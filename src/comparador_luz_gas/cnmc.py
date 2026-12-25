"""Cliente de la API pública del comparador de la CNMC.

La API vive en https://comparador.cnmc.gob.es/api/publico y no pide
autenticación. Los nombres de parámetro son los que usa su propio frontend;
se conservan tal cual para que una captura del navegador siga siendo
comparable con lo que enviamos aquí.
"""

from __future__ import annotations

import http.client
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Literal

BASE = "https://comparador.cnmc.gob.es/api/publico"

Suministro = Literal["luz", "gas", "ambas"]

_ENDPOINT: dict[Suministro, tuple[str, str, str]] = {
    # suministro -> (ruta, tipoSuministro, clave del resultado)
    "luz": ("ofertas/electricidad", "E", "resultadoComparador"),
    "gas": ("ofertas/gas", "G", "resultadoComparador"),
    "ambas": ("ofertas/conjuntas", "C", "resultadoComparadorConjuntas"),
}

# Reparto horario del perfil 2.0TD estándar (punta / llano / valle). Son las
# proporciones exactas que aplica el frontend de la CNMC: para 2600 kWh manda
# 745 / 639 / 1216. La API exige las tres franjas aunque solo conozcas el total.
PERFIL_2TD = (745 / 2600, 639 / 2600, 1216 / 2600)

# Comercializadoras con cuota relevante en España, para poder decir cuáles de
# ellas NO están en la respuesta. Se busca la palabra en cada nombre. EDP no está:
# traspasó sus clientes domésticos a TotalEnergies y saldría siempre como ausente.
GRANDES = (
    "ENDESA",
    "IBERDROLA",
    "NATURGY",
    "REPSOL",
    "TOTALENERGIES",
    "PLENITUDE",
    "HOLALUZ",
    "OCTOPUS",
    "GALP",
)

AVISO_COBERTURA = (
    "El comparador de la CNMC solo incluye ofertas que las comercializadoras le "
    "remiten y que sus técnicos validan una a una. No es un censo del mercado: "
    "varias comercializadoras grandes no publican aquí su oferta de mercado libre "
    "y aparecen, como mucho, bajo 'Comercializadora de referencia' (PVPC/TUR). "
    "Trata el resultado como 'la mejor oferta entre las verificadas por la CNMC', "
    "no como 'la mejor oferta que existe'."
)

# Campos que el backend exige presentes pero que solo se usan al comparar contra
# una factura escaneada por QR o con autoconsumo. A cero significa "no aplica".
_CAMPOS_A_CERO = (
    "consumoAnualEQr",
    "consumoPrimeraFranjaQr",
    "consumoSegundaFranjaQr",
    "consumoTerceraFranjaQr",
    "consumoCuartaFranjaQr",
    "consumoQuintaFranjaQr",
    "consumoSextaFranjaQr",
    "consumoAnualEPQr",
    "consumoPrimeraFranjaPQr",
    "consumoSegundaFranjaPQr",
    "consumoTerceraFranjaPQr",
    "consumoCuartaFranjaPQr",
    "consumoQuintaFranjaPQr",
    "consumoSextaFranjaPQr",
    "energiaAutoconsumo",
    "idAuditoriaQR",
    "importe",
    "mecanismoAjuste",
    "mecanismoAjusteIVA",
    "importeMecanismoAjustePunta",
    "importeMecanismoAjusteLlano",
    "importeMecanismoAjusteValle",
    "precioConsumoMecanismoAjusteTotal",
    "precioConsumoMecanismoAjustePunta",
    "precioConsumoMecanismoAjusteLlano",
    "precioConsumoMecanismoAjusteValle",
    "tc",
    "bs",
    "impSA",
    "impOtros",
    "exc",
    "reg",
    "impOtrosConIE",
    "impOtrosSinIE",
    "pmaxP1",
    "pmaxP2",
    "dtoBS",
    "finBS",
    "ajuste",
    "impPot",
    "impEner",
    "dto",
    "prP1",
    "prP2",
    "prE1",
    "prE2",
    "prE3",
    "cfP1flex",
    "cfP2flex",
    "cambio",
    "promo",
    "verde",
    "rev",
    "trampeo",
)


