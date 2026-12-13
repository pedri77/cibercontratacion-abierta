# CiberContratación abierta

Qué compra el sector público español en ciberseguridad: cada licitación de ciberseguridad publicada en la Plataforma de Contratación del Sector Público (PLACSP) y en las plataformas autonómicas que agrega, con quién la convoca, qué pide, por cuánto y quién la gana.

**Web:** <https://pedri77.github.io/cibercontratacion-abierta/>

Sustituye a la antigua CiberContratación (con servidor y base de datos) por una web estática sin coste: GitHub Actions descarga los datos cada semana y GitHub Pages los publica.

## Cómo funciona

| Pieza | Qué hace |
|---|---|
| `pipeline/ingesta.py` | Descarga un archivo mensual o anual de PLACSP (sindicación 643 o 1044), lo lee entrada a entrada sin cargarlo en memoria y guarda solo las licitaciones de ciberseguridad |
| `pipeline/codice.py` | Lee de cada entrada CODICE los campos que publica la web |
| `pipeline/clasificador.py` | Reglas públicas que deciden qué es ciberseguridad (CPV y expresiones del título) |
| `pipeline/publicar.py` | Une los lotes con lo ya publicado (gana la versión más reciente de cada expediente) y escribe `web/datos/` |
| `web/` | Página estática sin dependencias: panorama, explorador con filtros y CSV, organismos, empresas y método |
| `.github/workflows/actualizar.yml` | Cada lunes: mes en curso y anterior. A mano: cualquier periodo (`AAAAMM` o `AAAA`) |

Recarga histórica a mano:

```bash
gh workflow run actualizar.yml -f periodos="2024 2025 202601 202602"
```

Pruebas (datos sintéticos):

```bash
pip install --require-hashes -r requirements.txt
python -m unittest discover -s tests
```

## Datos personales

Los adjudicatarios que son personas físicas (NIF con formato de DNI o NIE, o sin forma social reconocible) no se nombran: solo se cuentan. Los títulos pasan por un filtro que oculta DNI, NIE y correos. El filtro reduce el riesgo, no lo elimina: si ves un dato personal, abre una incidencia.

## Límites

- Sin contratos menores ni plataformas que PLACSP no agrega.
- La clasificación lee títulos y CPV, no pliegos.
- Importes sin IVA: presupuesto base o, si falta, valor estimado.

## Fuente y licencias

Datos: Ministerio de Hacienda, [Plataforma de Contratación del Sector Público](https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/LicitacionesContratante.aspx), reutilizados conforme a la Ley 37/2007. La fuente oficial es siempre el anuncio enlazado.

Código: MIT. Tipografías Newsreader e IBM Plex: SIL Open Font License 1.1 (`web/fuentes/`).
