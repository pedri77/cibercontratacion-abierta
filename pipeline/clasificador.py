"""Reglas para decidir si una licitación es de ciberseguridad.

Las reglas son públicas a propósito: la web las enseña tal cual en «Cómo se hace».
Una licitación entra si cumple al menos una de estas condiciones:

1. Tiene un CPV propio de seguridad informática (CPV_NUCLEO).
2. Su título contiene una expresión fuerte (FUERTES).
3. Tiene un CPV de TIC o auditoría (CPV_APOYO) y además una expresión de apoyo (APOYO).

El texto se compara en minúsculas, sin tildes y por palabras completas.
"""
import re
import unicodedata

# CPV propios de seguridad informática (los 8 dígitos, sin el de control).
CPV_NUCLEO = {
    "48730000": "Paquetes de software de seguridad",
    "48731000": "Paquetes de software de seguridad de archivos",
    "48732000": "Paquetes de software de seguridad de datos",
    "48760000": "Paquetes de software de protección antivirus",
    "48761000": "Paquetes de software antivirus",
    "72212730": "Servicios de desarrollo de software de seguridad",
    "72212731": "Servicios de desarrollo de software de seguridad de archivos",
    "72212732": "Servicios de desarrollo de software de seguridad de datos",
    "72212760": "Servicios de desarrollo de software de protección antivirus",
    "72212761": "Servicios de desarrollo de software antivirus",
}

# CPV de TIC, auditoría o formación: solos no bastan.
CPV_APOYO_PREFIJOS = ("72", "48", "302", "324", "79212", "79132", "80533", "80550")

# Categoría, expresiones fuertes (bastan solas) y de apoyo (necesitan CPV de apoyo).
CATEGORIAS = [
    ("soc", "SOC y seguridad gestionada", [
        "centro de operaciones de seguridad", "centro de operaciones de ciberseguridad", "security operations center",
        "oficina de ciberseguridad", "oficina tecnica de seguridad", "seguridad gestionada",
        "servicios gestionados de seguridad", "monitorizacion de la seguridad", "monitorizacion de seguridad",
        "respuesta a incidentes de seguridad", "respuesta ante incidentes de ciberseguridad", "csirt", "cert",
    ], ["soc", "mdr", "vigilancia digital"]),
    ("siem", "SIEM y correlación", [
        "siem", "soar", "gestion de eventos de seguridad", "gestion de eventos e informacion de seguridad",
    ], ["correlacion de eventos"]),
    ("puesto", "Protección del puesto (EDR, XDR, antivirus)", [
        "antivirus", "antimalware", "anti-malware", "edr", "xdr", "endpoint detection", "proteccion de endpoints",
        "proteccion del puesto",
    ], ["proteccion avanzada"]),
    ("red", "Cortafuegos y seguridad de red", [
        "cortafuegos", "firewall", "firewalls", "seguridad perimetral", "prevencion de intrusiones",
        "deteccion de intrusiones", "microsegmentacion", "waf",
    ], ["seguridad de red", "seguridad de la red", "control de acceso a la red", "bastionado", "segmentacion de red", "proxy"]),
    ("auditoria", "Auditoría de seguridad y pentest", [
        "auditoria de seguridad", "auditorias de seguridad", "pentesting", "pentest", "test de intrusion",
        "pruebas de intrusion", "test de penetracion", "pruebas de penetracion", "hacking etico", "red team",
        "analisis de vulnerabilidades", "gestion de vulnerabilidades", "escaneo de vulnerabilidades",
    ], ["auditoria tecnica", "vulnerabilidades"]),
    ("ens", "ENS y cumplimiento", [
        "esquema nacional de seguridad", "adecuacion al ens", "certificacion del ens", "certificacion ens",
        "conformidad con el ens", "auditoria del ens", "iso 27001", "iso/iec 27001", "nis2",
    ], ["plan director de seguridad", "politica de seguridad", "analisis de riesgos"]),
    ("identidad", "Identidad y accesos", [
        "gestion de identidades", "acceso privilegiado", "accesos privilegiados", "autenticacion multifactor",
        "doble factor de autenticacion", "segundo factor de autenticacion",
    ], ["gestion de accesos", "identidad digital"]),
    ("datos", "Protección de datos y cifrado", [
        "prevencion de fuga de datos", "prevencion de perdida de datos", "dlp",
    ], ["cifrado", "encriptacion", "copias de seguridad inmutables"]),
    ("formacion", "Formación y concienciación", [
        "formacion en ciberseguridad", "concienciacion en ciberseguridad", "concienciacion en seguridad",
        "ciberejercicio", "ciberejercicios", "simulacion de phishing",
    ], ["phishing"]),
    ("general", "Ciberseguridad (general)", [
        "ciberseguridad", "ciber seguridad", "cybersecurity", "ciberataque", "ciberataques", "ciberamenazas",
        "ciberincidente", "ciberincidentes", "ciberresiliencia", "seguridad informatica",
        "seguridad de la informacion", "seguridad de los sistemas de informacion", "seguridad tic",
        "seguridad de las tic",
    ], ["seguridad logica", "seguridad digital"]),
]

ETIQUETAS = {clave: etiqueta for clave, etiqueta, _, _ in CATEGORIAS}


def normalizar(texto):
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", t)


def _patron(expresiones):
    partes = sorted((re.escape(e) for e in expresiones), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(partes) + r")(?![a-z0-9])")


_FUERTES = [(clave, _patron(f)) for clave, _, f, _ in CATEGORIAS]
_APOYO = [(clave, _patron(a)) for clave, _, _, a in CATEGORIAS if a]


def cpv8(codigo):
    d = re.sub(r"\D", "", codigo or "")
    return d[:8] if len(d) >= 8 else None


def clasificar(textos, cpvs):
    """Devuelve (categoria, motivo) si la licitación es de ciberseguridad, o None.

    textos: títulos del expediente y de sus lotes. cpvs: códigos CPV tal como vienen.
    El motivo dice qué regla la metió, para que se pueda comprobar.
    """
    texto = normalizar(" | ".join(t for t in textos if t))
    codigos = [c for c in (cpv8(x) for x in cpvs) if c]

    for clave, patron in _FUERTES:
        m = patron.search(texto)
        if m:
            return clave, "texto: «%s»" % m.group(0)

    nucleo = next((c for c in codigos if c in CPV_NUCLEO), None)
    if nucleo:
        clave = "puesto" if nucleo.startswith(("4876", "7221276")) else "general"
        return clave, "CPV %s" % nucleo

    apoyo = next((c for c in codigos if c.startswith(CPV_APOYO_PREFIJOS)), None)
    if apoyo:
        for clave, patron in _APOYO:
            m = patron.search(texto)
            if m:
                return clave, "CPV %s + texto: «%s»" % (apoyo, m.group(0))
    return None