# «Solo nuevos clientes» es texto libre de la CNMC. Los fixtures solo traen «nuevos
# clientes»; el resto son variantes razonables de la misma restricción.
_NUEVO_CLIENTE = re.compile(
    r"\bnuev[oa]s?\s+(client|contrata|alta)|\b(clientes?|contrataci\w+|altas?)\s+nuev", re.I
)
# Lo negado no cuenta: «no válida para actuales clientes» confirma la restricción.
_NEGADO = re.compile(r"\bno\b[^.;,]*", re.I)
_YA_CLIENTES = re.compile(r"\b(actual(es)?|existentes?)\b", re.I)


class ArgumentoInvalido(ValueError):
    """Datos que no permiten hacer la consulta; el mensaje dice cuál y por qué."""


class ErrorCNMC(RuntimeError):
    """La CNMC no contestó o rechazó la petición; el mensaje lleva su motivo."""


class RespuestaInesperada(ErrorCNMC):
    """La CNMC contestó con algo que no tiene la forma conocida."""


def version_paquete() -> str:
    try:
        return version("comparador-luz-gas")
    except PackageNotFoundError:  # pragma: no cover - solo sin instalar
        return "0"


@dataclass(frozen=True)
class Consulta:
    """Perfil de consumo a comparar."""

    codigo_postal: str
    consumo_anual_luz: float = 0.0
    consumo_anual_gas: float = 0.0
    potencia: float = 3.45
    suministro: Suministro = "luz"
    # Consumo por franja; si se deja en None se reparte con PERFIL_2TD.
    franjas: tuple[float, float, float] | None = None
    vivienda: bool = True
    tarifa: int = 4  # peaje 2.0TD doméstico
    # Filtros del comparador: 2 = indiferente, 1 = solo las que NO lo tienen.
    # La API responde 400 ante cualquier otro valor.
    permanencia: int = 2
    servicios_adicionales: int = 2
    revision_precios: int = 2
    # Modo factura ("mensual" en la web): en vez del coste anual estimado, la
    # CNMC calcula lo que habría costado *este* periodo de facturación con cada
    # oferta, con sus fechas reales. `consumo_anual_luz` sigue siendo el anual
    # (va como `consumoAnualEOrig`); el del periodo va aquí.
    consumo_factura: tuple[float, float, float] | None = None
    consumo_factura_gas: float = 0.0
    inicio_factura: str = ""  # ISO YYYY-MM-DD, tal como lo da el QR
    fin_factura: str = ""
    fecha_factura: str = ""

    def __post_init__(self) -> None:
        if self.suministro not in _ENDPOINT:
            raise ArgumentoInvalido("suministro es luz, gas o ambas")
        if not re.fullmatch(r"[0-9]{5}", self.codigo_postal):
            raise ArgumentoInvalido(
                f"el código postal son cinco dígitos, no {self.codigo_postal[:20]!r}"
            )
        for nombre, valor in (
            ("consumo de luz", self.consumo_anual_luz),
            ("consumo de gas", self.consumo_anual_gas),
            ("consumo de gas de la factura", self.consumo_factura_gas),
            *(("consumo por franjas", x) for x in self.franjas or ()),
            *(("consumo de la factura", x) for x in self.consumo_factura or ()),
        ):
            if not (math.isfinite(valor) and valor >= 0):
                raise ArgumentoInvalido(f"{nombre} no puede ser {valor}")
        if not (math.isfinite(self.potencia) and self.potencia >= 0):
            raise ArgumentoInvalido(f"potencia no puede ser {self.potencia}")
        if self.suministro != "gas":
            if not self.potencia:
                raise ArgumentoInvalido("potencia tiene que ser mayor que 0 kW")
            if self.tarifa == 4 and self.potencia > 15:
                raise ArgumentoInvalido(
                    f"potencia {self.potencia} kW: el peaje 2.0TD llega hasta 15 kW"
                )
        for nombre in ("permanencia", "servicios_adicionales", "revision_precios"):
            if getattr(self, nombre) not in (1, 2):
                raise ArgumentoInvalido(f"{nombre} es 1 (solo sin) o 2 (indiferente)")
        if self.franjas is not None:
            suma = round(sum(self.franjas), 2)
            if not self.consumo_anual_luz:
                object.__setattr__(self, "consumo_anual_luz", suma)
            elif abs(suma - self.consumo_anual_luz) > 1:
                raise ArgumentoInvalido(
                    f"las franjas suman {suma} kWh y el consumo anual es {self.consumo_anual_luz}"
                )
        self._validar_modo_factura()

    def _validar_modo_factura(self) -> None:
        if self.consumo_factura is None:
            return
        if not (self.inicio_factura and self.fin_factura):
            raise ArgumentoInvalido("el modo factura necesita inicio_factura y fin_factura")
        for fecha in (self.inicio_factura, self.fin_factura, self.fecha_factura):
            try:
                _ms(fecha or self.fin_factura)
            except ValueError as e:
                raise ArgumentoInvalido(f"fecha de factura no válida: {fecha!r}") from e
        if _ms(self.fin_factura) < _ms(self.inicio_factura):
            raise ArgumentoInvalido("el periodo de la factura acaba antes de empezar")
        if self.suministro in ("gas", "ambas") and not self.consumo_factura_gas:
            raise ArgumentoInvalido(
                "el modo factura con gas necesita consumo_factura_gas: el QR normativo "
                "es solo de electricidad, así que el consumo de gas del periodo hay que darlo"
            )

    @property
    def modo(self) -> str:
        return "factura" if self.consumo_factura is not None else "anual"

    def reparto(self) -> tuple[float, float, float]:
        if self.franjas is not None:
            return self.franjas
        c = self.consumo_anual_luz
        p, ll = round(c * PERFIL_2TD[0]), round(c * PERFIL_2TD[1])
        return (p, ll, c - p - ll)  # el valle absorbe el redondeo


