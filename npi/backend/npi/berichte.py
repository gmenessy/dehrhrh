"""Markdown-Bausteine für Berichte unter eval/berichte/."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from npi.weiche import Bewertung


def zahl(wert: Any, stellen: int = 3) -> str:
    if wert is None:
        return "–"
    if isinstance(wert, bool):
        return "ja" if wert else "nein"
    if isinstance(wert, float):
        return f"{wert:.{stellen}f}"
    return str(wert)


def tabelle(kopf: Sequence[str], zeilen: Sequence[Sequence[Any]]) -> str:
    def zelle(x: Any) -> str:
        return zahl(x).replace("|", "\\|").replace("\n", " ")

    aus = ["| " + " | ".join(kopf) + " |", "| " + " | ".join("---" for _ in kopf) + " |"]
    aus += ["| " + " | ".join(zelle(x) for x in z) + " |" for z in zeilen]
    return "\n".join(aus)


def bewertung_md(b: Bewertung) -> str:
    abn = [
        [k, wert, schwelle, "n. a." if ok is None else ("ja" if ok else "nein")]
        for k, (wert, schwelle, ok) in b.abnahme.items()
    ]
    werte = [[k, v] for k, v in b.werte.items()]
    return "\n".join([
        f"## {b.modell} ({b.backend})",
        "",
        tabelle(["Abnahme", "Wert", "Schwelle", "erfüllt"], abn),
        "",
        tabelle(["Kennzahl", "Wert"], werte),
    ])  # fmt: skip


def top_fehler(b: Bewertung, n: int = 5) -> list[list[Any]]:
    """Die n sichersten Fehlentscheidungen (ohne Plantext, nur IDs und Optionen)."""
    falsch = [e for e in b.faelle if not e.richtig and e.verteilung and e.gewaehlt]
    falsch.sort(key=lambda e: -(e.verteilung or {}).get(e.gewaehlt or "", 0.0))
    return [
        [e.fall, e.gewaehlt, ", ".join(sorted(e.gold)), (e.verteilung or {}).get(e.gewaehlt or "")]
        for e in falsch[:n]
    ]
