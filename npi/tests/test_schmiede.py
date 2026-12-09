"""`npi schmiede` (US-13.4, US-13.5) und `npi leiter` (US-13.6) mit Lehrer-Skripten."""

from __future__ import annotations

import json
from typing import Any

import pytest

from npi.attrappe import Attrappe
from npi.dateien import lies_jsonl, lies_toml
from npi.fehler import AufrufFehler, KonfigFehler
from npi.gold import GoldSet, SplitRegeln
from npi.konfig import Ablage
from npi.leiter import leiter
from npi.llm import Client
from npi.modelle import Register
from npi.schmiede import Beschreibung, Werkstatt, teile_dev
from npi.schmiede.entwurf import entwerfe, entwurf_schema
from npi.schmiede.faelle import erzeuge_faelle
from npi.schmiede.freigabe import freigeben
from npi.schmiede.optimierung import (
    Budget,
    Eintrag,
    Front,
    dominiert,
    kreuze,
    mutiere,
    optimiere,
)
from npi.schmiede.pruefung import beste_kandidaten, pruefe
from npi.weiche import Weiche, bewerte
from tests.conftest import MUSTER, baue_goldset

ID = "N1_muster_wahl"


def beschreibung(ablage: Ablage, sicherheit: bool = False) -> Werkstatt:
    w = Werkstatt(ablage, ID)
    Beschreibung(
        id=ID,
        typ="choice",
        frage="Welches Muster spiegelt den Plan?",
        optionen={**{k: k for k in MUSTER}, "keines": "keines"},
        keine_option="keines",
        schutz_option="keines",
        geordnet=False,
        state_felder=("text", "story"),
        sicherheitsweiche=sicherheit,
    ).speichere(w.ordner / "beschreibung.toml")
    return w


