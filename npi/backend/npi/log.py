"""Inhaltsfreies Logging: JSON-Zeilen auf stderr, nur erlaubte Felder.

Prompts, Plantexte, Modellausgaben und Schlüssel erscheinen nie (C9, F6).
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any, TextIO

ERLAUBT = frozenset(
    {
        "ereignis", "befehl", "weiche", "modell", "backend", "dauer_ms", "anzahl", "faelle",
        "status", "exit_code", "runde", "set", "teil", "hash", "fehler", "stufe", "system",
        "kandidat", "aufrufe", "http_status", "endpunkt", "lauf_id",
    }
)  # fmt: skip

_ziel: TextIO | None = None
verworfen: dict[str, int] = {}


def setze_ziel(ziel: TextIO | None) -> None:
    global _ziel  # noqa: PLW0603 - bewusst modulweites Ziel
    _ziel = ziel


def ereignis(name: str, **felder: Any) -> None:
    zeile: dict[str, Any] = {"zeit": round(time.time(), 3), "ereignis": name}
    for k, v in felder.items():
        if k in ERLAUBT and isinstance(v, str | int | float | bool | type(None)):
            zeile[k] = v
        else:
            verworfen[k] = verworfen.get(k, 0) + 1
    ziel = _ziel if _ziel is not None else sys.stderr
    ziel.write(json.dumps(zeile, ensure_ascii=False) + "\n")
