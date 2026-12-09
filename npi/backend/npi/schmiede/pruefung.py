"""Schritt 4 „Prüfung“: die besten drei Varianten auf dem Prüfteil (val) über die Leiter.

In Phase 1 ist der test-Split des Goldsets für den Thesen-Lauf versiegelt (F1 Regel 4);
die Schmiede prüft daher auf einem festen, nie optimierten Teil von dev (ADR 0003, A-4).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from npi import log
from npi.berichte import top_fehler
from npi.dateien import lies_jsonl, schreibe_atomar
from npi.fehler import AufrufFehler
from npi.gold import GoldSet
from npi.llm import Client
from npi.modelle import Register
from npi.schmiede import Werkstatt, teile_dev
from npi.weiche import bewerte

TOP = 3


def beste_kandidaten(werkstatt: Werkstatt, n: int = TOP) -> list[str]:
    """Rangfolge nach der letzten Front der Optimierung, sonst nach train-Werten."""
    runden = list(lies_jsonl(werkstatt.kandidaten / "runden.jsonl"))
    if runden:
        return list(runden[-1]["front"])[:n]
    werte = list(lies_jsonl(werkstatt.kandidaten / "bewertungen.jsonl"))
    if not werte:
        if (werkstatt.kandidaten / "v0.toml").exists():
            return ["v0"]
        raise AufrufFehler("keine Kandidaten; erst entwerfen und optimieren")
    werte.sort(key=lambda z: (-z["werte"]["genauigkeit"], z["werte"]["nll"]))
    return list(dict.fromkeys(z["kandidat"] for z in werte))[:n]


async def pruefe(
    client: Client,
    werkstatt: Werkstatt,
    goldset: GoldSet,
    register: Register,
    modelle: Sequence[str],
    *,
    seed: int = 42,
) -> dict[str, Any]:
    _, val = teile_dev(goldset.dev_faelle(), seed)
    if not val:
        raise AufrufFehler("Prüfteil (val) ist leer")
    reihe = sorted((register.modell(m) for m in modelle), key=lambda m: (m.rang, m.groesse_gb))
    ergebnis: dict[str, Any] = {
        "seed": seed,
        "val_faelle": [str(f["id"]) for f in val],
        "kandidaten": {},
    }
    empfehlung: tuple[int, float, float, str, str] | None = None
    for cid in beste_kandidaten(werkstatt):
        w = werkstatt.kandidat(cid)
        je_modell: dict[str, Any] = {}
        for m in reihe:
            b = await bewerte(client, w, m.id, val, backend=m.backend)
            je_modell[m.id] = {
                "backend": b.backend, "werte": b.werte, "bestanden": b.bestanden,
                "abnahme": {k: list(v) for k, v in b.abnahme.items()},
                "top_fehler": top_fehler(b),
            }  # fmt: skip
            if b.bestanden:
                schluessel = (
                    m.rang,
                    -float(b.werte["genauigkeit"] or 0),
                    float(b.werte["nll"] or 0),
                    cid,
                    m.id,
                )
                if empfehlung is None or schluessel < empfehlung:
                    empfehlung = schluessel
                break  # kleinste bestehende Stufe gefunden
        ergebnis["kandidaten"][cid] = {"prompt_hash": w.prompt_hash, "modelle": je_modell}
    ergebnis["empfehlung"] = (
        {"kandidat": empfehlung[3], "modell": empfehlung[4]} if empfehlung else None
    )
    schreibe_atomar(
        werkstatt.ordner / "pruefung.json",
        json.dumps(ergebnis, ensure_ascii=False, indent=2, sort_keys=True),
    )
    log.ereignis(
        "schmiede_pruefung",
        weiche=werkstatt.id,
        status=empfehlung is not None,
        anzahl=len(ergebnis["kandidaten"]),
    )
    return ergebnis
