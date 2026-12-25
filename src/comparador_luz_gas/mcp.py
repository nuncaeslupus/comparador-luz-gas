"""Servidor MCP: `comparador-luz-gas mcp` sirve el comparador como herramientas, por stdio.

El transporte es JSON-RPC 2.0 delimitado por saltos de línea en stdin/stdout, que es todo
lo que necesita un servidor MCP que solo ofrece herramientas; así el paquete sigue sin
dependencias. Las respuestas son el mismo JSON que da el CLI.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from typing import IO, Any

from comparador_luz_gas.cnmc import ArgumentoInvalido, comparar, version_paquete
from comparador_luz_gas.factura import desde_fichero, desde_qr, puede_leer_ficheros
from comparador_luz_gas.peticion import montar_salida, peticion_desde

# Revisiones del protocolo que habla; a un cliente que pida otra se le ofrece la más nueva.
PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

_QR = {
    "type": "string",
    "description": "contenido del QR de la factura de luz, ya decodificado: la URL de "
    "comparador.cnmc.gob.es que lleva impresa, p. ej. "
    "`https://comparador.cnmc.gob.es/comparador/QRE?cp=28013&pP1=4.6&caP1=740...`",
}

# Ninguna herramienta escribe nada: repetir una llamada con los mismos
# argumentos devuelve lo mismo y no cambia nada.
_SOLO_LECTURA: dict[str, Any] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
}

# Una sola forma de error para las tres herramientas.
_ERROR = (
    "Si falla, devuelve un error con texto JSON "
    '`{"ok": false, "error": "ArgumentoInvalido", "message": "..."}`'
)

_DATOS_FACTURA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "codigo_postal": {"type": "string"},
        "potencia_p1": {"type": "number"},
        "potencia_p2": {"type": "number"},
        "consumo_anual": {"type": "array", "items": {"type": "number"}},
        "consumo_factura": {"type": "array", "items": {"type": "number"}},
        "importe": {"type": "number"},
    },
    "required": ["codigo_postal", "consumo_anual"],
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "comparar_ofertas",
        "description": "Consulta el comparador oficial de la CNMC y devuelve las ofertas de luz "
        "y/o gas, de la más barata a la más cara, con un análisis a varios años (rotar de "
        "oferta, permanencias, fijo vs. tramos). Luz: `qr`, o `cp` + `consumo`; gas: "
        "`suministro` gas, `cp` + `consumo_gas`; ambas: lo de luz más `consumo_gas`. Con las "
        "facturas recientes, `qrs` en vez de `qr` anualiza su consumo. `cp`, `consumo` o "
        "`potencia` explícitos prevalecen sobre el `qr`; sin `qr`, 3,45 kW y reparto "
        "2.0TD. Con el texto del QR no hace falta `leer_factura_qr`. Una petición "
        "HTTPS sin caché (segundos; límite 90 s); las ofertas cambian con el mercado. Euros, "
        "sin desglose de impuestos. "
        + _ERROR
        + " (`ArgumentoInvalido` si un argumento falta o no vale; `SinQR`; `ErrorCNMC` si la "
        "CNMC no contesta o rechaza la consulta, con su motivo).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cp": {"type": "string", "description": "código postal, 5 dígitos, p. ej. 28013"},
                "consumo": {
                    "type": "number",
                    "minimum": 0,
                    "description": "consumo anual de luz en kWh",
                },
                "consumo_gas": {
                    "type": "number",
                    "minimum": 0,
                    "description": "consumo anual de gas en kWh",
                },
                "potencia": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": 15,
                    "description": "potencia contratada en kW (por defecto 3.45)",
                },
                "potencia_valle": {
                    "type": "number",
                    "exclusiveMinimum": 0,
                    "maximum": 15,
                    "description": "potencia en valle en kW, si no es la misma que en punta",
                },
                "suministro": {
                    "type": "string",
                    "enum": ["luz", "gas", "ambas"],
                    "description": "qué comparar (por defecto luz); ambas añade las ofertas "
                    "conjuntas y la alternativa de contratar por separado",
                },
                "franjas": {
                    "type": "array",
                    "items": {"type": "number", "minimum": 0},
                    "minItems": 3,
                    "maxItems": 3,
                    "description": "consumo anual punta, llano y valle en kWh; tienen que "
                    "sumar `consumo` si también se da; por defecto, perfil 2.0TD",
                },
                "qr": _QR,
                "qrs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "los QR de varias facturas del mismo suministro, sin repetir "
                    "ni solapar periodos: el consumo anual se extrapola de ellas; no se "
                    "combina con `qr`",
                },
                "mensual": {
                    "type": "boolean",
                    "description": "con qr, coste de ese periodo de facturación en vez del "
                    "anual; con gas necesita además `consumo_factura_gas`",
                },
                "consumo_factura_gas": {
                    "type": "number",
                    "minimum": 0,
                    "description": "con mensual y gas: gas consumido en ese periodo en kWh "
                    "(el QR es solo de luz)",
                },
                "sin_permanencia": {
                    "type": "boolean",
                    "description": "excluir ofertas con permanencia",
                },
                "sin_servicios": {
                    "type": "boolean",
                    "description": "excluir ofertas con servicios adicionales",
                },
                "sin_revision": {
                    "type": "boolean",
                    "description": "excluir ofertas con revisión de precios",
                },
                "empresa": {"type": "boolean", "description": "suministro que no es vivienda"},
                "anios": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "horizonte del análisis a largo plazo (por defecto 3)",
                },
                "max_ofertas": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "ofertas a devolver, las más baratas (por defecto 20)",
                },
            },
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "consulta": {"type": "object"},
                "ofertas": {"type": "array", "items": {"type": "object"}},
                "analisis": {"type": "object"},
            },
            "required": ["consulta", "ofertas", "analisis"],
        },
        "annotations": _SOLO_LECTURA | {"openWorldHint": True},
    },
    {
        "name": "leer_factura_qr",
        "description": "Interpreta el texto ya decodificado del QR de una factura de luz y "
        "devuelve sus datos. `qr` es la URL de comparador.cnmc.gob.es impresa en la factura; "
        "de su query se leen `cp` (código postal, obligatorio), `pP1`/`pP2` (potencias, kW), "
        "`caP1`-`caP3` (consumo anual punta/llano/valle, kWh), `cfP1`-`cfP3` (consumo del "
        "periodo facturado) e `imp` (importe, euros); un campo numérico ausente "
        "vale 0. Úsala para ver los datos; para comparar, pasa el QR a `comparar_ofertas`; "
        "con el archivo, `leer_factura_archivo` si está. Local e instantánea: sin red ni disco. "
        + _ERROR
        + ": `SinQR` si no es un QR del comparador falta `cp` (p. ej. QR de gas o de pago) o "
        "una potencia o consumo no es un número.",
        "inputSchema": {
            "type": "object",
            "properties": {"qr": _QR},
            "required": ["qr"],
            "additionalProperties": False,
        },
        "outputSchema": _DATOS_FACTURA,
        "annotations": _SOLO_LECTURA | {"openWorldHint": False},
    },
    {
        "name": "leer_factura_archivo",
        "description": "Busca el QR del comparador en una factura de luz del disco del "
        "servidor y devuelve los mismos datos que `leer_factura_qr`. `ruta`: si termina en "
        "`.pdf` (sin distinguir mayúsculas) se rasteriza con pdftoppm y se recorren las "
        "páginas (hasta 20) y se usa el primer QR; con cualquier otra extensión se "
        "abre como imagen (PNG, JPG...). Úsala cuando tengas el archivo y no el texto del "
        "QR. Necesita el extra `facturas`. Sin red; segundos por PDF, más con un escaneo "
        "malo. "
        + _ERROR
        + ": `FileNotFoundError`, `FacturaIlegible` (corrupto, cifrado, no es imagen o demasiado "
        "grande), `RuntimeError` (falta el extra o pdftoppm) o `SinQR`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ruta": {
                    "type": "string",
                    "description": "ruta al PDF o imagen de la factura en el disco del "
                    "servidor; mejor absoluta (una relativa se resuelve desde el "
                    "directorio de trabajo del proceso MCP), p. ej. "
                    "`/home/ana/facturas/2025-03.pdf`",
                }
            },
            "required": ["ruta"],
            "additionalProperties": False,
        },
        "outputSchema": _DATOS_FACTURA,
        "annotations": _SOLO_LECTURA | {"openWorldHint": False},
    },
]


_TIPOS: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "number": (int, float),
    "integer": (int,),
    "boolean": (bool,),
    "array": (list,),
}
_NOMBRE_TIPO = {
    "string": "un texto",
    "number": "un número",
    "integer": "un entero",
    "boolean": "true o false",
    "array": "una lista",
}


def _validar_valor(nombre: str, valor: Any, esquema: dict[str, Any]) -> Any:
    tipo = esquema["type"]
    if tipo == "integer" and isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if not isinstance(valor, _TIPOS[tipo]) or (isinstance(valor, bool) and tipo != "boolean"):
        raise ArgumentoInvalido(f"{nombre} tiene que ser {_NOMBRE_TIPO[tipo]}, no {valor!r:.60}")
    if "enum" in esquema and valor not in esquema["enum"]:
        raise ArgumentoInvalido(f"{nombre} tiene que ser uno de {esquema['enum']}")
    # Escritas en positivo para que un NaN, que no cumple ninguna, tampoco pase.
    if "minimum" in esquema and not valor >= esquema["minimum"]:
        raise ArgumentoInvalido(f"{nombre} tiene que ser {esquema['minimum']} o más, no {valor}")
    if "exclusiveMinimum" in esquema and not valor > esquema["exclusiveMinimum"]:
        raise ArgumentoInvalido(
            f"{nombre} tiene que ser mayor que {esquema['exclusiveMinimum']}, no {valor}"
        )
    if "maximum" in esquema and not valor <= esquema["maximum"]:
        raise ArgumentoInvalido(f"{nombre} no puede pasar de {esquema['maximum']}, y es {valor}")
    if isinstance(valor, list):
        if not esquema.get("minItems", 0) <= len(valor) <= esquema.get("maxItems", len(valor)):
            raise ArgumentoInvalido(f"{nombre} no puede llevar {len(valor)} valores")
        return [_validar_valor(f"{nombre}[{i}]", x, esquema["items"]) for i, x in enumerate(valor)]
    return valor


def validar(nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
    """Comprueba los argumentos contra el `inputSchema` publicado de esa herramienta.

    Solo entiende las palabras de JSON Schema que usan los esquemas de `TOOLS`. Un
    argumento a null cuenta como no dado.
    """
    esquema = next(t["inputSchema"] for t in TOOLS if t["name"] == nombre)
    propiedades = esquema["properties"]
    a = {k: v for k, v in argumentos.items() if v is not None}
    if sobran := sorted(a.keys() - propiedades.keys()):
        raise ArgumentoInvalido(
            f"argumento desconocido: {', '.join(sobran)}. Admite: {', '.join(propiedades)}"
        )
    if faltan := [k for k in esquema.get("required", []) if k not in a]:
        raise ArgumentoInvalido(f"falta {', '.join(faltan)}")
    # Un código postal en número ha perdido, como mucho, los ceros de delante.
    if type(a.get("cp")) is int:
        a["cp"] = f"{a['cp']:05d}"
    return {k: _validar_valor(k, v, propiedades[k]) for k, v in a.items()}


def _comparar_ofertas(a: dict[str, Any]) -> dict[str, Any]:
    if "qr" in a and "qrs" in a:
        raise ArgumentoInvalido("da qr o qrs, no los dos")
    qrs = a.get("qrs") or ([a["qr"]] if a.get("qr") else [])
    peticion = peticion_desde(a, [desde_qr(x) for x in qrs])
    return montar_salida(
        comparar(peticion.consulta),
        peticion,
        anios=a.get("anios", 3),
        max_ofertas=a.get("max_ofertas", 20),
    )


def llamar(nombre: str, argumentos: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta una herramienta; `handle` convierte sus excepciones en un error de la herramienta."""
    a = validar(nombre, argumentos)
    if nombre == "comparar_ofertas":
        return _comparar_ofertas(a)
    if nombre == "leer_factura_qr":
        return dataclasses.asdict(desde_qr(a["qr"]))
    return dataclasses.asdict(desde_fichero(a["ruta"]))


