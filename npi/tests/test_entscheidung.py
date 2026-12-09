"""Jede Zeile der Entscheidungstabelle B6 gegen konstruierte Fälle; Konfidenz-Umrechnung B4."""

from __future__ import annotations

import pytest

from eval.these.entscheidung import Eingang, entscheide, nachtest, sekundaer_besser
from eval.these.systeme import b0_konfidenz


def e(
    delta: float,
    p: float = 0.01,
    sek: tuple[bool | None, ...] = (True, True, True),
    s4a: bool = True,
    s4b: bool = True,
    echt: float | None = 5.0,
) -> Eingang:
    return Eingang(delta, p, sek, s4a, s4b, echt)


@pytest.mark.parametrize(
    ("eingang", "zeile", "ergebnis"),
    [
        (e(0.0), 1, "NO-GO"),
        (e(-3.0, sek=(True, True, True)), 1, "NO-GO"),
        (e(4.9, sek=(True, False, None)), 2, "NO-GO"),
        (e(4.9, sek=(True, True, None)), 6, "unentschieden"),
        (e(10.0, p=0.049), 3, "GO"),
        (e(10.0, p=0.01, s4a=False), 4, "GO mit technischer Auflage"),
        (e(15.0, p=0.01, s4b=False), 4, "GO mit technischer Auflage"),
        (e(12.0, p=0.05, sek=(True, True, False)), 5, "GO unter Vorbehalt"),
        (e(12.0, p=0.2, sek=(True, None, False)), 6, "unentschieden"),
        (e(7.0, p=0.01), 6, "unentschieden"),
        (e(5.0, sek=(False, False, None)), 6, "unentschieden"),
    ],
)
def test_zeilen(eingang: Eingang, zeile: int, ergebnis: str) -> None:
    ent = entscheide(eingang)
    assert (ent.zeile, ent.ergebnis) == (zeile, ergebnis)


def test_herabstufung_echt_vs_synthetisch() -> None:
    for s4a in (True, False):
        ent = entscheide(e(20.0, s4a=s4a, echt=0.0))
        assert ent.zeile == 5 and ent.herabgestuft
    assert not entscheide(e(20.0, echt=None)).herabgestuft
    assert entscheide(e(20.0, echt=1.0)).zeile == 3


def test_sekundaer_zaehlt_nur_anwendbare() -> None:
    assert sekundaer_besser([True, None, None]) == (1, 1)
    assert sekundaer_besser([True, True, None]) == (2, 2)
    assert sekundaer_besser([None, None, None]) == (0, 0)


def test_nachtest() -> None:
    assert nachtest(10.0, True)[0] == "GO"
    assert nachtest(10.0, False)[0] == "GO mit technischer Auflage"
    assert nachtest(9.9, True)[0] == "NO-GO"


def test_b0_konfidenz_umrechnung() -> None:
    assert b0_konfidenz("muster", 0.8, keines=False) == 0.8
    assert b0_konfidenz("keines", 0.3, keines=True) == pytest.approx(0.7)
    assert b0_konfidenz("keines", None, keines=True) == 1.0
    assert b0_konfidenz("muster", None, keines=False) == 0.0