@dataclass(frozen=True)
class Oferta:
    comercializadora: str
    oferta: str
    importe_primer_anio: float
    importe_segundo_anio: float
    permanencia: bool
    servicios_adicionales: bool
    verde: bool
    validez: str | None
    precio_unico: bool
    id_oferta: int
    penalizacion_estimada: float = 0.0
    """Lo que la CNMC estima que cuesta romper la permanencia, en euros."""
    solo_nuevos_clientes: bool = False
    """La oferta no la puede contratar quien ya es cliente de esa comercializadora."""
    regulada: str | None = None
    """"PVPC" o "TUR" si es la tarifa regulada: su precio cambia con el mercado."""
    detalle_servicios: str | None = None
    """Qué servicio adicional incluye, si lo dice la CNMC."""


_IMPORTES = {
    "anual": "importe_primer_anio / importe_segundo_anio son el coste estimado de 12 meses.",
    "factura": (
        "importe_primer_anio / importe_segundo_anio son el coste de ESE periodo de "
        "facturación, no de un año: compáralos con lo que pagaste en esa factura. El "
        "segundo es el mismo periodo ya sin descuentos de bienvenida."
    ),
}


@dataclass(frozen=True)
class Resultado:
    consulta: dict[str, Any]
    ofertas: list[Oferta]
    comercializadoras: list[str] = field(default_factory=list)
    grandes_ausentes: list[str] = field(default_factory=list)
    aviso_cobertura: str = AVISO_COBERTURA
    # Solo con suministro="ambas": la CNMC devuelve también la mejor oferta suelta
    # de luz y la de gas, que a menudo salen más baratas que el paquete dual.
    alternativa_por_separado: dict[str, Any] | None = None
    modo: str = "anual"

    def to_dict(self) -> dict[str, Any]:
        return {
            "modo": self.modo,
            "importes": _IMPORTES[self.modo],
            "consulta": self.consulta,
            "cobertura": {
                "aviso": self.aviso_cobertura,
                "comercializadoras_en_resultado": len(self.comercializadoras),
                "comercializadoras": self.comercializadoras,
                "grandes_ausentes": self.grandes_ausentes,
            },
            "ofertas": [vars(o) for o in self.ofertas],
            "alternativa_por_separado": self.alternativa_por_separado,
        }


def _fragmento(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)[:300]


def _importe(o: dict[str, Any], clave: str) -> float:
    v = o[clave]
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
        raise TypeError(f"{clave} no es un número")
    return v


def _regulada(o: dict[str, Any]) -> str | None:
    luz, gas = o.get("tipoElectricidad"), o.get("tipoGas")
    if luz == "PVPC":
        return "PVPC"
    if "TUR" in str(gas or ""):
        return "TUR"
    if luz or gas:  # la CNMC dice de qué tipo es, y no es regulada
        return None
    quien = str(o["comercializadora"]).lower()
    if "de referencia" in quien or "último recurso" in quien:
        return "TUR" if "último recurso" in quien else "PVPC"
    return None


