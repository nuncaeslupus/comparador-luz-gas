"""Prepara demo/build/ para el vídeo: ejecuta el CLI real (demo/offline.py, sin red)
y convierte su salida JSON en las tarjetas HTML y el JSON de consulta que usa el guion."""

import html
import json
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).parent
BUILD = AQUI / "build"
BUILD.mkdir(exist_ok=True)

salida = subprocess.run(
    [sys.executable, str(AQUI / "offline.py"), "--cp", "28001", "--consumo", "2500", "--top", "12"],
    check=True,
    capture_output=True,
    text=True,
    cwd=AQUI,
).stdout
d = json.loads(salida)
ofertas = d["ofertas"]
q = d["consulta"]
a = d["analisis"]


def eur(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def nombre(o: dict) -> str:
    return html.escape(o["oferta"].split(" 22/09")[0])


def com(o: dict) -> str:
    return html.escape(o["comercializadora"])


CSS = (
    "font-family:Inter,sans-serif;color:#111;background:#fff;width:100%;height:100%;padding:18px 22px;"
    "box-sizing:border-box;display:flex;flex-direction:column;justify-content:center"
)

# 1. Tabla del chat: las cinco más baratas, tal cual las ordena la herramienta.
filas = ""
for i, o in enumerate(ofertas[:5]):
    fondo = "background:#fff6c2;" if i == 0 else ""
    filas += (
        f'<tr style="{fondo}border-bottom:1px solid #e6e6e6"><td style="padding:5px 8px;font-weight:800;color:#b58900">{i + 1}</td>'
        f'<td style="padding:5px 8px"><b>{nombre(o)}</b><br><span style="color:#666;font-size:14px">{com(o)}</span></td>'
        f'<td style="padding:5px 8px;text-align:right;font-weight:800;font-family:DejaVu Sans Mono,monospace">{eur(o["importe_primer_anio"])}</td></tr>'
    )
(BUILD / "top5.html").write_text(
    f'<div style="{CSS}">'
    f'<table style="border-collapse:collapse;font-size:19px;width:100%">{filas}</table></div>',
    encoding="utf-8",
)

# 2. Datos para las barras (el guion los copia de aquí): ver demo/build/barras.json
pvpc = next(o for o in ofertas if o["oferta"].startswith("PVPC"))
mejor = ofertas[0]
(BUILD / "barras.json").write_text(
    json.dumps(
        {
            "mejor": mejor["importe_primer_anio"],
            "pvpc": pvpc["importe_primer_anio"],
            "ahorro": round(pvpc["importe_primer_anio"] - mejor["importe_primer_anio"], 2),
            "ofertas": [(o["oferta"], o["importe_primer_anio"]) for o in ofertas[:6]],
        },
        ensure_ascii=False,
        indent=1,
    ),
    encoding="utf-8",
)

# 3. La consulta (lo que el agente le pasa a la herramienta) para el panel de código.
(BUILD / "consulta.json").write_text(
    json.dumps({"consulta": q}, ensure_ascii=False, indent=2), encoding="utf-8"
)

# 4. Análisis a 3 años.
rk = a["ranking_a_largo_plazo"][:3]
filas = ""
for i, o in enumerate(rk):
    fondo = "background:#e3f9ea;" if i == 0 else ""
    filas += (
        f'<div style="{fondo}padding:10px 14px;border-radius:10px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center">'
        f'<div><b style="font-size:21px">{nombre(o)}</b><br><span style="color:#666;font-size:15px">{eur(o["primer_anio"])} el 1.er año, {eur(o["siguientes"])} después</span></div>'
        f'<div style="font-family:DejaVu Sans Mono,monospace;font-weight:800;font-size:22px">{eur(o["coste_total"])}</div></div>'
    )
(BUILD / "analisis.html").write_text(
    f'<div style="{CSS}"><div style="font-size:24px;font-weight:800;margin-bottom:4px">Análisis a {a["horizonte_anios"]} años</div>'
    f'<div style="font-size:15px;color:#666;margin-bottom:12px">no solo el primer año: el precio después también cuenta</div>{filas}</div>',
    encoding="utf-8",
)


def tarjeta(titulo: str, grande: str, texto: str, color: str) -> str:
    return (
        f'<div style="{CSS};padding:30px 40px;text-align:left">'
        f'<div style="font-size:26px;font-weight:700;color:{color}">{titulo}</div>'
        f'<div style="font-size:64px;font-weight:800;margin:10px 0;line-height:1.05">{grande}</div>'
        f'<div style="font-size:23px;color:#444;line-height:1.35">{texto}</div></div>'
    )


# 5. Lo que tiene en cuenta.
punta, llano, valle = q["reparto_franjas"]
(BUILD / "potencia.html").write_text(
    tarjeta(
        "Potencia y horarios",
        f"{str(q['potencia']).replace('.', ',')} kW",
        f"Reparto del consumo: punta {punta:.0f}, llano {llano:.0f}, valle {valle:.0f} kWh. "
        "Las tarifas con horarios se valoran con tu reparto.",
        "#b58900",
    ),
    encoding="utf-8",
)
nuevos = sum(o["solo_nuevos_clientes"] for o in ofertas)
perm = sum(o["permanencia"] for o in ofertas)
(BUILD / "condiciones.html").write_text(
    tarjeta(
        "Letra pequeña",
        f"{nuevos} de {len(ofertas)}",
        f"solo para nuevos clientes; {perm} con permanencia. El análisis avisa si la mejor no la puedes contratar.",
        "#1b9e5a",
    ),
    encoding="utf-8",
)
(BUILD / "cobertura.html").write_text(
    tarjeta(
        "Qué falta en la CNMC",
        f"{len(d['cobertura']['grandes_ausentes'])} grandes",
        "ausentes: "
        + ", ".join(x.title() for x in d["cobertura"]["grandes_ausentes"][:5])
        + "... La herramienta lo dice, no lo esconde.",
        "#c0392b",
    ),
    encoding="utf-8",
)
print("demo/build listo")

# Guardia: el guion (storyboard.json) copia estas cifras; si cambia la captura, que falle aquí.
guion = json.loads((AQUI / "storyboard.json").read_text(encoding="utf-8"))
barras = next(s for s in guion["scenes"] if s["type"] == "bars")
esperado = [round(o["importe_primer_anio"], 2) for o in ofertas[:5]]
assert [i["value"] for i in barras["items"]] == esperado, (
    esperado,
    "actualiza demo/storyboard.json",
)
assert barras["big"]["to"] == round(pvpc["importe_primer_anio"] - mejor["importe_primer_anio"], 2)
