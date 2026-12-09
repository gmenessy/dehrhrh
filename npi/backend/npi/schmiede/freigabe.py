"""Schritt 5 „Freigabe“: Bericht, Diff und Top-5-Fehler; erst nach Bestätigung werden
`weiche.toml` und `marken-prompt.md` geschrieben. Ein vorhandenes Kalibrierungsprofil verfällt."""

from __future__ import annotations

import datetime as dt
import difflib
import json
from typing import Any

from npi import log
from npi.berichte import tabelle
from npi.dateien import schreibe_atomar, sha256_obj, toml_text
from npi.fehler import AufrufFehler
from npi.gold import GoldSet
from npi.schmiede import Werkstatt
from npi.weiche import Weiche, marken_prompt_md


def bericht(
    werkstatt: Werkstatt,
    kandidat: str,
    pruefung: dict[str, Any],
    neu: Weiche,
    alt: Weiche | None,
) -> str:
    eintrag = pruefung["kandidaten"].get(kandidat, {})
    zeilen = []
    fehler: list[list[Any]] = []
    for modell, d in eintrag.get("modelle", {}).items():
        w = d["werte"]
        zeilen.append(
            [
                modell,
                d["backend"],
                w.get("genauigkeit"),
                w.get("makro_f1"),
                w.get("nll"),
                w.get("positions_bias"),
                w.get("praezision_schutz"),
                "ja" if d["bestanden"] else "nein",
            ]
        )
        fehler = fehler or d.get("top_fehler", [])
    alt_text = toml_text(alt.als_toml()).splitlines() if alt else []
    diff = "\n".join(
        difflib.unified_diff(
            alt_text,
            toml_text(neu.als_toml()).splitlines(),
            "weiche.toml (alt)",
            "weiche.toml (neu)",
            lineterm="",
        )
    )
    return "\n".join([
        f"# Freigabe {werkstatt.id}",
        "",
        f"- Kandidat: `{kandidat}`",
        f"- prompt_hash: `{neu.prompt_hash}`",
        f"- Prüfteil: {len(pruefung.get('val_faelle', []))} dev-Fälle (nie optimiert)",
        "- Wirkung nach Freigabe: beratend (bis zu einem Kalibrierungsprofil)",
        "",
        "## Prüfung",
        "",
        tabelle(["Modell", "Backend", "Genauigkeit", "Makro-F1", "NLL", "Bias",
                 "Präzision Schutz", "bestanden"], zeilen),
        "",
        "## Top-5-Fehler",
        "",
        tabelle(["Fall", "gewählt", "zulässig", "Konfidenz"], fehler) if fehler else "(keine)",
        "",
        "## Diff",
        "",
        "```diff",
        diff or "(keine Änderung)",
        "```",
    ]) + "\n"  # fmt: skip


def freigeben(
    werkstatt: Werkstatt,
    goldset: GoldSet,
    *,
    kandidat: str | None = None,
    bestaetigt: bool = False,
    heute: dt.date | None = None,
) -> tuple[str, bool]:
    """Gibt (Bericht, geschrieben) zurück. Ohne Bestätigung wird nichts überschrieben."""
    pfad_pruefung = werkstatt.ordner / "pruefung.json"
    if not pfad_pruefung.exists():
        raise AufrufFehler("erst `npi schmiede pruefen` ausführen")
    pruefung = json.loads(pfad_pruefung.read_text(encoding="utf-8"))
    if kandidat is None:
        if not pruefung.get("empfehlung"):
            raise AufrufFehler("kein Kandidat besteht die Abnahme; --kandidat angeben")
        kandidat = str(pruefung["empfehlung"]["kandidat"])
    if kandidat not in pruefung["kandidaten"]:
        raise AufrufFehler(f"Kandidat {kandidat} wurde nicht geprüft")
    k = werkstatt.kandidat(kandidat)
    if k.prompt_hash != pruefung["kandidaten"][kandidat]["prompt_hash"]:
        raise AufrufFehler("Kandidat seit der Prüfung verändert; erneut prüfen")
    ziel = werkstatt.ordner / "weiche.toml"
    alt = Weiche.lade(ziel) if ziel.exists() else None
    datum = (heute or dt.date.today()).isoformat()
    empfehlung = pruefung.get("empfehlung") or {}
    neu = k.mit(meta={
        **{x: y for x, y in k.meta.items() if x not in {"status", "prompt_hash"}},
        "status": "freigegeben", "wirkung": "beratend", "kandidat": kandidat,
        "version": int(alt.meta.get("version", 0)) + 1 if alt else 1,
        "freigegeben_am": datum,
        "dev_hash": sha256_obj(sorted(str(f["id"]) for f in goldset.dev_faelle())),
        **({"schueler": empfehlung["modell"]} if empfehlung.get("kandidat") == kandidat else {}),
    })  # fmt: skip
    text = bericht(werkstatt, kandidat, pruefung, neu, alt)
    schreibe_atomar(werkstatt.ordner / "bericht.md", text)
    if not bestaetigt:
        return text, False
    neu.speichere(ziel)
    schreibe_atomar(werkstatt.ordner / "marken-prompt.md", marken_prompt_md(neu))
    profil = werkstatt.ordner / "profil.json"
    if profil.exists():
        profil.replace(werkstatt.ordner / f"profil.verfallen-{datum}.json")
    log.ereignis("schmiede_freigabe", weiche=werkstatt.id, kandidat=kandidat, hash=neu.prompt_hash)
    return text, True
