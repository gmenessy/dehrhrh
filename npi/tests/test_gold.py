"""Goldsets nach B3/D5: Import, blindes Labeln, Zweitlabel, Statistik, Split, Versiegelung."""

from __future__ import annotations

import datetime as dt
import json
import os
from collections.abc import Iterator

import pytest

from npi.dateien import haenge_jsonl
from npi.fehler import AufrufFehler, KonfigFehler, VersiegelungsFehler
from npi.gold import GoldSet, Konsole, SplitRegeln
from npi.konfig import Ablage
from tests.conftest import MUSTER, baue_goldset

KLEIN = SplitRegeln(test=12, min_keines_test=3, min_je_option_test=2)


class Skript(Konsole):
    def __init__(self, antworten: list[str]) -> None:
        self.antworten: Iterator[str] = iter(antworten)
        self.ausgabe: list[str] = []
        super().__init__(lies=lambda _: next(self.antworten), zeige=self.ausgabe.append)


def neues_set(ablage: Ablage) -> GoldSet:
    return GoldSet.neu(
        ablage.goldset("g"),
        list(MUSTER),
        keine_option="keines",
        lehrer_familie="Gemma",
        beschreibungen=MUSTER,
    )


def test_neu_und_import_regeln(ablage: Ablage) -> None:
    g = neues_set(ablage)
    assert g.optionen == [*MUSTER, "keines"] and g.keine_option == "keines"
    with pytest.raises(AufrufFehler, match="existiert"):
        neues_set(ablage)
    n = g.importiere([
        {"text": "Plan A mit Bündnis"},
        {"text": "  plan a   mit bündnis "},  # Dublette nach Normalisierung
        {"text": "Synthetisch vom Lehrer", "quelle": "synthetisch", "generator": "e4b",
         "generator_familie": "gemma"},
        {"text": "Synthetisch fremd", "quelle": "synthetisch", "generator": "q",
         "generator_familie": "qwen"},
    ], quelle="echt")  # fmt: skip
    assert n == 3
    faelle = g.faelle()
    assert [f.get("nur_dev", False) for f in faelle] == [False, True, False]
    for schlecht, meldung in [
        ({"text": "x", "zulaessig": ["a"]}, "blind"),
        ({"text": ""}, "text fehlt"),
        ({"text": "y", "quelle": "erfunden"}, "quelle"),
        ({"text": "z", "quelle": "synthetisch"}, "generator"),
        ({"id": "f0001", "text": "neu"}, "doppelt"),
    ]:
        with pytest.raises(AufrufFehler, match=meldung):
            g.importiere([schlecht], quelle="echt")
    with pytest.raises(KonfigFehler):
        g.importiere([{"id": "../x", "text": "boese"}], quelle="echt")
    with pytest.raises(KonfigFehler):
        GoldSet(ablage.goldset("fehlt")).manifest()


def test_labeln_blind_und_fortsetzbar(ablage: Ablage) -> None:
    g = neues_set(ablage)
    g.importiere([{"text": f"Plan {i}"} for i in range(4)], quelle="echt")
    k = Skript(["1,3", "x", "9", "k", "s", "q"])
    assert g.labeln("kai", k) == 2
    text = "\n".join(k.ausgabe)
    assert "Vorschlag" not in text and "Modell" not in text  # blind: kein Modellvorschlag
    assert "Bitte Nummern" in text and "Ungültige Nummer" in text
    labels = g.labels()
    assert {frozenset(z["zulaessig"]) for z in labels} == {
        frozenset({"koalition_last", "umweg_anpassung"}),
        frozenset({"keines"}),
    }
    assert g.labeln("kai", Skript(["2", "2"])) == 2  # setzt bei offenen Fällen fort
    assert len(g.endlabel()) == 4


def test_zweitlabel_erst_nach_sieben_tagen(ablage: Ablage) -> None:
    g = neues_set(ablage)
    g.importiere([{"text": f"Plan {i}"} for i in range(10)], quelle="echt")
    g.labeln("kai", Skript(["1"] * 10))
    k = Skript([])
    assert g.zweitlabel("kai", k) == 0
    assert "Nur 0 Fälle" in k.ausgabe[0]
    spaeter = dt.datetime.now(dt.UTC) + dt.timedelta(days=8)
    assert g.zweitlabel("kai", Skript(["2", "2"]), heute=spaeter) == 2
    assert g.zweitlabel("kai", Skript([]), heute=spaeter) == 0
    zuv = g.zuverlaessigkeit()
    assert zuv["faelle_mehrfach"] == 2 and zuv["jaccard_mittel"] == 0.0