def herramientas() -> list[dict[str, Any]]:
    """Las que funcionan en esta instalación.

    Sin el extra `facturas` o sin poppler no se anuncia `leer_factura_archivo`: el
    modelo la elegiría para fallar siempre. Si aun así la llaman, el error dice qué
    instalar.
    """
    return [t for t in TOOLS if t["name"] != "leer_factura_archivo" or puede_leer_ficheros()]


def handle(message: Any) -> dict[str, Any] | None:
    """Responde a un mensaje JSON-RPC; None si es una notificación."""
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        return _error(None, -32600, "invalid request")
    if "id" not in message:
        return None
    msg_id, method = message["id"], message["method"]
    params = message.get("params")
    params = params if isinstance(params, dict) else {}
    if method == "initialize":
        pedida = params.get("protocolVersion")
        result: dict[str, Any] = {
            "protocolVersion": pedida if pedida in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "comparador-luz-gas", "version": version_paquete()},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": herramientas()}
    elif method == "tools/call":
        nombre, argumentos = params.get("name"), params.get("arguments") or {}
        if nombre not in {t["name"] for t in TOOLS} or not isinstance(argumentos, dict):
            return _error(msg_id, -32602, f"unknown tool or invalid arguments: {nombre}")
        try:
            datos = llamar(str(nombre), argumentos)
        except Exception as e:  # el modelo debe ver el fallo para corregir la llamada
            fallo = {"ok": False, "error": type(e).__name__, "message": str(e)}
            texto = json.dumps(fallo, ensure_ascii=False)
            result = {"content": [{"type": "text", "text": texto}], "isError": True}
        else:
            texto = json.dumps(datos, ensure_ascii=False)
            result = {
                "content": [{"type": "text", "text": texto}],
                "structuredContent": datos,
                "isError": False,
            }
    else:
        return _error(msg_id, -32601, f"method not found: {method}")
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def serve(stdin: IO[bytes] | None = None, stdout: IO[bytes] | None = None) -> int:
    """Sirve hasta que se cierre stdin. Bytes de entrada y salida: UTF-8 en cualquier sistema."""
    stdin = sys.stdin.buffer if stdin is None else stdin
    stdout = sys.stdout.buffer if stdout is None else stdout
    for line in stdin:
        if not line.strip():
            continue
        try:
            reply = handle(json.loads(line))
        except ValueError:
            reply = _error(None, -32700, "parse error")
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
            stdout.flush()
    return 0
