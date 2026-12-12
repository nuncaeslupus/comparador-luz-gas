"""Atheris coverage-guided fuzz harness (also detected by OpenSSF Scorecard).

Run: uv run --with atheris python fuzz/fuzz_qr.py -atheris_runs=100000
The hypothesis tests in tests/ cover the same contract on every CI run.
"""

import sys

import atheris

with atheris.instrument_imports():
    from comparador_luz_gas.factura import Factura, SinQR, desde_qr


def test_one_input(data: bytes) -> None:
    text = atheris.FuzzedDataProvider(data).ConsumeUnicodeNoSurrogates(400)
    try:
        factura = desde_qr(text)
    except SinQR:
        return
    if not isinstance(factura, Factura):
        raise TypeError(type(factura))


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()
