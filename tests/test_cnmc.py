import io
import json
import urllib.error
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from comparador_luz_gas.cnmc import (
    ArgumentoInvalido,
    Consulta,
    ErrorCNMC,
    RespuestaInesperada,
    _enteros,
    _fetch,
    _params,
    comparar,
    parsear,
    version_paquete,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "ofertas_luz_28001.json").read_text(encoding="utf-8")
)


def test_reparto_suma_el_consumo_anual() -> None:
    # El redondeo no puede inventar ni perder kWh: la CNMC compara franja a franja.
    for consumo in (2600, 2500, 999, 1, 12345):
        c = Consulta(codigo_postal="28001", consumo_anual_luz=consumo)
        assert sum(c.reparto()) == consumo


def test_reparto_reproduce_el_del_frontend() -> None:
    # Valores observados en una captura del comparador real para 2600 kWh.
    assert Consulta(codigo_postal="28013", consumo_anual_luz=2600).reparto() == (745, 639, 1216)


def test_franjas_explicitas_ganan_al_perfil() -> None:
    c = Consulta(codigo_postal="28013", consumo_anual_luz=2600, franjas=(1000, 800, 800))
    assert c.reparto() == (1000, 800, 800)


def test_params_lleva_lo_que_la_api_exige() -> None:
    p = _params(Consulta(codigo_postal="28013", consumo_anual_luz=2600, potencia=3.5))
    assert p["tipoSuministro"] == "E"
    assert p["codigoPostal"] == "28013"
    assert p["cups"] == "0000"
    # Seis franjas de potencia, aunque 2.0TD solo use dos.
    for n in ("Primera", "Segunda", "Tercera", "Cuarta", "Quinta", "Sexta"):
        assert p[f"potencia{n}Franja"] == "3.5"
    assert all(isinstance(v, str) for v in p.values())


def test_parsear_ordena_por_precio_y_normaliza() -> None:
    c = Consulta(codigo_postal="28001", consumo_anual_luz=2500)
    r = parsear(FIXTURE, c)
    assert len(r.ofertas) == 12
    importes = [o.importe_primer_anio for o in r.ofertas]
    assert importes == sorted(importes)
    assert all(o.comercializadora and o.oferta for o in r.ofertas)
    assert r.comercializadoras == sorted(set(r.comercializadoras))


def test_grandes_ausentes_detecta_a_endesa() -> None:
    # El caso que motiva el aviso de cobertura: Endesa no remite ofertas a la CNMC.
    r = parsear(FIXTURE, Consulta(codigo_postal="28001", consumo_anual_luz=2500))
    assert "ENDESA" in r.grandes_ausentes
    assert "cobertura" in r.to_dict()


def test_respuesta_vacia_no_revienta() -> None:
    r = parsear({"resultadoComparador": None}, Consulta(codigo_postal="99999"))
    assert r.ofertas == []
    assert {"ENDESA", "IBERDROLA"} <= set(r.grandes_ausentes)


# Lo que `_oferta` y `_regulada` leen. Las opcionales faltarían en silencio.
CLAVES_OFERTA = {
    *("id", "comercializadora", "oferta", "importePrimerAnio", "importeSegundoAnio"),
    *("penalizacion", "importeEstimadoPenalizacion", "validez", "verde", "tienePrecioUnico"),
    *(
        "serviciosAdicionales",
        "tipoServicioAdicional",
        "tipoElectricidad",
        "tipoGas",
        "tipoRevision",
    ),
}
_LIVE: dict[str, Any] = {
    "codigo_postal": "28001",
    "consumo_anual_luz": 2500,
    "consumo_anual_gas": 6000,
}


@pytest.mark.live
@pytest.mark.parametrize(
    ("campos", "minimo"),
    [
        ({"suministro": "luz"}, 20),
        ({"suministro": "gas"}, 5),
        ({"suministro": "ambas"}, 1),
        (
            {
                "consumo_factura": (47.57, 38.6, 59.57),
                "inicio_factura": "2026-08-23",
                "fin_factura": "2026-09-23",
            },
            20,
        ),
    ],
    ids=["luz", "gas", "ambas", "factura"],
)
def test_live(campos: dict[str, Any], minimo: int) -> None:
    c = Consulta(**(_LIVE | campos))
    payload = _fetch(c, 90)
    r = parsear(payload, c)
    assert len(r.ofertas) >= minimo
    assert r.ofertas[0].importe_primer_anio > 0
    crudas = payload[
        "resultadoComparadorConjuntas" if c.suministro == "ambas" else "resultadoComparador"
    ]
    if c.suministro == "ambas":
        assert r.alternativa_por_separado is not None
        crudas = crudas["ofertasConjuntas"]
    assert set(crudas[0]) >= CLAVES_OFERTA