def _oferta(o: Any) -> Oferta:
    try:
        validez = _NEGADO.sub("", o.get("validez") or "")
        return Oferta(
            comercializadora=str(o["comercializadora"]),
            oferta=str(o["oferta"]),
            importe_primer_anio=_importe(o, "importePrimerAnio"),
            # El PVPC no trae segundo año: a cero, que es «sin dato».
            importe_segundo_anio=(
                0.0 if o["importeSegundoAnio"] is None else _importe(o, "importeSegundoAnio")
            ),
            permanencia=bool(o.get("penalizacion")),
            servicios_adicionales=bool(o.get("serviciosAdicionales")),
            verde=bool(o.get("verde")),
            validez=o.get("validez"),
            precio_unico=o.get("tienePrecioUnico") == "S",
            id_oferta=o["id"],
            penalizacion_estimada=round(o.get("importeEstimadoPenalizacion") or 0, 2),
            solo_nuevos_clientes=bool(
                _NUEVO_CLIENTE.search(validez) and not _YA_CLIENTES.search(validez)
            ),
            regulada=_regulada(o),
            detalle_servicios=o.get("tipoServicioAdicional"),
        )
    except (AttributeError, KeyError, TypeError) as e:
        raise RespuestaInesperada(
            f"oferta de la CNMC con forma desconocida ({type(e).__name__}: {e}): {_fragmento(o)}"
        ) from e


def _ms(fecha: str) -> int:
    """Fecha ISO a milisegundos de epoch, que es como las manda el formulario.

    ponytail: el frontend manda medianoche de Madrid; aquí va la de UTC, que cae
    el mismo día natural se lea el epoch en UTC o en Madrid. Nos ahorra zoneinfo.
    """
    return int(datetime.strptime(fecha, "%Y-%m-%d").replace(tzinfo=UTC).timestamp() * 1000)


def _enteros(franjas: tuple[float, float, float]) -> tuple[int, int, int]:
    """Redondea a enteros que suman el total redondeado, sin que ninguno baje de cero.

    Los kWh que faltan tras truncar van a las franjas con más parte decimal.
    """
    n = [math.floor(x) for x in franjas]
    orden = sorted(range(3), key=lambda i: n[i] - franjas[i])
    for i in orden[: round(sum(franjas)) - sum(n)]:
        n[i] += 1
    return n[0], n[1], n[2]


def _params(c: Consulta) -> dict[str, str]:
    _, tipo, _ = _ENDPOINT[c.suministro]
    f1, f2, f3 = c.reparto()
    p: dict[str, Any] = {
        "tipoSuministro": tipo,
        "codigoPostal": c.codigo_postal,
        "potencia": c.potencia,
        "consumoAnualE": c.consumo_anual_luz,
        "consumoAnualEOrig": c.consumo_anual_luz,
        "consumoPrimeraFranja": f1,
        "consumoSegundaFranja": f2,
        "consumoTerceraFranja": f3,
        "consumoAnualG": c.consumo_anual_gas,
        "consumoAnualGOrig": c.consumo_anual_gas,
        "tarifa": c.tarifa,
        "vivienda": "true" if c.vivienda else "false",
        "permanencia": c.permanencia,
        "serviciosAdicionales": c.servicios_adicionales,
        "revisionPrecios": c.revision_precios,
        "perfilConsumo": 13,
        "autoconsumo": "false",
        "factura": "false",
    }
    # El backend exige las seis franjas de potencia y consumo, y una batería de
    # campos que solo se usan al comparar contra una factura escaneada (QR).
    for n in ("Primera", "Segunda", "Tercera", "Cuarta", "Quinta", "Sexta"):
        p[f"potencia{n}Franja"] = c.potencia
        p.setdefault(f"consumo{n}Franja", 0)
    for n in ("Cuarta", "Quinta", "Sexta"):
        p[f"consumo{n}Franja"] = 0
    p["potenciaAutoconsumo"] = c.potencia
    for k in _CAMPOS_A_CERO:
        p[k] = 0
    p["cups"] = "0000"
    if c.consumo_factura is not None:
        # El "Orig" se queda con el anual y el consumo pasa a ser el del periodo.
        # En este modo la API responde 400 si el total o las franjas llevan
        # decimales, y el QR los da con dos (47.57 kWh), así que se redondean.
        g1, g2, g3 = _enteros(c.consumo_factura)
        p |= {
            "factura": "true",
            "consumoAnualE": g1 + g2 + g3,
            "consumoPrimeraFranja": g1,
            "consumoSegundaFranja": g2,
            "consumoTerceraFranja": g3,
            "consumoAnualG": c.consumo_factura_gas,
            "dateInicio": _ms(c.inicio_factura),
            "dateFin": _ms(c.fin_factura),
            "fFact": _ms(c.fecha_factura or c.fin_factura),
        }
    return {k: str(v) for k, v in p.items()}