def test_statistik(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=5, synth_je_muster=2)
    st = g.statistik()
    assert st["faelle"] == 28 and st["gelabelt"] == 28
    assert st["verteilung"]["keines"] == 7
    assert st["synthetisch"]["anteil"] == pytest.approx(8 / 28)
    assert st["zuverlaessigkeit"]["alpha_masi"] == pytest.approx(1.0)
    assert st["zuverlaessigkeit"]["kappa"]["keines"] == pytest.approx(1.0)


def test_bereitschaft_zeigt_abstand_zu_b3(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=5, synth_je_muster=2)
    st = g.statistik()
    assert st["bereit"] is False
    zeilen = {z["name"]: z for z in st["bereitschaft"]}
    assert zeilen["Fälle gesamt"]["ist"] == 28 and not zeilen["Fälle gesamt"]["erfuellt"]
    assert zeilen["echte Pläne"]["soll"] == "≥ 68"  # 48 im test + 20 in dev
    assert zeilen["keines gesamt"]["ist"] == 7 and not zeilen["keines gesamt"]["erfuellt"]
    assert zeilen["koalition_last test-geeignet zulässig"]["erfuellt"]
    assert zeilen["Krippendorff's α (MASI)"]["erfuellt"]
    assert zeilen["Anteil zweitgelabelt"]["erfuellt"]


def test_bereitschaft_erfuellt_fuer_kleine_regeln(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=8, synth_je_muster=2)
    regeln = SplitRegeln(
        dev=20, test=12, min_keines_gesamt=5, min_keines_test=3, min_je_option_test=2
    )
    kriterien = g.bereitschaft(regeln)
    assert all(k.erfuellt for k in kriterien), [k for k in kriterien if not k.erfuellt]
    # bereit heißt: Split gelingt
    g.versiegele(regeln, seed=42)
    assert "bereitschaft" not in g.statistik()
    with pytest.raises(VersiegelungsFehler):
        g.bereitschaft(regeln)


def test_bereitschaft_ohne_label_und_zweitlabel(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=4, zweitlabel=False)
    g.importiere([{"text": "noch ungelabelt"}], quelle="echt")
    g.importiere(
        [{"text": "Lehrer-Fall", "generator": "gemma-4-e4b", "generator_familie": "gemma"}],
        quelle="synthetisch",
    )
    k = {x.name: x for x in g.bereitschaft(SplitRegeln())}
    assert k["Fälle gelabelt"].ist == 16 and not k["Fälle gelabelt"].erfuellt
    assert k["echte Pläne test-geeignet"].ist == 17  # Lehrer-Fall nur dev
    assert not k["Anteil zweitgelabelt"].erfuellt
    assert k["Krippendorff's α (MASI)"].ist is None


def test_split_regeln_und_versiegelung(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=8, synth_je_muster=2)
    dev, test, reserve = g.plane_split(KLEIN, seed=42)
    assert len(test) == 12 and not reserve and len(dev) == 40 - 12
    assert g.plane_split(KLEIN, seed=42) == (dev, test, reserve)  # reproduzierbar
    info = g.versiegele(KLEIN, seed=42)
    assert info["statistik_test"]["verteilung"]["keines"] >= 3
    assert info["statistik_test"]["synthetisch"]["anteil"] <= 0.2
    assert g.versiegelt
    # test-Fälle sind aus faelle.jsonl und labels.jsonl verschwunden
    assert not {f["id"] for f in g.faelle()} & set(test)
    assert not {z["fall"] for z in g.labels()} & set(test)
    assert {f["id"] for f in g.dev_faelle()} == set(dev)
    pfad = g.ordner / "versiegelt" / "test.jsonl"
    assert oct(pfad.stat().st_mode)[-3:] == "440"
    with pytest.raises(VersiegelungsFehler):
        g.test_faelle("schmiede")  # type: ignore[arg-type]
    gelesen = g.test_faelle("endlauf")
    assert sorted(f["id"] for f in gelesen) == sorted(test)
    assert all("zulaessig" in f for f in gelesen)
    zugriffe = (g.ordner / "zugriffe.jsonl").read_text().splitlines()
    assert json.loads(zugriffe[0])["zweck"] == "endlauf"
    with pytest.raises(VersiegelungsFehler, match="bereits"):
        g.versiegele(KLEIN, seed=1)
    st = g.statistik()
    assert st["test"]["faelle"] == 12 and "versiegelt" in st["teil"]
    # Manipulation fällt auf
    os.chmod(pfad, 0o640)
    pfad.write_text(pfad.read_text().replace("Variante", "variante"))
    with pytest.raises(VersiegelungsFehler, match="Hash"):
        g.test_faelle("endlauf")
    # nach dem Versiegeln importierte Fälle gehen nur nach dev
    g.importiere([{"text": "Neuer Fall nach dem Versiegeln"}], quelle="echt")
    assert g.faelle()[-1]["nur_dev"] is True


