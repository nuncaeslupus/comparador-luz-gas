"""De argumentos a `Consulta` y de `Resultado` a JSON: lo que comparten el CLI y el MCP.

Los argumentos llegan como un diccionario con los nombres de la herramienta MCP
`comparar_ofertas`; el CLI traduce los suyos. Así una regla (qué prevalece, qué
falta, qué se rechaza) está escrita una sola vez.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .analisis import interpretar
from .cnmc import ArgumentoInvalido, Consulta, Resultado, Suministro
from .factura import Factura, anualizar, avisos_anualizar

POTENCIA_POR_DEFECTO = 3.45


@dataclass(frozen=True)
class Peticion:
    """Lo que hay que preguntar y con qué facturas se ha montado."""

    consulta: Consulta
    facturas: list[Factura] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def peticion_desde(a: dict[str, Any], facturas: Sequence[Factura] = ()) -> Peticion:
    """Monta la consulta. Lo explícito prevalece sobre lo que traigan las facturas.

    Con varias facturas el consumo se anualiza a partir de sus periodos, y el
    código postal y la potencia salen de la más reciente.
    """
    facturas = sorted(facturas, key=lambda f: f.fin_factura)
    ultima = facturas[-1] if facturas else None
    avisos: list[str] = []
    suministro: Suministro = a.get("suministro") or "luz"
    con_luz, con_gas = suministro in ("luz", "ambas"), suministro in ("gas", "ambas")
    mensual = bool(a.get("mensual"))
    if len(facturas) > 1:
        # También con un consumo explícito: el código postal y la potencia salen de aquí.
        try:
            anual = anualizar(facturas)
        except ValueError as e:
            raise ArgumentoInvalido(str(e)) from e

    cp = a.get("cp") or (ultima.codigo_postal if ultima else None)
    if not cp:
        raise ArgumentoInvalido("hace falta cp (o una factura o qr, que ya lo traen)")
    if mensual and ultima is None:
        raise ArgumentoInvalido(
            "mensual necesita una factura o qr: el periodo y sus fechas los da el QR"
        )
    if mensual and len(facturas) > 1:
        raise ArgumentoInvalido("mensual es el coste de un periodo: da una sola factura")

    consumo, franjas = a.get("consumo"), a.get("franjas")
    if franjas is not None:
        if len(franjas) != 3:
            raise ArgumentoInvalido("franjas necesita tres valores: punta, llano, valle")
        franjas = tuple(franjas)
        # Sin consumo explícito el total es su suma; con él, `Consulta` exige que cuadren.
        consumo = sum(franjas) if consumo is None else consumo
    elif consumo is None and len(facturas) > 1:
        consumo, franjas = anual
        avisos += avisos_anualizar(facturas)
    elif consumo is None and ultima:
        # Reparto real de la factura; si han forzado otro consumo, ya no cuadra.
        consumo, franjas = ultima.consumo_anual_total, ultima.consumo_anual
    consumo_gas = a.get("consumo_gas") or 0
    if con_luz and not consumo:
        raise ArgumentoInvalido("consumo es obligatorio para luz")
    if con_gas and not consumo_gas:
        raise ArgumentoInvalido("consumo_gas es obligatorio para gas")

    potencia = a.get("potencia")
    if potencia is None:
        potencia = ultima.potencia if ultima else POTENCIA_POR_DEFECTO
        if ultima and con_luz and ultima.potencia_p1 != ultima.potencia_p2:
            avisos.append(
                f"La factura tiene dos potencias ({ultima.potencia_p1} kW en punta y "
                f"{ultima.potencia_p2} kW en valle) y se ha comparado con la mayor en las dos: "
                "el término de potencia sale algo más caro de lo que pagarías."
            )

    return Peticion(
        Consulta(
            codigo_postal=str(cp),
            consumo_anual_luz=consumo or 0,
            consumo_anual_gas=consumo_gas,
            potencia=potencia,
            suministro=suministro,
            franjas=franjas,
            vivienda=not a.get("empresa"),
            permanencia=1 if a.get("sin_permanencia") else 2,
            servicios_adicionales=1 if a.get("sin_servicios") else 2,
            revision_precios=1 if a.get("sin_revision") else 2,
            consumo_factura_gas=a.get("consumo_factura_gas") or 0,
            **(ultima.periodo if mensual and ultima else {}),
        ),
        facturas,
        avisos,
    )


def montar_salida(
    r: Resultado, p: Peticion, *, anios: int = 3, max_ofertas: int | None = None
) -> dict[str, Any]:
    """El JSON que devuelven el CLI y el MCP."""
    if max_ofertas is not None and max_ofertas < 1:
        raise ArgumentoInvalido("max_ofertas tiene que ser 1 o más")
    salida = r.to_dict()
    if max_ofertas is not None and len(r.ofertas) > max_ofertas:
        salida["ofertas"] = salida["ofertas"][:max_ofertas]
        salida["ofertas_omitidas"] = len(r.ofertas) - max_ofertas
    salida["analisis"] = interpretar(r, anios)
    if p.avisos:
        salida["avisos_consumo"] = p.avisos
    if len(p.facturas) == 1:
        salida["factura"] = p.facturas[0].resumen()
    elif p.facturas:
        salida["facturas"] = [f.resumen() for f in p.facturas]
    return salida
