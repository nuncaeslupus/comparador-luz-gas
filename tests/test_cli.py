import json
from typing import Any

import pytest

from comparador_luz_gas import cli
from comparador_luz_gas.cnmc import Consulta, ErrorCNMC, Resultado, parsear

from .test_cnmc import FIXTURE
from .test_factura import QR


@pytest.fixture
def sin_red(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(c: Consulta, timeout: float = 90.0) -> Resultado:
        return parsear(FIXTURE, c)

    monkeypatch.setattr(cli, "comparar", fake)


def test_json_por_defecto(sin_red: None, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--cp", "28001", "--consumo", "2500"]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["consulta"]["codigo_postal"] == "28001"
    assert salida["cobertura"]["grandes_ausentes"]
    assert len(salida["ofertas"]) == 12


def test_texto_avisa_de_la_cobertura(sin_red: None, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--cp", "28001", "--consumo", "2500", "--texto", "--top", "3"])
    out = capsys.readouterr().out
    assert "No están en el comparador" in out
    assert "no como 'la mejor oferta que existe'" in out


def test_luz_sin_consumo_es_error(sin_red: None) -> None:
    assert cli.main(["--cp", "28001"]) == 2


def test_gas_exige_consumo_de_gas(sin_red: None) -> None:
    assert cli.main(["--cp", "28001", "--suministro", "gas"]) == 2


def _error(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    salida = capsys.readouterr()
    assert not salida.out
    (linea,) = salida.err.splitlines()
    fallo: dict[str, Any] = json.loads(linea)
    assert fallo["ok"] is False
    return fallo


@pytest.mark.parametrize(
    ("argv", "codigo", "error"),
    [
        (["--qr", "hola"], 1, "SinQR"),
        (["--factura", "/no-existe.pdf"], 1, "FileNotFoundError"),
        (["--cp", "28001", "--franjas", "a,b,c"], 2, "ArgumentoInvalido"),
        (["--cp", "28001", "--franjas", "1,2"], 2, "ArgumentoInvalido"),
        (["--cp", "28001", "--consumo", "3000", "--franjas", "1,2,3"], 2, "ArgumentoInvalido"),
        (["--cp", "28001", "--consumo", "3000", "--anios", "0"], 2, "ArgumentoInvalido"),
        (["--cp", "28001", "--consumo", "3000", "--potencia", "0"], 2, "ArgumentoInvalido"),
        (["--cp", "28001", "--consumo", "3000", "--mensual"], 2, "ArgumentoInvalido"),
        (["--solo-datos"], 2, "ArgumentoInvalido"),
        (["--qr", QR, "--qr", QR], 2, "ArgumentoInvalido"),
        (["--qr", QR, "--qr", QR, "--consumo", "3000"], 2, "ArgumentoInvalido"),
        (["--qr", QR, "--mensual", "--suministro", "ambas", "--consumo-gas", "6000"], 2, None),
    ],
)
def test_los_errores_son_una_linea_json(
    sin_red: None,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    codigo: int,
    error: str | None,
) -> None:
    assert cli.main(argv) == codigo
    assert _error(capsys)["error"] == (error or "ArgumentoInvalido")


def test_argparse_da_el_mismo_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as e:
        cli.main(["--consumo", "mucho"])
    assert e.value.code == 2
    assert _error(capsys)["error"] == "ArgumentoInvalido"


def test_un_fallo_de_la_cnmc_sale_con_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def falla(c: Consulta) -> Resultado:
        raise ErrorCNMC("la CNMC respondió HTTP 400: motivo")

    monkeypatch.setattr(cli, "comparar", falla)
    assert cli.main(["--cp", "28001", "--consumo", "2500"]) == 1
    assert "motivo" in _error(capsys)["message"]


def test_con_factura_el_json_no_lleva_el_cups_entero(
    sin_red: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["--qr", QR, "--max-ofertas", "2"]) == 0
    texto = capsys.readouterr().out
    assert "ES0000000000000000XX" not in texto
    salida = json.loads(texto)
    assert (len(salida["ofertas"]), salida["ofertas_omitidas"]) == (2, 10)
    assert cli.main(["--qr", QR, "--solo-datos"]) == 0
    assert json.loads(capsys.readouterr().out)["cups"] == "ES0000000000000000XX"


def test_varias_facturas_se_anualizan(sin_red: None, capsys: pytest.CaptureFixture[str]) -> None:
    otra = QR.replace("iniF=2026-07-14", "iniF=2026-06-14").replace(
        "finF=2026-08-16", "finF=2026-07-14"
    )
    assert cli.main(["--qr", QR, "--qr", otra]) == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["consulta"]["consumo_anual_luz"] == pytest.approx(2 * 145.74 * 365 / 63, abs=0.02)
    assert len(salida["facturas"]) == 2
    assert cli.main(["--qr", QR, "--qr", otra, "--texto"]) == 0
    assert "Consumo comparado: 1689 kWh/año" in capsys.readouterr().out


def test_mensual_con_gas(sin_red: None, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["--qr", QR, "--mensual", "--suministro", "gas", "--consumo-gas", "6000"]
    assert cli.main([*argv, "--consumo-factura-gas", "300"]) == 0
    assert json.loads(capsys.readouterr().out)["consulta"]["periodo"]["consumo_gas"] == 300


@pytest.mark.parametrize(
    ("extra", "potencias"),
    [
        ([], (3.3, 4.6)),
        (["--potencia", "5"], (5, 5)),
        (["--potencia-valle", "7"], (3.3, 7)),
        (["--potencia", "5", "--potencia-valle", "7"], (5, 7)),
    ],
)
def test_las_dos_potencias_de_la_factura_y_lo_explicito(
    sin_red: None,
    capsys: pytest.CaptureFixture[str],
    extra: list[str],
    potencias: tuple[float, float],
) -> None:
    assert cli.main(["--qr", QR.replace("pP1=4.6", "pP1=3.3"), *extra]) == 0
    consulta = json.loads(capsys.readouterr().out)["consulta"]
    assert (consulta["potencia"], consulta["potencia_valle"]) == potencias
