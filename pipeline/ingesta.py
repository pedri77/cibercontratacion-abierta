"""Descarga un archivo de PLACSP (un mes o un año), lo recorre y guarda solo las licitaciones de ciberseguridad.

    python -I pipeline/ingesta.py --fuente placsp --periodo 202611 --salida lotes/placsp-202611.json

El ZIP se guarda en disco y se lee entrada a entrada: nunca se carga entero en memoria.
La salida lleva los registros clasificados y un resumen de lo leído (para la página de método).
"""
import argparse
import json
import os
import pathlib
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from defusedxml.ElementTree import iterparse  # noqa: E402

import clasificador  # noqa: E402
import codice  # noqa: E402

BASE = "https://contrataciondelsectorpublico.gob.es/sindicacion/"
FUENTES = {
    "placsp": BASE + "sindicacion_643/licitacionesPerfilesContratanteCompleto3_{periodo}.zip",
    "agregadas": BASE + "sindicacion_1044/PlataformasAgregadasSinMenores_{periodo}.zip",
}
NOMBRES = {
    "placsp": "Perfiles del contratante alojados en PLACSP",
    "agregadas": "Plataformas autonómicas agregadas a PLACSP (sin menores)",
}
AGENTE = "cibercontratacion-abierta/1.0 (+https://github.com/pedri77/cibercontratacion-abierta)"
LIMITE = 6 * 1024**3
ATOM = "{http://www.w3.org/2005/Atom}"


def descargar(url, destino):
    peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    for intento in range(3):
        try:
            with urllib.request.urlopen(peticion, timeout=120) as r, open(destino, "wb") as f:
                tipo = r.headers.get("Content-Type", "")
                n = 0
                while True:
                    trozo = r.read(1 << 20)
                    if not trozo:
                        break
                    n += len(trozo)
                    if n > LIMITE:
                        raise ValueError("archivo mayor de %d bytes" % LIMITE)
                    f.write(trozo)
            if not zipfile.is_zipfile(destino):
                raise ValueError("no es un ZIP (Content-Type %s, %d bytes)" % (tipo, n))
            return n
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            if intento == 2:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if intento == 2:
                raise
        time.sleep(30 * (intento + 1))


def entradas(ruta_zip):
    with zipfile.ZipFile(ruta_zip) as z:
        for info in z.infolist():
            if not info.filename.lower().endswith((".atom", ".xml")):
                continue
            with z.open(info) as f:
                raiz = None
                for evento, e in iterparse(f, events=("start", "end")):
                    if raiz is None and evento == "start":
                        raiz = e
                    elif evento == "end" and e.tag == ATOM + "entry":
                        yield e
                        raiz.clear()


def procesar(fuente, periodo, ruta_zip):
    leidas, campos, elegidos = 0, {}, {}
    for e in entradas(ruta_zip):
        r = codice.leer_entrada(e)
        if r is None or not r["id"]:
            continue
        leidas += 1
        for k in ("url", "organo", "importe", "nuts", "publicado", "estado", "tipo"):
            campos[k] = campos.get(k, 0) + (1 if r.get(k) else 0)
        campos["cpv"] = campos.get("cpv", 0) + (1 if r["cpv"] else 0)
        res = clasificador.clasificar(r.pop("_textos"), r["cpv"])
        if not res:
            continue
        r["categoria"], r["motivo"] = res
        r["fuente"] = fuente
        previo = elegidos.get(r["id"])
        if previo is None or (r["actualizado"] or "") >= (previo["actualizado"] or ""):
            elegidos[r["id"]] = r
    return {
        "fuente": fuente,
        "periodo": periodo,
        "entradas_leidas": leidas,
        "relleno": {k: round(v / leidas, 3) if leidas else 0 for k, v in sorted(campos.items())},
        "registros": list(elegidos.values()),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fuente", choices=sorted(FUENTES), required=True)
    ap.add_argument("--periodo", required=True, help="AAAAMM o AAAA")
    ap.add_argument("--salida", required=True)
    ap.add_argument("--zip", help="ZIP ya descargado (pruebas)")
    a = ap.parse_args()
    if not (a.periodo.isdigit() and len(a.periodo) in (4, 6)):
        sys.exit("periodo debe ser AAAAMM o AAAA")

    url = FUENTES[a.fuente].format(periodo=a.periodo)
    inicio = time.time()
    resumen = {"fuente": a.fuente, "periodo": a.periodo, "url": url}
    with tempfile.TemporaryDirectory() as tmp:
        ruta = a.zip or os.path.join(tmp, "archivo.zip")
        try:
            resumen["bytes"] = os.path.getsize(ruta) if a.zip else descargar(url, ruta)
        except urllib.error.HTTPError as e:
            resumen.update(estado="no publicado" if e.code == 404 else "error", error="HTTP %d" % e.code)
        except Exception as e:  # noqa: BLE001 la salida registra el fallo y el lote sigue con las demás fuentes
            resumen.update(estado="error", error="%s: %s" % (type(e).__name__, str(e)[:200]))
        else:
            resumen.update(procesar(a.fuente, a.periodo, ruta), estado="ok")
    resumen["segundos"] = round(time.time() - inicio, 1)
    pathlib.Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.salida).write_text(json.dumps(resumen, ensure_ascii=False), encoding="utf-8")
    n = len(resumen.get("registros", []))
    print(json.dumps({k: v for k, v in resumen.items() if k != "registros"} | {"ciber": n}, ensure_ascii=False))


if __name__ == "__main__":
    main()
