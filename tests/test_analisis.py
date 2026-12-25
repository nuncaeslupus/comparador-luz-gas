import itertools
import math
import random

import pytest

from comparador_luz_gas.analisis import coste, interpretar
from comparador_luz_gas.cnmc import ArgumentoInvalido, Consulta, Oferta, Resultado


def _o(com: str, primer: float, segundo: float, **kw: object) -> Oferta:
    campos: dict[str, object] = {
        "comercializadora": com,
        "oferta": f"tarifa de {com}",
        "importe_primer_anio": primer,
        "importe_segundo_anio": segundo,
        "permanencia": False,
        "servicios_adicionales": False,
        "verde": False,
        "validez": None,
        "precio_unico": True,
        "id_oferta": 1,
    }
    return Oferta(**(campos | kw))  # type: ignore[arg-type]


def _resultado(*ofertas: Oferta) -> Resultado:
    return Resultado(consulta={}, ofertas=list(ofertas))


def test_el_descuento_de_bienvenida_no_gana_a_largo_plazo() -> None:
    barata_un_anio = _o("Gancho", 100, 300, solo_nuevos_clientes=True)
    r = _resultado(barata_un_anio, _o("Sosa", 200, 200))
    a = interpretar(r, anios=3)

    assert coste(barata_un_anio, 3) == 700
    assert a["mejor_a_largo_plazo"]["comercializadora"] == "Sosa"
    assert any("Gancho" in x for x in a["avisos"])


def test_la_rotacion_gasta_una_comercializadora_por_anio() -> None:
    # Dos ofertas de la misma comercializadora no dan dos años de cliente nuevo.
    r = _resultado(
        _o("A", 100, 500, solo_nuevos_clientes=True),
        _o("A", 110, 500, solo_nuevos_clientes=True),
        _o("B", 120, 500, solo_nuevos_clientes=True),
        _o("Sosa", 300, 300),
    )
    rot = interpretar(r, anios=3)["rotar_nuevo_cliente"]

    assert [c["comercializadora"] for c in rot["cambios"]] == ["A", "B"]
    assert rot["anios_cubiertos"] == 2
    # El tercer año ya no queda nadie a quien estrenar: se paga a precio estable.
    assert rot["coste_total"] == 100 + 120 + 300
    assert rot["ahorro_frente_a_quedarse"] == 900 - 520


def test_el_pvpc_no_entra_en_la_proyeccion() -> None:
    # La CNMC le pone importe del segundo año a cero; proyectarlo daría 0 €.
    a = interpretar(_resultado(_o("PVPC", 50, 0, regulada="PVPC"), _o("Sosa", 200, 200)), anios=3)

    assert a["mejor_a_largo_plazo"]["comercializadora"] == "Sosa"
    assert any("más barato" in x for x in a["avisos"])


def test_en_modo_factura_no_se_proyecta_nada() -> None:
    c = Consulta(
        codigo_postal="28013",
        consumo_anual_luz=2200,
        consumo_factura=(48.0, 39.0, 59.0),
        inicio_factura="2026-08-23",
        fin_factura="2026-09-23",
    )
    a = interpretar(Resultado(consulta={}, ofertas=[_o("Sosa", 200, 200)], modo=c.modo))

    assert "no aplica" in a["nota"]
    assert "mejor_a_largo_plazo" not in a


def test_se_separan_precio_unico_y_discriminacion_horaria() -> None:
    plana = _o("Plana", 300, 300, precio_unico=True)
    r = _resultado(plana, _o("Tramos", 250, 250, precio_unico=False))
    op = interpretar(r, anios=3)["opciones"]

    assert op["todas_las_horas_igual"]["mejor"]["comercializadora"] == "Plana"
    assert op["con_discriminacion_horaria"]["mejor"]["comercializadora"] == "Tramos"
    # Con este reparto gana la horaria, y la pregunta lo dice con la diferencia.
    assert "150.00 €" in interpretar(r, anios=3)["pregunta"]


def test_si_la_mejor_es_de_nuevo_cliente_se_da_una_alternativa() -> None:
    r = _resultado(
        _o("Gancho", 100, 100, precio_unico=True, solo_nuevos_clientes=True),
        _o("Abierta", 200, 200, precio_unico=True),
    )
    a = interpretar(r, anios=3)
    op = a["opciones"]["todas_las_horas_igual"]

    assert op["mejor"]["comercializadora"] == "Gancho"
    assert op["sin_restriccion_de_nuevo_cliente"]["comercializadora"] == "Abierta"
    assert any("ya eres cliente de Gancho" in x for x in a["avisos"])