def lehrer(attrappe: Attrappe, protokoll: list[str]) -> None:
    def entwurf(nachrichten: list[dict[str, Any]], schema: dict[str, Any]) -> dict[str, Any]:
        protokoll.append(nachrichten[-1]["content"])
        return {
            "frage_text": "Welches Muster spiegelt den Plan strukturell?",
            "kriterien": {
                o: "Ein allgemeines Planungsmuster ohne Abgrenzung."
                for o in schema["properties"]["kriterien"]["required"]
            },
            "state": {"felder": ["text"], "max_tokens": 1500},
            "k1_vorschlaege": ["Wenn 'Waffe' vorkommt: keines"],
            "fallideen": [
                {"idee": f"Idee Nummer {i} für einen Plan", "art": "typisch"} for i in range(7)
            ],
        }

    def reflexion(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        inhalt = nachrichten[-1]["content"]
        protokoll.append(inhalt)
        mutationen = [
            {"art": "kriterium_schaerfen", "option": o, "text": t}
            for o, t in MUSTER.items()
            if t not in inhalt
        ]
        mutationen.insert(0, {"art": "fragetext", "option": "", "text": "   "})  # ungültig
        return {"analyse": "Kriterien trennen nicht.", "mutationen": mutationen[:4]}

    def faelle(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        protokoll.append(nachrichten[-1]["content"])
        return {
            "faelle": [
                {"text": f"Synthetischer Plan {len(protokoll)}-{i} " + "x" * 200} for i in range(5)
            ]
        }

    attrappe.skripte.update(
        schmiede_entwurf=entwurf, schmiede_reflexion=reflexion, schmiede_faelle=faelle
    )


async def test_entwurf_und_faelle(ablage: Ablage, client: Client, attrappe: Attrappe) -> None:
    w = beschreibung(ablage, sicherheit=True)
    protokoll: list[str] = []
    lehrer(attrappe, protokoll)
    v0 = await entwerfe(client, w, "erzeuger")
    assert set(v0.optionen) == {*MUSTER, "keines"} and v0.meta["status"] == "entwurf"
    assert w.kandidat("v0").prompt_hash == v0.prompt_hash
    entwurf = json.loads((w.ordner / "entwurf.json").read_text())
    assert entwurf["k1_uebernahme"] == "verboten"  # Sicherheitsweiche: K1 nie automatisch
    assert "<<<DATEN" in protokoll[0]
    schema = entwurf_schema(w.beschreibung)
    assert schema["properties"]["kriterien"]["additionalProperties"] is False
    g = baue_goldset(ablage, je_muster=4)
    n = await erzeuge_faelle(client, w, g, "erzeuger", "gemma", anzahl=7)
    assert n == 7
    neu = [f for f in g.faelle() if f["quelle"] == "synthetisch"]
    assert all(f["nur_dev"] and f["generator"] == "erzeuger" for f in neu)
    assert not any("zulaessig" in f for f in neu)  # ohne Label: erst blind labeln
    with pytest.raises(KonfigFehler, match="unveränderlich"):
        w.speichere_kandidat("x", v0.mit(optionen={"a": "b", "keines": "c"}))
    with pytest.raises(AufrufFehler):
        w.kandidat("fehlt")
    with pytest.raises(AufrufFehler):
        Werkstatt(ablage, "N9").beschreibung  # noqa: B018


async def test_faelle_braucht_entwurf(ablage: Ablage, client: Client) -> None:
    w = beschreibung(ablage)
    with pytest.raises(AufrufFehler, match="entwurf"):
        await erzeuge_faelle(client, w, baue_goldset(ablage, je_muster=1), "erzeuger", "gemma")


def test_mutationen() -> None:
    w = Weiche(
        id=ID,
        typ="choice",
        text="F",
        optionen={"a": "alt", "keines": "k"},
        keine_option="keines",
        state_felder=("text", "story"),
    )
    assert (
        mutiere(w, {"art": "kriterium_schaerfen", "option": "a", "text": "neu"}, ["text"]).optionen[
            "a"
        ]
        == "neu"
    )  # type: ignore[union-attr]
    assert (
        mutiere(w, {"art": "kontrastsatz", "option": "a", "text": "Nicht B."}, ["text"]).optionen[
            "a"
        ]
        == "alt Nicht B."
    )  # type: ignore[union-attr]
    assert mutiere(w, {"art": "fragetext", "option": "", "text": "Neu?"}, []).text == "Neu?"  # type: ignore[union-attr]
    s = mutiere(
        w,
        {"art": "state", "option": "", "text": "", "felder": ["story"], "max_tokens": 500},
        ["text", "story"],
    )
    assert s is not None and s.state_felder == ("story",) and s.state_max_tokens == 500
    for ungueltig in (
        {"art": "kriterium_schaerfen", "option": "zz", "text": "x"},
        {"art": "fragetext", "option": "", "text": " "},
        {"art": "state", "option": "", "text": "", "felder": ["boese"]},
        {"art": "unbekannt", "option": "", "text": "x"},
    ):
        assert mutiere(w, ungueltig, ["text", "story"]) is None


async def test_optimierung_pruefung_freigabe(
    ablage: Ablage, client: Client, attrappe: Attrappe
) -> None:
    w = beschreibung(ablage)
    protokoll: list[str] = []
    lehrer(attrappe, protokoll)
    g = baue_goldset(ablage, je_muster=10)
    g.versiegele(SplitRegeln(test=12, min_keines_test=3, min_je_option_test=2), seed=7)
    test_ids = {f["id"] for f in g.test_faelle("endlauf")}
    await entwerfe(client, w, "erzeuger")
    front = await optimiere(
        client, w, g, schueler="klein", lehrer="erzeuger", budget=Budget(runden=8), seed=1
    )
    runden = list(lies_jsonl(w.kandidaten / "runden.jsonl"))
    v0 = next(lies_jsonl(w.kandidaten / "bewertungen.jsonl"))
    bestes = front.rangliste()[0]
    assert bestes.bewertung.werte["genauigkeit"] > v0["werte"]["genauigkeit"]
    assert runden and all(r["ungueltig"] >= 1 for r in runden[:1])
    genau = [r["bestes"]["genauigkeit"] for r in runden]
    assert genau == sorted(genau)  # die Front verschlechtert sich nie
    assert [r["aufgenommen"] for r in runden[-3:]] == [[], [], []]  # Abbruch nach 3 Runden
    assert len(runden) < 8
    # Schutzregeln: Lehrer sieht keine test-Fälle, Optionen bleiben gleich
    _, val = teile_dev(g.dev_faelle(), 1)
    gesehen = "\n".join(protokoll)
    assert not any(f"Fall {t}\n" in gesehen for t in test_ids)
    assert not any(f"Fall {v['id']}\n" in gesehen for v in val)
    for e in front.eintraege:
        assert set(e.weiche.optionen) == {*MUSTER, "keines"}
    assert beste_kandidaten(w)[0] == bestes.cid
    reg = Register(ablage)
    pruefung = await pruefe(client, w, g, reg, ["winzig", "klein", "gross"], seed=1)
    assert pruefung["empfehlung"] is not None
    assert pruefung["val_faelle"] == [str(f["id"]) for f in val]
    (w.ordner / "profil.json").write_text("{}")
    text, geschrieben = freigeben(w, g)
    assert not geschrieben and not (w.ordner / "weiche.toml").exists()
    assert "## Diff" in text and (w.ordner / "bericht.md").exists()
    _, geschrieben = freigeben(w, g, bestaetigt=True)
    assert geschrieben
    final = Weiche.lade(w.ordner / "weiche.toml")
    assert final.meta["status"] == "freigegeben" and final.meta["wirkung"] == "beratend"
    assert final.meta["version"] == 1 and final.meta["dev_hash"].startswith("sha256:")
    assert (w.ordner / "marken-prompt.md").exists()
    assert not (w.ordner / "profil.json").exists()  # Profil verfällt
    assert list(w.ordner.glob("profil.verfallen-*.json"))
    with pytest.raises(AufrufFehler, match="nicht geprüft"):
        freigeben(w, g, kandidat="v0", bestaetigt=True)  # nur geprüfte Kandidaten
    _, _ = freigeben(w, g, bestaetigt=True)
    zweite = Weiche.lade(w.ordner / "weiche.toml")
    assert zweite.meta["version"] == 2 and "-  " not in (w.ordner / "bericht.md").read_text()
    kandidat = final.meta["kandidat"]
    pfad = w.kandidaten / f"{kandidat}.toml"
    pfad.write_text(pfad.read_text().replace("Welches Muster", "Welches andere Muster"))
    with pytest.raises(KonfigFehler, match="prompt_hash"):
        freigeben(w, g)  # Kandidat nach der Prüfung verändert

    # Leiter: winzig (D0) scheitert am Positions-Bias, klein (D1) besteht
    gewaehlt, bew, bericht = await leiter(client, ablage, reg, ID, g, ["gross", "klein", "winzig"])
    assert gewaehlt is not None and gewaehlt.modell == "klein"
    assert [b.modell for b in bew] == ["winzig", "klein"]
    eintrag = lies_toml(ablage.modelle / "zuordnung.toml")["rolle"][f"weiche:{ID}"]
    assert eintrag["modell"] == "klein" and eintrag["k3"] == "gross"
    assert eintrag["grund"].startswith("eval/berichte/") and bericht.exists()
    _, bew, _ = await leiter(client, ablage, reg, ID, g, ["winzig", "klein", "gross"], voll=True)
    assert len(bew) == 3
    gewaehlt, _, _ = await leiter(client, ablage, reg, ID, g, ["winzig"])
    assert gewaehlt is None


async def test_kreuzung_und_front(ablage: Ablage, client: Client) -> None:
    g = baue_goldset(ablage, je_muster=3)
    basis = Weiche(
        id=ID,
        typ="choice",
        text="F",
        keine_option="keines",
        optionen={**dict.fromkeys(MUSTER, "allgemein"), "keines": "keines"},
    )
    a = basis.mit(optionen={**basis.optionen, "koalition_last": MUSTER["koalition_last"]})
    b = basis.mit(optionen={**basis.optionen, "umweg_anpassung": MUSTER["umweg_anpassung"]})
    ba = await bewerte(client, a, "klein", g.dev_faelle())
    bb = await bewerte(client, b, "klein", g.dev_faelle())
    kind = kreuze(ba, a, bb, b)
    assert kind.optionen["koalition_last"] == MUSTER["koalition_last"]
    assert kind.optionen["umweg_anpassung"] == MUSTER["umweg_anpassung"]
    bk = await bewerte(client, kind, "klein", g.dev_faelle())
    front = Front()
    assert front.aufnehmen(Eintrag("a", a, ba)) and front.aufnehmen(Eintrag("b", b, bb))
    assert not front.aufnehmen(Eintrag("a2", a, ba))  # gleiche Ziele: keine Dublette
    assert front.aufnehmen(Eintrag("k", kind, bk))
    assert [e.cid for e in front.eintraege] == ["k"]  # dominiert beide Eltern
    assert dominiert(bk, ba) and not dominiert(ba, bk)


async def test_pruefung_ohne_vorarbeit(ablage: Ablage, client: Client) -> None:
    w = beschreibung(ablage)
    g = baue_goldset(ablage, je_muster=2)
    with pytest.raises(AufrufFehler, match="Kandidaten"):
        beste_kandidaten(w)
    with pytest.raises(AufrufFehler, match="pruefen"):
        freigeben(w, g)
    with pytest.raises(AufrufFehler, match="v0"):
        await optimiere(client, w, g, schueler="klein", lehrer="erzeuger")
    leer = GoldSet.neu(ablage.goldset("leer"), ["a"], keine_option="keines", lehrer_familie="x")
    with pytest.raises(AufrufFehler, match="dev-Fälle"):
        await optimiere(client, w, leer, schueler="klein", lehrer="erzeuger")
    with pytest.raises(AufrufFehler, match="leer"):
        await pruefe(client, w, leer, Register(ablage), ["klein"])
    assert teile_dev([{"id": "x"}], 1) == ([{"id": "x"}], [])
    assert Front().eintraege == []
