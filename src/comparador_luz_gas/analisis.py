"""Lectura a largo plazo de un `Resultado`: qué sale a cuenta más allá del primer año.

El comparador ordena por `importe_primer_anio`, y ese puesto lo gana casi
siempre una oferta de bienvenida: un descuento que solo se cobra una vez. Aquí
se calcula el coste a varios años y se comparan las dos estrategias que tienen
sentido — quedarse con la misma oferta, o cambiar de compañía cada año.

Son cuentas sobre los números que ya da la CNMC. No hay modelo de precios ni
predicción: lo que el catálogo no trae, aquí no se inventa. En concreto **el
catálogo no lleva fechas**, así que no se puede decir en qué mes del año
conviene cambiar; lo único que fija un momento es tu propia permanencia.
"""

from __future__ import annotations

from typing import Any

from .cnmc import ArgumentoInvalido, Oferta, Resultado

_SIN_DATOS = "Sin ofertas con coste a partir del segundo año: no hay nada que proyectar."


def coste(o: Oferta, anios: int) -> float:
    """Lo que cuesta esa oferta en `anios` años. El descuento de bienvenida va una sola vez."""
    return o.importe_primer_anio + (anios - 1) * o.importe_segundo_anio


def _rotacion(ofertas: list[Oferta], anios: int) -> tuple[list[Oferta], Oferta]:
    """El plan más barato: (ofertas de un solo año, oferta en la que quedarse el resto).

    Cualquier oferta se puede contratar siendo cliente nuevo, pero de cada
    comercializadora solo se es cliente nuevo una vez. Por eso se rota por los
    mejores primeros años, uno por comercializadora, y se acaba en una oferta que
    se mantiene los años que queden. Se prueban todas las ofertas finales con
    todos los números de cambios; si rotar no gana, el plan es no rotar.
    """
    mejor: dict[str, Oferta] = {}
    for o in ofertas:
        m = mejor.get(o.comercializadora)
        if m is None or o.importe_primer_anio < m.importe_primer_anio:
            mejor[o.comercializadora] = o
    baratas = sorted(mejor.values(), key=lambda o: o.importe_primer_anio)

    final = min(ofertas, key=lambda o: coste(o, anios))
    plan, total = 0, coste(final, anios)
    # A igual coste se prefiere acabar en la que sale más barata los años siguientes.
    for candidata in sorted(ofertas, key=lambda o: o.importe_segundo_anio):
        acumulado = 0.0
        otras = [o for o in baratas if o.comercializadora != candidata.comercializadora]
        for n, o in enumerate(otras[: anios - 1], start=1):
            acumulado += o.importe_primer_anio
            # Menos de un céntimo no justifica un cambio más.
            if acumulado + coste(candidata, anios - n) < total - 0.01:
                plan, final = n, candidata
                total = acumulado + coste(candidata, anios - n)
    otras = [o for o in baratas if o.comercializadora != final.comercializadora]
    return otras[:plan], final


def _rotar(fijas: list[Oferta], quedarse: Oferta, anios: int) -> dict[str, Any]:
    rota, final = _rotacion(fijas, anios)
    quedan = anios - len(rota)
    total = sum(o.importe_primer_anio for o in rota) + coste(final, quedan)
    ahorro = round(coste(quedarse, anios) - total, 2)
    con_permanencia = [o for o in rota if o.permanencia]
    nota = (
        f"Cambiar de compañía {len(rota)} {'vez' if len(rota) == 1 else 'veces'} ahorra "
        f"{ahorro:.2f} € en {anios} años frente a quedarse en la mejor. Son los precios de hoy: "
        "nadie garantiza que esas ofertas sigan el año que viene."
        if rota
        else "Con estas ofertas, cambiar de compañía cada año no sale más barato que quedarse."
    )
    if con_permanencia:
        nota += " Con permanencia, que hay que cumplir antes de irse: " + ", ".join(
            f"{o.comercializadora} «{o.oferta}»"
            + (f" (hasta {o.penalizacion_estimada:.2f} €)" if o.penalizacion_estimada else "")
            for o in con_permanencia
        )
        nota += ". Esa penalización no está sumada."
    return {
        "conviene": bool(rota),
        "coste_total": round(total, 2),
        "ahorro_frente_a_quedarse": ahorro,
        "anios_cubiertos": len(rota),
        "cambios": [
            {
                "comercializadora": o.comercializadora,
                "oferta": o.oferta,
                "primer_anio": o.importe_primer_anio,
                "permanencia": o.permanencia,
                "penalizacion_estimada": o.penalizacion_estimada,
            }
            for o in rota
        ],
        "despues": {
            "comercializadora": final.comercializadora,
            "oferta": final.oferta,
            "anios": quedan,
        },
        "nota": nota,
    }


