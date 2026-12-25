---
id: t-d52ee1aa
title: "El MCP anuncia leer_factura_archivo aunque no pueda funcionar"
label: "tool sin extra instalado"
priority: 10
tags: [BACKEND]
status: merged
---

**Importancia: baja.**

`tools/list` devuelve siempre las tres herramientas. Con la instalación que publica
`server.json` (`uvx comparador-luz-gas mcp`, sin el extra) y con la imagen Docker (sin
`facturas`, sin `libzbar0`, sin `poppler-utils` y sin acceso al disco del usuario),
`leer_factura_archivo` falla siempre con `RuntimeError`.

Propuesta: no anunciar la herramienta si faltan `cv2` / `pyzbar` / `pdftoppm`; documentar
en README y `server.json` cómo arrancar con el extra (`uvx --from
'comparador-luz-gas[facturas]' ...`) y, si se quiere en Docker, una variante con el extra
y un volumen.

Origen: revisión de errores del 25 dic 2026 sobre `main` 4c8b2f9 (0.2.6).

## Acceptance gate

```bash
make lint && make test
```
