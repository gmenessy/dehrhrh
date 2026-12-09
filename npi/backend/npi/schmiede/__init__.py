"""`npi schmiede` (D3): System-One-Prompts per Lehrer-LLM entwerfen, optimieren, prüfen, freigeben.

Schutzregeln: Der Lehrer sieht nie test-Fälle; die Optionsliste ist unveränderlich;
K1-Vorschläge für Sicherheitsweichen werden nie übernommen; Lehrer-Ausgaben laufen über
JSON-Schema; jede Runde wird protokolliert; `weiche.toml` entsteht nur mit Bestätigung.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from npi.dateien import lies_toml, schreibe_toml
from npi.fehler import AufrufFehler, KonfigFehler
from npi.konfig import Ablage, pruefe_id
from npi.weiche import Weiche

VAL_ANTEIL = 0.20


@dataclass(frozen=True)
class Beschreibung:
    """Kurze Beschreibung einer Weiche: Ausgangspunkt für den Lehrer (Schritt „neu“)."""

    id: str
    typ: str
    frage: str
    optionen: dict[str, str]
    keine_option: str | None
    schutz_option: str | None
    geordnet: bool
    state_felder: tuple[str, ...]
    sicherheitsweiche: bool

    @classmethod
    def lade(cls, pfad: Path) -> Beschreibung:
        if not pfad.exists():
            raise AufrufFehler(f"{pfad} fehlt; zuerst `npi schmiede neu`")
        d = lies_toml(pfad)
        w = d["weiche"]
        return cls(
            id=str(w["id"]), typ=str(w["typ"]), frage=str(w["frage"]),
            optionen={str(k): str(v) for k, v in d["optionen"].items()},
            keine_option=w.get("keine_option"), schutz_option=w.get("schutz_option"),
            geordnet=bool(w.get("geordnet", False)),
            state_felder=tuple(w.get("state_felder", ["text"])),
            sicherheitsweiche=bool(w.get("sicherheitsweiche", False)),
        )  # fmt: skip

    def speichere(self, pfad: Path) -> None:
        w: dict[str, Any] = {
            "id": self.id, "typ": self.typ, "frage": self.frage, "geordnet": self.geordnet,
            "state_felder": list(self.state_felder), "sicherheitsweiche": self.sicherheitsweiche,
        }  # fmt: skip
        if self.keine_option:
            w["keine_option"] = self.keine_option
        if self.schutz_option:
            w["schutz_option"] = self.schutz_option
        schreibe_toml(pfad, {"weiche": w, "optionen": self.optionen})


class Werkstatt:
    """Dateien einer Weiche unter weichen/<id>/."""

    def __init__(self, ablage: Ablage, weiche_id: str) -> None:
        self.id = pruefe_id(weiche_id)
        self.ordner = ablage.weiche(weiche_id)
        self.kandidaten = self.ordner / "kandidaten"

    @property
    def beschreibung(self) -> Beschreibung:
        return Beschreibung.lade(self.ordner / "beschreibung.toml")

    def kandidat(self, cid: str) -> Weiche:
        pfad = self.kandidaten / f"{pruefe_id(cid)}.toml"
        if not pfad.exists():
            raise AufrufFehler(f"Kandidat {cid} fehlt")
        return Weiche.lade(pfad)

    def speichere_kandidat(self, cid: str, w: Weiche) -> None:
        basis = self.beschreibung
        if list(w.optionen) and set(w.optionen) != set(basis.optionen):
            raise KonfigFehler("Optionsliste ist unveränderlich")
        w.speichere(self.kandidaten / f"{pruefe_id(cid)}.toml")


def teile_dev(
    faelle: Sequence[Mapping[str, Any]], seed: int, anteil: float = VAL_ANTEIL
) -> tuple[list[Mapping[str, Any]], list[Mapping[str, Any]]]:
    """Deterministische Aufteilung von dev in Optimierung (train) und Prüfung (val)."""

    def schluessel(f: Mapping[str, Any]) -> str:
        return hashlib.sha256(f"{seed}:{f['id']}".encode()).hexdigest()

    sortiert = sorted(faelle, key=schluessel)
    n_val = max(1, round(anteil * len(sortiert))) if len(sortiert) > 1 else 0
    return list(sortiert[n_val:]), list(sortiert[:n_val])
