---
id: t-d37fe4c3
title: "Canario semanal contra la API real de la CNMC"
label: "canario de la API"
priority: 10
tags: [INFRA]
status: merged
---

**Idea.** Importancia: media a la larga.

El cliente imita al formulario de la web (unos 60 parámetros obligatorios) contra una
API sin documentar ni versionar. `make test-live` existe pero nadie lo corre: si la CNMC
cambia un parámetro, el paquete publicado deja de funcionar y nadie se entera.

Propuesta: workflow programado (semanal) que corra `make test-live` para luz, gas, ambas
y modo factura, y abra o actualice una issue si falla. Ampliar los tests `live` a esos
cuatro casos y a comprobar las claves que usa `_oferta()`. Si los runners de GitHub no
llegan al host de la CNMC, dejarlo documentado y cerrar.

Origen: revisión de errores del 25 dic 2026 sobre `main` 4c8b2f9 (0.2.6).

## Acceptance gate

```bash
make lint && make test
```
