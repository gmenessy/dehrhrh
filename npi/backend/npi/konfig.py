"""Pfade und Verbindungsdaten. Modellnamen stehen nie hier, nur in modelle/zuordnung.toml."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from npi.fehler import KonfigFehler

STANDARD_URL = "http://127.0.0.1:8080"


@dataclass(frozen=True)
class Ablage:
    """Dateiablage nach D1: modelle/, weichen/, gold/, eval/berichte/."""

    wurzel: Path

    @property
    def modelle(self) -> Path:
        return self.wurzel / "modelle"

    @property
    def weichen(self) -> Path:
        return self.wurzel / "weichen"

    @property
    def gold(self) -> Path:
        return self.wurzel / "gold"

    @property
    def berichte(self) -> Path:
        return self.wurzel / "eval" / "berichte"

    def weiche(self, weiche_id: str) -> Path:
        return self.weichen / pruefe_id(weiche_id)

    def goldset(self, name: str) -> Path:
        return self.gold / pruefe_id(name)

    @classmethod
    def aus_umgebung(cls) -> Ablage:
        return cls(Path(os.environ.get("NPI_WURZEL", ".")).resolve())


def pruefe_id(wert: str) -> str:
    """Bezeichner für Dateipfade: verhindert Pfadausbruch (C9)."""
    erlaubt = wert.replace("_", "").replace("-", "").replace(".", "")
    if not wert or not erlaubt.isascii() or not erlaubt.isalnum() or wert.startswith("."):
        raise KonfigFehler(f"ungültiger Bezeichner: {wert!r}")
    return wert


@dataclass(frozen=True)
class Verbindung:
    basis_url: str
    api_key: str | None

    @classmethod
    def aus_umgebung(cls) -> Verbindung:
        url = os.environ.get("NPI_LLAMA_URL", STANDARD_URL)
        pruefe_lokal(url)
        return cls(url.rstrip("/"), os.environ.get("NPI_LLAMA_KEY") or None)

    def __repr__(self) -> str:  # Schlüssel nie ausgeben
        return (
            f"Verbindung(basis_url={self.basis_url!r}, api_key={'***' if self.api_key else None})"
        )


def pruefe_lokal(url: str) -> None:
    """llama-server läuft nur auf Loopback (C1, C9)."""
    teile = urlsplit(url)
    host = teile.hostname or ""
    if teile.scheme not in {"http", "https"}:
        raise KonfigFehler("NPI_LLAMA_URL braucht http oder https")
    if host == "localhost":
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise KonfigFehler("NPI_LLAMA_URL muss auf 127.0.0.1 oder localhost zeigen")
