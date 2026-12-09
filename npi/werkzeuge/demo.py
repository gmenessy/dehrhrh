"""Phase-1-Ablauf Ende zu Ende ohne Modell: `python -m werkzeuge.demo <ordner>`.

Startet die Modell-Attrappe als HTTP-Server auf 127.0.0.1 und spielt mit einem kleinen,
erfundenen Goldset alle Schritte über die echten Befehle durch: Modelle prüfen (mit Spike-
Bericht), Goldset anlegen, blind labeln, versiegeln, Schmiede, Leiter, Thesen-Lauf, blinde
Urteile, Auswertung nach B6. Kurator und Lehrer sind Skripte; alle Zahlen stammen aus der
Attrappe und sagen nichts über echte Modelle. Die Demo schreibt nur in `<ordner>`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from eval.these.__main__ import main as these_main
from npi import log
from npi.__main__ import main as npi_main
from npi.attrappe import Attrappe, Verhalten
from npi.dateien import schreibe_jsonl, schreibe_toml
from npi.gold import Konsole
from npi.llm import DATEN_ANFANG, DATEN_ENDE

PROJEKT = Path(__file__).resolve().parent.parent
SET = "g-analogie"
WEICHE = "N1_muster_wahl"
SCHLUESSEL = "demo-schluessel"  # nur für die Attrappe

# Erfundene Demo-Muster; Phase 1 nutzt die 10 Muster aus data_seed/patterns.json
MUSTER = {
    "koalition_last": "Ein Bündnis ungleicher Partner verfolgt ein gemeinsames Ziel; eine Person "
    "trägt die Hauptlast, und die Koalition droht unter der Bürde zu zerfallen.",
    "kritische_ressource": "Das Vorhaben hängt an einer einzigen knappen Ressource; wer den Vorrat "
    "kontrolliert, kontrolliert den Plan, und jeder Engpass in der Versorgung gefährdet alles.",
    "umweg_anpassung": "Der direkte Weg ist versperrt; das Ziel wird nur über Umwege erreicht, mit "
    "flexibler Anpassung an jedes Hindernis und wiederholtem Kurswechsel.",
    "zeitdruck_frist": "Eine harte Frist rückt näher; der Countdown läuft, jede Verzögerung frisst "
    "den Puffer, und unter Zeitdruck muss streng priorisiert werden.",
}
KERNE = {
    "koalition_last": [
        "Mehrere Partner bilden ein Bündnis, doch eine Person trägt fast die ganze Last.",
        "Die Koalition ist brüchig; die Bürde liegt bei einer Trägerin, Partner springen ab.",
        "Das Bündnis droht zu zerfallen, weil die Last ungleich verteilt ist.",
    ],
    "kritische_ressource": [
        "Alles hängt an einer knappen Ressource; der Vorrat reicht kaum.",
        "Ein Engpass in der Versorgung bedroht den Plan; die Ressource ist knapp.",
        "Wer den Vorrat kontrolliert, bestimmt das Tempo; die Versorgung ist der Engpass.",
    ],
    "umweg_anpassung": [
        "Der direkte Weg ist versperrt; das Team plant einen Umweg mit flexibler Anpassung.",
        "Ein Hindernis nach dem anderen erzwingt einen Kurswechsel und einen neuen Umweg.",
        "Nur durch Anpassung an jedes Hindernis und mehrere Kurswechsel geht es voran.",
    ],
    "zeitdruck_frist": [
        "Die Frist ist hart; der Countdown läuft und der Puffer schrumpft täglich.",
        "Jede Verzögerung frisst den Puffer; unter Zeitdruck wird streng priorisiert.",
        "Bis zur Frist bleiben Wochen; der Zeitdruck zwingt zu harter Priorisierung.",
    ],
    "keines": [
        "Es geht um eine Routineaufgabe ohne besondere Spannungen oder Konflikte.",
        "Der Ablauf ist eingespielt; alle Beteiligten kennen ihre Aufgaben seit Jahren.",
        "Die Planung folgt der Checkliste aus dem Vorjahr; Überraschungen sind nicht zu erwarten.",
    ],
}
KONTEXTE = [
    ("Eine Stadtverwaltung", "die Sanierung einer Schule"),
    ("Ein Start-up", "den Marktstart einer App"),
    ("Ein Sportverein", "ein Jugendturnier"),
    ("Eine Klinik", "die Umstellung auf digitale Akten"),
    ("Ein Bauernhof", "die nächste Ernte"),
    ("Ein Theater", "eine neue Inszenierung"),
    ("Eine Forschungsgruppe", "eine Expedition"),
    ("Ein Handwerksbetrieb", "einen Großauftrag"),
    ("Eine Schule", "die Projektwoche"),
    ("Ein Verlag", "eine neue Buchreihe"),
    ("Eine Gemeinde", "das Sommerfest"),
    ("Ein Logistiker", "ein neues Lager"),
]
KEINES_KRITERIUM = "Routineplan ohne strukturellen Konflikt; keines der Muster trägt."
ERKENNUNG = {
    "koalition_last": ("bündnis", "koalition", "last", "bürde", "partner"),
    "kritische_ressource": ("ressource", "vorrat", "engpass", "versorgung"),
    "umweg_anpassung": ("umweg", "hindernis", "kurswechsel", "anpassung"),
    "zeitdruck_frist": ("frist", "countdown", "puffer", "zeitdruck"),
}


def fall_text(muster: str, nr: int, kontext_versatz: int = 0) -> str:
    wer, was = KONTEXTE[(nr + kontext_versatz) % len(KONTEXTE)]
    kern = KERNE[muster][nr % len(KERNE[muster])]
    return (
        f"{wer} plant {was}. {kern} Der Plan beschreibt Ziele, Beteiligte und Meilensteine "
        f"für die kommenden Monate (Fall {kontext_versatz}-{nr})."
    )


def wahres_muster(text: str) -> str:
    """Kurator-Wissen der Demo: Erkennungswörter entscheiden, sonst keines."""
    t = text.lower()
    treffer = {m: sum(w in t for w in ws) for m, ws in ERKENNUNG.items()}
    bestes = max(treffer, key=lambda m: treffer[m])
    return bestes if treffer[bestes] else "keines"


class Kurator(Konsole):
    """Skriptierter Mensch für `labeln`, `zweitlabel` und `urteile` (liest nur die Anzeige)."""

    def __init__(self) -> None:
        self.text = ""
        self.nummern: dict[str, str] = {}
        self.vorschlag = ""
        super().__init__(lies=self._lies, zeige=self._zeige)

    def _zeige(self, zeile: str) -> None:
        if zeile.startswith(("\n── Fall", "\n── Plan")):
            self.text, self.nummern = zeile, {}
        elif m := re.match(r"^\s+(\d+)\s+(\S+)", zeile):
            self.nummern[m.group(2)] = m.group(1)
        elif zeile.startswith("Vorschlag: "):
            self.vorschlag = zeile.removeprefix("Vorschlag: ").split(" – ")[0]

    def _lies(self, frage: str) -> str:
        wahr = wahres_muster(self.text)
        if frage.startswith("Zulässig"):
            return "k" if wahr == "keines" else self.nummern[wahr]
        if "j/n" in frage:
            return "j" if wahr == "keines" else "n"
        return "1" if self.vorschlag == wahr else "3"


def lehrer_und_b0(attrappe: Attrappe) -> None:
    """Skripte der Attrappe je Schema: Lehrer der Schmiede, Planning Story, B0-Matcher."""

    def daten(nachrichten: list[dict[str, Any]]) -> str:
        inhalt = str(nachrichten[-1]["content"])
        if DATEN_ANFANG not in inhalt:
            return inhalt
        return inhalt.split(DATEN_ANFANG, 1)[1].split(DATEN_ENDE, 1)[0].strip()

    def entwurf(_: list[dict[str, Any]], schema: dict[str, Any]) -> dict[str, Any]:
        p = schema["properties"]
        return {
            "frage_text": "Welches Muster spiegelt die Planungsgeschichte strukturell?",
            "kriterien": {
                o: "Ein allgemeines Planungsmuster ohne klare Abgrenzung."
                for o in p["kriterien"]["required"]
            },
            "state": {"felder": ["text"], "max_tokens": 1500},
            "k1_vorschlaege": [],
            "fallideen": [
                {"idee": f"Plan mit dem Muster {m}", "art": "typisch"}
                for m in list(MUSTER)[: p["fallideen"]["maxItems"]]
            ],
        }

    def reflexion(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        inhalt = str(nachrichten[-1]["content"])
        mutationen = [
            {"art": "kriterium_schaerfen", "option": o, "text": t}
            for o, t in {**MUSTER, "keines": KEINES_KRITERIUM}.items()
            if t not in inhalt
        ] or [{"art": "fragetext", "option": "", "text": "Welches Muster trägt den Plan?"}]
        return {"analyse": "Die Kriterien trennen die Muster nicht.", "mutationen": mutationen[:4]}

    zaehler = iter(range(1000))

    def faelle(_: list[dict[str, Any]], schema: dict[str, Any]) -> dict[str, Any]:
        n = min(5, schema["properties"]["faelle"]["maxItems"])
        runde = next(zaehler)
        muster = [*MUSTER, "keines"]
        return {"faelle": [{"text": fall_text(muster[i], i, 50 + runde)} for i in range(n)]}

    def story(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        text = daten(nachrichten)
        return {
            "ziel": "Ziel des Plans", "protagonist": "Planungsteam", "unterstuetzer": [],
            "gegenkraefte": [], "wendepunkte": [], "tragischer_fehler": "",
            "zusammenfassung": text,
        }  # fmt: skip

    def b0(nachrichten: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
        # Basislinie der Demo: verwechselt Zeitdruck mit Umweg, erkennt `keines` nie
        text = str(nachrichten[-1]["content"]).split("Muster:")[0]
        wahr = wahres_muster(text)
        if wahr == "keines":
            return {"selected_pattern_id": "koalition_last", "match_score": 0.45}
        gewaehlt = "umweg_anpassung" if wahr == "zeitdruck_frist" else wahr
        return {"selected_pattern_id": gewaehlt, "match_score": 0.7}

    attrappe.skripte.update(
        schmiede_entwurf=entwurf,
        schmiede_reflexion=reflexion,
        schmiede_faelle=faelle,
        planning_story=story,
        pattern_match=b0,
    )


def attrappe() -> Attrappe:
    a = Attrappe(
        modelle={
            "lev": Verhalten(schaerfe=4.0, ids_beachten=False),
            "lev-q4": Verhalten(schaerfe=1.0, ids_beachten=False, positions_bias=2.0),
            "clef-flash": Verhalten(schaerfe=6.0, ids_beachten=False),
            "gemma-4-e4b": Verhalten(systemone=False, ids_beachten=False),
        },
        api_key=SCHLUESSEL,
    )
    lehrer_und_b0(a)
    return a


def bereite_vor(w: Path) -> None:
    """Projektstruktur der Demo: Register, Muster, Fälle, B0-Prompt, Versuchsplan, these.toml."""
    (w / "modelle").mkdir(parents=True)
    for datei in ("register.toml", "zuordnung.toml"):
        shutil.copy(PROJEKT / "modelle" / datei, w / "modelle" / datei)
    eingabe = w / "eingabe"
    eingabe.mkdir()
    (eingabe / "patterns.json").write_text(
        json.dumps(
            [{"pattern_id": k, "name": k, "planning_pattern": v} for k, v in MUSTER.items()],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    gruppen = [*MUSTER, "keines"]
    schreibe_jsonl(
        eingabe / "echt.jsonl", [{"text": fall_text(m, i)} for m in gruppen for i in range(9)]
    )
    schreibe_jsonl(
        eingabe / "synthetisch.jsonl",
        [{"text": fall_text(m, i, 20)} for m in gruppen for i in range(2)],
    )
    app = w / "app"
    (app / "prompts").mkdir(parents=True)
    # B0-Vertrag (A-7): Platzhalter wie im MVP-Prompt; hier ein Demo-Text
    (app / "prompts" / "pattern_matcher.md").write_text(
        "Ordne den Plan einem Muster zu.\n\nPlan:\n{{planning_story}}\n\n"
        "Muster:\n{{patterns_summary}}\n",
        encoding="utf-8",
    )
    (app / "data_seed").mkdir()
    shutil.copy(eingabe / "patterns.json", app / "data_seed" / "patterns.json")
    (w / "docs").mkdir()
    (w / "docs" / "these.md").write_text(
        "# Versuchsplan (Demo)\n\nSiehe docs/these.md im Projekt.\n", encoding="utf-8"
    )
    weichen = f"weichen/{WEICHE}"
    schreibe_toml(w / "eval" / "these" / "these.toml", {
        "these": {"version": "1.1-demo", "versuchsplan": "docs/these.md", "goldset": SET,
                  "urteile_runde": "these-v1", "story_modell": "rolle:generation"},
        "b0": {"modell": "rolle:generation", "prompt": "app/prompts/pattern_matcher.md",
               "patterns": "app/data_seed/patterns.json", "schwelle": 0.4},
        "system": {
            "B1": {"weiche": f"{weichen}/kandidaten/v0.toml", "modell": "rolle:decision"},
            "T": {"weiche": f"{weichen}/weiche.toml", "modell": "rolle:decision"},
            "R": {"weiche": f"{weichen}/weiche.toml", "modell": "rolle:escalation"},
            "E": {"weiche": f"{weichen}/weiche.toml", "modell": "rolle:generation",
                  "backend": "marken", "optional": True},
        },
    })  # fmt: skip


@contextmanager
def server(a: Attrappe) -> Iterator[str]:
    s = a.server(0)
    t = threading.Thread(target=s.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{s.server_address[1]}"
    finally:
        s.shutdown()
        s.server_close()


class Ablauf:
    def __init__(self, w: Path, ausgabe: Callable[[str], None]) -> None:
        self.w = w
        self.aus = ausgabe
        self.kurator = Kurator()
        self.schritt = 0

    def titel(self, text: str) -> None:
        self.schritt += 1
        self.aus(f"\n=== {self.schritt}. {text} ===")

    def npi(self, *args: str, erwartet: int = 0) -> None:
        self.aus("$ npi " + " ".join(args))
        code = npi_main(["--wurzel", str(self.w), *args], konsole=self.kurator)
        if code != erwartet:
            raise SystemExit(f"Demo abgebrochen: npi {args[0]} {args[1]} -> Exit {code}")

    def these(self, *args: str) -> None:
        self.aus("$ python -m eval.these " + " ".join(args))
        code = these_main(["--wurzel", str(self.w), *args])
        if code != 0:
            raise SystemExit(f"Demo abgebrochen: eval.these {args[0]} -> Exit {code}")


def demo(w: Path, ausgabe: Callable[[str], None] = print) -> Path:
    """Spielt den Ablauf durch und liefert den Pfad des Thesen-Berichts."""
    if w.exists() and any(w.iterdir()):
        raise SystemExit(f"{w} ist nicht leer; bitte einen leeren Ordner angeben")
    w.mkdir(parents=True, exist_ok=True)
    bereite_vor(w)
    e = w / "eingabe"
    a = Ablauf(w, ausgabe)
    with (w / "log.jsonl").open("w", encoding="utf-8") as logdatei, server(attrappe()) as url:
        log.setze_ziel(logdatei)
        alt = {k: os.environ.get(k) for k in ("NPI_LLAMA_URL", "NPI_LLAMA_KEY")}
        os.environ.update(NPI_LLAMA_URL=url, NPI_LLAMA_KEY=SCHLUESSEL)
        try:
            a.titel("Modelle prüfen und Spike-Bericht (US-13.1, US-5.0)")
            a.npi("modelle", "liste")
            a.npi("modelle", "pruefen", "--hardware", "m4-16", "--bericht")

            a.titel("Goldset anlegen, blind labeln, Zweitlabel (US-13.3, US-8.1)")
            a.npi("gold", "neu", SET, "--optionen-datei", str(e / "patterns.json"),
                  "--lehrer-familie", "gemma")  # fmt: skip
            a.npi("gold", "import", SET, str(e / "echt.jsonl"), "--quelle", "echt")
            a.npi("gold", "import", SET, str(e / "synthetisch.jsonl"), "--quelle", "synthetisch",
                  "--generator", "fremdmodell-7b", "--generator-familie", "mistral")  # fmt: skip
            a.npi("gold", "labeln", SET, "--blind", "--rater", "kurator")
            # Demo: Zweitlabel sofort; B3 verlangt mindestens 7 Tage Abstand
            a.npi("gold", "zweitlabel", SET, "--rater", "kurator", "--min-tage", "0")

            a.titel("Bereitschaft nach B3 und Versiegeln (Demo-Set ist kleiner als B3)")
            a.npi("gold", "statistik", SET)
            a.npi("gold", "split", SET, "--seed", "11", "--test", "15", "--min-keines-test", "3",
                  "--min-je-option-test", "2", "--versiegeln")  # fmt: skip

            a.titel("Schmiede: Entwurf v0 (B1), Fälle, Optimierung, Prüfung (US-13.4, US-13.5)")
            a.npi("schmiede", "neu", WEICHE, "--typ", "choice", "--frage",
                  "Welches Muster spiegelt den Plan strukturell?", "--optionen-datei",
                  str(e / "patterns.json"), "--keine-option", "keines")  # fmt: skip
            a.npi("schmiede", "entwurf", WEICHE)
            a.npi("schmiede", "faelle", WEICHE, "--set", SET, "--anzahl", "5")
            a.npi("gold", "labeln", SET, "--blind", "--rater", "kurator")
            a.npi("schmiede", "alle", WEICHE, "--set", SET, "--runden", "6",
                  "--modelle", "lev,clef-flash")  # fmt: skip
            # Demo: der Kurator gibt frei; im Projekt erst nach Durchsicht von bericht.md
            a.npi("schmiede", "freigeben", WEICHE, "--set", SET, "--bestaetigt")

            a.titel("Leiter: kleinstes bestehendes Modell (US-13.6)")
            a.npi("leiter", WEICHE, "--set", SET, "--modelle", "lev-q4,lev,clef-flash")

            a.titel("Thesen-Lauf (US-T.1) und Entscheidung (US-T.2)")
            a.these("einfrieren")
            a.these("stories", "--teil", "dev")
            a.these("stories")
            a.these("lauf")
            a.npi("gold", "urteile", SET, "--runde", "these-v1", "--blind")
            a.these("auswerten")
        finally:
            log.setze_ziel(None)
            for k, v in alt.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    berichte = sorted((w / "eval" / "berichte").glob("*-these-v1.md"))
    if not berichte:
        raise SystemExit("Demo abgebrochen: kein Thesen-Bericht")
    ausgabe(f"\nThesen-Bericht: {berichte[-1]}")
    ausgabe(f"Spike-Bericht:  {w / 'docs' / 'adr' / '0001-modelle-m4.md'}")
    ausgabe("Alle Zahlen stammen aus der Modell-Attrappe und sind nur Anschauung.")
    return berichte[-1]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m werkzeuge.demo", description=__doc__)
    p.add_argument("ordner", help="leerer Zielordner für die Demo")
    a = p.parse_args(argv)
    demo(Path(a.ordner).resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
