"""`npi modelle` (US-13.1): liste, hole mit sha256, presets mit Budget, pruefen mit Exit 30."""

from __future__ import annotations

import hashlib
import json

import httpx
import pytest

from npi import modelle
from npi.attrappe import Attrappe
from npi.dateien import lies_toml, schreibe_toml
from npi.fehler import AufrufFehler, HashFehler, KonfigFehler, ModellFehler
from npi.konfig import Ablage
from npi.llm import Client
from tests.conftest import REGISTER

INHALT = b"GGUF" + b"\x00" * 1000
HASH = hashlib.sha256(INHALT).hexdigest()


def mit_hash(ablage: Ablage, wert: str) -> modelle.Register:
    daten = json.loads(json.dumps(REGISTER))
    daten["modell"]["klein"]["sha256"] = wert
    schreibe_toml(ablage.modelle / "register.toml", daten)
    return modelle.Register(ablage)


def download(inhalt: bytes, status: int = 200) -> httpx.MockTransport:
    def handler(r: httpx.Request) -> httpx.Response:
        assert str(r.url) == "https://huggingface.co/org/klein-GGUF/resolve/main/klein.gguf"
        return httpx.Response(status, content=inhalt)

    return httpx.MockTransport(handler)


def test_liste_markiert_nicht_kommerziell(ablage: Ablage) -> None:
    zeilen = modelle.liste(modelle.Register(ablage))
    nach_id = {z["id"]: z for z in zeilen}
    assert "nicht kommerziell" in nach_id["winzig"]["lizenz"]
    assert nach_id["klein"]["status"] == "ohne Hash"
    assert [z["id"] for z in zeilen][:3] == ["winzig", "klein", "gross"]  # nach Stufe


def test_hole_prueft_sha256(ablage: Ablage) -> None:
    with pytest.raises(AufrufFehler, match="sha256"):
        modelle.hole(modelle.Register(ablage), "klein", transport=download(INHALT))
    reg = mit_hash(ablage, f"sha256:{HASH}")
    stand: list[int] = []
    assert modelle.hole(reg, "klein", transport=download(INHALT), fortschritt=stand.append) == HASH
    assert (reg.gguf_ordner / "klein.gguf").read_bytes() == INHALT and stand[-1] == len(INHALT)
    assert modelle.hole(reg, "klein") == HASH  # vorhanden und geprüft
    assert "vorhanden" in modelle.liste(reg)[1]["status"]
    (reg.gguf_ordner / "klein.gguf").write_bytes(b"anders")
    with pytest.raises(HashFehler):
        modelle.hole(reg, "klein")


def test_hole_bricht_bei_abweichung_ab(ablage: Ablage) -> None:
    reg = mit_hash(ablage, HASH)
    with pytest.raises(HashFehler):
        modelle.hole(reg, "klein", transport=download(b"manipuliert"))
    assert not list(reg.gguf_ordner.glob("klein.gguf*"))  # nichts bleibt liegen
    with pytest.raises(ModellFehler, match="404"):
        modelle.hole(reg, "klein", transport=download(b"", 404))
    with pytest.raises(AufrufFehler, match="Quelle"):
        modelle.hole(reg, "gross", nur_hash_ermitteln=True)
    with pytest.raises(AufrufFehler, match="steht nicht"):
        modelle.hole(reg, "unbekannt")


def test_hash_ermitteln_im_spike(ablage: Ablage) -> None:
    reg = modelle.Register(ablage)
    assert modelle.hole(reg, "klein", nur_hash_ermitteln=True, transport=download(INHALT)) == HASH
    assert (reg.gguf_ordner / "klein.gguf.ungeprueft").exists()
    assert not (reg.gguf_ordner / "klein.gguf").exists()


def test_download_url() -> None:
    m = modelle.Modell("x", 1, "D1", "x.gguf", "systemone", "MIT", 1.0, quelle="https://h/x.gguf")
    assert modelle.download_url(m) == "https://h/x.gguf"


def test_presets_budget(ablage: Ablage) -> None:
    reg = modelle.Register(ablage)
    # Schätzung Datei × 1,3: klein 5,2 + erzeuger 6,5 = 11,7 GB > 11 GB
    with pytest.raises(AufrufFehler, match=r"klein\+erzeuger: 11.7 GB > Budget 11.0"):
        modelle.presets(reg, "m4-16", ablage)
    assert not (ablage.modelle / "presets.ini").exists()
    daten = lies_toml(ablage.modelle / "register.toml")
    daten["hardware"]["gemessen"] = {"budget_gb": 11.0, "aufschlag": 1.1}
    daten["hardware"]["drei"] = {
        "budget_gb": 99.0,
        "models_max": 2,
        "belegungen": [["klein", "gross", "erzeuger"]],
    }
    schreibe_toml(ablage.modelle / "register.toml", daten)
    reg = modelle.Register(ablage)
    text = modelle.presets(reg, "gemessen", ablage)
    assert "[klein]" in text and "[gross]" in text and "ctx-size = 8192" in text
    assert text.index("[klein]") < text.index("[gross]")
    assert (ablage.modelle / "presets.ini").read_text() == text
    with pytest.raises(AufrufFehler, match="mehr als 2"):
        modelle.presets(reg, "drei", ablage)
    with pytest.raises(AufrufFehler, match="unbekannt"):
        modelle.presets(reg, "m9", ablage)