CONJUNTAS = json.loads(
    (Path(__file__).parent / "fixtures" / "ofertas_conjuntas_28001.json").read_text(
        encoding="utf-8"
    )
)


def test_conjuntas_separa_el_paquete_dual_de_las_ofertas_sueltas() -> None:
    # "ofertas/conjuntas" no devuelve una lista sino un objeto: los paquetes de
    # luz+gas y, aparte, la mejor oferta suelta de cada suministro.
    c = Consulta(
        codigo_postal="28001", consumo_anual_luz=2500, consumo_anual_gas=6000, suministro="ambas"
    )
    r = parsear(CONJUNTAS, c)
    assert len(r.ofertas) == 4
    alt = r.alternativa_por_separado
    assert alt is not None
    assert alt["luz"] is not None and alt["gas"] is not None
    esperado = alt["luz"]["importe_primer_anio"] + alt["gas"]["importe_primer_anio"]
    assert alt["importe_primer_anio"] == pytest.approx(esperado, abs=0.01)


def test_las_consultas_de_un_solo_suministro_no_traen_alternativa() -> None:
    r = parsear(FIXTURE, Consulta(codigo_postal="28001", consumo_anual_luz=2500))
    assert r.alternativa_por_separado is None


def test_modo_factura_manda_el_periodo_y_deja_el_anual_en_orig() -> None:
    # Valores de una captura del comparador en modo "mensual": el consumo pasa a
    # ser el del periodo y el anual se conserva en los campos "Orig".
    c = Consulta(
        codigo_postal="28013",
        consumo_anual_luz=2600,
        # Con los decimales que da el QR: en este modo la API los rechaza, así que
        # tienen que salir enteros y seguir sumando el total.
        consumo_factura=(47.57, 38.6, 59.57),
        inicio_factura="2026-08-23",
        fin_factura="2026-09-23",
    )
    p = _params(c)
    assert c.modo == "factura"
    assert p["factura"] == "true"
    assert (p["consumoAnualE"], p["consumoAnualEOrig"]) == ("146", "2600")
    franjas = [int(p[f"consumo{n}Franja"]) for n in ("Primera", "Segunda", "Tercera")]
    assert franjas == [48, 39, 59]
    assert sum(franjas) == int(p["consumoAnualE"])
    fechas = [
        datetime.fromtimestamp(int(p[k]) / 1000, UTC).date().isoformat()
        for k in ("dateInicio", "dateFin", "fFact")
    ]
    # fFact no se dio: cae en el fin del periodo, como hace el formulario.
    assert fechas == ["2026-08-23", "2026-09-23", "2026-09-23"]


def test_sin_modo_factura_no_se_cuelan_las_fechas() -> None:
    p = _params(Consulta(codigo_postal="28013", consumo_anual_luz=2600))
    assert p["factura"] == "false"
    assert "dateInicio" not in p and "fFact" not in p


def test_el_modo_factura_exige_fechas_y_gas_propio() -> None:
    with pytest.raises(ValueError, match="inicio_factura"):
        Consulta(codigo_postal="28013", consumo_factura=(64, 54, 103))
    with pytest.raises(ValueError, match="consumo_factura_gas"):
        Consulta(
            codigo_postal="28013",
            suministro="ambas",
            consumo_anual_gas=6000,
            consumo_factura=(64, 54, 103),
            inicio_factura="2026-08-23",
            fin_factura="2026-09-23",
        )


def test_el_redondeo_del_periodo_no_da_franjas_negativas() -> None:
    assert _enteros((0.6, 0.6, 0.0)) == (1, 0, 0)
    assert _enteros((47.57, 38.6, 59.57)) == (48, 39, 59)
    assert _enteros((10.0, 20.0, 30.0)) == (10, 20, 30)


@pytest.mark.parametrize(
    ("campos", "motivo"),
    [
        ({"codigo_postal": "2801"}, "cinco dígitos"),
        ({"codigo_postal": "28O13"}, "cinco dígitos"),
        ({"consumo_anual_luz": -1}, "consumo de luz"),
        ({"consumo_anual_luz": float("nan")}, "consumo de luz"),
        ({"consumo_anual_gas": float("inf")}, "consumo de gas"),
        ({"potencia": 0}, "potencia"),
        ({"potencia": 15.1}, "15 kW"),
        ({"suministro": "agua"}, "suministro"),
        ({"permanencia": 3}, "permanencia"),
        ({"consumo_anual_luz": 3000, "franjas": (100, 100, 100)}, "suman 300"),
        ({"franjas": (100, 300, -100)}, "franjas"),
        (
            {"consumo_factura": (1, 1, 1), "inicio_factura": "ayer", "fin_factura": "2026-09-23"},
            "fecha",
        ),
        (
            {
                "consumo_factura": (1, 1, 1),
                "inicio_factura": "2026-09-24",
                "fin_factura": "2026-09-23",
            },
            "antes de empezar",
        ),
    ],
)
def test_consulta_rechaza_datos_imposibles(campos: dict[str, Any], motivo: str) -> None:
    with pytest.raises(ArgumentoInvalido, match=motivo):
        Consulta(**({"codigo_postal": "28013"} | campos))


