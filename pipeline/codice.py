"""Lectura de entradas Atom/CODICE de la Plataforma de Contratación del Sector Público.

Solo se leen los campos que publica la web. Se buscan por nombre local (sin espacio de
nombres), como hace Licitante, porque PLACSP mezcla varios espacios de nombres CODICE.
"""
import re

ESTADOS = {
    "PRE": "Anuncio previo",
    "PUB": "En plazo",
    "EV": "Pendiente de adjudicación",
    "ADJ": "Adjudicada",
    "RES": "Resuelta",
    "ANUL": "Anulada",
    "CERR": "Plazo cerrado, sin adjudicación publicada",
}

TIPOS = {
    "1": "Suministros",
    "2": "Servicios",
    "3": "Obras",
    "21": "Gestión de servicios públicos",
    "22": "Concesión de servicios",
    "31": "Concesión de obras",
    "40": "Colaboración público-privada",
    "7": "Administrativo especial",
    "8": "Privado",
    "50": "Patrimonial",
    "999": "Otros",
}

# Prefijo NUTS 2 → comunidad o ciudad autónoma.
NUTS2 = {
    "ES11": "Galicia", "ES12": "Principado de Asturias", "ES13": "Cantabria",
    "ES21": "País Vasco", "ES22": "Comunidad Foral de Navarra", "ES23": "La Rioja",
    "ES24": "Aragón", "ES30": "Comunidad de Madrid", "ES41": "Castilla y León",
    "ES42": "Castilla-La Mancha", "ES43": "Extremadura", "ES51": "Cataluña",
    "ES52": "Comunitat Valenciana", "ES53": "Illes Balears", "ES61": "Andalucía",
    "ES62": "Región de Murcia", "ES63": "Ceuta", "ES64": "Melilla", "ES70": "Canarias",
}

# Identificadores fiscales. Una persona jurídica española lleva CIF (letra + 7 cifras + control);
# una persona física, DNI (8 cifras + letra) o NIE (X, Y, Z + 7 cifras + letra) o NIF K, L, M.
CIF = re.compile(r"^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$")
PERSONA = re.compile(r"^(?:\d{8}[A-Z]|[XYZKLM]\d{7}[A-Z])$")
# Señales de persona jurídica en el nombre, en cualquier posición (formas sociales y palabras de empresa).
FORMA_SOCIAL = re.compile(
    r"(?<![a-z0-9])(s\.?\s?l\.?\s?u?|s\.?\s?a\.?\s?u?|s\.?\s?l\.?\s?l|s\.?\s?coop|u\.?t\.?e|a\.?i\.?e|"
    r"gmbh|ltd|limited|inc|llc|corp|b\.?v|n\.?v|s\.?p\.?a|s\.?a\.?s|s\.?r\.?l|sarl|ag|plc|oy|ab|a/s|d\.?o\.?o|"
    r"sociedad|societe|societ[aà]|company|compa[nñ][ií]a|group|grupo|holding|international|internacional|"
    r"electronics|products|solutions|soluciones|systems|sistemas|technolog\w*|tecnolog\w*|consulting|"
    r"consultor\w*|services|servicios|ingenier\w*|telecom\w*|comunicaciones|networks|software|"
    r"fundaci[oó]n|asociaci[oó]n|universidad|instituto|cooperativa)(?![a-z0-9])",
    re.I,
)

# Datos personales que no deben salir en un título: DNI, NIE y correo.
DNI_NIE = re.compile(r"(?<![0-9A-Z])(?:\d{8}|[XYZ]\d{7})-?[A-Z](?![0-9A-Z])", re.I)
CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def local(e):
    return e.tag.rsplit("}", 1)[-1]


def hijos(e, nombre):
    return [x for x in e if local(x) == nombre] if e is not None else []


def hijo(e, nombre):
    return next(iter(hijos(e, nombre)), None)


def ruta(e, *pasos):
    for p in pasos:
        e = hijo(e, p)
        if e is None:
            return None
    return e


def texto(e, *pasos):
    x = ruta(e, *pasos)
    return x.text.strip() if x is not None and x.text and x.text.strip() else None


def importe(e):
    try:
        v = float(e.text)
    except (AttributeError, TypeError, ValueError):
        return None
    return round(v, 2) if v > 0 else None


def presupuesto(proyecto):
    """Presupuesto base sin impuestos; si falta, el valor estimado del contrato."""
    b = hijo(proyecto, "BudgetAmount")
    for campo in ("TaxExclusiveAmount", "EstimatedOverallContractAmount", "TotalAmount"):
        v = importe(hijo(b, campo))
        if v:
            return v, campo
    return None, None


