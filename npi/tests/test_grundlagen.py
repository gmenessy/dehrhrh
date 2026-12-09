"""Dateiablage, Schemaprüfung, inhaltsfreies Logging, Konfiguration."""

from __future__ import annotations

import io
import json
import math
import tomllib
from pathlib import Path

import pytest

from npi import log
from npi.dateien import (
    haenge_jsonl,
    kanonisch,
    lies_jsonl,
    schreibe_toml,
    sha256_datei,
    sha256_obj,
    toml_text,
)
from npi.fehler import KonfigFehler
from npi.konfig import Ablage, Verbindung, pruefe_id, pruefe_lokal
from npi.schemapruefung import pruefe


def test_kanonisch_unabhaengig_von_reihenfolge() -> None:
    assert (
        kanonisch({"b": 1, "a": "ä"}) == kanonisch({"a": "ä", "b": 1}) == b'{"a":"\xc3\xa4","b":1}'
    )
    assert sha256_obj({"x": [1, 2]}).startswith("sha256:")
    with pytest.raises(ValueError, match="endlich"):
        kanonisch({"x": math.nan})


def test_toml_rundlauf(tmp_path: Path) -> None:
    daten = {
        "frage": {
            "id": "N1",
            "text": 'Zitat "x"\nzweite Zeile',
            "optionen": {"a_b": "k", "x y": "z"},
        },
        "state": {"felder": ["story"], "max_tokens": 1500, "anteil": 0.25, "an": True},
        "rolle": {"weiche:N1": {"modell": "m", "liste": [["a", "b"], ["c"]]}},
    }
    pfad = tmp_path / "x.toml"
    schreibe_toml(pfad, daten)
    assert tomllib.loads(pfad.read_text()) == daten
    with pytest.raises(TypeError):
        toml_text({"x": object()})


def test_jsonl(tmp_path: Path) -> None:
    pfad = tmp_path / "a.jsonl"
    haenge_jsonl(pfad, {"a": 1})
    haenge_jsonl(pfad, {"b": "ü"})
    assert list(lies_jsonl(pfad)) == [{"a": 1}, {"b": "ü"}]
    assert list(lies_jsonl(tmp_path / "fehlt.jsonl")) == []
    pfad.write_text("[1]\n")
    with pytest.raises(ValueError, match="kein Objekt"):
        list(lies_jsonl(pfad))
    pfad.write_text("{kaputt\n")
    with pytest.raises(ValueError, match="kein JSON"):
        list(lies_jsonl(pfad))
    assert sha256_datei(pfad).startswith("sha256:")


@pytest.mark.parametrize(
    ("daten", "fehler"),
    [
        ({"a": "ja", "n": 0.5, "l": ["x"]}, 0),
        ({"a": "vielleicht", "n": 0.5, "l": ["x"]}, 1),
        ({"n": 2, "l": []}, 3),
        ({"a": "ja", "n": True, "l": ["x"], "extra": 1}, 2),
        ([], 1),
    ],
)
def test_schemapruefung(daten: object, fehler: int) -> None:
    schema = {
        "type": "object",
        "properties": {
            "a": {"enum": ["ja", "nein"]},
            "n": {"type": "number", "minimum": 0, "maximum": 1},
            "l": {"type": "array", "items": {"type": "string", "maxLength": 3}, "minItems": 1},
        },
        "required": ["a", "n", "l"],
        "additionalProperties": False,
    }
    ergebnis = pruefe(daten, schema)
    assert len(ergebnis) == fehler
    assert all("vielleicht" not in e for e in ergebnis)  # keine Werte in Meldungen


def test_schemapruefung_anyof_und_laengen() -> None:
    s = {"anyOf": [{"type": "null"}, {"type": "string", "minLength": 2, "maxLength": 3}]}
    assert pruefe(None, s) == []
    assert pruefe("ab", s) == []
    assert pruefe("a", s)
    assert pruefe({"x": 1}, {"type": "object", "additionalProperties": {"type": "string"}})
    assert pruefe([1, 2, 3], {"type": "array", "maxItems": 2})
    assert pruefe(1, {"const": 2})
    assert pruefe(1, {"type": "integer"}) == []


def test_log_ohne_inhalte() -> None:
    puffer = io.StringIO()
    log.setze_ziel(puffer)
    log.ereignis(
        "x", modell="m", text="geheim", prompt="p", inhalt="i", token="t", anzahl=3, status=[1]
    )
    zeile = json.loads(puffer.getvalue())
    assert zeile == {"zeit": zeile["zeit"], "ereignis": "x", "modell": "m", "anzahl": 3}
    for feld in ("text", "prompt", "inhalt", "token", "status"):
        assert log.verworfen[feld] >= 1


def test_konfig(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for gut in ("http://127.0.0.1:8080", "http://localhost:9", "http://[::1]:8080"):
        pruefe_lokal(gut)
    for schlecht in ("http://10.0.0.1:8080", "http://example.org", "ftp://127.0.0.1"):
        with pytest.raises(KonfigFehler):
            pruefe_lokal(schlecht)
    monkeypatch.setenv("NPI_LLAMA_KEY", "sehr-geheim")
    monkeypatch.setenv("NPI_LLAMA_URL", "http://127.0.0.1:8081/")
    v = Verbindung.aus_umgebung()
    assert v.basis_url == "http://127.0.0.1:8081"
    assert "sehr-geheim" not in repr(v)
    for boese in ("../x", "", ".versteckt", "a/b", "ä"):
        with pytest.raises(KonfigFehler):
            pruefe_id(boese)
    monkeypatch.setenv("NPI_WURZEL", str(tmp_path))
    a = Ablage.aus_umgebung()
    assert a.weiche("N1_x") == tmp_path / "weichen" / "N1_x"
    assert a.berichte == tmp_path / "eval" / "berichte"
