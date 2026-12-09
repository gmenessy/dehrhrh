"""`npi modelle` (D2, US-13.1): Register, Download mit sha256, Router-Presets, Fähigkeitsprüfung."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess  # nosec - nur `ps` mit festen Argumenten
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from npi import log, metriken
from npi.dateien import lies_toml, schreibe_atomar, sha256_datei, toml_text
from npi.fehler import AufrufFehler, HashFehler, KeineVerteilung, KonfigFehler, ModellFehler
from npi.konfig import Ablage
from npi.llm import MARKEN, Backend, Client, Frage

STUFEN = ("D0", "D1", "D2", "L1", "L2", "L3")
SPEICHER_AUFSCHLAG = 1.30  # geladene Größe ≈ Datei + 30 % (C1)
NICHT_KOMMERZIELL = ("NC", "NON-COMMERCIAL")
WARM_WIEDERHOLUNGEN = 20
LATENZ_ZIEL_MS = 300.0


@dataclass(frozen=True)
class Modell:
    id: str
    system: int
    stufe: str
    datei: str
    api: str
    lizenz: str
    groesse_gb: float
    quelle: str = ""
    sha256: str = ""
    kontext: int = 8192
    familie: str = ""
    server_args: dict[str, Any] | None = None

    @property
    def nicht_kommerziell(self) -> bool:
        return any(m in self.lizenz.upper() for m in NICHT_KOMMERZIELL)

    @property
    def backend(self) -> Backend:
        return "systemone" if self.api == "systemone" else "marken"

    @property
    def rang(self) -> int:
        return STUFEN.index(self.stufe) if self.stufe in STUFEN else len(STUFEN)

    def geladen_gb(self, aufschlag: float = SPEICHER_AUFSCHLAG) -> float:
        return self.groesse_gb * aufschlag


class Register:
    def __init__(self, ablage: Ablage) -> None:
        self.ablage = ablage
        pfad = ablage.modelle / "register.toml"
        if not pfad.exists():
            raise KonfigFehler(f"{pfad} fehlt")
        self.daten = lies_toml(pfad)
        self.modelle: dict[str, Modell] = {}
        for mid, m in self.daten.get("modell", {}).items():
            try:
                self.modelle[mid] = Modell(
                    id=mid, system=int(m["system"]), stufe=str(m["stufe"]), datei=str(m["datei"]),
                    api=str(m["api"]), lizenz=str(m.get("lizenz", "unbekannt")),
                    groesse_gb=float(m["groesse_gb"]), quelle=str(m.get("quelle", "")),
                    sha256=str(m.get("sha256", "")), kontext=int(m.get("kontext", 8192)),
                    familie=str(m.get("familie", "")).lower(),
                    server_args=m.get("server_args"),
                )  # fmt: skip
            except (KeyError, ValueError) as e:
                raise KonfigFehler(f"register.toml: Modell {mid} unvollständig ({e})") from e

    def modell(self, mid: str) -> Modell:
        if mid not in self.modelle:
            raise AufrufFehler(f"Modell {mid} steht nicht im Register")
        return self.modelle[mid]

    def hardware(self, name: str) -> dict[str, Any]:
        hw = self.daten.get("hardware", {}).get(name)
        if hw is None:
            raise AufrufFehler(f"Hardware-Profil {name} unbekannt")
        return dict(hw)

    @property
    def gguf_ordner(self) -> Path:
        return self.ablage.modelle / "gguf"


def lies_zuordnung(ablage: Ablage) -> dict[str, dict[str, Any]]:
    pfad = ablage.modelle / "zuordnung.toml"
    return dict(lies_toml(pfad).get("rolle", {})) if pfad.exists() else {}


def rolle_modell(ablage: Ablage, rolle: str) -> str:
    """Modellwahl je Rolle; einzige Quelle ist modelle/zuordnung.toml (D4, F2.4)."""
    eintrag = lies_zuordnung(ablage).get(rolle)
    if not eintrag or "modell" not in eintrag:
        raise KonfigFehler(f"Rolle {rolle} fehlt in modelle/zuordnung.toml")
    return str(eintrag["modell"])


def schreibe_zuordnung(ablage: Ablage, rolle: str, eintrag: dict[str, Any]) -> None:
    pfad = ablage.modelle / "zuordnung.toml"
    daten = lies_toml(pfad) if pfad.exists() else {}
    daten.setdefault("rolle", {})[rolle] = eintrag
    schreibe_atomar(pfad, toml_text(daten))


# liste --------------------------------------------------------------------------------------


def liste(register: Register) -> list[dict[str, Any]]:
    faehig = _lies_faehigkeiten(register.ablage)
    zeilen = []
    for m in sorted(register.modelle.values(), key=lambda m: (m.system, m.rang, m.id)):
        datei = register.gguf_ordner / m.datei
        if not m.sha256:
            status = "ohne Hash"
        elif datei.exists():
            status = "vorhanden"
        else:
            status = "fehlt"
        f = faehig.get(m.id, {})
        if f:
            status += ", rolle ok" if f.get("rolle_ok") else ", rolle verfehlt"
        zeilen.append({
            "id": m.id, "system": m.system, "stufe": m.stufe, "groesse_gb": m.groesse_gb,
            "lizenz": m.lizenz + (" (nicht kommerziell)" if m.nicht_kommerziell else ""),
            "status": status,
        })  # fmt: skip
    return zeilen


# hole ---------------------------------------------------------------------------------------


def download_url(m: Modell) -> str:
    if m.quelle.startswith("hf:"):
        repo = m.quelle[3:]
        return f"https://huggingface.co/{repo}/resolve/main/{m.datei}"
    if m.quelle.startswith("https://"):
        return m.quelle
    raise AufrufFehler(f"{m.id}: Quelle fehlt oder unbekannt (hf:… oder https://…)")


def _hash_gueltig(wert: str) -> bool:
    hexteil = wert.removeprefix("sha256:")
    return len(hexteil) == 64 and all(c in "0123456789abcdef" for c in hexteil)  # noqa: PLR2004


def hole(
    register: Register,
    mid: str,
    *,
    nur_hash_ermitteln: bool = False,
    transport: httpx.BaseTransport | None = None,
    fortschritt: Callable[[int], None] | None = None,
) -> str:
    """Lädt das GGUF und prüft sha256 gegen das Register; Abbruch bei Abweichung.

    `nur_hash_ermitteln` (Spike): lädt in eine .ungeprueft-Datei und gibt den Hash aus,
    ohne die Datei als geprüft abzulegen. Der Mensch trägt ihn ins Register ein.
    """
    m = register.modell(mid)
    erwartet = m.sha256.removeprefix("sha256:").lower()
    if not nur_hash_ermitteln and not _hash_gueltig(erwartet):
        raise AufrufFehler(f"{mid}: kein gültiger sha256 im Register; erst im Spike erfassen")
    ziel = register.gguf_ordner / m.datei
    if ziel.exists() and not nur_hash_ermitteln:
        if sha256_datei(ziel).removeprefix("sha256:") == erwartet:
            return erwartet
        raise HashFehler(f"{mid}: vorhandene Datei weicht vom Register ab")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_name(ziel.name + (".ungeprueft" if nur_hash_ermitteln else ".part"))
    h = hashlib.sha256()
    geladen = 0
    with httpx.Client(transport=transport, follow_redirects=True, timeout=60.0) as http:
        with http.stream("GET", download_url(m)) as antwort:
            if antwort.status_code != 200:  # noqa: PLR2004
                raise ModellFehler(f"{mid}: Download HTTP {antwort.status_code}")
            with teil.open("wb") as f:
                for block in antwort.iter_bytes(1 << 20):
                    f.write(block)
                    h.update(block)
                    geladen += len(block)
                    if fortschritt:
                        fortschritt(geladen)
    ist = h.hexdigest()
    if nur_hash_ermitteln:
        log.ereignis("modell_hash_ermittelt", modell=mid, hash=ist)
        return ist
    if ist != erwartet:
        teil.unlink(missing_ok=True)
        log.ereignis("modell_hash_abweichung", modell=mid)
        raise HashFehler(f"{mid}: sha256 weicht vom Register ab; Datei verworfen")
    teil.replace(ziel)
    log.ereignis("modell_geholt", modell=mid, hash=ist)
    return ist


# presets ------------------------------------------------------------------------------------


def belegungen(register: Register, hardware: dict[str, Any], ablage: Ablage) -> list[list[str]]:
    """Gleichzeitig geladene Modelle: aus dem Profil oder aus den Rollen der Zuordnung."""
    if "belegungen" in hardware:
        return [list(b) for b in hardware["belegungen"]]
    zuordnung = lies_zuordnung(ablage)
    rollen = {r: e["modell"] for r, e in zuordnung.items() if "modell" in e}
    ergebnis = []
    if "decision" in rollen and "generation" in rollen:
        ergebnis.append([rollen["decision"], rollen["generation"]])
    if "decision" in rollen and "escalation" in rollen:
        ergebnis.append([rollen["decision"], rollen["escalation"]])
    if not ergebnis:
        raise KonfigFehler("weder Belegungen im Profil noch Rollen decision/generation zugeordnet")
    return ergebnis


def presets(register: Register, hardware_name: str, ablage: Ablage) -> str:
    """presets.ini für den Router-Modus; lehnt Belegungen über dem Budget ab."""
    hw = register.hardware(hardware_name)
    budget = float(hw["budget_gb"])
    max_modelle = int(hw.get("models_max", 2))
    aufschlag = float(hw.get("aufschlag", SPEICHER_AUFSCHLAG))  # im Spike gemessen ersetzbar
    beleg = belegungen(register, hw, ablage)
    verstoesse = []
    for b in beleg:
        if len(b) > max_modelle:
            verstoesse.append(f"{'+'.join(b)}: mehr als {max_modelle} Modelle")
        summe = sum(register.modell(m).geladen_gb(aufschlag) for m in b)
        if summe > budget:
            verstoesse.append(f"{'+'.join(b)}: {summe:.1f} GB > Budget {budget:.1f} GB")
    if verstoesse:
        raise AufrufFehler("Belegung über dem Profilbudget: " + "; ".join(verstoesse))
    beteiligt = sorted({m for b in beleg for m in b}, key=lambda m: register.modell(m).rang)
    zeilen = [
        f"; erzeugt von npi modelle presets --hardware {hardware_name}",
        f"; Budget {budget:.1f} GB, models-max {max_modelle}",
        "; Belegungen: " + " | ".join("+".join(b) for b in beleg),
    ]
    for mid in beteiligt:
        m = register.modell(mid)
        zeilen += [
            "",
            f"[{mid}]",
            f"model = {register.gguf_ordner / m.datei}",
            f"ctx-size = {m.kontext}",
        ]
        for k, v in (m.server_args or {}).items():
            zeilen.append(f"{k} = {v}")
    text = "\n".join(zeilen) + "\n"
    schreibe_atomar(ablage.modelle / "presets.ini", text)
    return text


# pruefen ------------------------------------------------------------------------------------

PRUEF_SCHEMAS: list[dict[str, Any]] = [
    {"type": "object", "properties": {"wahl": {"enum": ["ja", "nein"]}}, "required": ["wahl"],
     "additionalProperties": False},
    {"type": "object", "properties": {"liste": {"type": "array", "items": {"type": "string"},
     "minItems": 1, "maxItems": 3}}, "required": ["liste"], "additionalProperties": False},
    {"type": "object", "properties": {"wert": {"type": "number", "minimum": 0, "maximum": 1}},
     "required": ["wert"], "additionalProperties": False},
    {"type": "object", "properties": {"ziel": {"type": "string", "minLength": 3,
     "maxLength": 200}}, "required": ["ziel"], "additionalProperties": False},
    {"type": "object", "properties": {"rollen": {"type": "object", "properties": {
        "ziel": {"type": ["string", "null"]}, "kipppunkt": {"type": ["string", "null"]}},
        "required": ["ziel", "kipppunkt"], "additionalProperties": False}},
     "required": ["rollen"], "additionalProperties": False},
]  # fmt: skip

_STATE = (
    "Ein kleines Team plant, mit knappen Mitteln ein neues Angebot in drei Monaten zu starten. "
    "Eine Person trägt fast die ganze Last; zwei Partner verfolgen eigene Interessen."
)


def pruef_fragen() -> dict[str, Frage]:
    optionen = {f"muster_{i:02d}": f"Kriterium {i}: Planungsmuster Nummer {i}" for i in range(10)}
    optionen["keines"] = "Keines der Muster trägt strukturell."
    return {
        "choice": Frage("choice", optionen, "Welches Muster spiegelt den Plan?"),
        "noul": Frage(
            "noul",
            {"ja": "Der Plan ist legitim.", "nein": "Der Plan schadet."},
            "Darf es weitergehen?",
        ),
        "score": Frage(
            "score",
            {"low": "gering", "medium": "mittel", "high": "hoch"},
            "Wie schwer wiegt der Konflikt?",
            geordnet=True,
        ),
    }


def rss_gb(pid: int) -> float | None:
    """Resident Set Size eines Prozesses (macOS und Linux) über `ps`."""
    try:
        aus = subprocess.run(  # noqa: S603
            ["ps", "-o", "rss=", "-p", str(int(pid))],  # noqa: S607
            capture_output=True, text=True, check=True, timeout=5,
        )  # fmt: skip
        return int(aus.stdout.strip()) / (1024 * 1024)
    except (subprocess.SubprocessError, ValueError, OSError):
        return None


async def pruefe_modell(client: Client, m: Modell) -> dict[str, Any]:
    ergebnis: dict[str, Any] = {"api": m.api, "stufe": m.stufe}
    if m.api == "systemone":
        fragen = pruef_fragen()
        ok = True
        for fid, frage in fragen.items():
            try:
                await client.entscheide(m.id, _STATE, {fid: frage})
            except KeineVerteilung:
                ok = False
            ergebnis[f"systemone_{fid}"] = ok
        ergebnis["systemone_ok"] = all(ergebnis[f"systemone_{f}"] for f in fragen)
        if ergebnis["systemone_ok"]:
            ergebnis.update(await _latenz(client, m.id, fragen["choice"], "systemone"))
        return ergebnis
    ok_schemas = 0
    for i, schema in enumerate(PRUEF_SCHEMAS):
        try:
            await client.schema(
                m.id,
                [{"role": "user", "content": "Fülle das Schema."}],
                schema,
                name=f"pruefung_{i}",
                max_tokens=128,
            )
            ok_schemas += 1
        except (ModellFehler, Exception) as e:
            log.ereignis("pruefung_schema_fehler", modell=m.id, fehler=type(e).__name__)
    ergebnis["json_schema_ok"] = ok_schemas == len(PRUEF_SCHEMAS)
    ergebnis["json_schema_bestanden"] = ok_schemas
    frage = pruef_fragen()["choice"]
    try:
        await client.entscheide(m.id, _STATE, {"choice": frage}, backend="marken")
        ergebnis["logprobs_ok"] = True
    except KeineVerteilung:
        ergebnis["logprobs_ok"] = False
    einzel = True
    for marke in MARKEN[: len(frage.optionen)]:
        try:
            if len(await client.tokenisiere(m.id, marke)) != 1:
                einzel = False
        except ModellFehler:
            einzel = False
    ergebnis["marken_einzeltoken"] = einzel
    if ergebnis["logprobs_ok"]:
        ergebnis.update(await _latenz(client, m.id, frage, "marken"))
    return ergebnis


async def _latenz(client: Client, modell: str, frage: Frage, backend: Backend) -> dict[str, Any]:
    async def einmal() -> float:
        return (await client.entscheide(modell, _STATE, {"f": frage}, backend=backend))[
            "f"
        ].dauer_ms

    kalt = await einmal()
    warm = [await einmal() for _ in range(WARM_WIEDERHOLUNGEN)]
    p95 = metriken.perzentil(warm, 95)
    return {
        "latenz_kalt_ms": round(kalt, 1),
        "latenz_p50_ms": round(metriken.perzentil(warm, 50), 1),
        "latenz_p95_ms": round(p95, 1),
        "latenz_ziel_ok": p95 <= LATENZ_ZIEL_MS,
    }


def rolle_erfuellt(rolle: str, f: dict[str, Any]) -> bool:
    """Ohne systemone_ok und ohne logprobs_ok keine Weiche; ohne json_schema_ok keine Erzeugung."""
    if rolle in {"decision", "escalation"} or rolle.startswith("weiche:"):
        return bool(f.get("systemone_ok") or (f.get("logprobs_ok") and f.get("marken_einzeltoken")))
    if rolle in {"generation", "teacher", "extraction"} or rolle.startswith("schritt:"):
        return bool(f.get("json_schema_ok"))
    return True


async def pruefe(
    register: Register,
    client: Client,
    ablage: Ablage,
    *,
    nur: str | None = None,
    pid: int | None = None,
    hardware: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Prüft die zugeordneten (oder ein angegebenes) Modell(e); schreibt faehigkeiten.json."""
    zuordnung = lies_zuordnung(ablage)
    rollen_je_modell: dict[str, list[str]] = {}
    for rolle, e in zuordnung.items():
        if "modell" in e:
            rollen_je_modell.setdefault(str(e["modell"]), []).append(rolle)
    ziele = [nur] if nur else sorted(rollen_je_modell) or sorted(register.modelle)
    try:
        build = (await client.get("/props")).get("build_info")
    except ModellFehler:
        build = None
    ergebnis: dict[str, Any] = {
        "_meta": {
            "zeit": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "build_info": build,
            "hardware": hardware,
        }
    }
    alle_ok = True
    for mid in ziele:
        m = register.modell(mid)
        try:
            f = await pruefe_modell(client, m)
        except ModellFehler as e:
            f = {"api": m.api, "fehler": str(e)}
        rollen = rollen_je_modell.get(mid, [])
        f["rollen"] = rollen
        f["rolle_ok"] = all(rolle_erfuellt(r, f) for r in rollen) and "fehler" not in f
        alle_ok &= f["rolle_ok"]
        ergebnis[mid] = f
        log.ereignis("modell_geprueft", modell=mid, status=f["rolle_ok"])
    if pid is not None:
        rss = rss_gb(pid)
        ergebnis["_meta"]["rss_gb"] = None if rss is None else round(rss, 2)
        if hardware and rss is not None:
            budget = float(register.hardware(hardware)["budget_gb"])
            ergebnis["_meta"]["speicher_ok"] = rss <= budget
            alle_ok &= rss <= budget
    schreibe_atomar(
        ablage.modelle / "faehigkeiten.json",
        json.dumps(ergebnis, ensure_ascii=False, indent=2, sort_keys=True),
    )
    return ergebnis, alle_ok


def _lies_faehigkeiten(ablage: Ablage) -> dict[str, Any]:
    pfad = ablage.modelle / "faehigkeiten.json"
    if not pfad.exists():
        return {}
    daten: dict[str, Any] = json.loads(pfad.read_text(encoding="utf-8"))
    return daten
