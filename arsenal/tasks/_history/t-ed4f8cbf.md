---
id: t-ed4f8cbf
title: "La estrategia de rotaci\u00f3n del an\u00e1lisis no es la mejor rotaci\u00f3n posible"
label: "rotaci\u00f3n mal calculada"
priority: 5
tags: [BACKEND]
status: merged
---

**Importancia: media.** El número se presenta como «lo que cuesta rotar».

`_rotacion()` en `analisis.py` solo usa ofertas marcadas «solo nuevos clientes», coge las
N más baratas el primer año y las suma. Problemas confirmados:

- Cualquier oferta se puede contratar como cliente nuevo; una oferta sin esa marca con
  mejor primer año se ignora.
- No se optimiza: rota todos los años aunque a partir de alguno salga más caro que
  quedarse. Ejemplo (3 años): A 500/900, B 700/950, C 900/990 (nuevos clientes), D
  560/560, E 300/800 → dice «rotar = 2100, ahorro -420», cuando E+A+D(560) sale mejor
  que quedarse (1680).
- No cuenta la permanencia ni `penalizacion_estimada` de las ofertas por las que se rota.

Propuesta: candidatas = mejor primer año de cada comercializadora entre todas las
ofertas; elegir cuántos años rotar minimizando el total (el resto, al precio estable de
la mejor); sumar o avisar de la penalización; si rotar no gana, decirlo en vez de dar un
ahorro negativo.

Origen: revisión de errores del 25 dic 2026 sobre `main` 4c8b2f9 (0.2.6).

## Acceptance gate

```bash
make lint && make test
```
