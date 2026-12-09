"""Messgrößen gegen Handrechnungen (US-T.1: McNemar, AUROC, F1, α, κ)."""

from __future__ import annotations

import math

import pytest

from npi import metriken as m

A, B, K = frozenset({"a"}), frozenset({"b"}), frozenset({"keines"})


def test_mcnemar_exakt_handrechnung() -> None:
    # b richtig/a falsch 8-mal, a richtig/b falsch 1-mal: p = 2·(C(9,0)+C(9,1))/2^9
    a = [True] * 1 + [False] * 8 + [True] * 5 + [False] * 2
    b = [False] * 1 + [True] * 8 + [True] * 5 + [False] * 2
    r = m.mcnemar_exakt(a, b)
    assert (r.beide_richtig, r.nur_a, r.nur_b, r.beide_falsch) == (5, 1, 8, 2)
    assert r.p == pytest.approx(20 / 512)
    assert m.mcnemar_exakt([True], [True]).p == 1.0
    assert m.mcnemar_exakt([True] * 3, [False] * 3).p == pytest.approx(0.25)
    assert m.mcnemar_exakt([True, False], [False, True]).p == 1.0


def test_auroc() -> None:
    assert m.auroc([0.9, 0.8, 0.7, 0.6], [True, False, True, False]) == pytest.approx(0.75)
    assert m.auroc([0.5, 0.5], [True, False]) == 0.5
    assert m.auroc([0.9, 0.1], [True, True]) is None


def test_f1_auf_keines_und_makro() -> None:
    vorh = ["keines", "keines", "a", "a"]
    gold = [K, A, K, A]
    kw = m.klassen_werte(vorh, gold, "keines", ["a", "b", "keines"])
    assert (kw.tp, kw.fp, kw.fn) == (1, 1, 1)
    assert kw.f1 == pytest.approx(0.5)
    # nie keines gewählt: F1 = 0 (B4, S1)
    assert m.klassen_werte(["a", "a"], [K, A], "keines", ["a", "keines"]).f1 == 0.0
    assert m.makro_f1(vorh, gold, ["a", "b", "keines"]) == pytest.approx(0.5)
    assert m.makro_f1([], [], ["a"]) == 0.0
    # mehrere zulässige Muster: die gewählte zulässige Option zählt als richtig
    assert m.klassen_werte(["b"], [frozenset({"a", "b"})], "b", ["a", "b"]).tp == 1
    assert m.effektives_gold(None, frozenset({"b", "a"}), ["a", "b"]) == "a"


def test_top1_topk_nll_brier() -> None:
    assert m.top1(["a", None, "b"], [A, A, frozenset({"a", "b"})]) == pytest.approx(2 / 3)
    assert m.top1([], []) == 0.0
    v = [{"a": 0.2, "b": 0.5, "keines": 0.3}]
    assert m.top_k(v, [A], 1) == 0 and m.top_k(v, [A], 3) == 1
    assert m.top_k([None], [A], 3) == 0 and m.top_k([], [], 1) == 0
    assert m.nll([{"a": 0.5, "b": 0.5}], [A]) == pytest.approx(math.log(2))
    assert m.nll([{"a": 0.5, "b": 0.5}], [frozenset({"a", "b"})]) == pytest.approx(0.0)
    assert m.nll([], []) == 0
    assert m.brier([{"a": 1.0, "b": 0.0}], [A]) == 0.0
    assert m.brier([{"a": 1.0, "b": 0.0}], [frozenset({"a", "b"})]) == pytest.approx(0.5)
    assert m.brier([], []) == 0
    assert m.gleichverteilt(["a", "b"]) == {"a": 0.5, "b": 0.5}


def test_ece_bias_eindeutig_perzentil() -> None:
    assert m.ece([0.9, 0.9], [True, False], klassen=1) == pytest.approx(0.4)
    assert m.ece([], []) == 0.0
    assert m.ece([1.0, 0.0], [True, False], klassen=2) == pytest.approx(0.0)
    assert m.positions_bias([["a", "a", "a"], ["a", "b", "a"]]) == 0.5
    assert m.positions_bias([]) == 0.0
    assert m.eindeutige_konfidenzen([0.1, 0.10001, 0.2]) == 2
    assert m.perzentil([1, 2, 3, 4], 95) == pytest.approx(3.85)
    assert m.perzentil([5], 50) == 5
    with pytest.raises(ValueError, match="leer"):
        m.perzentil([], 50)


def test_masi_und_jaccard() -> None:
    x, xy, yz = frozenset("x"), frozenset("xy"), frozenset("yz")
    assert m.masi(x, x) == 0
    assert m.masi(x, xy) == pytest.approx(1 - 0.5 * 2 / 3)
    assert m.masi(xy, yz) == pytest.approx(1 - 1 / 9)
    assert m.masi(x, frozenset("z")) == 1
    assert m.jaccard(frozenset(), frozenset()) == 1.0


def test_krippendorff_alpha_handrechnung() -> None:
    # D_o = 2/6, D_e = 18/30 → α = 1 − (1/3)/(3/5) = 4/9
    einheiten = [[A, A], [A, B], [B, B]]
    assert m.krippendorff_alpha(einheiten) == pytest.approx(4 / 9)
    assert m.krippendorff_alpha([[A, A], [B, B]]) == pytest.approx(1.0)
    assert m.krippendorff_alpha([[A]]) is None
    assert m.krippendorff_alpha([[A, A], [A, A]]) == 1.0
    # Teilübereinstimmung zählt bei MASI teilweise
    teil = m.krippendorff_alpha([[A, frozenset({"a", "b"})], [B, B], [A, A]])
    assert teil is not None and 0.4 < teil < 1


def test_cohen_kappa() -> None:
    assert m.cohen_kappa([True, True, False, False], [True, False, False, False]) == pytest.approx(
        0.5
    )
    assert m.cohen_kappa([], []) is None
    assert m.cohen_kappa([True, True], [True, True]) == 1.0
