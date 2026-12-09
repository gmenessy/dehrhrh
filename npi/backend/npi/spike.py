"""Spike-Bericht (US-5.0): Entwurf von `docs/adr/0001-modelle-m4.md` aus gemessenen Werten.

Quelle sind ausschließlich `modelle/faehigkeiten.json` (aus `npi modelle pruefen`), das Register
und lokal vorhandene GGUF-Dateien. Fehlende Messwerte erscheinen als offene Punkte; Hashes werden
nur aus der Datei berechnet oder aus dem Register übernommen, nie erfunden.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from npi.berichte import tabelle, zahl
from npi.dateien import schreibe_atomar, sha256_datei
from npi.fehler import AufrufFehler
from npi.modelle import (
    LATENZ_ZIEL_MS,
    SPEICHER_AUFSCHLAG,
    Register,
    belegungen,
    lies_faehigkeiten,
    lies_zuordnung,
)

ADR_NAME = "0001-modelle-m4.md"
ENTWURF = "Status: Entwurf"


def _ja_nein(wert: Any) -> str:
    if wert is None:
        return "–"
    return "ja" if wert else "**nein**"


def gguf_hashes(register: Register, ids: list[str]) -> list[dict[str, str]]:
    """Registrierter und (falls Datei vorhanden) berechneter sha256 je Modell."""
    zeilen = []
    for mid in ids:
        m = register.modell(mid)
        pfad = register.gguf_ordner / m.datei
        berechnet = sha256_datei(pfad).removeprefix("sha256:") if pfad.is_file() else ""
        registriert = m.sha256.removeprefix("sha256:").lower()
        if berechnet and registriert:
            status = "stimmt" if berechnet == registriert else "**ABWEICHUNG**"
        elif berechnet:
            status = "berechnet, Quelle prüfen und ins Register eintragen"
        elif registriert:
            status = "registriert, Datei nicht lokal"
        else:
            status = "**fehlt**"
        zeilen.append(
            {
                "modell": mid,
                "datei": m.datei,
                "sha256": berechnet or registriert or "–",
                "status": status,
            }
        )
    return zeilen


def bericht(register: Register, hardware: str, *, heute: str) -> tuple[str, list[str]]:
    """Liefert (Markdown, offene Punkte)."""
    f = lies_faehigkeiten(register.ablage)
    if not f:
        raise AufrufFehler("modelle/faehigkeiten.json fehlt; erst `npi modelle pruefen` ausführen")
    meta: dict[str, Any] = f.get("_meta", {})
    hw = register.hardware(hardware)
    budget = float(hw["budget_gb"])
    aufschlag = float(hw.get("aufschlag", SPEICHER_AUFSCHLAG))
    gemessen = sorted(k for k in f if not k.startswith("_"))
    offen: list[str] = []

    build = meta.get("build_info")
    if not build:
        offen.append("llama.cpp-Build-Nummer fehlt (`/props` lieferte keine `build_info`).")
    if meta.get("hardware") not in {None, hardware}:
        offen.append(f"Messung lief mit Profil {meta['hardware']}, Bericht für {hardware}.")

    faehig = []
    for mid in gemessen:
        e = f[mid]
        if "fehler" in e:
            offen.append(f"{mid}: Prüfung fehlgeschlagen ({e['fehler']}).")
        if e.get("latenz_ziel_ok") is False:
            offen.append(f"{mid}: P95 über {LATENZ_ZIEL_MS:.0f} ms.")
        if not e.get("rolle_ok"):
            offen.append(f"{mid}: Rolle(n) {', '.join(e.get('rollen', [])) or '–'} verfehlt.")
        faehig.append(
            [
                mid,
                e.get("api", "–"),
                ", ".join(e.get("rollen", [])) or "–",
                _ja_nein(e.get("systemone_ok")),
                _ja_nein(e.get("json_schema_ok")),
                _ja_nein(e.get("logprobs_ok")),
                zahl(e.get("latenz_kalt_ms"), 0),
                zahl(e.get("latenz_p50_ms"), 0),
                zahl(e.get("latenz_p95_ms"), 0),
                _ja_nein(e.get("rolle_ok")),
            ]
        )

    hashes = gguf_hashes(register, gemessen)
    offen += [
        f"{h['modell']}: sha256 {h['status'].strip('*').lower()}."
        for h in hashes
        if h["status"] not in {"stimmt", "registriert, Datei nicht lokal"}
    ]

    planung = []
    for b in belegungen(register, hw, register.ablage):
        summe = sum(register.modell(m).geladen_gb(aufschlag) for m in b)
        planung.append(["+".join(b), zahl(summe, 1), zahl(budget, 1), _ja_nein(summe <= budget)])
        if summe > budget:
            offen.append(
                f"Belegung {'+'.join(b)} geplant {summe:.1f} GB > {budget:.1f} GB "
                "(ADR 0003 A-6): Messung mit `--pid` entscheidet; Abweichung hier begründen."
            )
    rss = meta.get("rss_gb")
    if rss is None:
        offen.append("Speicher nicht gemessen: `npi modelle pruefen --pid <llama-server>`.")
    erzeuger = lies_zuordnung(register.ablage).get("generation", {}).get("modell", "generation")
    offen.append(
        f"{erzeuger}: Latenz einer Planning Story und eines B0-Aufrufs aus dem "
        "Thesen-Lauf (`python -m eval.these lauf`, Spalte P95) eintragen."
    )

    md = [
        "# ADR 0001 – Modelle auf dem Mac mini M4 (Spike US-5.0)",
        "",
        ENTWURF,
        f"Datum: {heute}",
        "",
        "Erzeugt mit `npi modelle pruefen --bericht` aus gemessenen Werten. Den Abschnitt "
        "„Entscheidung“ schreibt ein Mensch, danach den Status auf „angenommen“ setzen; "
        "ein angenommenes ADR überschreibt das Werkzeug nicht.",
        "",
        "## Umgebung",
        "",
        tabelle(
            ["Merkmal", "Wert"],
            [
                ["Hardware-Profil", hardware],
                ["Budget", f"{zahl(budget, 1)} GB"],
                ["Speicheraufschlag (Planung)", zahl(aufschlag, 2)],
                ["llama.cpp-Build", str(build) if build else "–"],
                ["Messzeit (UTC)", str(meta.get("zeit", "–"))],
            ],
        ),
        "",
        "## Fähigkeiten und Latenz",
        "",
        f"Latenz in ms für eine `choice`-Frage über 11 Optionen; Ziel P95 ≤ {LATENZ_ZIEL_MS:.0f}.",
        "",
        tabelle(
            [
                "Modell",
                "API",
                "Rollen",
                "systemone",
                "JSON-Schema",
                "Logprobs",
                "kalt",
                "P50",
                "P95",
                "Rolle ok",
            ],
            faehig,
        ),
        "",
        "## GGUF-Hashes",
        "",
        tabelle(
            ["Modell", "Datei", "sha256", "Status"],
            [[h["modell"], h["datei"], f"`{h['sha256']}`", h["status"]] for h in hashes],
        ),
        "",
        "## Speicher",
        "",
        tabelle(["Belegung (geplant)", "GB", "Budget", "passt"], planung),
        "",
        "Gemessen (RSS llama-server): "
        + (
            "nicht gemessen"
            if rss is None
            else f"{zahl(rss, 2)} GB, innerhalb des Budgets: {_ja_nein(rss <= budget)}"
        ),
        "",
        "## Offene Punkte",
        "",
        *([f"- {p}" for p in offen] or ["- keine"]),
        "",
        "## Entscheidung",
        "",
        "Vom Menschen nach Durchsicht der Messwerte zu schreiben.",
        "",
    ]
    return "\n".join(md), offen


def schreibe_bericht(register: Register, hardware: str, ziel: Path, *, heute: str) -> list[str]:
    """Schreibt den Entwurf; ein angenommenes ADR (Status ≠ Entwurf) bleibt unberührt."""
    if ziel.exists() and ENTWURF not in ziel.read_text(encoding="utf-8"):
        raise AufrufFehler(f"{ziel.name} ist kein Entwurf mehr; nicht überschrieben")
    text, offen = bericht(register, hardware, heute=heute)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    schreibe_atomar(ziel, text)
    return offen
