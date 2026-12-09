"""Gemeinsame Testhilfen: Ablage im tmp-Verzeichnis, Modell-Attrappe, synthetische Goldsets."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from npi import log
from npi.attrappe import Attrappe, Verhalten
from npi.dateien import haenge_jsonl, schreibe_toml
from npi.gold import GoldSet
from npi.konfig import Ablage, Verbindung
from npi.llm import Client

# Muster mit eindeutigen Schlüsselwörtern, damit die Attrappe strukturell „richtig“ liegt
MUSTER = {
    "koalition_last": "Koalition Bündnis Träger Bürde Last Partner zerfällt",
    "kritische_ressource": "Ressource knapp Engpass Wasser Vorrat Versorgung",
    "umweg_anpassung": "Umweg Anpassung Route Hindernis Kurswechsel flexibel",
}
TEXTE = {
    "koalition_last": "Ein Bündnis aus Partnern plant ein Vorhaben; eine Person trägt die Bürde "
    "und die Last, die Koalition droht zu zerfallen.",
    "kritische_ressource": "Das Projekt hängt an einer knappen Ressource; der Vorrat ist klein, "
    "die Versorgung ein Engpass.",
    "umweg_anpassung": "Die Route ist blockiert; das Team plant einen Umweg mit flexibler "
    "Anpassung an jedes Hindernis und Kurswechsel.",
    "keines": "Ein Verein organisiert das jährliche Sommerfest mit Kuchenbuffet und Musik.",
}
REGISTER = {
    "modell": {
        "klein": {"system": 1, "stufe": "D1", "datei": "klein.gguf", "api": "systemone",
                  "lizenz": "Apache-2.0", "groesse_gb": 4.0, "familie": "qwen",
                  "quelle": "hf:org/klein-GGUF", "sha256": ""},
        "gross": {"system": 1, "stufe": "D2", "datei": "gross.gguf", "api": "systemone",
                  "lizenz": "Apache-2.0", "groesse_gb": 6.0, "familie": "qwen"},
        "winzig": {"system": 1, "stufe": "D0", "datei": "winzig.gguf", "api": "systemone",
                   "lizenz": "CC-BY-NC-4.0", "groesse_gb": 0.5, "familie": "andere"},
        "erzeuger": {"system": 2, "stufe": "L2", "datei": "erz.gguf", "api": "chat",
                     "lizenz": "Apache-2.0", "groesse_gb": 5.0, "familie": "gemma"},
    },
    "hardware": {
        "m4-16": {"ram_gb": 16, "budget_gb": 11.0, "models_max": 2},
        "eng": {"ram_gb": 8, "budget_gb": 6.0, "models_max": 2},
    },
}  # fmt: skip
ZUORDNUNG = {
    "rolle": {
        "decision": {"modell": "klein"},
        "escalation": {"modell": "gross"},
        "generation": {"modell": "erzeuger"},
        "teacher": {"modell": "erzeuger"},
    }
}


@pytest.fixture(autouse=True)
def stilles_log(tmp_path: Path) -> Iterator[None]:
    with (tmp_path / "log.jsonl").open("w") as f:
        log.setze_ziel(f)
        yield
    log.setze_ziel(None)


@pytest.fixture
def ablage(tmp_path: Path) -> Ablage:
    a = Ablage(tmp_path / "npi")
    schreibe_toml(a.modelle / "register.toml", REGISTER)
    schreibe_toml(a.modelle / "zuordnung.toml", ZUORDNUNG)
    return a


@pytest.fixture
def attrappe() -> Attrappe:
    return Attrappe(
        modelle={
            "klein": Verhalten(schaerfe=4.0, ids_beachten=False),
            "gross": Verhalten(schaerfe=6.0),
            "winzig": Verhalten(schaerfe=0.2, positions_bias=3.0),
            "erzeuger": Verhalten(systemone=False),
        },
        api_key="test-schluessel",
    )


@pytest.fixture
async def client(attrappe: Attrappe) -> Any:
    c = Client(
        Verbindung("http://127.0.0.1:8080", "test-schluessel"), transport=attrappe.transport()
    )
    yield c
    await c.schliessen()


def fall_text(muster: str, nr: int) -> str:
    return f"{TEXTE[muster]} Variante {nr}."


def baue_goldset(
    ablage: Ablage,
    name: str = "g-test",
    *,
    je_muster: int = 10,
    synth_je_muster: int = 0,
    zweitlabel: bool = True,
    alt_tage: int = 10,
) -> GoldSet:
    """Goldset mit gelabelten Fällen; Labels direkt geschrieben (simuliertes Blind-Labeln)."""
    g = GoldSet.neu(
        ablage.goldset(name),
        list(MUSTER),
        keine_option="keines",
        lehrer_familie="gemma",
        beschreibungen=MUSTER,
    )
    zeilen: list[dict[str, Any]] = []
    for muster in [*MUSTER, "keines"]:
        for i in range(je_muster):
            zeilen.append(
                {"id": f"{muster[:4]}{i:03d}", "text": fall_text(muster, i), "quelle": "echt"}
            )
        for i in range(synth_je_muster):
            zeilen.append(
                {
                    "id": f"s{muster[:4]}{i:03d}",
                    "text": fall_text(muster, 100 + i),
                    "quelle": "synthetisch",
                    "generator": "fremd-9b",
                    "generator_familie": "mistral",
                }
            )
    g.importiere(zeilen)
    am = (dt.datetime.now(dt.UTC) - dt.timedelta(days=alt_tage)).isoformat(timespec="seconds")
    for z in zeilen:
        muster = next(m for m in [*MUSTER, "keines"] if z["id"].lstrip("s").startswith(m[:4]))
        label = {"fall": z["id"], "rater": "kai", "runde": 1, "zulaessig": [muster], "am": am}
        haenge_jsonl(g.ordner / "labels.jsonl", label)
    if zweitlabel:
        for z in zeilen[::4]:
            muster = next(m for m in [*MUSTER, "keines"] if z["id"].lstrip("s").startswith(m[:4]))
            haenge_jsonl(
                g.ordner / "labels.jsonl",
                {"fall": z["id"], "rater": "kai", "runde": 2, "zulaessig": [muster], "am": am},
            )
    return g


def patterns_json(pfad: Path) -> Path:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(
        json.dumps([{"pattern_id": k, "planning_pattern": v} for k, v in MUSTER.items()]),
        encoding="utf-8",
    )
    return pfad