def _resumen(o: Oferta, anios: int) -> dict[str, Any]:
    return {
        "comercializadora": o.comercializadora,
        "oferta": o.oferta,
        "primer_anio": o.importe_primer_anio,
        "siguientes": o.importe_segundo_anio,
        "coste_total": round(coste(o, anios), 2),
        "permanencia": o.permanencia,
        "penalizacion_estimada": o.penalizacion_estimada,
        "solo_nuevos_clientes": o.solo_nuevos_clientes,
        "precio_unico": o.precio_unico,
    }


def _opcion(pool: list[Oferta], anios: int) -> dict[str, Any] | None:
    """La mejor de ese grupo y, si es de nuevo cliente, la mejor que no lo es.

    «Solo nuevos clientes» quiere decir que no la puedes contratar si ya eres
    cliente de esa comercializadora, así que quien vuelva a una que ya tuvo
    necesita la segunda.
    """
    if not pool:
        return None
    mejor = min(pool, key=lambda o: coste(o, anios))
    libres = [o for o in pool if not o.solo_nuevos_clientes]
    alt = min(libres, key=lambda o: coste(o, anios)) if libres else None
    return {
        "mejor": _resumen(mejor, anios),
        "sin_restriccion_de_nuevo_cliente": (
            _resumen(alt, anios) if alt is not None and alt is not mejor else None
        ),
    }


