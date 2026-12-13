# CiberContratación abierta

Qué compra el sector público español en ciberseguridad: las licitaciones de ciberseguridad publicadas en TED (Diario Oficial de la UE) y en la Plataforma de Contratación del Sector Público (PLACSP), con quién las convoca, qué piden, por cuánto y quién las gana.

**Web:** <https://pedri77.github.io/cibercontratacion-abierta/>

Sustituye a la antigua CiberContratación (con servidor y base de datos) por una web estática sin coste: GitHub Actions consulta TED cada semana y GitHub Pages lo publica. PLACSP bloquea las descargas automáticas desde diciembre de 2026: sus archivos se incorporan a mano (abajo).

## Cómo funciona

| Pieza | Qué hace |
|---|---|
| `pipeline/ted.py` | Consulta la API pública de TED (anuncios de compradores españoles con alguna expresión del clasificador en el título o un CPV de seguridad) y une convocatoria y adjudicación de cada procedimiento |
| `pipeline/ingesta.py` | Lee un archivo mensual o anual de PLACSP (sindicación 643 o 1044), lo lee entrada a entrada sin cargarlo en memoria y guarda solo las licitaciones de ciberseguridad |
| `pipeline/codice.py` | Lee de cada entrada CODICE los campos que publica la web |
| `pipeline/clasificador.py` | Reglas públicas que deciden qué es ciberseguridad (CPV y expresiones del título) |
| `pipeline/publicar.py` | Une los lotes con lo ya publicado (gana la versión más reciente de cada expediente; si un expediente está en PLACSP y en TED, queda el de PLACSP con enlace a TED) y escribe `web/datos/` |
| `web/` | Página estática sin dependencias: panorama, explorador con filtros y CSV, organismos, empresas y método |
| `.github/workflows/actualizar.yml` | Cada lunes: TED de las últimas 6 semanas. A mano: TED desde la fecha que se indique |
| `.github/workflows/aviso-dominio.yml` | Cada lunes: abre una incidencia si al dominio de Licitante le quedan menos de 45 días |

Recarga histórica de TED:

```bash
gh workflow run actualizar.yml -f desde=20240101
```

### PLACSP, a mano

1. En el navegador, descarga el ZIP del mes desde la [página de datos abiertos de Hacienda](https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/LicitacionesContratante.aspx) («Licitaciones publicadas en la Plataforma», sindicación 643).
2. Procésalo y publícalo (el ZIP no se sube: solo el resultado):

```bash
git pull --rebase
python -I pipeline/ingesta.py --fuente placsp --periodo 202611 --zip ~/Downloads/licitacionesPerfilesContratanteCompleto3_202611.zip --salida lotes/placsp-202611.json
python -I pipeline/publicar.py lotes/placsp-202611.json
git add web/datos && git commit -m "Datos: PLACSP 202611" && git push
```

Pruebas (datos sintéticos):

```bash
pip install --require-hashes -r requirements.txt
python -m unittest discover -s tests
```

## Datos personales

Los adjudicatarios que son personas físicas (NIF con formato de DNI o NIE, o sin forma social reconocible) no se nombran: solo se cuentan. Un NIF enmascarado (TED los publica así cuando es de una persona) también cuenta como persona física. Los títulos y números de expediente pasan por un filtro que oculta DNI, NIE y correos. El filtro reduce el riesgo, no lo elimina: si ves un dato personal, abre una incidencia.

## Límites

- TED solo tiene los contratos por encima de los umbrales europeos; los pequeños solo están en los meses de PLACSP incorporados.
- Sin contratos menores ni plataformas que PLACSP no agrega.
- La clasificación lee títulos y CPV, no pliegos.
- Importes sin IVA: en PLACSP, presupuesto base o, si falta, valor estimado; en TED, valor estimado del procedimiento (puede incluir prórrogas).

## Fuente y licencias

Datos: [TED](https://ted.europa.eu/), Oficina de Publicaciones de la UE (Decisión 2011/833/UE), y Ministerio de Hacienda, [Plataforma de Contratación del Sector Público](https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/LicitacionesContratante.aspx), reutilizados conforme a la Ley 37/2007. La fuente oficial es siempre el anuncio enlazado.

Código: MIT. Tipografías Newsreader e IBM Plex: SIL Open Font License 1.1 (`web/fuentes/`).
