"""CLI: perfil de consumo entra, JSON sale."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from typing import Any, NoReturn

from comparador_luz_gas.analisis import interpretar
from comparador_luz_gas.cnmc import ArgumentoInvalido, Resultado, comparar
from comparador_luz_gas.factura import Factura, desde_fichero, desde_qr
from comparador_luz_gas.peticion import montar_salida, peticion_desde


def _fallo(error: str, mensaje: str) -> None:
    """Una línea JSON en stderr, con la misma forma que los errores del MCP."""
    print(
        json.dumps({"ok": False, "error": error, "message": mensaje}, ensure_ascii=False),
        file=sys.stderr,
    )


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        _fallo("ArgumentoInvalido", message)
        raise SystemExit(2)


def _tabla(r: Resultado, top: int) -> str:
    a, b = ("periodo", "sin dto.") if r.modo == "factura" else ("1er año", "2º año")
    lineas = [
        f"{a:>9} {b:>9}  {'comercializadora':38} oferta",
        "-" * 100,
    ]
    lineas += [
        f"{o.importe_primer_anio:9.2f} {o.importe_segundo_anio:9.2f}  "
        f"{o.comercializadora[:38]:38} {o.oferta}"
        for o in r.ofertas[:top]
    ]
    lineas += ["", f"{len(r.ofertas)} ofertas de {len(r.comercializadoras)} comercializadoras."]
    alt = r.alternativa_por_separado
    if alt:
        lineas.append(
            f"Contratando por separado: {alt['importe_primer_anio']:.2f} el primer año "
            f"(luz {alt['luz']['comercializadora']}, gas {alt['gas']['comercializadora']})."
        )
    if r.grandes_ausentes:
        lineas.append("No están en el comparador: " + ", ".join(r.grandes_ausentes) + ".")
    lineas.append(r.aviso_cobertura)
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["mcp"]:
        from comparador_luz_gas.mcp import serve

        return serve()
    p = _Parser(
        prog="comparador-luz-gas",
        description="Consulta el comparador de la CNMC; ofertas ordenadas por precio. "
        "`comparador-luz-gas mcp` lo sirve como servidor MCP por stdio.",
        epilog="Los errores salen en stderr como una línea JSON {ok, error, message}. Códigos "
        "de salida: 0 bien, 1 fallo al leer la factura o al consultar la CNMC, 2 argumentos "
        "que no valen.",
    )
    p.add_argument("--cp", help="código postal, p. ej. 28013")
    p.add_argument("--consumo", type=float, help="consumo anual de luz en kWh")
    p.add_argument("--consumo-gas", type=float, default=0, help="consumo anual de gas en kWh")
    p.add_argument("--potencia", type=float, help="potencia contratada en kW")
    p.add_argument(
        "--potencia-valle", type=float, help="potencia en valle en kW, si no es la de punta"
    )
    origen = p.add_mutually_exclusive_group()
    origen.add_argument(
        "--factura",
        action="append",
        default=[],
        help="PDF o imagen de una factura de luz: lee su QR. Repetida, anualiza el consumo "
        "de todas en vez de usar los 12 meses del QR",
    )
    origen.add_argument(
        "--qr",
        action="append",
        default=[],
        help="contenido del QR de la factura, ya decodificado; se puede repetir",
    )
    p.add_argument(
        "--solo-datos",
        action="store_true",
        help="con --factura/--qr, imprime los datos leídos y no consulta la CNMC",
    )
    p.add_argument(
        "--mensual",
        action="store_true",
        help="calcula el coste de ese periodo de facturación en vez del anual "
        "(necesita --factura/--qr: las fechas y el consumo del periodo los da el QR)",
    )
    p.add_argument(
        "--consumo-factura-gas",
        type=float,
        help="con --mensual y gas: consumo de gas de ese periodo en kWh (el QR es solo de luz)",
    )
    p.add_argument("--suministro", choices=["luz", "gas", "ambas"], default="luz")
    p.add_argument(
        "--franjas",
        help="consumo punta,llano,valle en kWh; por defecto se reparte con el perfil 2.0TD",
    )
    p.add_argument("--sin-permanencia", action="store_true", help="excluir ofertas con permanencia")
    p.add_argument(
        "--sin-servicios", action="store_true", help="excluir ofertas con servicios adicionales"
    )
    p.add_argument(
        "--sin-revision", action="store_true", help="excluir ofertas con revisión de precios"
    )
    p.add_argument("--empresa", action="store_true", help="suministro que no es vivienda")
    p.add_argument("--top", type=int, default=10, help="filas a mostrar en modo texto")
    p.add_argument("--max-ofertas", type=int, help="ofertas en el JSON (por defecto, todas)")
    p.add_argument("--texto", action="store_true", help="tabla legible en vez de JSON")
    p.add_argument(
        "--anios",
        type=int,
        default=3,
        help="horizonte del análisis a largo plazo (por defecto 3)",
    )
    a = p.parse_args(argv)
    try:
        return _ejecutar(a)
    except ArgumentoInvalido as e:
        _fallo("ArgumentoInvalido", str(e))
        return 2
    except (OSError, ValueError, RuntimeError) as e:
        _fallo(type(e).__name__, str(e))
        return 1


def _imprimir(datos: Any) -> None:
    json.dump(datos, sys.stdout, ensure_ascii=False, indent=2)
    print()


def _argumentos(a: argparse.Namespace) -> dict[str, Any]:
    """Los del CLI con los nombres que usa `peticion_desde`."""
    args = dict(vars(a))
    if a.franjas is not None:
        try:
            args["franjas"] = [float(x) for x in a.franjas.split(",")]
        except ValueError as e:
            raise ArgumentoInvalido(
                f"--franjas son tres números, punta,llano,valle, no {a.franjas!r}"
            ) from e
    return args


def _kw(f: Factura) -> str:
    punta, valle = f.potencias
    return f"{punta}" if punta == valle else f"{punta}/{valle}"


def _cabecera(f: Factura) -> str:
    fecha = f" del {f.fecha_factura}" if f.fecha_factura else ""
    return (
        f"Factura{fecha}: {f.consumo_anual_total:.0f} kWh/año, {_kw(f)} kW, "
        f"CP {f.codigo_postal}. Periodo {f.inicio_factura}→{f.fin_factura}: "
        f"{sum(f.consumo_factura):.0f} kWh, pagaste {f.importe:.2f} €."
    )


def _ejecutar(a: argparse.Namespace) -> int:
    # Lo barato primero: no hay que consultar a la CNMC para rechazar esto.
    if a.anios < 1:
        raise ArgumentoInvalido("--anios tiene que ser 1 o más")
    if a.top < 1 or (a.max_ofertas is not None and a.max_ofertas < 1):
        raise ArgumentoInvalido("--top y --max-ofertas tienen que ser 1 o más")
    if a.solo_datos and not (a.factura or a.qr):
        raise ArgumentoInvalido("--solo-datos necesita --factura o --qr")
    facturas = [desde_fichero(x) for x in a.factura] + [desde_qr(x) for x in a.qr]
    if a.solo_datos:
        datos = [dataclasses.asdict(f) for f in facturas]
        _imprimir(datos[0] if len(datos) == 1 else datos)
        return 0

    peticion = peticion_desde(_argumentos(a), facturas)
    r = comparar(peticion.consulta)
    if not a.texto:
        _imprimir(montar_salida(r, peticion, anios=a.anios, max_ofertas=a.max_ofertas))
        return 0
    for f in peticion.facturas:
        print(_cabecera(f))
    if len(facturas) > 1:
        print(f"Consumo comparado: {peticion.consulta.consumo_anual_luz:.0f} kWh/año.")
    for aviso in peticion.avisos:
        print(f"- {aviso}")
    if facturas:
        print()
    print(_tabla(r, a.top))
    an = interpretar(r, a.anios)
    print("\n" + str(an.get("resumen") or an["nota"]))
    avisos = list(an.get("avisos", []))
    if "rotar_nuevo_cliente" in an:
        avisos.append(an["rotar_nuevo_cliente"]["nota"])
    for aviso in avisos:
        print(f"- {aviso}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
