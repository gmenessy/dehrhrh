"""Messgrößen (D8, B4): F1, Makro-F1, NLL, Brier, ECE, AUROC, Positions-Bias, McNemar exakt,
Krippendorff's α mit MASI-Distanz, Jaccard, Cohens κ.

Gold-Labels sind Mengen zulässiger Optionen (ein Fall kann mehrere Muster zulassen).
Alle Funktionen sind rein und gegen Handrechnungen getestet.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations

Label = frozenset[str]
EPS = 1e-12


def treffer(gewaehlt: str | None, gold: Label) -> bool:
    return gewaehlt is not None and gewaehlt in gold


def effektives_gold(gewaehlt: str | None, gold: Label, reihenfolge: Sequence[str]) -> str:
    """Für Klassenmetriken: die gewählte Option, wenn zulässig, sonst die erste zulässige."""
    if gewaehlt is not None and gewaehlt in gold:
        return gewaehlt
    return min(gold, key=lambda o: reihenfolge.index(o) if o in reihenfolge else len(reihenfolge))


@dataclass(frozen=True)
class KlassenWerte:
    praezision: float
    recall: float
    f1: float
    tp: int
    fp: int
    fn: int


def klassen_werte(
    vorhersagen: Sequence[str | None], gold: Sequence[Label], klasse: str, optionen: Sequence[str]
) -> KlassenWerte:
    tp = fp = fn = 0
    for v, g in zip(vorhersagen, gold, strict=True):
        eff = effektives_gold(v, g, optionen)
        if v == klasse and eff == klasse:
            tp += 1
        elif v == klasse:
            fp += 1
        elif eff == klasse:
            fn += 1
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return KlassenWerte(p, r, f1, tp, fp, fn)


def makro_f1(
    vorhersagen: Sequence[str | None], gold: Sequence[Label], optionen: Sequence[str]
) -> float:
    """Mittel über Klassen, die im Gold oder in Vorhersagen vorkommen."""
    vorkommend = [
        o
        for o in optionen
        if any(o == effektives_gold(v, g, optionen) for v, g in zip(vorhersagen, gold, strict=True))
        or o in vorhersagen
    ]
    if not vorkommend:
        return 0.0
    werte = [klassen_werte(vorhersagen, gold, o, optionen).f1 for o in vorkommend]
    return sum(werte) / len(werte)


def top1(vorhersagen: Sequence[str | None], gold: Sequence[Label]) -> float:
    if not gold:
        return 0.0
    return sum(treffer(v, g) for v, g in zip(vorhersagen, gold, strict=True)) / len(gold)


def top_k(
    verteilungen: Sequence[Mapping[str, float] | None], gold: Sequence[Label], k: int
) -> float:
    if not gold:
        return 0.0
    n = 0
    for vert, g in zip(verteilungen, gold, strict=True):
        if vert and set(sorted(vert, key=lambda o: -vert[o])[:k]) & g:
            n += 1
    return n / len(gold)


def nll(verteilungen: Sequence[Mapping[str, float]], gold: Sequence[Label]) -> float:
    """Mittlere negative Log-Likelihood der zulässigen Menge."""
    werte = [
        -math.log(max(sum(v.get(o, 0.0) for o in g), EPS))
        for v, g in zip(verteilungen, gold, strict=True)
    ]
    return sum(werte) / len(werte) if werte else 0.0


def brier(verteilungen: Sequence[Mapping[str, float]], gold: Sequence[Label]) -> float:
    """Mehrklassen-Brier; Zielverteilung gleichmäßig über die zulässigen Optionen."""
    werte = []
    for v, g in zip(verteilungen, gold, strict=True):
        ziel = {o: (1 / len(g) if o in g else 0.0) for o in v}
        werte.append(sum((v[o] - ziel[o]) ** 2 for o in v))
    return sum(werte) / len(werte) if werte else 0.0


def gleichverteilt(optionen: Sequence[str]) -> dict[str, float]:
    return dict.fromkeys(optionen, 1 / len(optionen))


def ece(konfidenzen: Sequence[float], richtig: Sequence[bool], klassen: int = 10) -> float:
    """Expected Calibration Error mit adaptiven Klassen (gleich viele Fälle je Klasse)."""
    n = len(konfidenzen)
    if n == 0:
        return 0.0
    paare = sorted(zip(konfidenzen, richtig, strict=True))
    klassen = max(1, min(klassen, n))
    summe = 0.0
    for i in range(klassen):
        teil = paare[i * n // klassen : (i + 1) * n // klassen]
        if teil:
            mittel_k = sum(k for k, _ in teil) / len(teil)
            mittel_r = sum(r for _, r in teil) / len(teil)
            summe += len(teil) / n * abs(mittel_k - mittel_r)
    return summe


def auroc(werte: Sequence[float], positiv: Sequence[bool]) -> float | None:
    """Fläche unter der ROC-Kurve (Mann-Whitney, Gleichstände zählen halb).

    None, wenn eine der Klassen fehlt (dann nicht definiert).
    """
    pos = [w for w, p in zip(werte, positiv, strict=True) if p]
    neg = [w for w, p in zip(werte, positiv, strict=True) if not p]
    if not pos or not neg:
        return None
    rang = 0.0
    for p in pos:
        for q in neg:
            rang += 1.0 if p > q else 0.5 if p == q else 0.0
    return rang / (len(pos) * len(neg))


def eindeutige_konfidenzen(konfidenzen: Sequence[float], stellen: int = 4) -> int:
    return len({round(k, stellen) for k in konfidenzen})


def positions_bias(wahl_je_reihenfolge: Sequence[Sequence[str | None]]) -> float:
    """Anteil der Fälle, deren Top-1 nicht in allen Reihenfolgen gleich ist.

    Eingabe: je Fall die gewählte Option in jeder Reihenfolge.
    """
    if not wahl_je_reihenfolge:
        return 0.0
    wechsel = sum(1 for wahlen in wahl_je_reihenfolge if len(set(wahlen)) > 1)
    return wechsel / len(wahl_je_reihenfolge)


@dataclass(frozen=True)
class McNemar:
    beide_richtig: int
    nur_a: int  # a richtig, b falsch
    nur_b: int  # b richtig, a falsch
    beide_falsch: int
    p: float


def mcnemar_exakt(a_richtig: Sequence[bool], b_richtig: Sequence[bool]) -> McNemar:
    """Exakter zweiseitiger McNemar-Test (Binomialtest auf den diskordanten Paaren)."""
    paare = list(zip(a_richtig, b_richtig, strict=True))
    rr = sum(1 for a, b in paare if a and b)
    rf = sum(1 for a, b in paare if a and not b)
    fr = sum(1 for a, b in paare if b and not a)
    ff = len(paare) - rr - rf - fr
    n = rf + fr
    if n == 0:
        return McNemar(rr, rf, fr, ff, 1.0)
    k = min(rf, fr)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return McNemar(rr, rf, fr, ff, min(1.0, p))


def jaccard(a: Label, b: Label) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def masi(a: Label, b: Label) -> float:
    """MASI-Distanz (Passonneau 2006): 1 − Jaccard · Monotonie."""
    if a == b:
        m = 1.0
    elif a <= b or b <= a:
        m = 2 / 3
    elif a & b:
        m = 1 / 3
    else:
        m = 0.0
    return 1 - jaccard(a, b) * m


def krippendorff_alpha(
    einheiten: Sequence[Sequence[Label]], distanz: Callable[[Label, Label], float] = masi
) -> float | None:
    """Krippendorff's α für Mengen-Labels; je Einheit die Labels aller Kodierungen.

    Einheiten mit weniger als zwei Kodierungen zählen nicht. None, wenn nicht berechenbar.
    """
    paarbar = [list(u) for u in einheiten if len(u) >= 2]  # noqa: PLR2004
    n = sum(len(u) for u in paarbar)
    if n < 2:  # noqa: PLR2004
        return None
    d_o = 0.0
    for u in paarbar:
        m = len(u)
        d_o += sum(distanz(a, b) for i, a in enumerate(u) for j, b in enumerate(u) if i != j) / (
            m - 1
        )
    d_o /= n
    alle = [w for u in paarbar for w in u]
    d_e = sum(distanz(a, b) for a, b in combinations(alle, 2)) * 2 / (n * (n - 1))
    if d_e == 0:
        return 1.0 if d_o == 0 else None
    return 1 - d_o / d_e


def cohen_kappa(a: Sequence[bool], b: Sequence[bool]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(1 for x, y in zip(a, b, strict=True) if x == y) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    if pe == 1:
        return 1.0 if po == 1 else None
    return (po - pe) / (1 - pe)


def perzentil(werte: Sequence[float], q: float) -> float:
    """Perzentil mit linearer Interpolation (q in [0, 100])."""
    if not werte:
        raise ValueError("leere Liste")
    s = sorted(werte)
    pos = (len(s) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)