def test_register_fehler(ablage: Ablage) -> None:
    (ablage.modelle / "register.toml").unlink()
    with pytest.raises(KonfigFehler):
        modelle.Register(ablage)
    schreibe_toml(ablage.modelle / "register.toml", {"modell": {"x": {"system": 1}}})
    with pytest.raises(KonfigFehler, match="unvollständig"):
        modelle.Register(ablage)
    (ablage.modelle / "zuordnung.toml").unlink()
    with pytest.raises(KonfigFehler, match="zuordnung"):
        modelle.rolle_modell(ablage, "decision")
    with pytest.raises(KonfigFehler, match="Belegungen"):
        modelle.belegungen(modelle.Register.__new__(modelle.Register), {}, ablage)


def test_rolle_erfuellt() -> None:
    assert modelle.rolle_erfuellt("decision", {"systemone_ok": True})
    assert modelle.rolle_erfuellt("weiche:N1", {"logprobs_ok": True, "marken_einzeltoken": True})
    assert not modelle.rolle_erfuellt("decision", {"logprobs_ok": True})
    assert modelle.rolle_erfuellt("generation", {"json_schema_ok": True})
    assert not modelle.rolle_erfuellt("schritt:story", {"systemone_ok": True})
    assert modelle.rolle_erfuellt("sonstiges", {})


async def test_pruefen(ablage: Ablage, client: Client, attrappe: Attrappe) -> None:
    reg = modelle.Register(ablage)
    ergebnis, ok = await modelle.pruefe(reg, client, ablage)
    assert ok
    assert ergebnis["klein"]["systemone_ok"] and ergebnis["klein"]["latenz_ziel_ok"]
    assert ergebnis["klein"]["rollen"] == ["decision"]
    assert ergebnis["erzeuger"]["json_schema_ok"] and ergebnis["erzeuger"]["logprobs_ok"]
    assert ergebnis["erzeuger"]["marken_einzeltoken"]
    assert ergebnis["_meta"]["build_info"] == "attrappe-0"
    assert json.loads((ablage.modelle / "faehigkeiten.json").read_text())["klein"]["rolle_ok"]
    assert "rolle ok" in modelle.liste(reg)[1]["status"]
    # Decision-Modell ohne /v1/systemone verfehlt seine Rolle → Exit 30 in der CLI
    attrappe.modelle["klein"].systemone = False
    ergebnis, ok = await modelle.pruefe(reg, client, ablage, nur="klein")
    assert not ok and ergebnis["klein"]["systemone_ok"] is False
    attrappe.modelle["erzeuger"].json_schema = False
    attrappe.modelle["erzeuger"].logprobs = False
    ergebnis, ok = await modelle.pruefe(reg, client, ablage, nur="erzeuger")
    assert not ok and ergebnis["erzeuger"]["json_schema_bestanden"] == 0
    del attrappe.modelle["gross"]
    ergebnis, ok = await modelle.pruefe(reg, client, ablage, nur="gross")
    assert not ok and not ergebnis["gross"]["rolle_ok"]


async def test_pruefen_speicher(ablage: Ablage, client: Client) -> None:
    import os  # noqa: PLC0415

    reg = modelle.Register(ablage)
    ergebnis, _ = await modelle.pruefe(
        reg, client, ablage, nur="klein", pid=os.getpid(), hardware="m4-16"
    )
    assert ergebnis["_meta"]["rss_gb"] is not None and ergebnis["_meta"]["speicher_ok"]
    assert modelle.rss_gb(-5) is None


async def test_spike_bericht(ablage: Ablage, client: Client, attrappe: Attrappe) -> None:
    from npi import spike  # noqa: PLC0415

    reg = mit_hash(ablage, HASH)
    ziel = ablage.wurzel / "docs" / "adr" / spike.ADR_NAME
    with pytest.raises(AufrufFehler, match="faehigkeiten"):
        spike.schreibe_bericht(reg, "m4-16", ziel, heute="2026-12-09")
    attrappe.modelle["gross"].systemone = False
    await modelle.pruefe(reg, client, ablage, hardware="m4-16")
    (reg.gguf_ordner).mkdir(parents=True, exist_ok=True)
    (reg.gguf_ordner / "klein.gguf").write_bytes(INHALT)
    (reg.gguf_ordner / "erz.gguf").write_bytes(b"anders")
    offen = spike.schreibe_bericht(reg, "m4-16", ziel, heute="2026-12-09")
    text = ziel.read_text()
    assert "Status: Entwurf" in text and "attrappe-0" in text
    assert f"`{HASH}` | stimmt" in text
    # Hash aus der Datei berechnet, nie erfunden; Modelle ohne Datei und Hash bleiben offen
    erz = modelle.Register(ablage).gguf_ordner / "erz.gguf"
    assert f"`{hashlib.sha256(erz.read_bytes()).hexdigest()}` | berechnet" in text
    assert any("gross" in p and "verfehlt" in p for p in offen)
    assert any("Speicher nicht gemessen" in p for p in offen)
    assert "## Entscheidung" in text
    # angenommenes ADR wird nicht überschrieben
    ziel.write_text(text.replace("Status: Entwurf", "Status: angenommen"))
    with pytest.raises(AufrufFehler, match="kein Entwurf"):
        spike.schreibe_bericht(reg, "m4-16", ziel, heute="2026-12-10")
