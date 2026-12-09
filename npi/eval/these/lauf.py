"""`python -m eval.these lauf`: Endlauf aller Systeme auf dem versiegelten test-Split.

Kanonische Reihenfolge für Primär- und Sekundärwerte, zwei weitere nur für den Positions-Bias.
Prüft Einfrierung und Hashes, wärmt jedes System vor (Präfix-Cache), misst Latenz und
optional den Speicher von llama-server im Produktiv-Setup von T.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from eval.these.konfig import TheseKonfig, pruefe_eingefroren
from eval.these.stories import lade_stories_test
from eval.these.systeme import Antwort, FreitextMatcher, WeichenSystem, reihenfolgen
from npi import log
from npi.dateien import jsonl_text, schreibe_atomar, schreibe_toml
from npi.fehler import AufrufFehler, ModellFehler
from npi.llm import Client
from npi.modelle import rss_gb

AUFWAERM_TEXT = "Ein Team plant ein Projekt mit knappen Mitteln."


def laeufe_ordner(k: TheseKonfig) -> Path:
    return k.ordner / "laeufe"


async def lauf(
    client: Client,
    k: TheseKonfig,
    *,
    llama_pid: int | None = None,
    jetzt: dt.datetime | None = None,
) -> Path:
    einfrierung = pruefe_eingefroren(k)
    stories = lade_stories_test(k)
    faelle = k.goldset.test_faelle("endlauf")
    if set(stories) != {f["id"] for f in faelle}:
        raise AufrufFehler("Stories passen nicht zum test-Split")
    zeit = jetzt or dt.datetime.now(dt.UTC)
    lauf_id = zeit.strftime("%Y%m%dT%H%M%S")
    ordner = laeufe_ordner(k) / lauf_id
    if ordner.exists():
        raise AufrufFehler(f"Lauf {lauf_id} existiert bereits")
    systeme: dict[str, FreitextMatcher | WeichenSystem] = {
        "B0": FreitextMatcher(k.b0, k.systeme["B0"].modell)
    }
    for kuerzel, s in k.systeme.items():
        if s.verfahren == "weiche" and s.weiche is not None:
            if not s.weiche.exists() and s.optional:
                continue
            systeme[kuerzel] = WeichenSystem(s, k.weiche(kuerzel))
    zeilen: list[dict[str, Any]] = []
    speicher: float | None = None
    for kuerzel, system in systeme.items():
        await system.antworte(client, AUFWAERM_TEXT, system.kanonisch)  # warm, nicht gezählt
        for name, folge in reihenfolgen(system.kanonisch).items():
            for f in faelle:
                a: Antwort = await system.antworte(client, stories[f["id"]], folge)
                zeilen.append({
                    "system": kuerzel, "fall": f["id"], "reihenfolge": name,
                    "gewaehlt": a.gewaehlt, "konfidenz": a.konfidenz, "verteilung": a.verteilung,
                    "dauer_ms": a.dauer_ms, "fehler": a.fehler, "roh_score": a.roh_score,
                })  # fmt: skip
        log.ereignis("these_system", system=kuerzel, faelle=len(faelle))
        if kuerzel == "T" and llama_pid is not None:
            # Produktiv-Setup von T: Erzeugungsmodell und Decision-Modell gleichzeitig geladen
            try:
                await client.text(k.story_modell, [{"role": "user", "content": "ok"}], 1)
            except ModellFehler:
                pass
            await system.antworte(client, AUFWAERM_TEXT, system.kanonisch)
            speicher = rss_gb(llama_pid)
    try:
        build = (await client.get("/props")).get("build_info")
    except ModellFehler:
        build = None
    schreibe_atomar(ordner / "ergebnisse.jsonl", jsonl_text(zeilen))
    # Vorschläge für die blinde Bewertung: ohne Systemkennung; Zuordnung getrennt
    kanonisch = [z for z in zeilen if z["reihenfolge"] == "kanonisch" and z["gewaehlt"]]
    vorschlaege = sorted({(z["fall"], z["gewaehlt"]) for z in kanonisch})
    urteile = k.goldset.ordner / "urteile" / k.urteile_runde
    schreibe_atomar(
        urteile / "vorschlaege.jsonl", jsonl_text({"fall": f, "option": o} for f, o in vorschlaege)
    )
    schreibe_toml(ordner / "lauf.toml", {
        "lauf": {
            "id": lauf_id, "start": zeit.isoformat(timespec="seconds"),
            "ende": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "faelle": len(faelle), "systeme": list(systeme), "build_info": build or "unbekannt",
            "urteile_runde": k.urteile_runde,
            **({"rss_gb": round(speicher, 3)} if speicher is not None else {}),
        },
        "einfrierung": einfrierung["einfrierung"],
        "fingerabdruck": einfrierung["fingerabdruck"],
    })  # fmt: skip
    log.ereignis("these_lauf", lauf_id=lauf_id, faelle=len(faelle))
    return ordner


def letzter_lauf(k: TheseKonfig) -> Path:
    kandidaten = sorted(p for p in laeufe_ordner(k).glob("*") if (p / "lauf.toml").exists())
    if not kandidaten:
        raise AufrufFehler("noch kein Lauf; erst `python -m eval.these lauf`")
    return kandidaten[-1]
