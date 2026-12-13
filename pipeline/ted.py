"""Licitaciones españolas de ciberseguridad publicadas en TED (Diario Oficial de la UE), vía su API pública.

    python -I pipeline/ted.py --desde 20240101 --salida lotes/ted.json [--hasta 20261231]

TED solo recoge los contratos que superan los umbrales europeos. La consulta trae los anuncios de
compradores españoles cuyo título contiene alguna expresión del clasificador (o un CPV propio de
seguridad); después el clasificador local decide, con las mismas reglas que para PLACSP.
Los anuncios de un mismo procedimiento (convocatoria, adjudicación) se unen en una sola fila.
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import clasificador  # noqa: E402
import codice  # noqa: E402

API = "https://api.ted.europa.eu/v3/notices/search"
AGENTE = "cibercontratacion-abierta/1.0 research"
CAMPOS = ["publication-number", "notice-title", "notice-type", "publication-date", "buyer-name",
          "classification-cpv", "contract-nature", "estimated-value-proc", "total-value", "winner-name",
          "winner-identifier", "place-of-performance", "deadline-receipt-tender-date-lot",
          "procedure-identifier", "internal-identifier-proc", "links"]
NATURALEZA = {"supplies": "1", "services": "2", "works": "3"}
MAX_PAGINAS = 200


def consulta(desde, hasta):
    terminos = sorted({e for _, _, f, a in clasificador.CATEGORIAS for e in f + a})
    texto = " OR ".join('notice-title ~ "%s"' % t for t in terminos)
    cpv = " ".join(clasificador.CPV_NUCLEO)
    return ("buyer-country = ESP AND publication-date >= %s AND publication-date <= %s AND (%s OR classification-cpv IN (%s))"
            % (desde, hasta, texto, cpv))


def pedir(cuerpo):
    for intento in range(4):
        try:
            peticion = urllib.request.Request(API, data=json.dumps(cuerpo).encode(), headers={
                "Content-Type": "application/json", "User-Agent": AGENTE})
            with urllib.request.urlopen(peticion, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or intento == 3:
                raise
        except (urllib.error.URLError, TimeoutError):
            if intento == 3:
                raise
        time.sleep(10 * (intento + 1))


def anuncios(desde, hasta):
    cuerpo = {"query": consulta(desde, hasta), "fields": CAMPOS, "limit": 100, "scope": "ALL",
              "paginationMode": "ITERATION"}
    for _ in range(MAX_PAGINAS):
        d = pedir(cuerpo)
        yield from d.get("notices", [])
        token = d.get("iterationNextToken")
        if not token or not d.get("notices"):
            return
        cuerpo["iterationNextToken"] = token
        time.sleep(1)
    raise RuntimeError("más de %d páginas: acota el periodo" % MAX_PAGINAS)


def idioma(v):
    """Texto en español si lo hay; si no, el primero disponible."""
    if isinstance(v, dict):
        v = v.get("spa") or next(iter(v.values()), None)
    if isinstance(v, list):
        v = v[0] if v else None
    return v.strip() if isinstance(v, str) else None


def titulo_limpio(t):
    """Quita el prefijo «España – <descripción del CPV principal> – » que antepone TED.

    None si el prefijo es de otro país o de varios: compras conjuntas o de instituciones
    europeas en las que España es solo uno de los participantes.
    """
    partes = (t or "").split(" – ", 2)
    if len(partes) == 3:
        return partes[2] if partes[0].strip() in ("España", "Spain") else None
    return t


def numero(v):
    if isinstance(v, list):
        v = v[0] if v else None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, 2) if f > 0 else None


def fecha(v):
    return v[:10] if isinstance(v, str) else None


def estado(tipo, plazo):
    if tipo.startswith("can"):
        return "ADJ"
    if tipo.startswith("pin"):
        return "PRE"
    if plazo and plazo >= dt.date.today().isoformat():
        return "PUB"
    return "CERR"


def empresas(n):
    nombres = n.get("winner-name") or {}
    nombres = nombres.get("spa") or next(iter(nombres.values()), []) if isinstance(nombres, dict) else nombres or []
    nifs = n.get("winner-identifier") or []
    out, personas = {}, 0
    for i, nombre in enumerate(nombres):
        nif = (nifs[i] if i < len(nifs) else "") or ""
        a = codice.clasificar_adjudicatario(nombre, nif)
        if a == "persona":
            personas += 1
        elif a:
            out.setdefault(a["nif"] or a["nombre"], a)
    return list(out.values()), personas


def a_registro(n):
    titulo = titulo_limpio(idioma(n.get("notice-title")))
    if not titulo:
        return None
    cpvs = sorted(set(n.get("classification-cpv") or []))
    res = clasificador.clasificar([titulo], cpvs)
    if not res:
        return None
    lugar = next((p for p in n.get("place-of-performance") or [] if p.startswith("ES") and len(p) == 5), None)
    plazo = fecha(min(n.get("deadline-receipt-tender-date-lot") or [None], key=lambda x: x or "9"))
    tipo = n.get("notice-type") or ""
    emp, personas = empresas(n)
    html = (n.get("links") or {}).get("html") or {}
    return {
        "proc": n.get("procedure-identifier") or n["publication-number"],
        "url": html.get("SPA") or html.get("ENG"),
        "actualizado": fecha(n.get("publication-date")),
        "expediente": n.get("internal-identifier-proc"),
        "titulo": codice.limpiar_titulo(titulo),
        "estado": estado(tipo, plazo),
        "tipo": NATURALEZA.get((n.get("contract-nature") or [None])[0]),
        "organo": idioma(n.get("buyer-name")),
        "cpv": cpvs,
        "importe": numero(n.get("estimated-value-proc")),
        "adjudicado": numero(n.get("total-value")) if tipo.startswith("can") else None,
        "empresas": emp,
        "personas_fisicas": personas,
        "nuts": lugar,
        "ccaa": codice.NUTS2.get((lugar or "")[:4]),
        "plazo": plazo,
        "categoria": res[0],
        "motivo": res[1],
    }


def unir(registros):
    """Un procedimiento puede tener convocatoria y adjudicación: una fila con lo mejor de cada una."""
    procs = {}
    for r in sorted(registros, key=lambda r: r["actualizado"] or ""):
        p = procs.get(r["proc"])
        if p is None:
            procs[r["proc"]] = dict(r, publicado=r["actualizado"])
            continue
        for k in ("url", "titulo", "estado", "actualizado", "categoria", "motivo"):
            p[k] = r[k] or p[k]
        for k in ("expediente", "tipo", "organo", "importe", "nuts", "ccaa", "plazo"):
            p[k] = p[k] or r[k]
        p["adjudicado"] = r["adjudicado"] or p["adjudicado"]
        if r["empresas"] or r["personas_fisicas"]:
            p["empresas"], p["personas_fisicas"] = r["empresas"], r["personas_fisicas"]
        p["cpv"] = sorted(set(p["cpv"]) | set(r["cpv"]))
    out = []
    for proc, p in procs.items():
        p.pop("proc")
        p["id"] = "ted:" + proc
        p["fuente"] = "ted"
        p["importe_campo"] = "valor estimado (TED)" if p["importe"] else None
        p["lotes"] = []
        out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", required=True, help="AAAAMMDD")
    ap.add_argument("--hasta", default=dt.date.today().strftime("%Y%m%d"))
    ap.add_argument("--salida", required=True)
    a = ap.parse_args()
    for v in (a.desde, a.hasta):
        if not (v.isdigit() and len(v) == 8):
            sys.exit("fechas en formato AAAAMMDD")
    inicio = time.time()
    resumen = {"fuente": "ted", "periodo": "%s-%s" % (a.desde, a.hasta), "url": API}
    try:
        leidos, registros = 0, []
        for n in anuncios(a.desde, a.hasta):
            leidos += 1
            r = a_registro(n)
            if r:
                registros.append(r)
        resumen.update(estado="ok", entradas_leidas=leidos, registros=unir(registros))
    except Exception as e:  # noqa: BLE001 el resumen registra el fallo
        resumen.update(estado="error", error="%s: %s" % (type(e).__name__, str(e)[:200]))
    resumen["segundos"] = round(time.time() - inicio, 1)
    pathlib.Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.salida).write_text(json.dumps(resumen, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in resumen.items() if k != "registros"} | {"ciber": len(resumen.get("registros", []))},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
