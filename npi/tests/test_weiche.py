"""Weichen-Definition, prompt_hash, state und Bewertung nach D3."""

from __future__ import annotations

from pathlib import Path

import pytest

from npi.attrappe import Attrappe
from npi.fehler import KonfigFehler
from npi.konfig import Ablage
from npi.llm import Client
from npi.weiche import Abnahme, Weiche, bewerte, marken_prompt_md, pruefe_abnahme
from tests.conftest import MUSTER, baue_goldset


def n1(**kw: object) -> Weiche:
    basis = {
        "id": "N1_muster_wahl",
        "typ": "choice",
        "text": "Welches Muster trägt?",
        "optionen": {"keines": "Keines trägt.", **MUSTER},
        "keine_option": "keines",
        "schutz_option": "keines",
        "state_felder": ("story", "text"),
    }
    return Weiche(**{**basis, **kw})  # type: ignore[arg-type]


def test_kanonische_reihenfolge_und_permutationen() -> None:
    w = n1()
    assert w.kanonisch == [*sorted(MUSTER), "keines"]
    k, um, rot = w.reihenfolgen()
    assert um == k[::-1] and sorted(rot) == sorted(k) and rot != k
    assert list(w.frage(rot).optionen) == rot


def test_toml_rundlauf_und_hash_schutz(tmp_path: Path) -> None:
    w = n1(meta={"status": "entwurf"}, state_vorlage="Story: {story}")
    pfad = tmp_path / "weiche.toml"
    w.speichere(pfad)
    geladen = Weiche.lade(pfad)
    assert geladen.prompt_hash == w.prompt_hash and geladen.kanonisch == w.kanonisch
    assert n1(text="anders").prompt_hash != w.prompt_hash
    pfad.write_text(pfad.read_text().replace("Welches Muster trägt?", "Manipuliert?"))
    with pytest.raises(KonfigFehler, match="prompt_hash"):
        Weiche.lade(pfad)
    with pytest.raises(KonfigFehler):
        Weiche.lade(tmp_path / "fehlt.toml")
    with pytest.raises(KonfigFehler, match="unvollständig"):
        Weiche.aus_toml({"frage": {"id": "x"}})


def test_validierung() -> None:
    with pytest.raises(KonfigFehler, match="a-z"):
        n1(optionen={"Groß": "x", "keines": "y"})
    with pytest.raises(KonfigFehler, match="keine_option"):
        n1(keine_option="nichts")
    with pytest.raises(KonfigFehler, match="Platzhalter"):
        n1(state_vorlage="{unbekannt}")


def test_state_vorlage_und_kuerzung() -> None:
    w = n1(state_vorlage="Story: {story}\nPlan: {text}", state_max_tokens=10)
    s = w.state({"story": "S" * 100, "text": "T"})
    assert s.startswith("Story: SSS") and len(s) == 40
    assert n1().state({"text": "nur Text"}) == "nur Text"
    # Platzhalter im Inhalt werden nicht ausgewertet
    assert n1(state_vorlage="{story}").state({"story": "{text}"}) == "{text}"


def test_marken_prompt() -> None:
    md = marken_prompt_md(n1())
    assert "**A** `koalition_last`" in md and "**D** `keines`" in md


async def test_bewertung_und_abnahme(ablage: Ablage, client: Client, attrappe: Attrappe) -> None:
    g = baue_goldset(ablage, je_muster=6)
    w = n1()
    gut = await bewerte(client, w, "gross", g.dev_faelle())
    assert gut.werte["genauigkeit"] == 1.0 and gut.werte["positions_bias"] == 0.0
    assert gut.werte["praezision_schutz"] == 1.0
    assert gut.abnahme["eindeutige_konfidenzen"][2] is None  # zu wenige Fälle: n. a.
    assert gut.bestanden
    schlecht = await bewerte(client, w, "winzig", g.dev_faelle())
    assert schlecht.werte["positions_bias"] > 0.1 and not schlecht.bestanden
    kaputt = await bewerte(client, w, "erzeuger", g.dev_faelle()[:2])
    assert kaputt.werte["gescheitert"] == 2 and kaputt.faelle[0].fehler == "KeineVerteilung"
    assert kaputt.werte["latenz_p95_ms"] is None
    abn = pruefe_abnahme(n1(abnahme=Abnahme(eindeutige_konfidenzen=1)), gut.werte, 24)
    assert abn["eindeutige_konfidenzen"][2] is True
