# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Fechas de
publicación de las releases de GitHub.

## [Unreleased]

## [0.3.0] - 2026-12-25

### Añadido
- Workflow de OpenSSF Scorecard, procedencia de compilación (attestation) de las
  distribuciones, acciones fijadas a SHA, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`,
  `SECURITY.md`, `CITATION.cff` y `context7.json`.
- Reglas de seguridad de ruff (`S`) y test de fuzzing de `desde_qr`.
- Varias facturas a la vez (`--factura`/`--qr` repetidos, `qrs` en el MCP): anualiza su
  consumo, y rechaza las repetidas, solapadas o de distinto CUPS (#86).
- `--sin-servicios`, `--sin-revision`, `--max-ofertas` y `--consumo-factura-gas`, también en
  el MCP (#79, #83).
- `regulada` (PVPC o TUR) y `detalle_servicios` en cada oferta; `tarifa_regulada` en el
  análisis (#77, #78).
- `--potencia-valle` (`potencia_valle` en el MCP y en `Consulta`), y `revision` en cada
  oferta: cada cuánto puede cambiar el precio (#72, #78).
- Canario semanal contra la API real de la CNMC (#84).

### Cambiado
- La comparación ya no incluye `crudo` ni `url_qr` de la factura, y enmascara el CUPS.
  Completos en `--solo-datos` y `leer_factura_*` (#82).
- Los errores del CLI son una línea JSON en stderr, con código 1 o 2 (#73).
- `rotar_nuevo_cliente` busca el plan más barato entre todas las ofertas y dice si no
  conviene (#76).
- El MCP valida los argumentos contra su esquema (#75) y solo anuncia `leer_factura_archivo`
  si puede funcionar (#81).
- `Consulta` rechaza datos imposibles: código postal, consumos, potencia y franjas que no
  suman el total (#74).
- Topes de tamaño, páginas y tiempo al leer facturas del disco (#80).

### Corregido
- `desde_qr` lanza `SinQR` (no `ValueError`) ante una URL mal formada como `http://[`.
- Un PDF cuyo QR no se leía a la primera acababa en `CalledProcessError`; ahora llega a las
  pasadas ampliadas o da `SinQR` (#70).
- Los errores HTTP de la CNMC llevan su motivo, y una respuesta con otra forma da
  `RespuestaInesperada` (#73).
- Con dos potencias distintas se manda cada una en su franja, como la web; antes iba la
  mayor en las dos y el importe salía inflado (#72).
- El PVPC previsto para el año siguiente ya no entra como una oferta fija más (#78).
- Si la CNMC corta la conexión, se reintenta hasta dos veces.
- Un QR con unidades (`pP1=4.6kW`) se lee bien.
- El redondeo del modo factura ya no puede dar un consumo de valle negativo (#74).
- En gas, el análisis no habla de franjas horarias ni del PVPC (#77).
- EDP ya no figura como «grande ausente»: no vende a hogares (#78).

## [0.2.6] - 2026-11-26

### Cambiado
- Palabras clave y clasificadores de PyPI.
- Se vuelve a vendorizar claude-arsenal (hasta 5.33.1) y se adopta su política de revisión.

## [0.2.5] - 2026-10-20

### Cambiado
- README reescrito, con las entradas del MCP solo de gas y la descripción de `--factura`;
  se muestra bien en PyPI.

## [0.2.4] - 2026-10-15

### Cambiado
- Los parámetros de las herramientas MCP se describen en sus descripciones.

## [0.2.3] - 2026-10-15

### Cambiado
- Descripciones MCP con formato de parámetros, coste y errores típicos.

## [0.2.2] - 2026-10-15

### Añadido
- Herramienta MCP `leer_factura_archivo` y esquemas de salida.

### Cambiado
- Descripciones MCP más precisas.

## [0.2.1] - 2026-10-15

### Añadido
- Publicación en el registro oficial de MCP.

## [0.2.0] - 2026-10-15

### Añadido
- Servidor MCP por stdio y metadatos para Glama.

## [0.1.0] - 2026-10-12

### Añadido
- Primera versión: consulta a la CNMC, lectura del QR de la factura, análisis a largo plazo,
  CLI y publicación automática en PyPI.

[Unreleased]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.6...v0.3.0
[0.2.6]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/nuncaeslupus/comparador-luz-gas/releases/tag/v0.1.0