def interpretar(r: Resultado, anios: int = 3) -> dict[str, Any]:
    """Valoración textual y numérica del resultado, sin LLM y sin datos de fuera."""
    if anios < 1:
        raise ArgumentoInvalido("anios tiene que ser 1 o más")
    if r.modo == "factura":
        return {
            "nota": "En modo factura los importes son de un periodo, no de un año: "
            "la proyección a varios años no aplica. Repite la consulta en modo anual."
        }
    solo_gas = r.consulta.get("suministro") == "gas"
    fijas = [o for o in r.ofertas if o.importe_segundo_anio > 0 and not o.regulada]
    if not fijas:
        return {"nota": _SIN_DATOS}

    largo = sorted(fijas, key=lambda o: coste(o, anios))
    quedarse = largo[0]
    primer = min(fijas, key=lambda o: o.importe_primer_anio)
    regulada = min(
        (o for o in r.ofertas if o.regulada), key=lambda o: o.importe_primer_anio, default=None
    )

    # La pregunta que decide la mitad del resultado: precio plano o por tramos.
    # El gas no tiene franjas horarias, así que ahí no hay pregunta.
    plana = None if solo_gas else _opcion([o for o in fijas if o.precio_unico], anios)
    horaria = None if solo_gas else _opcion([o for o in fijas if not o.precio_unico], anios)
    pregunta = (
        "En gas no hay precios por horas: no hay nada que elegir entre precio plano y tramos."
        if solo_gas
        else _pregunta(plana, horaria)
    )

    avisos = []
    if quedarse.solo_nuevos_clientes:
        libre = next((o for o in largo if not o.solo_nuevos_clientes), None)
        avisos.append(
            f"La mejor a {anios} años es solo para nuevos clientes: no la puedes contratar si "
            f"ya eres cliente de {quedarse.comercializadora}."
            + (
                f" Sin esa restricción lo mejor es {libre.comercializadora} «{libre.oferta}», "
                f"{coste(libre, anios) - coste(quedarse, anios):.2f} € más a {anios} años."
                if libre
                else ""
            )
        )
    if primer.importe_primer_anio < quedarse.importe_primer_anio:
        avisos.append(
            f"La más barata a un año ({primer.comercializadora}, {primer.oferta}) cuesta "
            f"{primer.importe_primer_anio:.2f} € el primero y {primer.importe_segundo_anio:.2f} € "
            f"después: a {anios} años son {coste(primer, anios):.2f} €, "
            f"{coste(primer, anios) - coste(quedarse, anios):.2f} € más que quedarse con la mejor."
        )
    if not solo_gas:
        avisos.append(
            "Las ofertas con discriminación horaria están valoradas con TU reparto "
            "punta/llano/valle actual. Si piensas mover consumo al valle, vuelve a consultar con "
            "el reparto que esperas tener: es lo único que cambia su posición."
        )
    if quedarse.permanencia:
        avisos.append(
            f"La mejor a {anios} años tiene permanencia"
            + (
                f"; salirse antes cuesta unos {quedarse.penalizacion_estimada:.2f} €."
                if quedarse.penalizacion_estimada
                else "."
            )
        )
    if quedarse.servicios_adicionales:
        avisos.append(
            "La mejor a largo plazo incluye servicios adicionales"
            + (f" ({quedarse.detalle_servicios})" if quedarse.detalle_servicios else "")
            + "; comprueba si los usas."
        )
    if regulada:
        dif = regulada.importe_primer_anio - quedarse.importe_segundo_anio
        nombre, o = ("La TUR", "a") if regulada.regulada == "TUR" else ("El PVPC", "o")
        avisos.append(
            f"{nombre} (tarifa regulada) sale {abs(dif):.2f} € "
            f"{'más car' if dif > 0 else 'más barat'}{o} al año que la mejor fija "
            f"({regulada.importe_primer_anio:.2f} € frente a "
            f"{quedarse.importe_segundo_anio:.2f} €), pero su precio cambia: ese número es una "
            f"estimación con precios pasados, de hoy o previstos, no un precio garantizado."
        )
    con_perm = [o for o in r.ofertas if o.permanencia]
    if con_perm:
        penas = [o.penalizacion_estimada for o in con_perm if o.penalizacion_estimada]
        avisos.append(
            f"{len(con_perm)} de {len(r.ofertas)} ofertas tienen permanencia"
            + (f" (penalización de {min(penas):.2f} a {max(penas):.2f} €)." if penas else ".")
        )
    avisos.append(
        "No se puede decir en qué mes conviene cambiar: el catálogo de la CNMC no lleva "
        "fechas de alta ni de caducidad de las ofertas, solo el tipo de cliente que admiten, "
        "y la CNMC no publica el histórico. El momento lo marca tu permanencia, no el mercado."
    )

    return {
        "horizonte_anios": anios,
        "pregunta": pregunta,
        "opciones": {"todas_las_horas_igual": plana, "con_discriminacion_horaria": horaria},
        "mejor_a_largo_plazo": _resumen(quedarse, anios),
        "ranking_a_largo_plazo": [_resumen(o, anios) for o in largo[:5]],
        "tarifa_regulada": (
            {
                "tipo": regulada.regulada,
                "oferta": regulada.oferta,
                "importe_anual": regulada.importe_primer_anio,
            }
            if regulada
            else None
        ),
        "rotar_nuevo_cliente": _rotar(fijas, quedarse, anios),
        "avisos": avisos,
        "resumen": (
            f"A {anios} años, lo más barato "
            f"{'sin contar la tarifa regulada ' if regulada else ''}es "
            f"{quedarse.comercializadora} «{quedarse.oferta}»: "
            f"{coste(quedarse, anios):.2f} € ({quedarse.importe_segundo_anio:.2f} €/año en "
            f"régimen). {pregunta}"
        ),
    }


def _pregunta(plana: dict[str, Any] | None, horaria: dict[str, Any] | None) -> str:
    """Lo que hay que preguntarle al usuario, ya con la diferencia calculada."""
    if not (plana and horaria):
        return "Solo hay ofertas de un tipo: no hay nada que elegir entre precio plano y tramos."
    a, b = plana["mejor"], horaria["mejor"]
    dif = b["coste_total"] - a["coste_total"]
    gana, pierde = (a, b) if dif > 0 else (b, a)
    tipo = "el precio igual a todas horas" if dif > 0 else "la discriminación horaria"
    return (
        f"¿Prefieres pagar lo mismo a cualquier hora o puedes concentrar el consumo en las horas "
        f"baratas? Con tu reparto actual gana {tipo} por {abs(dif):.2f} €: "
        f"{gana['comercializadora']} «{gana['oferta']}» {gana['coste_total']:.2f} € frente a "
        f"{pierde['comercializadora']} «{pierde['oferta']}» {pierde['coste_total']:.2f} €."
    )
