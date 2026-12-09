"""CLI `npi` über main(): Befehle, Exit-Codes, Fehlermeldungen ohne Inhalte."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from npi.__main__ import lies_optionen_datei, main
from npi.attrappe import Attrappe
from npi.dateien import schreibe_jsonl
from npi.fehler import AufrufFehler
from npi.gold import Konsole
from npi.konfig import Ablage
from tests.conftest import MUSTER, TEXTE, patterns_json
from tests.test_schmiede import lehrer


@pytest.fixture
def umgebung(monkeypatch: pytest.MonkeyPatch, ablage: Ablage) -> Ablage:
    monkeypatch.setenv("NPI_LLAMA_KEY", "test-schluessel")
    monkeypatch.setenv("NPI_LLAMA_URL", "http://127.0.0.1:8080")
    monkeypatch.setenv("NPI_WURZEL", str(ablage.wurzel))
    return ablage


def npi(*args: str, attrappe: Attrappe | None = None, antworten: list[str] | None = None) -> int:
    it = iter(antworten or [])
    konsole = Konsole(lies=lambda _: next(it), zeige=lambda _: None)
    return main(list(args), transport=attrappe.transport() if attrappe else None, konsole=konsole)


def test_gold_ablauf(umgebung: Ablage, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    datei = patterns_json(tmp_path / "patterns.json")
    assert npi("gold", "neu", "g", "--optionen-datei", str(datei), "--lehrer-familie", "gemma") == 0
    assert npi("gold", "neu", "g", "--optionen", "a", "--lehrer-familie", "x") == 2
    assert npi("gold", "neu", "h", "--lehrer-familie", "x") == 2
    faelle = tmp_path / "faelle.jsonl"
    schreibe_jsonl(faelle, [{"text": f"{TEXTE[m]} Nr {i}"} for m in TEXTE for i in range(2)])
    assert npi("gold", "import", "g", str(faelle), "--quelle", "echt") == 0
    assert npi("gold", "labeln", "g") == 2  # ohne --blind verweigert
    antworten = ["1", "1", "2", "2", "3", "3", "k", "k"]
    assert npi("gold", "labeln", "g", "--blind", "--rater", "kai", antworten=antworten) == 0
    assert npi("gold", "zweitlabel", "g", "--rater", "kai") == 0
    capsys.readouterr()
    assert npi("gold", "statistik", "g") == 0
    st = json.loads(capsys.readouterr().out)
    assert st["gelabelt"] == 8 and st["verteilung"]["keines"] == 2
    assert (
        npi(
            "gold",
            "split",
            "g",
            "--seed",
            "1",
            "--test",
            "4",
            "--min-keines-test",
            "1",
            "--min-je-option-test",
            "1",
        )
        == 0
    )
    assert "nicht versiegelt" in capsys.readouterr().out
    assert (
        npi(
            "gold",
            "split",
            "g",
            "--seed",
            "1",
            "--test",
            "4",
            "--min-keines-test",
            "1",
            "--min-je-option-test",
            "1",
            "--versiegeln",
        )
        == 2
    )  # ohne Zweitlabel
    assert "20 %" in capsys.readouterr().err
    assert (
        npi(
            "gold",
            "split",
            "g",
            "--seed",
            "1",
            "--test",
            "4",
            "--min-keines-test",
            "1",
            "--min-je-option-test",
            "1",
            "--versiegeln",
            "--ohne-zuverlaessigkeitspruefung",
        )
        == 0
    )
    assert npi("gold", "urteile", "g", "--runde", "r1") == 2
    assert npi("gold", "urteile", "g", "--runde", "r1", "--aufdecken") == 2
    assert npi("gold", "urteile", "g", "--runde", "r1", "--blind") == 2  # keine Vorschläge
    assert npi("gold", "statistik", "fehlt") == 2


def test_modelle_befehle(
    umgebung: Ablage, attrappe: Attrappe, capsys: pytest.CaptureFixture[str]
) -> None:
    assert npi("modelle", "liste") == 0
    assert "nicht kommerziell" in capsys.readouterr().out
    assert npi("modelle", "presets", "--hardware", "m4-16") == 2
    assert npi("modelle", "hole", "klein") == 2
    assert npi("modelle", "pruefen", attrappe=attrappe) == 0
    assert "klein: rolle_ok=True" in capsys.readouterr().out
    assert npi("modelle", "pruefen", "--bericht", attrappe=attrappe) == 2  # ohne --hardware
    assert npi("modelle", "pruefen", "--hardware", "m4-16", "--bericht", attrappe=attrappe) == 0
    assert "Entwurf geschrieben" in capsys.readouterr().out
    assert (umgebung.wurzel / "docs" / "adr" / "0001-modelle-m4.md").exists()
    attrappe.modelle["klein"].systemone = False
    assert npi("modelle", "pruefen", "klein", attrappe=attrappe) == 30


def test_schmiede_und_leiter_befehle(
    umgebung: Ablage, attrappe: Attrappe, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.conftest import baue_goldset  # noqa: PLC0415

    lehrer(attrappe, [])
    datei = patterns_json(tmp_path / "patterns.json")
    assert (
        npi(
            "schmiede",
            "neu",
            "N1_muster_wahl",
            "--typ",
            "choice",
            "--frage",
            "Welches?",
            "--optionen-datei",
            str(datei),
            "--keine-option",
            "keines",
        )
        == 0
    )
    assert npi("schmiede", "entwurf", "N1_muster_wahl", attrappe=attrappe) == 0
    baue_goldset(umgebung, "g", je_muster=6)
    assert (
        npi(
            "schmiede", "faelle", "N1_muster_wahl", "--set", "g", "--anzahl", "2", attrappe=attrappe
        )
        == 0
    )
    assert (
        npi(
            "schmiede",
            "optimieren",
            "N1_muster_wahl",
            "--set",
            "g",
            "--runden",
            "2",
            attrappe=attrappe,
        )
        == 0
    )
    assert "Front:" in capsys.readouterr().out
    assert (
        npi(
            "schmiede",
            "alle",
            "N1_muster_wahl",
            "--set",
            "g",
            "--runden",
            "4",
            "--modelle",
            "klein,gross",
            attrappe=attrappe,
        )
        == 0
    )
    aus = capsys.readouterr().out
    assert "Freigabe durch einen Menschen" in aus
    assert npi("schmiede", "freigeben", "N1_muster_wahl", "--set", "g") == 0
    assert "Nichts geschrieben" in capsys.readouterr().out
    assert npi("schmiede", "freigeben", "N1_muster_wahl", "--set", "g", "--bestaetigt") == 0
    assert npi("schmiede", "pruefen", "N1_muster_wahl", "--set", "g", attrappe=attrappe) == 0
    assert (
        npi(
            "schmiede",
            "faelle",
            "N1_muster_wahl",
            "--set",
            "g",
            "--lehrer",
            "klein",
            attrappe=attrappe,
        )
        == 0
    )
    assert (
        npi(
            "leiter", "N1_muster_wahl", "--set", "g", "--modelle", "winzig,klein", attrappe=attrappe
        )
        == 0
    )
    assert re.search(r"weiche:N1_muster_wahl -> klein", capsys.readouterr().out)
    assert (
        npi("leiter", "N1_muster_wahl", "--set", "g", "--modelle", "winzig", attrappe=attrappe)
        == 30
    )
    assert (
        npi(
            "schmiede",
            "neu",
            "N2",
            "--typ",
            "score",
            "--frage",
            "Wie?",
            "--optionen",
            "low,high",
            "--geordnet",
        )
        == 0
    )
    assert npi("schmiede", "faelle", "N2", "--set", "g", attrappe=attrappe) == 2
    assert npi("schmiede", "entwurf", "../boese") == 2


def test_lehrer_ohne_familie(umgebung: Ablage, attrappe: Attrappe) -> None:
    from npi.dateien import lies_toml, schreibe_toml  # noqa: PLC0415

    daten = lies_toml(umgebung.modelle / "register.toml")
    daten["modell"]["erzeuger"]["familie"] = ""
    schreibe_toml(umgebung.modelle / "register.toml", daten)
    npi("schmiede", "neu", "N3", "--typ", "choice", "--frage", "?", "--optionen", "a,b")
    assert npi("schmiede", "faelle", "N3", "--set", "g", attrappe=attrappe) == 2


def test_optionen_datei(tmp_path: Path) -> None:
    pfad = tmp_path / "o.json"
    pfad.write_text(
        json.dumps(
            {
                "patterns": [
                    {"id": "a", "name": "A"},
                    {"pattern_id": "b", "planning_pattern": "P", "central_conflict": "K"},
                ]
            }
        )
    )
    assert lies_optionen_datei(pfad) == {"a": "A", "b": "P K"}
    pfad.write_text(json.dumps({"patterns": {"a": 1}}))
    with pytest.raises(AufrufFehler):
        lies_optionen_datei(pfad)
    pfad.write_text(json.dumps([{"name": "ohne id"}]))
    with pytest.raises(AufrufFehler):
        lies_optionen_datei(pfad)
    toml = tmp_path / "o.toml"
    toml.write_text('[optionen]\na = "x"\n')
    assert lies_optionen_datei(toml) == {"a": "x"}
    assert set(lies_optionen_datei(patterns_json(tmp_path / "p.json"))) == set(MUSTER)


def test_attrappe_befehl(monkeypatch: pytest.MonkeyPatch, umgebung: Ablage) -> None:
    class Server:
        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            self.geschlossen = True

    monkeypatch.setattr(Attrappe, "server", lambda self, port: Server())
    assert npi("attrappe", "--port", "0") == 0


def test_url_nicht_lokal(
    umgebung: Ablage, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("NPI_LLAMA_URL", "http://example.org:8080")
    assert npi("modelle", "pruefen") == 2
    err = capsys.readouterr().err
    assert "127.0.0.1" in err and "test-schluessel" not in err
