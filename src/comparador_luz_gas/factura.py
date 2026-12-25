"""Lectura del QR normativo que llevan las facturas eléctricas españolas.

Desde la Resolución de la CNMC de 24/06/2021 (modificada por BOE-A-2022-16989)
toda factura de electricidad debe imprimir un QR que apunta al comparador con
los datos del suministro ya desglosados::

    https://comparador.cnmc.gob.es/comparador/QRE?cp=28013&pP1=4.6&caP1=740...

Como el formato lo fija la CNMC y no la comercializadora, leer el QR sirve para
cualquier compañía: no hace falta un parser de texto por marca.
"""

from __future__ import annotations

import importlib.util
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .cnmc import Consulta

HOST_QR = "comparador.cnmc.gob.es"
_RESOLUCION_PDF = 300
_LADOS = (0, 9000, 7000, 6000, 5300)
"""Píxeles del lado largo a los que reescalar la página; 0 es el tamaño original.

El QR ocupa ~3 px por módulo a 300 dpi, justo en el límite de los
decodificadores, así que lo que decide no es el dpi del escaneo sino el tamaño
al que se le presenta la página. Medido en `docs/qr-escaneado.md`.
"""


# Límites al leer un fichero: el servidor MCP atiende una petición cada vez, así
# que un documento enorme o raro no puede dejarlo ocupado sin fin.
MAX_BYTES = 50 * 1024 * 1024
MAX_PAGINAS = 20
MAX_PIXELES = 120_000_000
"""Tope de una imagen, y de una página de PDF ya renderizada (un A3 a 600 dpi son 70 M)."""
_SEGUNDOS_PAGINA = 30
_SEGUNDOS_TOTAL = 180


class SinQR(ValueError):
    """No se encontró un QR del comparador en el documento."""


class FacturaIlegible(SinQR):
    """El fichero no se puede abrir (corrupto, cifrado, no es imagen) o supera un límite."""


@dataclass(frozen=True)
class Factura:
    """Datos de un suministro eléctrico tal y como los publica el QR."""

    cups: str
    codigo_postal: str
    potencia_p1: float
    potencia_p2: float
    consumo_anual: tuple[float, float, float]
    """Consumo de los últimos 12 meses en kWh: (punta, llano, valle)."""
    consumo_factura: tuple[float, float, float]
    """Consumo de este periodo de facturación en kWh: (punta, llano, valle)."""
    importe: float
    comercializadora: str
    inicio_anualidad: str
    inicio_factura: str
    fin_factura: str
    fecha_factura: str
    fin_contrato: str
    precio_potencia: tuple[float, float]
    """€/kW y año de P1 y P2."""
    precio_energia: tuple[float, float, float]
    """€/kWh de punta, llano y valle."""
    url_qr: str
    crudo: dict[str, str]
    """Todos los parámetros del QR, por si hace falta alguno que no mapeamos."""

    @property
    def consumo_anual_total(self) -> float:
        return round(sum(self.consumo_anual), 2)

    @property
    def potencia(self) -> float:
        """La mayor de las dos contratadas."""
        return max(self.potencia_p1, self.potencia_p2)

    @property
    def potencias(self) -> tuple[float, float]:
        """(punta, valle); si el QR solo trae una, es la misma en las dos."""
        return self.potencia_p1 or self.potencia, self.potencia_p2 or self.potencia

    def resumen(self) -> dict[str, Any]:
        """Los datos de la factura para acompañar a una comparación.

        Sin la URL del QR ni los parámetros en crudo, que repiten lo mismo, y con
        el CUPS enmascarado: identifica el punto de suministro y no hace falta
        para leer el resultado.
        """
        datos = {k: v for k, v in vars(self).items() if k not in ("url_qr", "crudo")}
        datos["cups"] = "*" * len(self.cups[:-4]) + self.cups[-4:]
        return datos

    @property
    def periodo(self) -> dict[str, Any]:
        """Campos del modo factura de `Consulta`: consumo y fechas de este periodo."""
        return {
            "consumo_factura": self.consumo_factura,
            "inicio_factura": self.inicio_factura,
            "fin_factura": self.fin_factura,
            "fecha_factura": self.fecha_factura,
        }

    def consulta(self, *, mensual: bool = False, **extra: Any) -> Consulta:
        """Consulta lista para `comparar()`, con el reparto real por franjas.

        Con `mensual=True` la CNMC calcula el coste de *este* periodo de
        facturación en vez del anual estimado, así que el resultado es
        directamente comparable con el importe que pone la factura.
        """
        campos: dict[str, Any] = {
            "codigo_postal": self.codigo_postal,
            "consumo_anual_luz": self.consumo_anual_total,
            "potencia": self.potencias[0],
            "potencia_valle": self.potencias[1],
            "suministro": "luz",
            "franjas": self.consumo_anual,
        }
        if mensual:
            campos |= self.periodo
        if "potencia" in extra:  # vale para las dos franjas, salvo que también den la del valle
            del campos["potencia_valle"]
        return Consulta(**(campos | extra))


