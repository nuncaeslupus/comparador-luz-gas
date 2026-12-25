"""`leer_qr` con PDFs e imágenes generados aquí: ninguna factura real de por medio."""

import os
import shutil
import stat
import subprocess
import zlib
from pathlib import Path
from typing import Any

import pytest

from comparador_luz_gas import factura
from comparador_luz_gas.factura import FacturaIlegible, SinQR, desde_fichero, leer_qr

from .test_factura import QR

# En CI no se salta nunca: que falte poppler o libzbar allí tiene que verse.
pytestmark = pytest.mark.skipif(
    not factura.puede_leer_ficheros() and not os.environ.get("CI"),
    reason="faltan libzbar0 o poppler-utils",
)


def _pagina(texto: str | None = None, *, desenfoque: float = 0) -> Any:
    """Página en gris, en blanco o con un QR de 2 px por módulo."""
    import cv2
    import numpy as np

    pagina = np.full((1200, 900), 255, dtype="uint8")
    if texto:
        qr = cv2.QRCodeEncoder.create().encode(texto)
        qr = cv2.resize(qr, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
        pagina[100 : 100 + qr.shape[0], 100 : 100 + qr.shape[1]] = qr
    return cv2.GaussianBlur(pagina, (0, 0), desenfoque) if desenfoque else pagina


def _png(ruta: Path, pagina: Any) -> Path:
    import cv2

    assert cv2.imwrite(str(ruta), pagina)
    return ruta


def _pdf(ruta: Path, *paginas: Any, escala: float = 1) -> Path:
    """PDF mínimo con cada página como imagen, a 300 dpi si `escala` es 1."""
    objetos = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    hijos = []
    for p in paginas:
        alto, ancho = p.shape
        w, h = ancho * 72 / 300 * escala, alto * 72 / 300 * escala
        n = len(objetos) + 1
        hijos.append(f"{n} 0 R")
        dibujo = f"{w} 0 0 {h} 0 0 cm /I Do".encode()
        datos = zlib.compress(p.tobytes())
        objetos += [
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] /Contents {n + 1} 0 R "
            f"/Resources << /XObject << /I {n + 2} 0 R >> >> >>".encode(),
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(dibujo), dibujo),
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray "
            b"/BitsPerComponent 8 /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream"
            % (ancho, alto, len(datos), datos),
        ]
    objetos[1] = f"<< /Type /Pages /Count {len(hijos)} /Kids [{' '.join(hijos)}] >>".encode()
    salida, posiciones = b"%PDF-1.4\n", []
    for i, o in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (i, o)
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % x for x in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (
        len(objetos) + 1,
        xref,
    )
    ruta.write_bytes(salida)
    return ruta


def test_qr_en_una_imagen(tmp_path: Path) -> None:
    assert leer_qr(_png(tmp_path / "a.png", _pagina(QR))) == QR


def test_qr_en_la_primera_pagina_y_en_la_tercera(tmp_path: Path) -> None:
    assert desde_fichero(_pdf(tmp_path / "a.pdf", _pagina(QR))).codigo_postal == "28001"
    blanca = _pagina()
    assert leer_qr(_pdf(tmp_path / "b.PDF", blanca, blanca, _pagina(QR))) == QR


def test_un_escaneo_que_solo_se_lee_ampliado(tmp_path: Path, monkeypatch: Any) -> None:
    """Con un PDF la primera pasada fallida acababa en CalledProcessError (#70)."""
    borrosa = _pagina(QR, desenfoque=0.6)
    png, pdf = _png(tmp_path / "a.png", borrosa), _pdf(tmp_path / "a.pdf", _pagina(), borrosa)
    assert leer_qr(png) == QR
    assert leer_qr(pdf) == QR
    monkeypatch.setattr(factura, "_LADOS", (0,))
    with pytest.raises(SinQR):
        leer_qr(pdf)


