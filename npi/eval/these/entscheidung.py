"""Entscheidungsregel B6: Zeilen von oben nach unten, die erste zutreffende entscheidet."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

DELTA_GO_PP = 10.0
DELTA_KNAPP_PP = 5.0
ALPHA = 0.05

ERGEBNISSE = {
    1: ("NO-GO", "Phase 2b; kein Nachtest"),
    2: ("NO-GO", "Phase 2b; kein Nachtest"),
    3: ("GO", "Phase 2a"),
    4: ("GO mit technischer Auflage", "Phase 2a beginnt mit Leistungspaket; kein Nachtest"),
    5: ("GO unter Vorbehalt", "Nachtest"),
    6: ("unentschieden", "Nachtest"),
}


@dataclass(frozen=True)
class Eingang:
    delta_pp: float  # Top-1(T) − Top-1(B0) in Prozentpunkten
    p: float  # exakter McNemar-Test
    sekundaer: Sequence[bool | None]  # S1–S3: besser / nicht besser / nicht anwendbar
    s4a: bool
    s4b: bool
    delta_echt_pp: float | None  # Δ nur auf echten test-Fällen


@dataclass(frozen=True)
class Entscheidung:
    zeile: int
    ergebnis: str
    folge: str
    sekundaer_besser: int
    sekundaer_anwendbar: int
    herabgestuft: bool
    begruendung: str


def sekundaer_besser(sekundaer: Sequence[bool | None]) -> tuple[int, int]:
    """Erfüllte Kriterien unter den anwendbaren."""
    anwendbar = [s for s in sekundaer if s is not None]
    return sum(1 for s in anwendbar if s), len(anwendbar)


def zeile(e: Eingang) -> int:
    besser, _ = sekundaer_besser(e.sekundaer)
    if e.delta_pp <= 0:
        return 1
    if e.delta_pp < DELTA_KNAPP_PP and besser <= 1:
        return 2
    if e.delta_pp >= DELTA_GO_PP and e.p < ALPHA:
        return 3 if e.s4a and e.s4b else 4
    if e.delta_pp >= DELTA_GO_PP and besser >= 2:  # noqa: PLR2004
        return 5
    return 6


def entscheide(e: Eingang) -> Entscheidung:
    nr = zeile(e)
    besser, anwendbar = sekundaer_besser(e.sekundaer)
    herab = False
    gruende = [
        f"Δ = {e.delta_pp:+.1f} pp, p = {e.p:.4f}, Sekundär besser {besser}/{anwendbar}, "
        f"S4a {'erfüllt' if e.s4a else 'verfehlt'}, S4b {'erfüllt' if e.s4b else 'verfehlt'}"
    ]
    if nr in {3, 4} and e.delta_echt_pp is not None and e.delta_echt_pp <= 0:
        herab = True
        gruende.append(f"Δ echt = {e.delta_echt_pp:+.1f} pp ≤ 0: Herabstufung auf Zeile 5")
        nr = 5
    ergebnis, folge = ERGEBNISSE[nr]
    return Entscheidung(nr, ergebnis, folge, besser, anwendbar, herab, "; ".join(gruende))


def nachtest(delta_pp: float, s4_erfuellt: bool) -> tuple[str, str]:
    """Entscheidung im Nachtest (B6): nur der neue Split zählt."""
    if delta_pp >= DELTA_GO_PP and s4_erfuellt:
        return "GO", "bestätigt, statistisch schwach"
    if delta_pp >= DELTA_GO_PP:
        return "GO mit technischer Auflage", "Zeile 4"
    return "NO-GO", "Phase 2b"