def _fetch(c: Consulta, timeout: float) -> dict[str, Any]:
    ruta, _, _ = _ENDPOINT[c.suministro]
    url = f"{BASE}/{ruta}?" + urllib.parse.urlencode(_params(c))
    req = urllib.request.Request(  # noqa: S310  # BASE es una constante https://
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": f"comparador-luz-gas/{version_paquete()}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310  # misma URL https:// de arriba
            cuerpo = r.read()
    except urllib.error.HTTPError as e:
        # El cuerpo es donde la CNMC dice qué parámetro rechaza.
        try:
            motivo = " ".join(e.read(2000).decode("utf-8", "replace").split())[:500]
        except (OSError, http.client.HTTPException):
            motivo = ""
        raise ErrorCNMC(f"la CNMC respondió HTTP {e.code}: {motivo or e.reason}") from e
    except (OSError, http.client.HTTPException) as e:  # URLError y timeout son OSError
        raise ErrorCNMC(f"no se pudo consultar la CNMC: {e}") from e
    try:
        data: dict[str, Any] = json.loads(cuerpo)
    except ValueError as e:
        raise RespuestaInesperada(
            f"la CNMC no devolvió JSON: {cuerpo[:300].decode('utf-8', 'replace')!r}"
        ) from e
    return data


def parsear(payload: Any, c: Consulta) -> Resultado:
    """Normaliza la respuesta cruda de la CNMC. Separado de la red para poder testearlo.

    `RespuestaInesperada`, con el fragmento recibido, si no tiene la forma conocida.
    """
    _, _, clave = _ENDPOINT[c.suministro]
    if not isinstance(payload, dict) or clave not in payload:
        raise RespuestaInesperada(f"falta {clave} en la respuesta: {_fragmento(payload)}")
    crudas = payload[clave] or []
    sueltas: dict[str, Any] | None = None
    if isinstance(crudas, dict):
        # "ofertas/conjuntas" devuelve un objeto: el paquete dual y, aparte, la
        # mejor oferta individual de cada suministro.
        luz, gas = crudas.get("electricidad"), crudas.get("gas")
        # Sin las dos no hay con qué comparar el paquete.
        if luz and gas:
            o_luz, o_gas = _oferta(luz), _oferta(gas)
            sueltas = {
                "luz": vars(o_luz),
                "gas": vars(o_gas),
                "importe_primer_anio": round(
                    o_luz.importe_primer_anio + o_gas.importe_primer_anio, 2
                ),
            }
        crudas = crudas.get("ofertasConjuntas") or []
    if not isinstance(crudas, list):
        raise RespuestaInesperada(f"{clave} no es una lista: {_fragmento(crudas)}")
    ofertas = [_oferta(o) for o in crudas]
    ofertas.sort(key=lambda o: o.importe_primer_anio)
    nombres = sorted({o.comercializadora for o in ofertas})
    ausentes = [g for g in GRANDES if not any(re.search(rf"\b{g}\b", n, re.I) for n in nombres)]
    return Resultado(
        consulta={
            "codigo_postal": c.codigo_postal,
            "suministro": c.suministro,
            "consumo_anual_luz": c.consumo_anual_luz,
            "consumo_anual_gas": c.consumo_anual_gas,
            "potencia": c.potencia,
            "reparto_franjas": list(c.reparto()),
            **(
                {
                    "periodo": {
                        "inicio": c.inicio_factura,
                        "fin": c.fin_factura,
                        "fecha_factura": c.fecha_factura,
                        "consumo_luz": round(sum(c.consumo_factura), 2),
                        "consumo_gas": c.consumo_factura_gas,
                    }
                }
                if c.consumo_factura is not None
                else {}
            ),
        },
        ofertas=ofertas,
        comercializadoras=nombres,
        grandes_ausentes=ausentes,
        alternativa_por_separado=sueltas,
        modo=c.modo,
    )


def comparar(c: Consulta, timeout: float = 90.0) -> Resultado:
    """Consulta la CNMC y devuelve el resultado normalizado y ordenado por precio."""
    return parsear(_fetch(c, timeout), c)
