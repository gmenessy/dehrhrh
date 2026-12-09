"""`python -m eval.these stories`: Planning Story je Fall einmal mit dem Erzeugungsmodell
erzeugen und einfrieren, damit alle Systeme dieselbe Eingabe sehen (B2)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from eval.these.konfig import TheseKonfig, pruefe_eingefroren
from npi import log
from npi.dateien import (
    jsonl_text,
    lies_jsonl,
    lies_toml,
    schreibe_atomar,
    schreibe_toml,
    sha256_bytes,
    sha256_datei,
)
from npi.fehler import AufrufFehler, SchemaFehler
from npi.llm import Client, daten_block

ANLEITUNG = Path(__file__).parent / "anleitungen" / "planning_story.md"
FELD = {"type": "string", "maxLength": 600}
LISTE = {"type": "array", "items": FELD, "maxItems": 5}
STORY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ziel": FELD,
        "protagonist": FELD,
        "unterstuetzer": LISTE,
        "gegenkraefte": LISTE,
        "wendepunkte": LISTE,
        "tragischer_fehler": FELD,
        "zusammenfassung": FELD,
    },
    "required": ["ziel", "protagonist", "unterstuetzer", "gegenkraefte", "wendepunkte",
                 "tragischer_fehler", "zusammenfassung"],
    "additionalProperties": False,
}  # fmt: skip
TITEL = {
    "ziel": "Ziel", "protagonist": "Protagonist", "unterstuetzer": "Unterstützer",
    "gegenkraefte": "Gegenkräfte", "wendepunkte": "Wendepunkte",
    "tragischer_fehler": "Tragischer Fehler", "zusammenfassung": "Zusammenfassung",
}  # fmt: skip


def story_text(story: Mapping[str, Any]) -> str:
    zeilen = []
    for feld, titel in TITEL.items():
        wert = story.get(feld)
        if isinstance(wert, list):
            wert = "; ".join(str(x) for x in wert if x)
        if wert:
            zeilen.append(f"{titel}: {wert}")
    return "\n".join(zeilen)


async def erzeuge(
    client: Client, modell: str, faelle: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    vorlage = ANLEITUNG.read_text(encoding="utf-8")
    zeilen = []
    for f in faelle:
        inhalt = vorlage.replace("{{eingabe}}", daten_block(str(f["text"])))
        try:
            story = await client.schema(
                modell,
                [{"role": "user", "content": inhalt}],
                STORY_SCHEMA,
                name="planning_story",
                max_tokens=1200,
            )
        except SchemaFehler:
            story = None
        zeilen.append({
            "fall": f["id"], "story": story,
            "story_text": story_text(story) if story else str(f["text"]),
            "fehler": None if story else "SchemaFehler",
        })  # fmt: skip
    return zeilen


async def stories_dev(client: Client, k: TheseKonfig, *, neu: bool = False) -> int:
    pfad = k.goldset.ordner / "stories-dev.jsonl"
    vorhanden = {z["fall"] for z in lies_jsonl(pfad)} if not neu else set()
    offen = [f for f in k.goldset.dev_faelle() if f["id"] not in vorhanden]
    zeilen = await erzeuge(client, k.story_modell, offen)
    alt = [] if neu else list(lies_jsonl(pfad))
    schreibe_atomar(pfad, jsonl_text(alt + zeilen))
    log.ereignis("these_stories", teil="dev", anzahl=len(zeilen))
    return len(zeilen)


def stories_test_pfad(k: TheseKonfig) -> Path:
    return k.ordner / "laeufe" / "stories-test.jsonl"


async def stories_test(client: Client, k: TheseKonfig) -> int:
    """Einmalig nach dem Einfrieren; das Ergebnis wird per Hash eingefroren."""
    pruefe_eingefroren(k)
    pfad = stories_test_pfad(k)
    if pfad.exists():
        raise AufrufFehler("Stories für test sind bereits eingefroren")
    faelle = k.goldset.test_faelle("endlauf-stories")
    zeilen = await erzeuge(client, k.story_modell, faelle)
    text = jsonl_text(zeilen)
    schreibe_atomar(pfad, text)
    schreibe_toml(pfad.with_suffix(".toml"), {"stories": {
        "sha256": sha256_bytes(text.encode()), "modell": k.story_modell,
        "anleitung_sha256": sha256_datei(ANLEITUNG), "faelle": len(zeilen),
        "fehlgeschlagen": sum(1 for z in zeilen if z["fehler"]),
        "am": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }})  # fmt: skip
    log.ereignis("these_stories", teil="test", anzahl=len(zeilen))
    return len(zeilen)


def lade_stories_test(k: TheseKonfig) -> dict[str, str]:
    pfad = stories_test_pfad(k)
    meta_pfad = pfad.with_suffix(".toml")
    if not pfad.exists() or not meta_pfad.exists():
        raise AufrufFehler("erst `python -m eval.these stories`")
    if sha256_datei(pfad) != lies_toml(meta_pfad)["stories"]["sha256"]:
        raise AufrufFehler("eingefrorene Stories wurden verändert")
    return {z["fall"]: z["story_text"] for z in lies_jsonl(pfad)}
