import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "pipeline"))

import clasificador  # noqa: E402
import ingesta  # noqa: E402

FIXTURE = RAIZ / "tests" / "fixtures" / "sintetico.atom"


def zip_sintetico(carpeta):
    ruta = pathlib.Path(carpeta) / "s.zip"
    with zipfile.ZipFile(ruta, "w") as z:
        z.write(FIXTURE, "parte1.atom")
    return ruta


class Clasificador(unittest.TestCase):
    def test_expresion_fuerte(self):
        self.assertEqual(clasificador.clasificar(["Servicio de ciberseguridad"], [])[0], "general")
        self.assertEqual(clasificador.clasificar(["Renovación de cortafuegos"], [])[0], "red")
        self.assertEqual(clasificador.clasificar(["Adecuación al Esquema Nacional de Seguridad"], [])[0], "ens")

    def test_palabra_completa(self):
        # «cert» no debe saltar dentro de «certamen»; «edr» no dentro de «cedro».
        self.assertIsNone(clasificador.clasificar(["Certamen de pintura"], []))
        self.assertIsNone(clasificador.clasificar(["Poda de cedros"], []))

    def test_apoyo_necesita_cpv(self):
        self.assertIsNone(clasificador.clasificar(["Servicio SOC"], ["90910000"]))
        self.assertEqual(clasificador.clasificar(["Servicio SOC"], ["72222300"])[0], "soc")

    def test_cpv_nucleo(self):
        self.assertEqual(clasificador.clasificar(["Licencias"], ["48761000-0"]), ("puesto", "CPV 48761000"))

    def test_no_ciber(self):
        self.assertIsNone(clasificador.clasificar(["Seguridad y vigilancia de edificios"], ["79713000"]))
        self.assertIsNone(clasificador.clasificar(["Suministro de mobiliario"], ["39160000"]))


class Adjudicatarios(unittest.TestCase):
    def test_reglas(self):
        import codice
        f = codice.clasificar_adjudicatario
        self.assertEqual(f("Empresa Inventada, S.L.", "B00000000")["nif"], "B00000000")
        self.assertEqual(f("Nombre Apellido", "00000000T"), "persona")
        self.assertEqual(f("Nombre Apellido", "***0000**"), "persona")
        self.assertEqual(f("Nombre Apellido", ""), "persona")
        self.assertEqual(f("Nombre Apellido, S.L.", "X0000000T"), "persona")  # un NIE nunca es empresa
        self.assertIsInstance(f("Inventada Group d.o.o.", "SI00000000"), dict)
        self.assertIsInstance(f("UTE Inventada Uno-Dos", "000000"), dict)
        self.assertIsInstance(f("Inventada Societe Anonyme", "FR00000000000"), dict)


class Ted(unittest.TestCase):
    def test_titulo(self):
        import ted
        self.assertEqual(ted.titulo_limpio("España – Servicios – Oficina de ciberseguridad"), "Oficina de ciberseguridad")
        self.assertIsNone(ted.titulo_limpio("Bélgica, Francia, España – Servicios – Algo"))

    def test_registro_y_union(self):
        import ted
        base = {"procedure-identifier": "p1", "notice-title": {"spa": "España – Servicios – Centro de operaciones de seguridad"},
                "classification-cpv": ["72000000"], "buyer-name": {"spa": ["Organismo Inventado"]},
                "place-of-performance": ["ES300", "ESP"], "contract-nature": ["services"],
                "links": {"html": {"SPA": "https://ted.europa.eu/es/notice/-/detail/1-2026"}}}
        cn = dict(base, **{"publication-number": "1-2026", "notice-type": "cn-standard", "publication-date": "2026-01-02+01:00",
                           "estimated-value-proc": "100000"})
        can = dict(base, **{"publication-number": "2-2026", "notice-type": "can-standard", "publication-date": "2026-03-02+01:00",
                            "total-value": 90000, "winner-name": {"spa": ["Empresa Inventada, S.L.", "Nombre Apellido"]},
                            "winner-identifier": ["B00000000", "00000000T"]})
        filas = ted.unir([ted.a_registro(cn), ted.a_registro(can)])
        self.assertEqual(len(filas), 1)
        f = filas[0]
        self.assertEqual((f["id"], f["estado"], f["importe"], f["adjudicado"]), ("ted:p1", "ADJ", 100000.0, 90000.0))
        self.assertEqual((f["publicado"], f["ccaa"], f["categoria"], f["personas_fisicas"]), ("2026-01-02", "Comunidad de Madrid", "soc", 1))
        self.assertEqual([e["nif"] for e in f["empresas"]], ["B00000000"])


class Ingesta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = ingesta.procesar("placsp", "202611", zip_sintetico(self.tmp.name))
        self.r = r
        self.por_id = {x["expediente"]: x for x in r["registros"]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_filtra_y_deduplica(self):
        self.assertEqual(self.r["entradas_leidas"], 4)
        self.assertEqual(sorted(self.por_id), ["EXP-SINT-1", "EXP-SINT-3"])
        self.assertEqual(self.por_id["EXP-SINT-1"]["estado"], "ADJ")  # gana la versión más reciente

    def test_campos(self):
        x = self.por_id["EXP-SINT-1"]
        self.assertEqual(x["organo"], "Ayuntamiento de Villaejemplo")
        self.assertEqual(x["importe"], 120000)
        self.assertEqual(x["importe_campo"], "TaxExclusiveAmount")
        self.assertEqual(x["adjudicado"], 99000)
        self.assertEqual(x["ccaa"], "Comunidad de Madrid")
        self.assertEqual(x["publicado"], "2026-10-01")
        self.assertEqual(x["categoria"], "soc")
        self.assertTrue(x["url"].startswith("https://contrataciondelestado.es/"))

    def test_persona_fisica_no_se_publica(self):
        x = self.por_id["EXP-SINT-1"]
        self.assertEqual([e["nif"] for e in x["empresas"]], ["B00000000"])
        self.assertEqual(x["personas_fisicas"], 1)
        self.assertNotIn("00000000T", json.dumps(self.r, ensure_ascii=False))
        self.assertNotIn("Nombre Inventado", json.dumps(self.r, ensure_ascii=False))

    def test_titulo_sin_datos_personales(self):
        t = self.por_id["EXP-SINT-3"]["titulo"]
        self.assertNotIn("00000000T", t)
        self.assertNotIn("@", t)
        self.assertEqual(self.por_id["EXP-SINT-3"]["importe"], 1500.5)  # suma de lotes
        self.assertEqual(self.por_id["EXP-SINT-3"]["categoria"], "puesto")


class Publicar(unittest.TestCase):
    def test_cli_y_publicar(self):
        with tempfile.TemporaryDirectory() as tmp:
            salida = pathlib.Path(tmp) / "lote.json"
            subprocess.run([sys.executable, "-I", str(RAIZ / "pipeline" / "ingesta.py"), "--fuente", "placsp",
                            "--periodo", "202611", "--salida", str(salida), "--zip", str(zip_sintetico(tmp))],
                           check=True, capture_output=True)
            lote = json.loads(salida.read_text())
            self.assertEqual(lote["estado"], "ok")
            self.assertEqual(len(lote["registros"]), 2)


if __name__ == "__main__":
    unittest.main()
