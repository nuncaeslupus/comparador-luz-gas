"""Demo-only wrapper: runs the real CLI, but answers from a recorded CNMC snapshot.

The CNMC API is not reachable from CI, so `make demo` replaces the single network
call (`cli.comparar`) with the response recorded in tests/fixtures. Everything after
that (parsing, sorting, coverage warning, text table) is the real package code.
"""

import json
import sys
from pathlib import Path

from comparador_luz_gas import cli
from comparador_luz_gas.cnmc import Consulta, Resultado, parsear

SNAPSHOT = json.loads(
    (Path(__file__).parent.parent / "tests/fixtures/ofertas_luz_28001.json").read_text(
        encoding="utf-8"
    )
)


def _recorded(c: Consulta, timeout: float = 90.0) -> Resultado:
    return parsear(SNAPSHOT, c)


cli.comparar = _recorded
sys.exit(cli.main())