def _dias(f: Factura) -> tuple[date, date]:
    try:
        inicio, fin = date.fromisoformat(f.inicio_factura), date.fromisoformat(f.fin_factura)
    except ValueError as e:
        raise ValueError(
            "la factura no trae las fechas del periodo (iniF/finF): "
            f"{f.inicio_factura!r} → {f.fin_factura!r}"
        ) from e
    if fin < inicio:
        raise ValueError(f"el periodo de la factura acaba antes de empezar: {inicio} → {fin}")
    return inicio, fin


def _periodos(facturas: Sequence[Factura]) -> list[tuple[date, date]]:
    """Los periodos en orden, tras comprobar que se pueden sumar sin contar nada dos veces."""
    if len({f.cups for f in facturas if f.cups}) > 1:
        raise ValueError("las facturas son de suministros distintos (CUPS diferentes)")
    periodos = sorted(_dias(f) for f in facturas)
    for (ini_a, fin_a), (ini_b, fin_b) in pairwise(periodos):
        if (ini_a, fin_a) == (ini_b, fin_b):
            raise ValueError(f"factura repetida: dos del periodo {ini_a} → {fin_a}")
        if ini_b < fin_a:
            raise ValueError(
                f"los periodos {ini_a} → {fin_a} y {ini_b} → {fin_b} se solapan: "
                "ese consumo se contaría dos veces"
            )
    return periodos


def anualizar(facturas: Sequence[Factura]) -> tuple[float, tuple[float, float, float]]:
    """Consumo anual extrapolado de esas facturas: (total, (punta, llano, valle)).

    El QR trae los 12 meses rodantes, que arrastran lo que consumías hace un año.
    Con las últimas facturas a mano se puede usar una ventana más corta y más
    parecida a hoy; el reparto por franjas sale de las mismas facturas.

    `ValueError` si hay facturas repetidas, solapadas o de distinto suministro.
    """
    dias = sum((fin - inicio).days for inicio, fin in _periodos(facturas))
    if not dias:
        raise ValueError("las facturas no cubren ningún día: ¿les falta iniF/finF?")
    franjas = tuple(sum(f.consumo_factura[i] for f in facturas) * 365 / dias for i in range(3))
    return round(sum(franjas), 2), (
        round(franjas[0], 2),
        round(franjas[1], 2),
        round(franjas[2], 2),
    )


def avisos_anualizar(facturas: Sequence[Factura]) -> list[str]:
    """Lo que resta fiabilidad a `anualizar()` con esas facturas."""
    periodos = _periodos(facturas)
    dias = sum((fin - inicio).days for inicio, fin in periodos)
    avisos = []
    if dias < 60:
        avisos.append(
            f"El consumo anual sale de solo {dias} días facturados: con menos de 60, "
            "una estación pesa demasiado."
        )
    # Hasta un día de hueco es la forma de escribir periodos seguidos (31 → 1).
    huecos = [(a, b) for (_, a), (b, _) in pairwise(periodos) if (b - a).days > 1]
    if huecos:
        avisos.append(
            "Faltan facturas entre medias ("
            + ", ".join(f"{a} → {b}" for a, b in huecos)
            + "): ese consumo se supone igual al del resto."
        )
    return avisos


def _f(params: dict[str, list[str]], clave: str) -> float:
    """Un número del QR; ausente o vacío es 0. Admite coma decimal y unidades.

    La web de la CNMC acepta también una forma con unidades: `pP1=4.6kW&caP1=740kWh`.
    """
    texto = params.get(clave, [""])[0].strip()
    if not texto:
        return 0.0
    numero = texto
    for unidad in ("kwh", "kw", "€"):
        if texto.lower().endswith(unidad):
            numero = texto[: -len(unidad)]
            break
    try:
        n = float(numero.replace(",", "."))
    except ValueError:
        n = math.nan
    if math.isfinite(n):
        return n
    # Con una potencia o un consumo a cero la comparación saldría mal sin avisar;
    # el resto de los campos solo informa.
    if re.match(r"pP|caP|cfP", clave):
        raise SinQR(f"El QR trae un valor que no es un número en {clave}: {texto[:40]!r}")
    return 0.0


def _s(params: dict[str, list[str]], clave: str) -> str:
    return params.get(clave, [""])[0]


