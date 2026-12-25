---
id: t-3f3dafc8
title: "El modo mensual con gas o ambas no se puede usar desde el CLI ni el MCP"
label: "mensual con gas"
priority: 10
tags: [BACKEND]
status: merged
---

**Importancia: baja.** Confirmado.

`Consulta` exige `consumo_factura_gas` en modo factura con gas, pero ni el CLI ni el MCP
tienen cómo darlo: `--mensual --suministro ambas` acaba siempre en `ValueError` (traceback
en el CLI). La descripción de la herramienta MCP no dice que `mensual` sea solo de luz.

Propuesta por defecto: añadir `--consumo-factura-gas` / `consumo_factura_gas`; si no se
quiere, rechazarlo pronto con un mensaje claro y documentar que `mensual` es solo luz.

Origen: revisión de errores del 25 dic 2026 sobre `main` 4c8b2f9 (0.2.6).

## Acceptance gate

```bash
make lint && make test
```