def test_con_solo_las_franjas_el_total_es_su_suma() -> None:
    c = Consulta(codigo_postal="28013", franjas=(100, 200, 300.5))
    assert _params(c)["consumoAnualE"] == "600.5"


def _respuesta(**cambios: Any) -> dict[str, Any]:
    return {"resultadoComparador": [FIXTURE["resultadoComparador"][0] | cambios]}


@pytest.mark.parametrize(
    "payload",
    [
        [],
        "mantenimiento",
        {"error": "x"},
        {"resultadoComparador": "x"},
        {"resultadoComparador": [None]},
        {"resultadoComparador": [{"oferta": "sin nada más"}]},
        _respuesta(importePrimerAnio=None),
        _respuesta(importePrimerAnio="574,94"),
    ],
)
def test_una_respuesta_con_otra_forma_se_dice(payload: Any) -> None:
    with pytest.raises(RespuestaInesperada):
        parsear(payload, Consulta(codigo_postal="28001"))


def test_un_segundo_anio_nulo_es_sin_dato() -> None:
    r = parsear(_respuesta(importeSegundoAnio=None), Consulta(codigo_postal="28001"))
    assert r.ofertas[0].importe_segundo_anio == 0


@pytest.mark.parametrize(
    ("validez", "solo_nuevos"),
    [(o["validez"], "nuevos clientes" in o["validez"]) for o in FIXTURE["resultadoComparador"]]
    + [
        # Los demás textos vistos en la API el 25-12-2026.
        ("Válida para nuevos clientes que cumplen ciertos requisitos (ver detalle)", True),
        ("Válida para consumidores domésticos y pequeños negocios", False),
        ("Válida sólo para consumidores no domésticos", False),
        ("Oferta válida solo para comercios o negocios", False),
        (
            "Válido para clientes domésticos, pequeños negocios y comunidades de propietarios.",
            False,
        ),
        ("Oferta válida sólo para consumidores con derecho a TUR", False),
        # Inventados: otras formas de decirlo.
        ("Solo clientes nuevos", True),
        ("Válida para nuevas contrataciones", True),
        ("Clientes nuevos y actuales", False),
        ("Solo para nuevos clientes. No válida para actuales clientes", True),
        ("Solo nuevos clientes, no aplicable a clientes existentes", True),
        (None, False),
    ],
)
def test_solo_nuevos_clientes(validez: str | None, solo_nuevos: bool) -> None:
    r = parsear(_respuesta(validez=validez), Consulta(codigo_postal="28001"))
    assert r.ofertas[0].solo_nuevos_clientes is solo_nuevos


def test_se_reconoce_la_tarifa_regulada() -> None:
    r = parsear(FIXTURE, Consulta(codigo_postal="28001", consumo_anual_luz=2500))
    assert [o.regulada for o in r.ofertas if o.regulada] == ["PVPC"]
    dual = parsear(CONJUNTAS, Consulta(codigo_postal="28001", suministro="ambas"))
    assert dual.alternativa_por_separado is not None
    assert dual.alternativa_por_separado["gas"]["regulada"] == "TUR"


def test_el_pvpc_previsto_tambien_es_regulado() -> None:
    # La API devuelve dos: el histórico (PVPC) y el del año que viene (COR), con segundo año.
    r = parsear(_respuesta(tipoElectricidad="COR", tipoRevision=2), Consulta("28001"))
    assert (r.ofertas[0].regulada, r.ofertas[0].revision) == ("PVPC", "trimestral")


def test_punta_en_la_primera_franja_y_valle_en_la_segunda() -> None:
    p = _params(Consulta(codigo_postal="28001", potencia=3.3, potencia_valle=5.5))
    franjas = [p[f"potencia{n}Franja"] for n in ("Primera", "Segunda", "Tercera", "Sexta")]
    assert (p["potencia"], franjas) == ("5.5", ["3.3", "5.5", "5.5", "5.5"])
    with pytest.raises(ArgumentoInvalido, match="valle"):
        Consulta(codigo_postal="28001", potencia=3.3, potencia_valle=16)