def test_un_pdf_sin_qr_da_sinqr(tmp_path: Path) -> None:
    with pytest.raises(SinQR, match="No se encontró") as e:
        leer_qr(_pdf(tmp_path / "a.pdf", _pagina()))
    assert not isinstance(e.value, FacturaIlegible)


def test_un_qr_de_otra_cosa_no_vale(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(factura, "_LADOS", (0,))
    with pytest.raises(SinQR):
        leer_qr(_png(tmp_path / "a.png", _pagina("https://ejemplo.test/pago")))


@pytest.mark.parametrize("nombre", ["roto.pdf", "roto.png"])
def test_un_fichero_corrupto_se_dice(tmp_path: Path, nombre: str) -> None:
    ruta = tmp_path / nombre
    ruta.write_bytes(b"esto no es nada")
    with pytest.raises(FacturaIlegible, match="No se pudo"):
        leer_qr(ruta)


def test_un_nombre_con_guion_no_es_una_opcion(tmp_path: Path, monkeypatch: Any) -> None:
    _pdf(tmp_path / "-r.pdf", _pagina(QR))
    monkeypatch.chdir(tmp_path)
    assert leer_qr("-r.pdf") == QR


def test_un_enlace_simbolico_conserva_su_extension(tmp_path: Path) -> None:
    _pdf(tmp_path / "blob", _pagina(QR))
    (tmp_path / "factura.pdf").symlink_to(tmp_path / "blob")
    assert leer_qr(tmp_path / "factura.pdf") == QR


def test_limites(tmp_path: Path, monkeypatch: Any) -> None:
    blanca = _pagina()
    pdf = _pdf(tmp_path / "a.pdf", blanca, blanca, _pagina(QR))
    png = _png(tmp_path / "a.png", _pagina(QR))
    with monkeypatch.context() as m:
        m.setattr(factura, "MAX_PAGINAS", 2)
        m.setattr(factura, "_LADOS", (0,))
        with pytest.raises(SinQR, match="2 pág"):
            leer_qr(pdf)
    with monkeypatch.context() as m:
        m.setattr(factura, "MAX_BYTES", 10)
        with pytest.raises(FacturaIlegible, match="MB"):
            leer_qr(pdf)
    with monkeypatch.context() as m:
        m.setattr(factura, "MAX_PIXELES", 1000)
        with pytest.raises(FacturaIlegible, match="Mpx"):
            leer_qr(png)
    with monkeypatch.context() as m:
        m.setattr(factura, "_SEGUNDOS_TOTAL", -1)
        with pytest.raises(SinQR, match="-1 s"):
            leer_qr(png)


def test_una_pagina_descomunal_se_renderiza_a_lo_que_quepa(tmp_path: Path) -> None:
    import cv2

    pdf = _pdf(tmp_path / "a.pdf", _pagina(), escala=40)  # 3 x 4 metros
    with factura._paginas(pdf, 300) as (total, pagina):
        img = cv2.imread(str(pagina(1)), cv2.IMREAD_GRAYSCALE)
    assert total == 1
    assert img is not None
    assert img.size <= factura.MAX_PIXELES * 1.01


def test_un_pdftoppm_que_no_acaba_se_corta(tmp_path: Path, monkeypatch: Any) -> None:
    pdf = _pdf(tmp_path / "a.pdf", _pagina(QR))
    falsos = tmp_path / "bin"
    falsos.mkdir()
    lento = falsos / "pdftoppm"
    lento.write_text("#!/bin/sh\nexec sleep 20\n")
    lento.chmod(lento.stat().st_mode | stat.S_IXUSR)
    (falsos / "pdfinfo").symlink_to(str(shutil.which("pdfinfo")))
    monkeypatch.setenv("PATH", f"{falsos}:/usr/bin:/bin")
    monkeypatch.setattr(factura, "_SEGUNDOS_PAGINA", 0.5)
    with pytest.raises(FacturaIlegible, match="tardó") as e:
        leer_qr(pdf)
    assert isinstance(e.value.__cause__, subprocess.TimeoutExpired)
