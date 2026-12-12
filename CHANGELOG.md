# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). Fechas de
publicación de las releases de GitHub.

## [Unreleased]

### Añadido
- Workflow de OpenSSF Scorecard, procedencia de compilación (attestation) de las
  distribuciones, acciones fijadas a SHA, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`,
  `SECURITY.md`, `CITATION.cff` y `context7.json`.
- Reglas de seguridad de ruff (`S`) y test de fuzzing de `desde_qr`.

### Corregido
- `desde_qr` lanza `SinQR` (no `ValueError`) ante una URL mal formada como `http://[`.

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

[Unreleased]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.6...HEAD
[0.2.6]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/nuncaeslupus/comparador-luz-gas/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/nuncaeslupus/comparador-luz-gas/releases/tag/v0.1.0