@pytest.mark.live
def test_live_la_potencia_de_punta_cambia_el_importe() -> None:
    def pvpc(punta: float) -> float:
        c = Consulta("28001", consumo_anual_luz=2500, potencia=punta, potencia_valle=5.5)
        return next(o.importe_primer_anio for o in comparar(c).ofertas if o.regulada)

    assert pvpc(3.3) < pvpc(5.5) - 10


def test_una_oferta_fija_de_la_comercializadora_de_referencia_no_es_regulada() -> None:
    nombre = {"comercializadora": "X Comercializadora de Referencia"}
    c = Consulta(codigo_postal="28001")
    assert parsear(_respuesta(tipoElectricidad="TE", **nombre), c).ofertas[0].regulada is None
    assert parsear(_respuesta(tipoElectricidad=None, **nombre), c).ofertas[0].regulada == "PVPC"


def test_sin_una_de_las_dos_sueltas_no_hay_alternativa() -> None:
    cojo = {
        "resultadoComparadorConjuntas": CONJUNTAS["resultadoComparadorConjuntas"] | {"gas": None}
    }
    r = parsear(cojo, Consulta(codigo_postal="28001", suministro="ambas"))
    assert r.alternativa_por_separado is None
    assert len(r.ofertas) == 4


def test_los_grandes_se_buscan_como_palabra_en_cada_nombre() -> None:
    r = parsear(_respuesta(comercializadora="Galpón Energía"), Consulta(codigo_postal="28001"))
    assert "GALP" in r.grandes_ausentes
    r = parsear(_respuesta(comercializadora="Galp Energia España"), Consulta(codigo_postal="28001"))
    assert "GALP" not in r.grandes_ausentes
    assert "EDP" not in r.grandes_ausentes


def _con_red(monkeypatch: pytest.MonkeyPatch, efecto: Any) -> list[Any]:
    peticiones = []

    def urlopen(req: Any, timeout: float) -> Any:
        peticiones.append(req)
        if isinstance(efecto, Exception):
            raise efecto
        return io.BytesIO(efecto)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    return peticiones


def test_un_400_lleva_el_motivo_de_la_cnmc(monkeypatch: pytest.MonkeyPatch) -> None:
    cuerpo = io.BytesIO(b'{"message": "potencia no permitida"}')
    error = urllib.error.HTTPError("https://x", 400, "Bad Request", Message(), cuerpo)
    _con_red(monkeypatch, error)
    with pytest.raises(ErrorCNMC, match=r"HTTP 400.*potencia no permitida"):
        comparar(Consulta(codigo_postal="28001"))


@pytest.mark.parametrize("fallo", [urllib.error.URLError("sin red"), TimeoutError("tarde")])
def test_los_fallos_de_red_son_errorcnmc(monkeypatch: pytest.MonkeyPatch, fallo: Any) -> None:
    _con_red(monkeypatch, fallo)
    with pytest.raises(ErrorCNMC):
        comparar(Consulta(codigo_postal="28001"))


def test_una_conexion_cortada_se_reintenta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda s: None)
    peticiones = _con_red(monkeypatch, urllib.error.URLError(ConnectionResetError("cortada")))
    with pytest.raises(ErrorCNMC, match="cortada"):
        comparar(Consulta(codigo_postal="28001"))
    assert len(peticiones) == 3


def test_los_reintentos_no_pasan_del_limite_de_tiempo(monkeypatch: pytest.MonkeyPatch) -> None:
    reloj = [0.0]
    limites = []

    def urlopen(req: Any, timeout: float) -> Any:
        limites.append(timeout)
        reloj[0] += 5
        raise urllib.error.URLError(ConnectionResetError("cortada"))

    monkeypatch.setattr("time.monotonic", lambda: reloj[0])
    monkeypatch.setattr("time.sleep", lambda s: reloj.__setitem__(0, reloj[0] + s))
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    with pytest.raises(ErrorCNMC, match="cortada"):
        comparar(Consulta(codigo_postal="28001"), timeout=12)
    assert limites == [12, 5]


def test_html_en_vez_de_json_y_user_agent_con_la_version(monkeypatch: pytest.MonkeyPatch) -> None:
    peticiones = _con_red(monkeypatch, b"<html>mantenimiento</html>")
    with pytest.raises(RespuestaInesperada, match="mantenimiento"):
        comparar(Consulta(codigo_postal="28001"))
    assert peticiones[0].get_header("User-agent") == f"comparador-luz-gas/{version_paquete()}"