def cpvs(proyecto):
    return [x.text.strip() for c in hijos(proyecto, "RequiredCommodityClassification")
            for x in hijos(c, "ItemClassificationCode") if x.text]


def limpiar_titulo(t):
    if not t:
        return t
    t = DNI_NIE.sub("[dato personal oculto]", t)
    return CORREO.sub("[correo oculto]", t)


def adjudicatario(resultado):
    parte = hijo(resultado, "WinningParty")
    if parte is None:
        return None
    return clasificar_adjudicatario(texto(parte, "PartyName", "Name"), texto(parte, "PartyIdentification", "ID"))


def clasificar_adjudicatario(nombre, nif):
    """{'nombre', 'nif'} si es persona jurídica; 'persona' si es (o puede ser) persona física."""
    nombre = (nombre or "").strip() or None
    nif = (nif or "").upper().replace("-", "").replace(" ", "")
    nif = nif[2:] if nif.startswith("ES") and len(nif) == 11 else nif
    if not nombre and not nif:
        return None
    # Un DNI o NIE, o un identificador enmascarado (TED los publica así), es de persona física.
    if nif and (PERSONA.match(nif) or "*" in nif):
        return "persona"
    if nif and CIF.match(nif):
        return {"nombre": nombre, "nif": nif}
    # Sin NIF español reconocible: solo se publica si el nombre lleva forma social.
    if nombre and FORMA_SOCIAL.search(nombre):
        return {"nombre": nombre, "nif": nif or None}
    return "persona"


def fecha_publicacion(estado):
    fechas = []
    for aviso in hijos(estado, "ValidNoticeInfo"):
        for pub in hijos(aviso, "AdditionalPublicationStatus"):
            for ref in hijos(pub, "AdditionalPublicationDocumentReference"):
                f = texto(ref, "IssueDate")
                if f:
                    fechas.append(f[:10])
    return min(fechas) if fechas else None


def leer_entrada(entrada):
    """Una entrada Atom → dict con los campos de la web, o None si no es un expediente."""
    estado = next((x for x in entrada.iter() if local(x) == "ContractFolderStatus"), None)
    if estado is None:
        return None
    enlace = next((x.get("href") for x in hijos(entrada, "link") if x.get("href")), None)
    proyecto = hijo(estado, "ProcurementProject")
    organo = ruta(estado, "LocatedContractingParty", "Party")
    lotes = hijos(estado, "ProcurementProjectLot")

    titulos = [texto(proyecto, "Name") or texto(entrada, "title")]
    codigos = cpvs(proyecto)
    for lote in lotes:
        lp = hijo(lote, "ProcurementProject")
        titulos.append(texto(lp, "Name"))
        codigos += cpvs(lp)

    base, base_campo = presupuesto(proyecto)
    if base is None and lotes:
        suma = [presupuesto(hijo(l, "ProcurementProject"))[0] for l in lotes]
        if suma and all(suma):
            base, base_campo = round(sum(suma), 2), "suma de lotes"

    nuts = texto(proyecto, "RealizedLocation", "CountrySubentityCode")
    empresas, personas, adjudicado = {}, 0, 0.0
    for r in hijos(estado, "TenderResult"):
        a = adjudicatario(r)
        if a == "persona":
            personas += 1
        elif a:
            empresas.setdefault(a["nif"] or a["nombre"], a)
        v = importe(ruta(r, "AwardedTenderedProject", "LegalMonetaryTotal", "TaxExclusiveAmount"))
        adjudicado += v or 0

    return {
        "id": texto(entrada, "id"),
        "url": enlace,
        "actualizado": texto(entrada, "updated"),
        "expediente": texto(estado, "ContractFolderID"),
        "titulo": limpiar_titulo(titulos[0]),
        "lotes": [limpiar_titulo(t) for t in titulos[1:] if t],
        "estado": texto(estado, "ContractFolderStatusCode"),
        "tipo": texto(proyecto, "TypeCode"),
        "organo": texto(organo, "PartyName", "Name"),
        "cpv": sorted(set(codigos)),
        "importe": base,
        "importe_campo": base_campo,
        "adjudicado": round(adjudicado, 2) or None,
        "empresas": list(empresas.values()),
        "personas_fisicas": personas,
        "nuts": nuts,
        "ccaa": NUTS2.get((nuts or "")[:4]),
        "publicado": fecha_publicacion(estado),
        "plazo": texto(estado, "TenderingProcess", "TenderSubmissionDeadlinePeriod", "EndDate"),
        "_textos": [t for t in titulos if t],
    }
