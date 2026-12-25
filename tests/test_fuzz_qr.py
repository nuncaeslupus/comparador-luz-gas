"""Fuzz: `desde_qr` recibe texto no fiable (lo que decodifica un QR) y solo puede
devolver una `Factura` o lanzar `SinQR`; nunca otra excepción."""

from hypothesis import given, settings
from hypothesis import strategies as st

from comparador_luz_gas.cnmc import ArgumentoInvalido, _params
from comparador_luz_gas.factura import Factura, SinQR, desde_qr

CLAVES = ["cp", "caP1", "pP1", "cfP1", "cups", "imp", "com", "prE1", "iniF", "finF", "x"]
VALORES = st.one_of(
    st.text(max_size=20),
    st.sampled_from(
        ["28001", "4.6", "4,6", "nan", "inf", "-1", "1e300", "2026-07-14", "0000-00-00"]
    ),
)
consultas = st.lists(st.tuples(st.sampled_from(CLAVES), VALORES), max_size=8).map(
    lambda kv: "&".join(f"{k}={v}" for k, v in kv)
)


# Caracteres que dan problemas a urlparse/parse_qs (corchetes de IPv6, '%', '#', NUL...).
URLISH = st.text(alphabet="[]:/@?&=%#.;\x00ab1 ", max_size=60)


@settings(max_examples=200, deadline=None)
@given(
    st.one_of(
        st.text(max_size=300),
        URLISH,
        URLISH.map(lambda t: f"http://{t}"),
        st.binary(max_size=100).map(lambda b: b.decode("latin-1")),
        consultas.map(lambda q: f"https://example.org/x?{q}"),
    )
)
def test_desde_qr_nunca_falla_de_otra_forma(texto: str) -> None:
    try:
        f = desde_qr(texto)
    except SinQR:
        return
    assert isinstance(f, Factura)
    for mensual in (False, True):
        try:
            _params(f.consulta(mensual=mensual))
        except ArgumentoInvalido:
            continue