def desde_qr(texto: str) -> Factura:
    """Convierte el contenido de un QR (la URL) en una `Factura`.

    Es el punto de entrada para quien ya haya decodificado el QR por su cuenta
    (una app móvil, por ejemplo): no necesita ni el PDF ni las dependencias de
    imagen.
    """
    texto = texto.strip()
    try:
        p = parse_qs(urlparse(texto).query, keep_blank_values=True)
    except ValueError as e:  # p. ej. "http://[": urlparse rechaza el host
        raise SinQR(f"El texto no es un QR del comparador de la CNMC: {texto[:80]!r}") from e
    # Solo se han visto facturas de Iberdrola, así que no damos por hecho el
    # host: basta con que lleve los campos que define la resolución.
    if HOST_QR not in texto and not ("cp" in p and ("caP1" in p or "pP1" in p)):
        raise SinQR(f"El texto no es un QR del comparador de la CNMC: {texto[:80]!r}")
    if "cp" not in p:
        raise SinQR("El QR no lleva código postal; ¿es un QR de gas o de pago?")
    return Factura(
        cups=_s(p, "cups"),
        codigo_postal=_s(p, "cp"),
        potencia_p1=_f(p, "pP1"),
        potencia_p2=_f(p, "pP2"),
        consumo_anual=(_f(p, "caP1"), _f(p, "caP2"), _f(p, "caP3")),
        consumo_factura=(_f(p, "cfP1"), _f(p, "cfP2"), _f(p, "cfP3")),
        importe=_f(p, "imp"),
        comercializadora=_s(p, "com"),
        inicio_anualidad=_s(p, "iniA"),
        inicio_factura=_s(p, "iniF"),
        fin_factura=_s(p, "finF"),
        fecha_factura=_s(p, "fFact"),
        fin_contrato=_s(p, "finContrato"),
        precio_potencia=(_f(p, "prP1"), _f(p, "prP2")),
        precio_energia=(_f(p, "prE1"), _f(p, "prE2"), _f(p, "prE3")),
        url_qr=texto,
        crudo={k: v[0] for k, v in p.items()},
    )


def _es_qr(texto: str) -> bool:
    return HOST_QR in texto or "cp=" in texto


def _candidatos(img: Any, nativo: bool) -> Iterator[str]:
    """Lo que lean los decodificadores en esta imagen.

    A tamaño original solo se llama a zbar, que es quien lee el PDF nativo
    (22/22 facturas reales) y además es el rápido. OpenCV entra solo en las
    pasadas ampliadas, que es donde gana: no acertó ni un caso a escala 1 en
    ninguna de las medidas de `docs/qr-escaneado.md`.
    """
    import cv2
    from pyzbar.pyzbar import ZBarSymbol, decode  # type: ignore[import-untyped]

    # Solo QR: si no, zbar intenta además el código de barras de pago de la
    # factura y tarda varias veces más en cada página.
    for res in decode(img, symbols=[ZBarSymbol.QRCODE]):
        yield res.data.decode("utf-8", "replace")
    if nativo:
        return
    try:
        ok, textos, _, _ = cv2.QRCodeDetector().detectAndDecodeMulti(img)
    except cv2.error:  # pragma: no cover - OpenCV revienta con imágenes raras
        return
    if ok:
        yield from textos


def _escalar(img: Any, lado: int) -> Any | None:
    """La página a ese lado largo, o None si ya se probó a ese tamaño."""
    import cv2

    if not lado:
        return img
    f = lado / max(img.shape[:2])
    if abs(f - 1) < 0.1:
        return None
    interp = cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA
    return cv2.resize(img, None, fx=f, fy=f, interpolation=interp)


def _poppler(*args: str) -> str:
    """Ejecuta una utilidad de poppler; cualquier fallo sale como `FacturaIlegible`."""
    try:
        r = subprocess.run(  # noqa: S603  # args en lista, sin shell; la ruta va en absoluto
            args, check=True, capture_output=True, timeout=_SEGUNDOS_PAGINA
        )
    except subprocess.TimeoutExpired as e:
        raise FacturaIlegible(f"{args[0]} tardó más de {_SEGUNDOS_PAGINA} s con el PDF") from e
    except subprocess.CalledProcessError as e:
        motivo = " ".join(e.stderr.decode("utf-8", "replace").split())[:200]
        raise FacturaIlegible(f"No se pudo leer el PDF: {motivo or e}") from e
    return r.stdout.decode("utf-8", "replace")


