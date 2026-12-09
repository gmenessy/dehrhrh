"""Thesen-Lauf Ende-zu-Ende (US-T.1) mit Modell-Attrappe: einfrieren, Stories, Lauf,
blinde Urteile, Auswertung mit Entscheidung nach B6."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import pytest

from eval.these import konfig, lauf, stories
from eval.these.__main__ import main as these_main
from eval.these.auswertung import auswerten
from npi.attrappe import Attrappe
from npi.dateien import lies_jsonl, lies_toml, schreibe_toml
from npi.fehler import AufrufFehler
from npi.gold import Konsole, SplitRegeln
from npi.konfig import Ablage
from npi.llm import DATEN_ANFANG, DATEN_ENDE, Client
from npi.weiche import Weiche
from tests.conftest import MUSTER, baue_goldset, patterns_json

REGELN = SplitRegeln(test=12, min_keines_test=3, min_je_option_test=2)


def projekt(ablage: Ablage) -> konfig.TheseKonfig:
    w = ablage.wurzel
    g = baue_goldset(ablage, "g-analogie", je_muster=10, synth_je_muster=1)
    g.versiegele(REGELN, seed=11)
    (w / "docs").mkdir(parents=True)
    (w / "docs" / "these.md").write_text("# Versuchsplan 1.1\n", encoding="utf-8")
    app = w / "app"
    (app / "prompts").mkdir(parents=True)
    (app / "prompts" / "pattern_matcher.md").write_text(
        "Plan:\n{{planning_story}}\n\nMuster:\n{{patterns_summary}}\n", encoding="utf-8"
    )
    patterns_json(app / "data_seed" / "patterns.json")
    basis = Weiche(
        id="N1_muster_wahl",
        typ="choice",
        text="Welches Muster trägt?",
        optionen={**dict.fromkeys(MUSTER, "Ein allgemeines Muster."), "keines": "Keines trägt."},
        keine_option="keines",
        state_felder=("story",),
    )
    ordner = ablage.weiche("N1_muster_wahl")
    basis.speichere(ordner / "kandidaten" / "v0.toml")
    basis.mit(optionen={**MUSTER, "keines": "Keines trägt."}).speichere(ordner / "weiche.toml")
    schreibe_toml(w / "eval" / "these" / "these.toml", {
        "these": {"version": "1.1", "versuchsplan": "docs/these.md", "goldset": "g-analogie",
                  "urteile_runde": "these-v1", "story_modell": "rolle:generation"},
        "b0": {"modell": "rolle:generation", "prompt": "app/prompts/pattern_matcher.md",
               "patterns": "app/data_seed/patterns.json", "schwelle": 0.4},
        "system": {
            "B1": {"weiche": "weichen/N1_muster_wahl/kandidaten/v0.toml",
                   "modell": "rolle:decision"},
            "T": {"weiche": "weichen/N1_muster_wahl/weiche.toml", "modell": "rolle:decision"},
            "R": {"weiche": "weichen/N1_muster_wahl/weiche.toml", "modell": "rolle:escalation"},
            "E": {"weiche": "weichen/N1_muster_wahl/fehlt.toml", "modell": "rolle:generation",
                  "backend": "marken", "optional": True},
        },
    })  # fmt: skip
    return konfig.lade(ablage)


def skripte(attrappe: Attrappe) -> None:
    def story(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        inhalt = nachrichten[-1]["content"]
        text = inhalt.split(DATEN_ANFANG, 1)[1].split(DATEN_ENDE, 1)[0].strip()
        return {
            "ziel": "Ziel",
            "protagonist": "Team",
            "unterstuetzer": [],
            "gegenkraefte": [],
            "wendepunkte": [],
            "tragischer_fehler": "",
            "zusammenfassung": text,
        }

    def b0(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        # Basislinie: hängt an der Oberfläche und wählt fast immer dasselbe Muster
        return {
            "selected_pattern_id": "koalition_last",
            "match_score": b0_score(nachrichten[-1]["content"]),
        }

    attrappe.skripte.update(planning_story=story, pattern_match=b0)


def b0_score(text: str) -> float:
    """Nur beim Sommerfest in Variante 0 bleibt B0 unter der Schwelle 0,4 (→ keines)."""
    if "Sommerfest" in text:
        return 0.3 if "Variante 0." in text else 0.5
    return 0.7


def urteilen(prompt: str) -> str:
    return "j" if "j/n" in prompt else "3"


async def test_thesen_lauf_ende_zu_ende(ablage: Ablage, attrappe: Attrappe, client: Client) -> None:
    k = projekt(ablage)
    skripte(attrappe)
    transport = attrappe.transport()
    w = str(ablage.wurzel)
    with pytest.raises(AufrufFehler, match="nicht eingefroren"):
        await stories.stories_test(client, k)
    assert these_main(["--wurzel", w, "einfrieren"]) == 0
    assert these_main(["--wurzel", w, "einfrieren"]) == 2  # nur einmal
    frier = lies_toml(k.einfrierung_pfad)["fingerabdruck"]
    assert set(frier["systeme"]) == {"B0", "B1", "T", "R"}  # E optional und nicht vorhanden

    assert await stories.stories_dev(client, k) == len(k.goldset.dev_faelle())
    assert "story" in k.goldset.dev_faelle()[0]
    assert await stories.stories_dev(client, k) == 0  # schon vorhanden
    assert await stories.stories_test(client, k) == 12
    with pytest.raises(AufrufFehler, match="bereits"):
        await stories.stories_test(client, k)

    ordner = await lauf.lauf(client, k, jetzt=dt.datetime(2026, 12, 20, 10, tzinfo=dt.UTC))
    assert lauf.letzter_lauf(k) == ordner
    zeilen = list(lies_jsonl(ordner / "ergebnisse.jsonl"))
    assert len(zeilen) == 4 * 3 * 12  # vier Systeme, drei Reihenfolgen, zwölf Fälle
    assert {z["reihenfolge"] for z in zeilen} == {"kanonisch", "umgekehrt", "rotiert"}
    vorschlaege = list(lies_jsonl(k.goldset.ordner / "urteile" / "these-v1" / "vorschlaege.jsonl"))
    assert vorschlaege and all(set(v) == {"fall", "option"} for v in vorschlaege)
    with pytest.raises(AufrufFehler, match="unvollständig"):
        auswerten(k, ordner)
    k.goldset.urteile("these-v1", Konsole(lies=urteilen, zeige=lambda _: None))
    with pytest.raises(AufrufFehler, match="existiert"):
        await lauf.lauf(client, k, jetzt=dt.datetime(2026, 12, 20, 10, tzinfo=dt.UTC))

    e = auswerten(k, ordner, s4b_gb=9.5, heute=dt.date(2026, 12, 21))
    t, b0 = e.werte["T"], e.werte["B0"]
    test = k.goldset.test_faelle("endlauf-auswertung")
    erwartet_b0 = (
        sum(
            1
            for f in test
            if f["zulaessig"] == ["koalition_last"]
            or (f["zulaessig"] == ["keines"] and b0_score(f["text"]) < 0.4)
        )
        / 12
    )
    assert t.top1 == 1.0 and b0.top1 == pytest.approx(erwartet_b0) and b0.top1 < 0.6
    assert e.delta_pp == pytest.approx(100 * (1 - erwartet_b0)) and e.mcnemar.p < 0.05
    assert e.mcnemar.nur_b == round(12 * (1 - erwartet_b0)) and e.mcnemar.nur_a == 0
    keines = [i for i, g in b0.gewaehlt.items() if g == "keines"]
    assert keines and all(b0.konfidenz[i] == pytest.approx(0.7) for i in keines)  # 1 − Score
    assert e.sek.s1 is True and e.sek.s2 is None  # zu wenige Muster-Vorschläge für S2
    assert e.s4a and e.s4b
    assert (e.entscheidung.zeile, e.entscheidung.ergebnis) == (3, "GO")
    text = e.bericht.read_text(encoding="utf-8")
    assert e.bericht.name == "2026-12-21-these-v1.md"
    for abschnitt in (
        "## 1. Kopf",
        "## 2. Systeme",
        "## 3. McNemar",
        "## 4. Entscheidung",
        "## 5. Fälle",
        "## 6. Label-Lücken",
        "## 7. Nebenfragen",
    ):
        assert abschnitt in text
    assert "**Zeile 3: GO**" in text and "N-c Verfahren | T vs. E | nicht gelaufen" in text
    assert "Variante" not in text  # keine Plantexte im Bericht
    assert e.werte["B1"].top1 < t.top1  # N-a: Optimierung hilft

    # ohne Speichermessung ist S4b verfehlt → Zeile 4
    e2 = auswerten(k, ordner, heute=dt.date(2026, 12, 21))
    assert e2.entscheidung.zeile == 4 and e2.rss_gb is None

    # Speichermessung im Produktiv-Setup von T (RSS des angegebenen Prozesses)
    import os  # noqa: PLC0415

    ordner2 = await lauf.lauf(
        client, k, llama_pid=os.getpid(), jetzt=dt.datetime(2026, 12, 20, 11, tzinfo=dt.UTC)
    )
    assert lies_toml(ordner2 / "lauf.toml")["lauf"]["rss_gb"] > 0

    # Nach dem Einfrieren verändert: Lauf und Auswertung verweigern
    pfad = ablage.weiche("N1_muster_wahl") / "weiche.toml"
    w_neu = Weiche.lade(pfad).mit(text="Geändert nach dem Einfrieren?")
    w_neu.speichere(pfad)
    with pytest.raises(AufrufFehler, match="systeme"):
        await lauf.lauf(client, k)
    assert these_main(["--wurzel", w, "auswerten"], transport=transport) == 2


def test_cli_einstieg(
    ablage: Ablage,
    attrappe: Attrappe,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    k = projekt(ablage)
    skripte(attrappe)
    monkeypatch.setenv("NPI_LLAMA_KEY", "test-schluessel")
    w = str(ablage.wurzel)
    t = attrappe.transport()
    assert these_main(["--wurzel", w, "einfrieren"]) == 0
    assert these_main(["--wurzel", w, "stories", "--teil", "dev"], transport=t) == 0
    assert these_main(["--wurzel", w, "stories", "--teil", "dev", "--neu"], transport=t) == 0
    assert these_main(["--wurzel", w, "stories"], transport=t) == 0
    assert these_main(["--wurzel", w, "lauf"], transport=t) == 0
    assert these_main(["--wurzel", w, "auswerten", "--ohne-urteile", "--s4b-gb", "20"]) == 0
    aus = capsys.readouterr().out
    assert "Zeile 4: GO mit technischer Auflage" in aus
    assert "npi gold urteile g-analogie --runde these-v1 --blind" in aus
    assert k.einfrierung_pfad.exists()


def test_konfig_fehler(ablage: Ablage) -> None:
    from npi.fehler import KonfigFehler  # noqa: PLC0415

    with pytest.raises(KonfigFehler):
        konfig.lade(ablage)
    pfad = ablage.wurzel / "eval" / "these" / "these.toml"
    schreibe_toml(
        pfad,
        {
            "these": {
                "version": "1",
                "versuchsplan": "x",
                "goldset": "g",
                "urteile_runde": "r",
                "story_modell": "m",
            },
            "b0": {"modell": "m", "prompt": "p", "patterns": "q"},
            "system": {"T": {"weiche": "w", "modell": "m"}},
        },
    )
    with pytest.raises(KonfigFehler, match="B1"):
        konfig.lade(ablage)
    with pytest.raises(AufrufFehler, match="noch kein Lauf"):
        lauf.letzter_lauf(_k(ablage))
    assert konfig.git_commit(Path("/")) is None or isinstance(konfig.git_commit(Path("/")), str)


def _k(ablage: Ablage) -> konfig.TheseKonfig:
    pfad = ablage.wurzel / "eval" / "these" / "these.toml"
    d = lies_toml(pfad)
    d["system"]["B1"] = d["system"]["T"]
    schreibe_toml(pfad, d)
    return konfig.lade(ablage)


def test_story_text_und_b0_vertrag(tmp_path: Path) -> None:
    from eval.these.systeme import b0_schema, patterns_summary, reihenfolgen  # noqa: PLC0415

    assert (
        stories.story_text({"ziel": "Z", "wendepunkte": ["a", "", "b"], "leer": "x"})
        == "Ziel: Z\nWendepunkte: a; b"
    )
    schema = b0_schema(["a", "b"])
    assert schema["required"] == ["selected_pattern_id", "match_score"]
    assert patterns_summary([{"id": "a", "name": "A"}], ["a"]) == "- a: A"
    folgen = reihenfolgen(["a", "b", "c", "keines"])
    assert folgen["kanonisch"][-1] == "keines" and folgen["umgekehrt"][0] == "keines"
    assert json.dumps(folgen["rotiert"]) == '["c", "keines", "a", "b"]'
    assert re.match(r"^\d", "1")
