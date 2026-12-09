"""Vergleichssysteme (B2): B0 Freitext-Matcher und Weichen-Systeme B1, T, R, E.

B0 folgt dem Vertrag des heutigen Matchers: Prompt-Datei unverändert, JSON-Schema, selbst
gemeldeter `match_score`, Schwelle 0,4 → `keines`. Die Konfidenz c folgt B4.
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from eval.these.konfig import B0Konfig, System
from npi.fehler import KeineVerteilung, ModellFehler, SchemaFehler
from npi.llm import Client
from npi.weiche import Weiche

KEINES = "keines"


@dataclass(frozen=True)
class Antwort:
    gewaehlt: str | None  # None = technisch gescheitert
    konfidenz: float | None
    verteilung: dict[str, float] | None
    dauer_ms: float | None
    fehler: str | None = None
    roh_score: float | None = None


def lade_patterns(pfad: Any) -> list[dict[str, Any]]:
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    eintraege = daten.get("patterns", daten) if isinstance(daten, dict) else daten
    return sorted(eintraege, key=lambda p: str(p.get("pattern_id") or p.get("id")))


def patterns_summary(patterns: Sequence[dict[str, Any]], reihenfolge: Sequence[str]) -> str:
    nach_id = {str(p.get("pattern_id") or p.get("id")): p for p in patterns}
    zeilen = []
    for pid in reihenfolge:
        p = nach_id[pid]
        beschreibung = p.get("planning_pattern") or p.get("beschreibung") or p.get("name") or ""
        zeilen.append(f"- {pid}: {beschreibung}")
    return "\n".join(zeilen)


def b0_schema(ids: Sequence[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "selected_pattern_id": {"anyOf": [{"enum": list(ids)}, {"type": "null"}]},
            "match_score": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
            "match_reasons": {"type": "array", "items": {"type": "string"}},
            "limits": {"type": "array", "items": {"type": "string"}},
            "reason_if_none": {"type": ["string", "null"]},
        },
        "required": ["selected_pattern_id", "match_score"],
    }


def b0_konfidenz(gewaehlt: str, score: float | None, keines: bool) -> float:
    """B4: Muster → match_score; keines → 1 − Score des besten genannten Musters, ohne Score 1."""
    if not keines:
        return min(1.0, max(0.0, score or 0.0))
    if score is None:
        return 1.0
    return min(1.0, max(0.0, 1.0 - score))


class FreitextMatcher:
    """B0. Prompt-Datei unverändert; Platzhalter {{planning_story}} und {{patterns_summary}}."""

    def __init__(self, k: B0Konfig, modell: str) -> None:
        self.prompt = k.prompt.read_text(encoding="utf-8")
        self.patterns = lade_patterns(k.patterns)
        self.ids = [str(p.get("pattern_id") or p.get("id")) for p in self.patterns]
        self.schwelle = k.schwelle
        self.modell = modell

    @property
    def kanonisch(self) -> list[str]:
        return [*self.ids, KEINES]

    async def antworte(self, client: Client, story: str, reihenfolge: Sequence[str]) -> Antwort:
        muster = [o for o in reihenfolge if o != KEINES]
        inhalt = self.prompt.replace("{{planning_story}}", story).replace(
            "{{patterns_summary}}", patterns_summary(self.patterns, muster)
        )
        start = time.perf_counter()
        try:
            obj = await client.schema(
                self.modell,
                [{"role": "user", "content": inhalt}],
                b0_schema(self.ids),
                name="pattern_match",
                max_tokens=600,
            )
        except (SchemaFehler, ModellFehler) as e:
            return Antwort(None, None, None, None, type(e).__name__)
        dauer = (time.perf_counter() - start) * 1000
        sel, score = obj.get("selected_pattern_id"), obj.get("match_score")
        keines = sel is None or score is None or score < self.schwelle
        gewaehlt = KEINES if keines else str(sel)
        return Antwort(gewaehlt, b0_konfidenz(gewaehlt, score, keines), None, dauer, None, score)


class WeichenSystem:
    def __init__(self, s: System, w: Weiche) -> None:
        self.system = s
        self.weiche = w

    @property
    def kanonisch(self) -> list[str]:
        return self.weiche.kanonisch

    async def antworte(self, client: Client, story: str, reihenfolge: Sequence[str]) -> Antwort:
        w = self.weiche
        try:
            v = (
                await client.entscheide(
                    self.system.modell,
                    w.state({"story": story, "text": story}),
                    {w.id: w.frage(reihenfolge)},
                    backend=self.system.backend,
                )
            )[w.id]
        except (KeineVerteilung, ModellFehler) as e:
            return Antwort(None, None, None, None, type(e).__name__)
        return Antwort(v.gewaehlt, v.konfidenz, v.werte, v.dauer_ms)


def reihenfolgen(kanonisch: Sequence[str]) -> dict[str, list[str]]:
    """Kanonisch zählt; umgekehrt und rotiert nur für den Positions-Bias (B2)."""
    k = list(kanonisch)
    h = len(k) // 2
    return {"kanonisch": k, "umgekehrt": k[::-1], "rotiert": k[h:] + k[:h]}