@contextmanager
def _paginas(ruta: Path, resolucion: int) -> Iterator[tuple[int, Callable[[int], Path]]]:
    """Da el número de páginas y una función que devuelve la imagen de la página n.

    Renderiza página a página y cachea: la factura normal lleva el QR en la 3ª,
    así que rendirizar las cinco cuesta 6,5 s y parar en la tercera, 2,5 s.
    """
    if ruta.suffix.lower() != ".pdf":
        yield 1, lambda n: ruta
        return
    if not (shutil.which("pdftoppm") and shutil.which("pdfinfo")):
        raise RuntimeError("Falta 'pdftoppm' (paquete poppler-utils) para leer PDFs.")
    info = _poppler("pdfinfo", "-f", "1", "-l", str(MAX_PAGINAS), str(ruta))
    total = re.search(r"^Pages:\s+(\d+)", info, re.M)
    if not total:
        raise FacturaIlegible("No se pudo leer el PDF: no dice cuántas páginas tiene")
    medidas = {
        int(n): float(ancho) * float(alto)
        for n, ancho, alto in re.findall(r"^Page\s+(\d+) size:\s+([\d.]+) x ([\d.]+)", info, re.M)
    }
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        def pagina(n: int) -> Path:
            destino = tmp / f"pg-{n}.png"
            if not destino.exists():
                # Una página descomunal se renderiza a menos resolución, la que quepa.
                area = max(medidas.get(n, 0.0) / 72**2, 1e-6)
                dpi = max(1, min(resolucion, int(math.sqrt(MAX_PIXELES / area))))
                _poppler(
                    "pdftoppm",
                    *("-f", str(n), "-l", str(n), "-r", str(dpi)),
                    *("-png", "-singlefile", str(ruta), str(tmp / f"pg-{n}")),
                )
            if not destino.exists():
                raise FacturaIlegible(f"No se pudo leer la página {n} del PDF")
            return destino

        yield min(int(total[1]), MAX_PAGINAS), pagina


def _abrir(png: Path) -> Any:
    import cv2

    try:
        img = cv2.imread(str(png), cv2.IMREAD_GRAYSCALE)
    except cv2.error as e:  # la imagen supera el tope de píxeles de OpenCV
        raise FacturaIlegible(f"No se pudo abrir la imagen {png.name}: {e.err}") from e
    if img is None:
        raise FacturaIlegible(f"No se pudo abrir como imagen {png.name}")
    if img.shape[0] * img.shape[1] > MAX_PIXELES:
        raise FacturaIlegible(f"La imagen {png.name} pasa de {MAX_PIXELES // 10**6} Mpx")
    return img


def puede_leer_ficheros() -> bool:
    """Si están el extra `facturas`, libzbar y poppler, que es lo que pide `leer_qr`."""
    if not (importlib.util.find_spec("cv2") and shutil.which("pdftoppm")):
        return False
    try:
        import pyzbar.pyzbar  # type: ignore[import-untyped]  # noqa: F401
    except ImportError:  # falta pyzbar, o la libzbar del sistema
        return False
    return True


def leer_qr(ruta: Path | str) -> str:
    """Busca el QR del comparador en un PDF o en una imagen y devuelve su URL.

    `SinQR` si no aparece, `FacturaIlegible` si el fichero no se puede abrir o
    pasa de `MAX_BYTES` / `MAX_PIXELES`. De un PDF se miran `MAX_PAGINAS` páginas.
    """
    # En absoluto, para que un nombre que empiece por «-» no parezca una opción.
    ruta = Path(ruta).absolute()
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el fichero {ruta}")
    if ruta.stat().st_size > MAX_BYTES:
        raise FacturaIlegible(f"{ruta.name} pasa de {MAX_BYTES // 2**20} MB")
    # OpenCV lo lee al importarse: así rechaza la imagen antes de descomprimirla.
    os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(MAX_PIXELES))
    try:
        import cv2  # noqa: F401
        import pyzbar.pyzbar  # noqa: F401
    except ImportError as e:  # pragma: no cover - depende del entorno
        raise RuntimeError(
            "Leer el QR necesita el extra 'facturas': pip install "
            "'comparador-luz-gas[facturas]' (y el sistema, libzbar: "
            "apt install libzbar0)."
        ) from e

    limite = time.monotonic() + _SEGUNDOS_TOTAL
    with _paginas(ruta, _RESOLUCION_PDF) as (total, pagina):
        # Escala por fuera y página por dentro: la factura normal cae en la
        # primera pasada, que es la barata, y solo un escaneo malo paga el resto.
        for lado in _LADOS:
            for n in range(1, total + 1):
                if time.monotonic() > limite:
                    raise SinQR(f"No se encontró el QR en {ruta.name} en {_SEGUNDOS_TOTAL} s")
                if (b := _escalar(_abrir(pagina(n)), lado)) is None:
                    continue
                for texto in _candidatos(b, nativo=not lado):
                    if _es_qr(texto):
                        return texto
    raise SinQR(f"No se encontró el QR del comparador en {ruta.name} ({total} pág. miradas)")


def desde_fichero(ruta: Path | str) -> Factura:
    """Lee el QR de un PDF/imagen de factura y devuelve sus datos."""
    return desde_qr(leer_qr(ruta))