def test_sin_restriccion_es_none_cuando_la_mejor_ya_es_para_todos() -> None:
    r = _resultado(_o("Abierta", 100, 100, precio_unico=True))
    assert (
        interpretar(r, anios=3)["opciones"]["todas_las_horas_igual"][
            "sin_restriccion_de_nuevo_cliente"
        ]
        is None
    )


def test_se_rota_solo_los_anios_en_que_sale_a_cuenta() -> None:
    # El caso de la issue #76: la mejor no está marcada como «nuevos clientes».
    r = _resultado(
        _o("A", 500, 900, solo_nuevos_clientes=True),
        _o("B", 700, 950, solo_nuevos_clientes=True),
        _o("C", 900, 990, solo_nuevos_clientes=True),
        _o("D", 560, 560),
        _o("E", 300, 800),
    )
    rot = interpretar(r, anios=3)["rotar_nuevo_cliente"]
    assert rot["coste_total"] == 300 + 500 + 560
    assert rot["ahorro_frente_a_quedarse"] == 1680 - 1360
    assert [c["comercializadora"] for c in rot["cambios"]] == ["E", "A"]
    assert rot["despues"] == {"comercializadora": "D", "oferta": "tarifa de D", "anios": 1}


def test_si_rotar_no_gana_se_dice_y_no_hay_ahorro_negativo() -> None:
    r = _resultado(_o("A", 500, 900, solo_nuevos_clientes=True), _o("Sosa", 200, 200))
    rot = interpretar(r, anios=3)["rotar_nuevo_cliente"]
    assert rot["conviene"] is False
    assert rot["cambios"] == []
    assert rot["ahorro_frente_a_quedarse"] == 0
    assert "no sale más barato" in rot["nota"]


def test_la_rotacion_es_la_optima_frente_a_fuerza_bruta() -> None:
    rnd = random.Random(76)
    for _ in range(60):
        ofertas = [
            _o(rnd.choice("ABCD"), rnd.randint(100, 900), rnd.randint(100, 900))
            for _ in range(rnd.randint(1, 5))
        ]
        anios = rnd.randint(1, 4)
        # Cada año se tiene una oferta; repetirla el año siguiente cuesta el precio
        # estable, y a una comercializadora solo se entra una vez.
        mejor = math.inf
        for plan in itertools.product(range(len(ofertas)), repeat=anios):
            tramos = [i for i, _ in itertools.groupby(plan)]
            entradas = [ofertas[i].comercializadora for i in tramos]
            if len(set(entradas)) < len(entradas):
                continue
            total = sum(ofertas[i].importe_primer_anio for i in tramos)
            total += sum(
                ofertas[b].importe_segundo_anio for a, b in itertools.pairwise(plan) if a == b
            )
            mejor = min(mejor, total)
        assert interpretar(_resultado(*ofertas), anios)["rotar_nuevo_cliente"][
            "coste_total"
        ] == pytest.approx(mejor)


def test_la_permanencia_de_una_oferta_de_paso_se_avisa() -> None:
    r = _resultado(
        _o("A", 100, 500, permanencia=True, penalizacion_estimada=30.0), _o("Sosa", 300, 300)
    )
    rot = interpretar(r, anios=2)["rotar_nuevo_cliente"]
    assert rot["cambios"][0]["penalizacion_estimada"] == 30.0
    assert "A «tarifa de A» (hasta 30.00 €)" in rot["nota"]


def test_en_gas_no_se_habla_de_horas_y_la_tur_se_nombra() -> None:
    r = Resultado(
        consulta={"suministro": "gas"},
        ofertas=[
            _o("Comercializadora de último recurso", 400, 400, regulada="TUR", precio_unico=False),
            _o("Gasista", 450, 450, precio_unico=False, permanencia=True),
        ],
    )
    a = interpretar(r, anios=3)
    assert a["mejor_a_largo_plazo"]["comercializadora"] == "Gasista"
    assert a["tarifa_regulada"]["tipo"] == "TUR"
    assert any("La TUR" in x and "50.00 € más barata" in x for x in a["avisos"])
    assert not any("PVPC" in x or "llano" in x for x in a["avisos"])
    assert any(x.startswith("1 de 2 ofertas") for x in a["avisos"])
    assert "sin contar la tarifa regulada" in a["resumen"]
    assert a["opciones"] == {"todas_las_horas_igual": None, "con_discriminacion_horaria": None}


def test_un_horizonte_de_cero_anios_se_rechaza() -> None:
    with pytest.raises(ArgumentoInvalido, match="anios"):
        interpretar(_resultado(_o("Sosa", 200, 200)), anios=0)
