"""Une los lotes de ingesta con los datos publicados y escribe lo que lee la web.

    python -I pipeline/publicar.py lotes/*.json

web/datos/licitaciones.json  una fila por expediente (la versión más reciente gana)
web/datos/meta.json          fecha de actualización, cobertura por fuente y periodo, reglas
"""
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import clasificador  # noqa: E402
import codice  # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parent.parent
DATOS = RAIZ / "web" / "datos"
CAMPOS = ["id", "url", "actualizado", "expediente", "titulo", "lotes", "estado", "tipo", "organo", "cpv",
          "importe", "importe_campo", "adjudicado", "empresas", "personas_fisicas", "nuts", "ccaa",
          "publicado", "plazo", "categoria", "motivo", "fuente"]


def leer(ruta, defecto):
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else defecto


def main(rutas):
    filas = {f["id"]: f for f in leer(DATOS / "licitaciones.json", [])}
    meta = leer(DATOS / "meta.json", {})
    cobertura = {(c["fuente"], c["periodo"]): c for c in meta.get("cobertura", [])}

    for ruta in rutas:
        lote = json.loads(pathlib.Path(ruta).read_text(encoding="utf-8"))
        registros = lote.pop("registros", [])
        clave = (lote["fuente"], lote["periodo"])
        if lote.get("estado") != "ok" and cobertura.get(clave, {}).get("estado") == "ok":
            # Un fallo puntual no borra una cobertura buena anterior: se anota y se conserva.
            cobertura[clave]["ultimo_error"] = lote.get("error")
            continue
        lote["ciber"] = len(registros)
        lote["revisado"] = dt.date.today().isoformat()
        cobertura[clave] = lote
        for r in registros:
            previo = filas.get(r["id"])
            if previo is None or (r["actualizado"] or "") >= (previo["actualizado"] or ""):
                filas[r["id"]] = {k: r.get(k) for k in CAMPOS}

    lista = sorted(filas.values(), key=lambda f: (f["publicado"] or f["actualizado"] or "", f["id"]), reverse=True)
    DATOS.mkdir(parents=True, exist_ok=True)
    (DATOS / "licitaciones.json").write_text(
        json.dumps(lista, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta = {
        "actualizado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "total": len(lista),
        "fuentes": {"placsp": "Perfiles del contratante alojados en PLACSP (sindicación 643)",
                    "agregadas": "Plataformas autonómicas agregadas a PLACSP, sin contratos menores (sindicación 1044)"},
        "cobertura": sorted(cobertura.values(), key=lambda c: (c["fuente"], c["periodo"])),
        "categorias": clasificador.ETIQUETAS,
        "estados": codice.ESTADOS,
        "tipos": codice.TIPOS,
        "reglas": {
            "cpv_nucleo": clasificador.CPV_NUCLEO,
            "cpv_apoyo_prefijos": list(clasificador.CPV_APOYO_PREFIJOS),
            "expresiones": {clave: {"fuertes": f, "apoyo": a} for clave, _, f, a in clasificador.CATEGORIAS},
        },
    }
    (DATOS / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"total": len(lista), "lotes": len(rutas)}))


if __name__ == "__main__":
    main(sys.argv[1:])
