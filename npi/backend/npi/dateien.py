"""Dateiablage: kanonisches JSON, Hashes, JSONL, TOML schreiben, atomares Speichern."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import tomllib
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")


def kanonisch(obj: Any) -> bytes:
    """JSON mit sortierten Schlüsseln, ohne Leerraum, UTF-8; nur endliche Zahlen."""
    _pruefe_endlich(obj)
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _pruefe_endlich(obj: Any) -> None:
    if isinstance(obj, float) and not math.isfinite(obj):
        raise ValueError("nicht endliche Zahl")
    if isinstance(obj, Mapping):
        for wert in obj.values():
            _pruefe_endlich(wert)
    elif isinstance(obj, list | tuple):
        for wert in obj:
            _pruefe_endlich(wert)


def sha256_bytes(daten: bytes) -> str:
    return "sha256:" + hashlib.sha256(daten).hexdigest()


def sha256_obj(obj: Any) -> str:
    return sha256_bytes(kanonisch(obj))


def sha256_datei(pfad: Path) -> str:
    h = hashlib.sha256()
    with pfad.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return "sha256:" + h.hexdigest()


def schreibe_atomar(pfad: Path, inhalt: str | bytes) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    daten = inhalt.encode() if isinstance(inhalt, str) else inhalt
    fd, tmp = tempfile.mkstemp(dir=pfad.parent, prefix=f".{pfad.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(daten)
        Path(tmp).replace(pfad)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def lies_jsonl(pfad: Path) -> Iterator[dict[str, Any]]:
    if not pfad.exists():
        return
    with pfad.open(encoding="utf-8") as f:
        for nr, zeile in enumerate(f, 1):
            if zeile.strip():
                try:
                    obj = json.loads(zeile)
                except json.JSONDecodeError as e:
                    raise ValueError(f"{pfad.name}: Zeile {nr} ist kein JSON") from e
                if not isinstance(obj, dict):
                    raise ValueError(f"{pfad.name}: Zeile {nr} ist kein Objekt")
                yield obj


def jsonl_text(zeilen: Iterable[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(z, ensure_ascii=False, sort_keys=True) + "\n" for z in zeilen)


def schreibe_jsonl(pfad: Path, zeilen: Iterable[Mapping[str, Any]]) -> None:
    schreibe_atomar(pfad, jsonl_text(zeilen))


def haenge_jsonl(pfad: Path, zeile: Mapping[str, Any]) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("a", encoding="utf-8") as f:
        f.write(json.dumps(zeile, ensure_ascii=False, sort_keys=True) + "\n")


def lies_toml(pfad: Path) -> dict[str, Any]:
    with pfad.open("rb") as f:
        return tomllib.load(f)


def _schluessel(k: str) -> str:
    return k if _BARE_KEY.match(k) else json.dumps(k, ensure_ascii=False)


def _wert(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError("nicht endliche Zahl in TOML")
        return repr(v)
    if isinstance(v, str):
        if "\n" in v:
            return '"""\n' + v.replace("\\", "\\\\").replace('"""', '\\"\\"\\"') + '"""'
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list | tuple):
        return "[" + ", ".join(_wert(x) for x in v) + "]"
    if isinstance(v, Mapping):
        return "{ " + ", ".join(f"{_schluessel(k)} = {_wert(x)}" for k, x in v.items()) + " }"
    raise TypeError(f"Typ {type(v).__name__} nicht als TOML darstellbar")


def toml_text(daten: Mapping[str, Any]) -> str:
    """Schreibt verschachtelte Tabellen; Listen von Tabellen als Inline-Tabellen."""
    zeilen: list[str] = []

    def tabelle(pfad: list[str], inhalt: Mapping[str, Any]) -> None:
        skalare = {k: v for k, v in inhalt.items() if not isinstance(v, Mapping)}
        untertabellen = {k: v for k, v in inhalt.items() if isinstance(v, Mapping)}
        if pfad and (skalare or not untertabellen):
            if zeilen:
                zeilen.append("")
            zeilen.append("[" + ".".join(_schluessel(p) for p in pfad) + "]")
        for k, v in skalare.items():
            zeilen.append(f"{_schluessel(k)} = {_wert(v)}")
        for k, v in untertabellen.items():
            tabelle([*pfad, k], v)

    tabelle([], daten)
    return "\n".join(zeilen) + "\n"


def schreibe_toml(pfad: Path, daten: Mapping[str, Any]) -> None:
    text = toml_text(daten)
    tomllib.loads(text)  # Selbstprüfung: was wir schreiben, muss lesbar sein
    schreibe_atomar(pfad, text)
