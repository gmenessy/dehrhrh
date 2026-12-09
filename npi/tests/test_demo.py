"""Demo ohne Modell: der ganze Phase-1-Ablauf über echte Befehle und HTTP-Attrappe."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from werkzeuge.demo import Kurator, demo, main, wahres_muster


def test_demo_laeuft_durch(tmp_path: Path) -> None:
    zeilen: list[str] = []
    bericht = demo(tmp_path / "demo", zeilen.append)
    text = bericht.read_text(encoding="utf-8")
    assert "## 4. Entscheidung" in text and "**Zeile" in text
    adr = (tmp_path / "demo" / "docs" / "adr" / "0001-modelle-m4.md").read_text(encoding="utf-8")
    assert "Status: Entwurf" in adr and "**fehlt**" in adr  # keine erfundenen Hashes
    assert any(z.startswith("$ npi gold split") for z in zeilen)
    log = (tmp_path / "demo" / "log.jsonl").read_text(encoding="utf-8")
    assert "Bündnis" not in log and "demo-schluessel" not in log  # keine Inhalte, kein Schlüssel
    assert "NPI_LLAMA_URL" not in os.environ or "127.0.0.1" in os.environ["NPI_LLAMA_URL"]
    with pytest.raises(SystemExit, match="nicht leer"):
        main([str(tmp_path / "demo")])


def test_kurator_liest_nur_die_anzeige() -> None:
    k = Kurator()
    k.zeige("\n── Fall 1/1 ──\nDer Countdown läuft, die Frist rückt näher.\n")
    k.zeige("   1  koalition_last – …")
    k.zeige("   2  zeitdruck_frist – …")
    assert k.lies("Zulässig (z. B. 1,4 oder k): ") == "2"
    k.zeige("\n── Plan ──\nEin eingespielter Routineablauf.\n")
    assert k.lies("… (j/n/q): ") == "j"
    k.zeige("Vorschlag: koalition_last – …")
    assert k.lies("1 trägt · 2 teilweise · 3 oberflächlich · q beenden: ") == "3"
    assert wahres_muster("Routine") == "keines"
