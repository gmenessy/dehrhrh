"""Konfiguration des Thesen-Laufs (eval/these/these.toml) und Einfrierung (B, Kopf)."""

from __future__ import annotations

import datetime as dt
import subprocess  # nosec - nur `git rev-parse` mit festen Argumenten
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from npi.dateien import lies_toml, schreibe_toml, sha256_datei
from npi.fehler import AufrufFehler, KonfigFehler
from npi.gold import GoldSet
from npi.konfig import Ablage
from npi.llm import Backend
from npi.modelle import rolle_modell
from npi.weiche import Weiche

KANONISCH = "kanonisch"
REIHENFOLGEN = ("kanonisch", "umgekehrt", "rotiert")


@dataclass(frozen=True)
class System:
    kuerzel: str
    verfahren: Literal["freitext", "weiche"]
    modell: str
    backend: Backend
    weiche: Path | None = None
    optional: bool = False


@dataclass(frozen=True)
class B0Konfig:
    prompt: Path
    patterns: Path
    schwelle: float


@dataclass(frozen=True)
class TheseKonfig:
    ablage: Ablage
    version: str
    versuchsplan: Path
    goldset: GoldSet
    urteile_runde: str
    story_modell: str
    b0: B0Konfig
    systeme: dict[str, System]
    speicher_budget_gb: float
    latenz_ziel_ms: float
    daten: dict[str, Any] = field(default_factory=dict)

    @property
    def ordner(self) -> Path:
        return self.ablage.wurzel / "eval" / "these"

    @property
    def einfrierung_pfad(self) -> Path:
        return self.ordner / "einfrierung.toml"

    def weiche(self, kuerzel: str) -> Weiche:
        s = self.systeme[kuerzel]
        if s.weiche is None:
            raise KonfigFehler(f"{kuerzel} hat keine Weiche")
        return Weiche.lade(s.weiche)


def _modell(ablage: Ablage, wert: str) -> str:
    """`rolle:<name>` wird über modelle/zuordnung.toml aufgelöst (F2.4)."""
    return rolle_modell(ablage, wert[6:]) if wert.startswith("rolle:") else wert


def lade(ablage: Ablage, pfad: Path | None = None) -> TheseKonfig:
    pfad = pfad or ablage.wurzel / "eval" / "these" / "these.toml"
    if not pfad.exists():
        raise KonfigFehler(f"{pfad} fehlt")
    d = lies_toml(pfad)
    t, b0 = d["these"], d["b0"]
    w = ablage.wurzel

    def rel(p: str) -> Path:
        return (w / p).resolve()

    systeme = {
        "B0": System("B0", "freitext", _modell(ablage, b0["modell"]), "systemone"),
    }
    for k, s in d.get("system", {}).items():
        systeme[k] = System(
            k,
            "weiche",
            _modell(ablage, s["modell"]),
            s.get("backend", "systemone"),
            rel(s["weiche"]),
            bool(s.get("optional", False)),
        )
    for pflicht in ("B1", "T"):
        if pflicht not in systeme:
            raise KonfigFehler(f"System {pflicht} fehlt in these.toml")
    return TheseKonfig(
        ablage=ablage, version=str(t["version"]), versuchsplan=rel(t["versuchsplan"]),
        goldset=GoldSet(ablage.goldset(t["goldset"])), urteile_runde=str(t["urteile_runde"]),
        story_modell=_modell(ablage, t["story_modell"]),
        b0=B0Konfig(rel(b0["prompt"]), rel(b0["patterns"]), float(b0.get("schwelle", 0.4))),
        systeme=systeme, speicher_budget_gb=float(t.get("speicher_budget_gb", 11.0)),
        latenz_ziel_ms=float(t.get("latenz_ziel_ms", 300.0)), daten=d,
    )  # fmt: skip


def git_commit(wurzel: Path) -> str | None:
    try:
        aus = subprocess.run(
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            cwd=wurzel, capture_output=True, text=True, check=True, timeout=10,
        )  # fmt: skip
        return aus.stdout.strip() or None
    except (subprocess.SubprocessError, OSError):
        return None


def fingerabdruck(k: TheseKonfig) -> dict[str, Any]:
    """Alles, was nach dem Einfrieren nicht mehr wechseln darf."""
    for p in (k.versuchsplan, k.b0.prompt, k.b0.patterns):
        if not p.exists():
            raise KonfigFehler(f"{p} fehlt")
    systeme = {}
    for kuerzel, s in sorted(k.systeme.items()):
        eintrag: dict[str, Any] = {"modell": s.modell, "backend": s.backend}
        if s.weiche is not None:
            if not s.weiche.exists():
                if s.optional:
                    continue
                raise KonfigFehler(f"{kuerzel}: {s.weiche} fehlt")
            eintrag["prompt_hash"] = Weiche.lade(s.weiche).prompt_hash
        systeme[kuerzel] = eintrag
    return {
        "version": k.version,
        "versuchsplan_sha256": sha256_datei(k.versuchsplan),
        "test_sha256": k.goldset.split_info()["test_sha256"],
        "b0_prompt_sha256": sha256_datei(k.b0.prompt),
        "b0_patterns_sha256": sha256_datei(k.b0.patterns),
        "b0_schwelle": k.b0.schwelle,
        "story_modell": k.story_modell,
        "systeme": systeme,
    }


def einfrieren(k: TheseKonfig) -> dict[str, Any]:
    if k.einfrierung_pfad.exists():
        raise AufrufFehler("Versuchsplan ist bereits eingefroren; Änderungen nur als neue Version")
    if not k.goldset.versiegelt:
        raise AufrufFehler("test-Split ist nicht versiegelt")
    daten = {
        "einfrierung": {
            "am": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "commit": git_commit(k.ablage.wurzel) or "unbekannt",
        },
        "fingerabdruck": fingerabdruck(k),
    }
    schreibe_toml(k.einfrierung_pfad, daten)
    return daten


def pruefe_eingefroren(k: TheseKonfig) -> dict[str, Any]:
    if not k.einfrierung_pfad.exists():
        raise AufrufFehler("Versuchsplan nicht eingefroren: erst `python -m eval.these einfrieren`")
    gespeichert = lies_toml(k.einfrierung_pfad)
    ist = fingerabdruck(k)
    soll = gespeichert["fingerabdruck"]
    abweichend = sorted(x for x in set(soll) | set(ist) if soll.get(x) != ist.get(x))
    if abweichend:
        raise AufrufFehler("seit dem Einfrieren verändert: " + ", ".join(abweichend))
    return gespeichert
