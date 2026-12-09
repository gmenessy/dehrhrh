"""CLI `npi` (D8): modelle, gold, schmiede, leiter, attrappe."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import sys
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

import httpx

from npi import log
from npi.berichte import tabelle
from npi.dateien import lies_jsonl
from npi.fehler import AufrufFehler, ExitCode, NpiFehler
from npi.gold import GoldSet, Konsole, SplitRegeln
from npi.konfig import Ablage, Verbindung
from npi.llm import Client
from npi.modelle import Register, rolle_modell

_umgebung: dict[str, Any] = {"transport": None, "konsole": None}


def _client() -> Client:
    transport: httpx.AsyncBaseTransport | None = _umgebung["transport"]
    return Client(Verbindung.aus_umgebung(), transport=transport)


def _mit_client[T](arbeit: Callable[[Client], Awaitable[T]]) -> T:
    async def lauf() -> T:
        async with _client() as c:
            return await arbeit(c)

    return asyncio.run(lauf())


def _konsole() -> Konsole:
    k: Konsole | None = _umgebung["konsole"]
    return k or Konsole()


def _liste(wert: str | None) -> list[str]:
    return [x.strip() for x in (wert or "").split(",") if x.strip()]


def lies_optionen_datei(pfad: Path) -> dict[str, str]:
    """Optionen aus einer Muster-Datei (patterns.json) oder einer TOML-Tabelle."""
    if pfad.suffix == ".toml":
        from npi.dateien import lies_toml  # noqa: PLC0415

        return {str(k): str(v) for k, v in lies_toml(pfad).get("optionen", {}).items()}
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    eintraege = daten.get("patterns", daten) if isinstance(daten, dict) else daten
    if not isinstance(eintraege, list):
        raise AufrufFehler("Optionen-Datei: Liste von Mustern erwartet")
    optionen: dict[str, str] = {}
    for e in eintraege:
        oid = e.get("pattern_id") or e.get("id")
        if not oid:
            raise AufrufFehler("Optionen-Datei: Eintrag ohne pattern_id/id")
        teile = [
            str(e[f])
            for f in ("planning_pattern", "beschreibung", "description", "central_conflict")
            if e.get(f)
        ]
        optionen[str(oid)] = " ".join(teile) or str(e.get("name", oid))
    return optionen


# modelle ------------------------------------------------------------------------------------


def cmd_modelle(a: argparse.Namespace, ablage: Ablage) -> int:
    from npi import modelle  # noqa: PLC0415

    register = Register(ablage)
    if a.aktion == "liste":
        zeilen = modelle.liste(register)
        print(
            tabelle(
                ["id", "System", "Stufe", "GB", "Lizenz", "Status"],
                [list(z.values()) for z in zeilen],
            )
        )
        return 0
    if a.aktion == "hole":
        h = modelle.hole(register, a.id, nur_hash_ermitteln=a.nur_hash_ermitteln)
        print(
            f"{a.id}: sha256 {h}"
            + (" (ungeprüft, ins Register eintragen)" if a.nur_hash_ermitteln else " geprüft")
        )
        return 0
    if a.aktion == "presets":
        print(modelle.presets(register, a.hardware, ablage), end="")
        return 0
    ergebnis, ok = _mit_client(
        lambda c: modelle.pruefe(register, c, ablage, nur=a.id, pid=a.pid, hardware=a.hardware)
    )
    for mid, f in ergebnis.items():
        if not mid.startswith("_"):
            print(
                f"{mid}: rolle_ok={f.get('rolle_ok')} "
                + " ".join(f"{k}={v}" for k, v in sorted(f.items()) if k.endswith(("_ok", "_ms")))
            )
    if a.bericht:
        from npi.spike import ADR_NAME, schreibe_bericht  # noqa: PLC0415

        if not a.hardware:
            raise AufrufFehler("--bericht braucht --hardware")
        ziel = ablage.wurzel / "docs" / "adr" / ADR_NAME
        offen = schreibe_bericht(register, a.hardware, ziel, heute=dt.date.today().isoformat())
        print(f"Entwurf geschrieben: {ziel} ({len(offen)} offene Punkte)")
    return 0 if ok else int(ExitCode.ROLLE_VERFEHLT)


# gold ---------------------------------------------------------------------------------------


def cmd_gold(a: argparse.Namespace, ablage: Ablage) -> int:
    ordner = ablage.goldset(a.set)
    if a.aktion == "neu":
        if a.optionen_datei:
            besch = lies_optionen_datei(Path(a.optionen_datei))
            opts = list(besch)
        else:
            opts, besch = _liste(a.optionen), {}
        if not opts:
            raise AufrufFehler("--optionen oder --optionen-datei angeben")
        GoldSet.neu(
            ordner,
            opts,
            keine_option=a.keine_option or None,
            lehrer_familie=a.lehrer_familie,
            beschreibungen=besch,
        )
        print(f"Goldset {a.set} angelegt ({len(opts)} Optionen)")
        return 0
    g = GoldSet(ordner)
    g.manifest()
    if a.aktion == "import":
        n = g.importiere(
            lies_jsonl(Path(a.datei)),
            quelle=a.quelle,
            generator=a.generator,
            generator_familie=a.generator_familie,
        )
        print(f"{n} Fälle importiert")
        return 0
    if a.aktion == "labeln":
        if not a.blind:
            raise AufrufFehler("Labeln nur blind (--blind)")
        print(f"{g.labeln(a.rater, _konsole(), seed=a.seed)} Fälle gelabelt")
        return 0
    if a.aktion == "zweitlabel":
        n = g.zweitlabel(a.rater, _konsole(), anteil=a.anteil, min_tage=a.min_tage, seed=a.seed)
        print(f"{n} Fälle zweitgelabelt")
        return 0
    if a.aktion == "statistik":
        st = g.statistik(SplitRegeln(dev=a.dev, test=a.test, reserve=a.reserve))
        print(json.dumps(st, ensure_ascii=False, indent=2, default=str))
        return 0
    if a.aktion == "split":
        regeln = SplitRegeln(
            test=a.test,
            reserve=a.reserve,
            min_keines_test=a.min_keines_test,
            min_je_option_test=a.min_je_option_test,
        )
        if not a.versiegeln:
            dev, test, reserve = g.plane_split(regeln, a.seed)
            print(
                f"Plan (nicht versiegelt): dev {len(dev)}, test {len(test)}, "
                f"reserve {len(reserve)}; mit --versiegeln ausführen"
            )
            return 0
        info = g.versiegele(regeln, a.seed, ohne_zuverlaessigkeit=a.ohne_zuverlaessigkeitspruefung)
        print(f"versiegelt: test {info['test_anzahl']} Fälle, {info['test_sha256']}")
        return 0
    # urteile
    if a.aufdecken:
        if not g.urteile_vollstaendig(a.runde):
            raise AufrufFehler("Aufdecken erst nach allen Urteilen")
        print(
            f"Alle Urteile liegen vor; Zuordnung in urteile/{a.runde}/vorschlaege.jsonl "
            "(Auswertung: python -m eval.these auswerten)"
        )
        return 0
    if not a.blind:
        raise AufrufFehler("Urteile nur blind (--blind)")
    print(f"{g.urteile(a.runde, _konsole(), seed=a.seed)} Urteile erfasst")
    return 0


# schmiede -----------------------------------------------------------------------------------


def cmd_schmiede(a: argparse.Namespace, ablage: Ablage) -> int:
    from npi.schmiede import Beschreibung, Werkstatt  # noqa: PLC0415
    from npi.schmiede.entwurf import entwerfe  # noqa: PLC0415
    from npi.schmiede.faelle import erzeuge_faelle  # noqa: PLC0415
    from npi.schmiede.freigabe import freigeben  # noqa: PLC0415
    from npi.schmiede.optimierung import Budget, optimiere  # noqa: PLC0415
    from npi.schmiede.pruefung import pruefe  # noqa: PLC0415

    w = Werkstatt(ablage, a.id)
    if a.aktion == "neu":
        optionen = (
            lies_optionen_datei(Path(a.optionen_datei))
            if a.optionen_datei
            else {o: o for o in _liste(a.optionen)}
        )
        if a.keine_option:
            optionen.setdefault(a.keine_option, "Keine der Optionen trägt.")
        Beschreibung(
            id=a.id, typ=a.typ, frage=a.frage, optionen=optionen, keine_option=a.keine_option,
            schutz_option=a.schutz_option or a.keine_option, geordnet=a.geordnet,
            state_felder=tuple(_liste(a.state_felder)) or ("text",),
            sicherheitsweiche=a.sicherheitsweiche,
        ).speichere(w.ordner / "beschreibung.toml")  # fmt: skip
        print(f"weichen/{a.id}/beschreibung.toml angelegt")
        return 0
    register = Register(ablage)
    lehrer = getattr(a, "lehrer", None) or rolle_modell(ablage, "teacher")
    schueler = getattr(a, "schueler", None) or rolle_modell(ablage, "decision")
    g = GoldSet(ablage.goldset(a.set)) if getattr(a, "set", None) else None

    def gold() -> GoldSet:
        if g is None:
            raise AufrufFehler("--set angeben")
        return g

    modelle = _liste(getattr(a, "modelle", None)) or [schueler]
    if a.aktion == "entwurf":
        k = _mit_client(lambda c: entwerfe(c, w, lehrer))
        print(f"Kandidat v0 entworfen ({k.prompt_hash})")
        return 0
    if a.aktion == "faelle":
        familie = register.modell(lehrer).familie
        if not familie:
            raise AufrufFehler(f"Register: familie für {lehrer} fehlt")
        n = _mit_client(lambda c: erzeuge_faelle(c, w, gold(), lehrer, familie, anzahl=a.anzahl))
        print(f"{n} synthetische dev-Vorschläge importiert; jetzt blind labeln")
        return 0
    budget = Budget(runden=getattr(a, "runden", 10), modellaufrufe=getattr(a, "max_aufrufe", 5000))
    if a.aktion in {"optimieren", "alle"}:
        if a.aktion == "alle" and not (w.kandidaten / "v0.toml").exists():
            _mit_client(lambda c: entwerfe(c, w, lehrer))
        front = _mit_client(
            lambda c: optimiere(
                c,
                w,
                gold(),
                schueler=schueler,
                lehrer=lehrer,
                backend=register.modell(schueler).backend,
                budget=budget,
                seed=a.seed,
            )
        )
        print(
            "Front: "
            + ", ".join(
                f"{e.cid} ({e.bewertung.werte['genauigkeit']:.3f})" for e in front.rangliste()
            )
        )
        if a.aktion == "optimieren":
            return 0
    if a.aktion in {"pruefen", "alle"}:
        ergebnis = _mit_client(lambda c: pruefe(c, w, gold(), register, modelle, seed=a.seed))
        print(f"Empfehlung: {ergebnis['empfehlung'] or 'kein Kandidat besteht'}")
        if a.aktion == "alle":
            print(
                f"Freigabe durch einen Menschen: npi schmiede freigeben {a.id} --set {a.set} "
                "--bestaetigt"
            )
        return 0
    text, geschrieben = freigeben(w, gold(), kandidat=a.kandidat, bestaetigt=a.bestaetigt)
    print(text)
    print(
        "weiche.toml geschrieben."
        if geschrieben
        else "Nichts geschrieben. Nach Durchsicht mit --bestaetigt freigeben."
    )
    return 0


def cmd_leiter(a: argparse.Namespace, ablage: Ablage) -> int:
    from npi.leiter import leiter  # noqa: PLC0415

    register = Register(ablage)
    gewaehlt, _, bericht = _mit_client(
        lambda c: leiter(
            c,
            ablage,
            register,
            a.id,
            GoldSet(ablage.goldset(a.set)),
            _liste(a.modelle),
            voll=a.voll,
        )
    )
    print(f"Bericht: {bericht}")
    if gewaehlt is None:
        print("Keine Stufe besteht die Abnahme.")
        return int(ExitCode.ROLLE_VERFEHLT)
    print(f"Zuordnung: weiche:{a.id} -> {gewaehlt.modell} ({gewaehlt.backend})")
    return 0


def cmd_attrappe(a: argparse.Namespace, _: Ablage) -> int:
    from npi.attrappe import Attrappe  # noqa: PLC0415

    server = Attrappe(api_key=os.environ.get("NPI_LLAMA_KEY") or None).server(a.port)
    print(f"Modell-Attrappe auf http://127.0.0.1:{a.port} (Strg+C beendet)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


# Parser -------------------------------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="npi", description="Werkzeuge für kleine Modelle (Teil D)")
    p.add_argument("--wurzel", help="Projektwurzel (Standard: NPI_WURZEL oder .)")
    sub = p.add_subparsers(dest="befehl", required=True)

    m = sub.add_parser("modelle", help="Register, Download, Presets, Fähigkeitsprüfung")
    ms = m.add_subparsers(dest="aktion", required=True)
    ms.add_parser("liste")
    h = ms.add_parser("hole")
    h.add_argument("id")
    h.add_argument("--nur-hash-ermitteln", action="store_true")
    pr = ms.add_parser("presets")
    pr.add_argument("--hardware", required=True)
    pf = ms.add_parser("pruefen")
    pf.add_argument("id", nargs="?")
    pf.add_argument("--hardware")
    pf.add_argument("--pid", type=int, help="PID von llama-server für die Speichermessung")
    pf.add_argument("--bericht", action="store_true", help="Entwurf docs/adr/0001-modelle-m4.md")

    g = sub.add_parser("gold", help="Goldsets")
    gs = g.add_subparsers(dest="aktion", required=True)
    n = gs.add_parser("neu")
    n.add_argument("set")
    n.add_argument("--optionen")
    n.add_argument("--optionen-datei")
    n.add_argument("--keine-option", default="keines")
    n.add_argument("--lehrer-familie", required=True)
    i = gs.add_parser("import")
    i.add_argument("set")
    i.add_argument("datei")
    i.add_argument("--quelle", choices=["echt", "synthetisch"])
    i.add_argument("--generator")
    i.add_argument("--generator-familie")
    for name in ("labeln", "zweitlabel"):
        x = gs.add_parser(name)
        x.add_argument("set")
        x.add_argument("--rater", default=os.environ.get("USER", "kurator"))
        x.add_argument("--seed", type=int, default=0)
        x.add_argument("--blind", action="store_true")
    z = gs.choices["zweitlabel"]
    z.add_argument("--anteil", type=float, default=0.20)
    z.add_argument("--min-tage", type=int, default=7)
    st = gs.add_parser("statistik")
    st.add_argument("set")
    st.add_argument("--dev", type=int, default=40)
    st.add_argument("--test", type=int, default=60)
    st.add_argument("--reserve", type=int, default=0)
    sp = gs.add_parser("split")
    sp.add_argument("set")
    sp.add_argument("--seed", type=int, required=True)
    sp.add_argument("--versiegeln", action="store_true")
    sp.add_argument("--test", type=int, default=60)
    sp.add_argument("--reserve", type=int, default=0)
    sp.add_argument("--min-keines-test", type=int, default=12)
    sp.add_argument("--min-je-option-test", type=int, default=3)
    sp.add_argument("--ohne-zuverlaessigkeitspruefung", action="store_true")
    u = gs.add_parser("urteile")
    u.add_argument("set")
    u.add_argument("--runde", required=True)
    u.add_argument("--blind", action="store_true")
    u.add_argument("--aufdecken", action="store_true")
    u.add_argument("--seed", type=int, default=0)

    s = sub.add_parser("schmiede", help="System-One-Prompts per Lehrer-LLM")
    ss = s.add_subparsers(dest="aktion", required=True)
    sn = ss.add_parser("neu")
    sn.add_argument("id")
    sn.add_argument("--typ", choices=["choice", "noul", "score"], required=True)
    sn.add_argument("--frage", required=True)
    sn.add_argument("--optionen")
    sn.add_argument("--optionen-datei")
    sn.add_argument("--keine-option")
    sn.add_argument("--schutz-option")
    sn.add_argument("--geordnet", action="store_true")
    sn.add_argument("--state-felder", default="text")
    sn.add_argument("--sicherheitsweiche", action="store_true")
    for name in ("entwurf", "faelle", "optimieren", "pruefen", "freigeben", "alle"):
        x = ss.add_parser(name)
        x.add_argument("id")
        x.add_argument("--set", required=name != "entwurf")
        x.add_argument("--lehrer")
        x.add_argument("--schueler")
        x.add_argument("--seed", type=int, default=42)
        x.add_argument("--modelle", help="Leiter für die Prüfung, z. B. lev,clef-flash")
    ss.choices["faelle"].add_argument("--anzahl", type=int, default=20)
    for name in ("optimieren", "alle"):
        ss.choices[name].add_argument("--runden", type=int, default=10)
        ss.choices[name].add_argument("--max-aufrufe", type=int, default=5000)
    ss.choices["freigeben"].add_argument("--kandidat")
    ss.choices["freigeben"].add_argument("--bestaetigt", action="store_true")

    le = sub.add_parser("leiter", help="kleinstes bestehendes Modell je Weiche (nur dev)")
    le.add_argument("id")
    le.add_argument("--set", required=True)
    le.add_argument("--modelle", required=True)
    le.add_argument("--voll", action="store_true")

    at = sub.add_parser("attrappe", help="Modell-Attrappe als lokaler Server (Demo, CI)")
    at.add_argument("--port", type=int, default=8080)
    return p


BEFEHLE: dict[str, Callable[[argparse.Namespace, Ablage], int]] = {
    "modelle": cmd_modelle,
    "gold": cmd_gold,
    "schmiede": cmd_schmiede,
    "leiter": cmd_leiter,
    "attrappe": cmd_attrappe,
}


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    konsole: Konsole | None = None,
) -> int:
    _umgebung.update(transport=transport, konsole=konsole)
    a = parser().parse_args(argv)
    ablage = Ablage(Path(a.wurzel).resolve()) if a.wurzel else Ablage.aus_umgebung()
    try:
        code = BEFEHLE[a.befehl](a, ablage)
    except NpiFehler as e:
        print(f"npi: {e}", file=sys.stderr)
        code = int(e.exit_code)
    log.ereignis(
        "befehl_ende", befehl=f"{a.befehl} {getattr(a, 'aktion', '')}".strip(), exit_code=code
    )
    return code


if __name__ == "__main__":
    sys.exit(main())