def test_split_verletzt_regeln(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=3)
    with pytest.raises(AufrufFehler, match="test hat"):
        g.plane_split(SplitRegeln(test=60), seed=1)
    with pytest.raises(AufrufFehler, match="mindestens 5"):
        g.plane_split(SplitRegeln(test=10, min_keines_test=5, min_je_option_test=1), seed=1)
    g.importiere([{"text": "ohne Label"}], quelle="echt")
    with pytest.raises(AufrufFehler, match="ohne Label"):
        g.plane_split(KLEIN, seed=1)
    with pytest.raises(VersiegelungsFehler):
        g.test_faelle("endlauf")
    with pytest.raises(AufrufFehler, match="noch kein Split"):
        g.split_info()


def test_versiegeln_braucht_zuverlaessigkeit(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=8, zweitlabel=False)
    with pytest.raises(AufrufFehler, match="20 %"):
        g.versiegele(KLEIN, seed=1)
    for f in g.faelle()[:10]:  # Zweitlabel widersprechen dem ersten Label
        haenge_jsonl(
            g.ordner / "labels.jsonl",
            {
                "fall": f["id"],
                "rater": "kai",
                "runde": 2,
                "zulaessig": ["keines"],
                "am": "2026-01-01",
            },
        )
    with pytest.raises(AufrufFehler, match="α"):
        g.versiegele(KLEIN, seed=1)
    info = g.versiegele(KLEIN, seed=1, ohne_zuverlaessigkeit=True)
    assert info["ohne_zuverlaessigkeitspruefung"] is True


def test_lehrerfaelle_nie_im_test(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=6)
    g.importiere(
        [
            {
                "id": f"lehrer{i}",
                "text": f"Lehrerfall {i}",
                "quelle": "synthetisch",
                "generator": "e4b",
                "generator_familie": "gemma",
            }
            for i in range(6)
        ]
    )
    for i in range(6):
        haenge_jsonl(
            g.ordner / "labels.jsonl",
            {
                "fall": f"lehrer{i}",
                "rater": "kai",
                "runde": 1,
                "zulaessig": ["keines"],
                "am": "2026-01-01T00:00:00+00:00",
            },
        )
    _, test, _ = g.plane_split(
        SplitRegeln(test=12, min_keines_test=3, min_je_option_test=2, reserve=2), seed=3
    )
    assert not any(t.startswith("lehrer") for t in test)


def test_reserve_wird_getrennt_versiegelt(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=8)
    info = g.versiegele(
        SplitRegeln(test=12, min_keines_test=3, min_je_option_test=2, reserve=6), seed=5
    )
    assert info["reserve_anzahl"] == 6 and info["reserve_sha256"]
    assert (g.ordner / "versiegelt" / "reserve.jsonl").exists()
    assert len(g.dev_faelle()) == 32 - 12 - 6


def test_urteile_blind_und_aufdecken(ablage: Ablage) -> None:
    g = baue_goldset(ablage, je_muster=8)
    g.versiegele(KLEIN, seed=42)
    test = g.test_faelle("endlauf")
    ordner = g.ordner / "urteile" / "these-v1"
    with pytest.raises(AufrufFehler, match="keine Vorschläge"):
        g.urteile("these-v1", Skript([]))
    vorschlaege = [
        {"fall": test[0]["id"], "option": "koalition_last"},
        {"fall": test[0]["id"], "option": "keines"},
        {"fall": test[1]["id"], "option": "umweg_anpassung"},
    ]
    for v in vorschlaege:
        haenge_jsonl(ordner / "vorschlaege.jsonl", v)
    assert not g.urteile_vollstaendig("these-v1")
    k = Skript(["7", "1", "j", "q"])
    anzahl = g.urteile("these-v1", k)
    assert anzahl in {1, 2}
    ausgabe = "\n".join(k.ausgabe)
    assert "B0" not in ausgabe and "zulaessig" not in ausgabe  # keine Systemkennung, kein Gold
    g.urteile("these-v1", Skript(["3", "n", "2", "1"]))
    assert g.urteile_vollstaendig("these-v1")
    urteile = [json.loads(z) for z in (ordner / "urteile.jsonl").read_text().splitlines()]
    assert {u["urteil"] for u in urteile} <= {
        "traegt",
        "teilweise",
        "oberflaechlich",
        "keines_richtig",
        "keines_falsch",
    }
    assert g.urteile("these-v1", Skript([])) == 0
