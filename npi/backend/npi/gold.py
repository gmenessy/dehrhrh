"""Goldsets (D5, US-13.3): anlegen, importieren, blind labeln, Zweitlabel, Statistik,
stratifizierter Split mit Versiegelung, blinde Urteile über Systemvorschläge.

Ablage je Set: manifest.toml, faelle.jsonl, labels.jsonl, split.json,
versiegelt/test.jsonl (nur Endlauf), zugriffe.jsonl, urteile/<runde>/.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import random
import stat
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from npi import log, metriken
from npi.dateien import (
    haenge_jsonl,
    jsonl_text,
    lies_jsonl,
    lies_toml,
    schreibe_atomar,
    schreibe_toml,
    sha256_bytes,
    sha256_datei,
)
from npi.fehler import AufrufFehler, KonfigFehler, VersiegelungsFehler
from npi.konfig import pruefe_id

ZWECKE_TEST = ("endlauf", "endlauf-stories", "endlauf-urteile", "endlauf-auswertung")
Zweck = Literal["endlauf", "endlauf-stories", "endlauf-urteile", "endlauf-auswertung"]
URTEILE = ("traegt", "teilweise", "oberflaechlich")
ALPHA_MIN = 0.667


def jetzt() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


@dataclass
class Konsole:
    """Ein- und Ausgabe fürs Labeln; in Tests ersetzbar."""

    lies: Callable[[str], str] = input
    zeige: Callable[[str], None] = print


@dataclass(frozen=True)
class SplitRegeln:
    """Regeln aus B3 und D5 (Ausgangswerte für G-Analogie)."""

    dev: int = 40
    test: int = 60
    reserve: int = 0
    min_keines_gesamt: int = 20
    min_keines_test: int = 12
    min_je_option_test: int = 3
    max_synth_test: float = 0.20
    max_synth_dev: float = 0.50
    min_zweitlabel: float = 0.20

    @property
    def min_echt_test(self) -> int:
        return self.test - int(self.max_synth_test * self.test + 1e-9)

    @property
    def min_echt_dev(self) -> int:
        return self.dev - int(self.max_synth_dev * self.dev + 1e-9)


@dataclass(frozen=True)
class Kriterium:
    """Eine Zeile der Bereitschaftsprüfung: Ist-Wert gegen Soll-Wert."""

    name: str
    ist: float | None
    soll: str
    erfuellt: bool


class GoldSet:
    def __init__(self, ordner: Path) -> None:
        self.ordner = ordner
        self.name = ordner.name

    # Grunddaten ---------------------------------------------------------------------------

    @property
    def manifest_pfad(self) -> Path:
        return self.ordner / "manifest.toml"

    def manifest(self) -> dict[str, Any]:
        if not self.manifest_pfad.exists():
            raise KonfigFehler(f"Goldset {self.name} existiert nicht")
        return lies_toml(self.manifest_pfad)

    @property
    def optionen(self) -> list[str]:
        return list(self.manifest()["set"]["optionen"])

    @property
    def keine_option(self) -> str | None:
        k = self.manifest()["set"].get("keine_option")
        return str(k) if k else None

    @property
    def beschreibungen(self) -> dict[str, str]:
        return dict(self.manifest().get("beschreibungen", {}))

    @property
    def versiegelt(self) -> bool:
        return (self.ordner / "split.json").exists() and self._test_pfad.exists()

    @property
    def _test_pfad(self) -> Path:
        return self.ordner / "versiegelt" / "test.jsonl"

    def faelle(self) -> list[dict[str, Any]]:
        return list(lies_jsonl(self.ordner / "faelle.jsonl"))

    def labels(self) -> list[dict[str, Any]]:
        return list(lies_jsonl(self.ordner / "labels.jsonl"))

    def endlabel(self) -> dict[str, frozenset[str]]:
        """Gold-Label je Fall: das erste Label der ersten Runde."""
        ergebnis: dict[str, frozenset[str]] = {}
        for z in self.labels():
            if z["runde"] == 1 and z["fall"] not in ergebnis:
                ergebnis[z["fall"]] = frozenset(z["zulaessig"])
        return ergebnis

    @classmethod
    def neu(
        cls,
        ordner: Path,
        optionen: Sequence[str],
        *,
        keine_option: str | None,
        lehrer_familie: str,
        beschreibungen: dict[str, str] | None = None,
    ) -> GoldSet:
        if ordner.exists() and any(ordner.iterdir()):
            raise AufrufFehler(f"Goldset {ordner.name} existiert bereits")
        alle = list(dict.fromkeys(optionen))
        if keine_option and keine_option not in alle:
            alle.append(keine_option)
        for o in alle:
            pruefe_id(o)
        daten: dict[str, Any] = {
            "set": {
                "name": ordner.name,
                "optionen": alle,
                "lehrer_familie": lehrer_familie.lower(),
                "erstellt": jetzt().isoformat(timespec="seconds"),
            }
        }
        if keine_option:
            daten["set"]["keine_option"] = keine_option
        if beschreibungen:
            daten["beschreibungen"] = {o: beschreibungen[o] for o in alle if o in beschreibungen}
        schreibe_toml(ordner / "manifest.toml", daten)
        (ordner / "faelle.jsonl").touch()
        log.ereignis("gold_neu", set=ordner.name, anzahl=len(alle))
        return cls(ordner)

    def importiere(
        self,
        zeilen: Iterable[dict[str, Any]],
        *,
        quelle: Literal["echt", "synthetisch"] | None = None,
        generator: str | None = None,
        generator_familie: str | None = None,
    ) -> int:
        """Importiert Fälle ohne Labels; synthetische Fälle des Lehrers bleiben in dev."""
        lehrer = self.manifest()["set"]["lehrer_familie"]
        # Dubletten auch gegen den versiegelten Teil prüfen, damit kein test-Fall über dev
        # zurückkommt; nur Hashes werden verglichen, nichts wird angezeigt oder protokolliert.
        vorhanden = self.faelle() + (self._lies_test_roh() if self.versiegelt else [])
        bekannte_ids = {f["id"] for f in vorhanden}
        bekannte_texte = {_text_hash(f["text"]) for f in vorhanden if "text" in f}
        neu: list[dict[str, Any]] = []
        for i, z in enumerate(zeilen, 1):
            if "zulaessig" in z:
                raise AufrufFehler(f"Zeile {i}: Labels werden nicht importiert, nur blind gelabelt")
            text = str(z.get("text", "")).strip()
            if not text:
                raise AufrufFehler(f"Zeile {i}: text fehlt")
            if _text_hash(text) in bekannte_texte:
                continue
            q = z.get("quelle", quelle)
            if q not in {"echt", "synthetisch"}:
                raise AufrufFehler(f"Zeile {i}: quelle muss echt oder synthetisch sein")
            fall: dict[str, Any] = {
                "id": str(z.get("id") or f"f{len(bekannte_ids) + 1:04d}"),
                "text": text,
                "quelle": q,
            }
            pruefe_id(fall["id"])
            if fall["id"] in bekannte_ids:
                raise AufrufFehler(f"Zeile {i}: id {fall['id']} doppelt")
            if q == "synthetisch":
                gen = z.get("generator", generator)
                fam = str(z.get("generator_familie", generator_familie) or "").lower()
                if not gen or not fam:
                    raise AufrufFehler(f"Zeile {i}: synthetisch braucht generator und Familie")
                fall["generator"], fall["generator_familie"] = gen, fam
                # B3: test-Fälle nie vom Lehrer bzw. seiner Familie
                if fam == lehrer or z.get("nur_dev"):
                    fall["nur_dev"] = True
            if self.versiegelt:
                fall["nur_dev"] = True  # nach dem Versiegeln nur noch dev (Nachtest-Regel)
            bekannte_ids.add(fall["id"])
            bekannte_texte.add(_text_hash(text))
            neu.append(fall)
        for fall in neu:
            haenge_jsonl(self.ordner / "faelle.jsonl", fall)
        log.ereignis("gold_import", set=self.name, anzahl=len(neu))
        return len(neu)

    # Labeln -------------------------------------------------------------------------------

    def _optionen_anzeigen(self, konsole: Konsole) -> list[str]:
        opts = [o for o in self.optionen if o != self.keine_option]
        besch = self.beschreibungen
        for i, o in enumerate(opts, 1):
            konsole.zeige(f"  {i:>2}  {o}" + (f" – {besch[o]}" if o in besch else ""))
        if self.keine_option:
            konsole.zeige(f"   k  {self.keine_option} (keines der Muster trägt)")
        konsole.zeige("   s  überspringen · q  beenden")
        return opts

    def _frage_label(self, konsole: Konsole, opts: list[str]) -> frozenset[str] | str:
        while True:
            antwort = konsole.lies("Zulässig (z. B. 1,4 oder k): ").strip().lower()
            if antwort in {"s", "q"}:
                return antwort
            if antwort == "k" and self.keine_option:
                return frozenset({self.keine_option})
            try:
                nummern = {int(t) for t in antwort.replace(" ", "").split(",") if t}
            except ValueError:
                konsole.zeige("Bitte Nummern, k, s oder q.")
                continue
            if nummern and all(1 <= n <= len(opts) for n in nummern):
                return frozenset(opts[n - 1] for n in nummern)
            konsole.zeige("Ungültige Nummer.")

    def labeln(self, rater: str, konsole: Konsole, *, seed: int = 0) -> int:
        """Blind: nur Text und Optionen, kein Modellvorschlag (B3)."""
        gelabelt = {z["fall"] for z in self.labels() if z["runde"] == 1 and z["rater"] == rater}
        offen = [f for f in self.faelle() if f["id"] not in gelabelt]
        random.Random(seed).shuffle(offen)
        return self._schleife(offen, rater, 1, konsole)

    def zweitlabel(
        self,
        rater: str,
        konsole: Konsole,
        *,
        anteil: float = 0.20,
        min_tage: int = 7,
        seed: int = 0,
        heute: dt.datetime | None = None,
    ) -> int:
        """Stichprobe erneut labeln, frühestens `min_tage` nach dem ersten Label (B3)."""
        heute = heute or jetzt()
        erste: dict[str, dt.datetime] = {}
        zweite: set[str] = set()
        for z in self.labels():
            if z["runde"] == 1 and z["fall"] not in erste:
                erste[z["fall"]] = dt.datetime.fromisoformat(z["am"])
            elif z["runde"] == 2:  # noqa: PLR2004
                zweite.add(z["fall"])
        ziel = max(1, round(anteil * len(erste))) - len(zweite)
        reif = sorted(
            f for f, am in erste.items() if f not in zweite and (heute - am).days >= min_tage
        )
        random.Random(seed).shuffle(reif)
        if ziel <= 0:
            konsole.zeige("Zweitlabel-Anteil ist bereits erreicht.")
            return 0
        if len(reif) < ziel:
            konsole.zeige(f"Nur {len(reif)} Fälle sind {min_tage} Tage alt; benötigt: {ziel}.")
        texte = {f["id"]: f for f in self.faelle()}
        auswahl = [texte[f] for f in reif[:ziel] if f in texte]
        return self._schleife(auswahl, rater, 2, konsole)

    def _schleife(
        self, faelle: list[dict[str, Any]], rater: str, runde: int, konsole: Konsole
    ) -> int:
        anzahl = 0
        for nr, fall in enumerate(faelle, 1):
            konsole.zeige(f"\n── Fall {nr}/{len(faelle)} ──\n{fall['text']}\n")
            opts = self._optionen_anzeigen(konsole)
            antwort = self._frage_label(konsole, opts)
            if antwort == "q":
                break
            if antwort == "s" or isinstance(antwort, str):
                continue
            haenge_jsonl(self.ordner / "labels.jsonl", {
                "fall": fall["id"], "rater": rater, "runde": runde,
                "zulaessig": sorted(antwort), "am": jetzt().isoformat(timespec="seconds"),
            })  # fmt: skip
            anzahl += 1
        log.ereignis("gold_labeln", set=self.name, anzahl=anzahl, runde=runde)
        return anzahl

    # Statistik ----------------------------------------------------------------------------

    def zuverlaessigkeit(self) -> dict[str, Any]:
        je_fall: dict[str, list[frozenset[str]]] = {}
        for z in self.labels():
            je_fall.setdefault(z["fall"], []).append(frozenset(z["zulaessig"]))
        mehrfach = [ls for ls in je_fall.values() if len(ls) >= 2]  # noqa: PLR2004
        alpha = metriken.krippendorff_alpha(mehrfach)
        jac = [metriken.jaccard(ls[0], ls[1]) for ls in mehrfach]
        kappa = {
            o: metriken.cohen_kappa(
                [o in ls[0] for ls in mehrfach], [o in ls[1] for ls in mehrfach]
            )
            for o in self.optionen
        }
        return {
            "faelle_mehrfach": len(mehrfach),
            "faelle_gelabelt": len(je_fall),
            "alpha_masi": alpha,
            "jaccard_mittel": sum(jac) / len(jac) if jac else None,
            "kappa": kappa,
        }

    def statistik(self, regeln: SplitRegeln | None = None) -> dict[str, Any]:
        faelle = self.faelle()
        label = self.endlabel()
        ergebnis: dict[str, Any] = {
            "faelle": len(faelle),
            "gelabelt": sum(1 for f in faelle if f["id"] in label),
            "verteilung": _verteilung(label[f["id"]] for f in faelle if f["id"] in label),
            "synthetisch": _synth(faelle),
            "zuverlaessigkeit": self.zuverlaessigkeit(),
        }
        if self.versiegelt:
            split = self.split_info()
            ergebnis["teil"] = "dev (test versiegelt; Kennzahlen aus split.json)"
            ergebnis["test"] = split["statistik_test"]
            ergebnis["zuverlaessigkeit"] = split.get(
                "zuverlaessigkeit", ergebnis["zuverlaessigkeit"]
            )
        else:
            kriterien = self.bereitschaft(regeln or SplitRegeln())
            ergebnis["bereit"] = all(k.erfuellt for k in kriterien)
            ergebnis["bereitschaft"] = [k.__dict__ for k in kriterien]
        return ergebnis

    def bereitschaft(self, regeln: SplitRegeln) -> list[Kriterium]:
        """Prüft vor dem Versiegeln, wie weit das Set von B3 entfernt ist.

        Notwendige Bedingungen; den genauen Split prüft `plane_split` beim Versiegeln.
        """
        if self.versiegelt:
            raise VersiegelungsFehler("Bereitschaft nur vor dem Versiegeln")
        faelle = self.faelle()
        label = self.endlabel()
        keines = self.keine_option
        geeignet = [f for f in faelle if not f.get("nur_dev")]
        echt = [f for f in faelle if f["quelle"] == "echt"]
        n, n_label = len(faelle), sum(1 for f in faelle if f["id"] in label)
        zuv = self.zuverlaessigkeit()

        def nur_keines(fs: list[dict[str, Any]]) -> int:
            nur = frozenset({keines}) if keines else None
            return sum(1 for f in fs if nur is not None and label.get(f["id"]) == nur)

        ziel = regeln.dev + regeln.test + regeln.reserve
        echt_min = regeln.min_echt_test + regeln.min_echt_dev
        max_synth = regeln.max_synth_dev * max(n - regeln.test, 0) + (
            regeln.max_synth_test * regeln.test
        )
        anteil_zweit = zuv["faelle_mehrfach"] / n_label if n_label else 0.0
        alpha = zuv["alpha_masi"]
        k: list[Kriterium] = [
            Kriterium("Fälle gesamt", n, f"≥ {ziel}", n >= ziel),
            Kriterium("Fälle gelabelt", n_label, f"= {n}", n > 0 and n_label == n),
            Kriterium("echte Pläne", len(echt), f"≥ {echt_min}", len(echt) >= echt_min),
            Kriterium(
                "echte Pläne test-geeignet",
                sum(1 for f in geeignet if f["quelle"] == "echt"),
                f"≥ {regeln.min_echt_test}",
                sum(1 for f in geeignet if f["quelle"] == "echt") >= regeln.min_echt_test,
            ),
            Kriterium(
                "synthetische Fälle",
                _anzahl_synth(faelle),
                f"≤ {int(max_synth + 1e-9)}",
                _anzahl_synth(faelle) <= max_synth + 1e-9,
            ),
        ]
        if keines:
            k += [
                Kriterium(
                    f"{keines} gesamt",
                    nur_keines(faelle),
                    f"≥ {regeln.min_keines_gesamt}",
                    nur_keines(faelle) >= regeln.min_keines_gesamt,
                ),
                Kriterium(
                    f"{keines} test-geeignet",
                    nur_keines(geeignet),
                    f"≥ {regeln.min_keines_test}",
                    nur_keines(geeignet) >= regeln.min_keines_test,
                ),
            ]
        for o in self.optionen:
            if o != keines:
                m = sum(1 for f in geeignet if o in label.get(f["id"], frozenset()))
                k.append(
                    Kriterium(
                        f"{o} test-geeignet zulässig",
                        m,
                        f"≥ {regeln.min_je_option_test}",
                        m >= regeln.min_je_option_test,
                    )
                )
        k += [
            Kriterium(
                "Anteil zweitgelabelt",
                round(anteil_zweit, 3),
                f"≥ {regeln.min_zweitlabel:.2f}",
                n_label > 0 and anteil_zweit >= regeln.min_zweitlabel - 1e-9,
            ),
            Kriterium(
                "Krippendorff's α (MASI)",
                None if alpha is None else round(alpha, 3),
                f"≥ {ALPHA_MIN}",
                alpha is not None and alpha >= ALPHA_MIN,
            ),
        ]
        return k

    # Split und Versiegelung ---------------------------------------------------------------

    def plane_split(self, regeln: SplitRegeln, seed: int) -> tuple[list[str], list[str], list[str]]:
        """Liefert (dev, test, reserve) oder bricht mit allen verletzten Regeln ab."""
        faelle = self.faelle()
        label = self.endlabel()
        fehlend = [f["id"] for f in faelle if f["id"] not in label]
        if fehlend:
            raise AufrufFehler(f"{len(fehlend)} Fälle ohne Label; erst labeln")
        rng = random.Random(seed)
        geeignet = [f for f in faelle if not f.get("nur_dev")]
        rng.shuffle(geeignet)
        geeignet.sort(key=lambda f: f["quelle"] != "echt")  # echt bevorzugt, stabil gemischt
        max_synth = int(regeln.max_synth_test * regeln.test + 1e-9)
        test: list[dict[str, Any]] = []

        def nimm(f: dict[str, Any]) -> bool:
            if f in test or len(test) >= regeln.test:
                return False
            if f["quelle"] == "synthetisch" and _anzahl_synth(test) >= max_synth:
                return False
            test.append(f)
            return True

        keines = self.keine_option
        if keines:
            for f in geeignet:
                if sum(1 for t in test if label[t["id"]] == {keines}) >= regeln.min_keines_test:
                    break
                if label[f["id"]] == {keines}:
                    nimm(f)
        for o in self.optionen:
            if o == keines:
                continue
            for f in sorted(geeignet, key=lambda f: len(label[f["id"]])):
                if sum(1 for t in test if o in label[t["id"]]) >= regeln.min_je_option_test:
                    break
                if o in label[f["id"]]:
                    nimm(f)
        # Rest geschichtet nach Hauptoption auffüllen (Rundlauf über Schichten)
        schichten: dict[str, list[dict[str, Any]]] = {}
        for f in geeignet:
            schichten.setdefault(min(label[f["id"]]), []).append(f)
        while len(test) < regeln.test and any(schichten.values()):
            for s in sorted(schichten):
                if schichten[s]:
                    nimm(schichten[s].pop(0))
        test_ids = {t["id"] for t in test}
        rest = [f for f in faelle if f["id"] not in test_ids]
        rest_geeignet = [f for f in rest if not f.get("nur_dev")]
        rng.shuffle(rest_geeignet)
        reserve = [f["id"] for f in rest_geeignet[: regeln.reserve]]
        dev = [f["id"] for f in rest if f["id"] not in set(reserve)]
        self._pruefe_split(regeln, [f for f in faelle if f["id"] in set(dev)], test, label)
        return dev, [t["id"] for t in test], reserve

    def _pruefe_split(
        self,
        regeln: SplitRegeln,
        dev: list[dict[str, Any]],
        test: list[dict[str, Any]],
        label: dict[str, frozenset[str]],
    ) -> None:
        verstoesse: list[str] = []
        if len(test) < regeln.test:
            verstoesse.append(f"test hat {len(test)} statt {regeln.test} Fälle")
        if test and _anzahl_synth(test) > regeln.max_synth_test * len(test) + 1e-9:
            verstoesse.append("test über dem Anteil synthetischer Fälle")
        if dev and _anzahl_synth(dev) > regeln.max_synth_dev * len(dev) + 1e-9:
            verstoesse.append("dev über dem Anteil synthetischer Fälle")
        if self.keine_option:
            k = sum(1 for t in test if label[t["id"]] == {self.keine_option})
            if k < regeln.min_keines_test:
                verstoesse.append(f"test hat {k} keines-Fälle, mindestens {regeln.min_keines_test}")
        for o in self.optionen:
            if o != self.keine_option:
                n = sum(1 for t in test if o in label[t["id"]])
                if n < regeln.min_je_option_test:
                    verstoesse.append(
                        f"{o} im test {n}-mal zulässig, mindestens {regeln.min_je_option_test}"
                    )
        lehrer = self.manifest()["set"]["lehrer_familie"]
        if any(t.get("generator_familie") == lehrer for t in test):
            verstoesse.append("test enthält Fälle aus der Lehrer-Familie")
        if verstoesse:
            raise AufrufFehler("Split verletzt Regeln: " + "; ".join(verstoesse))

    def versiegele(
        self, regeln: SplitRegeln, seed: int, *, ohne_zuverlaessigkeit: bool = False
    ) -> dict[str, Any]:
        if self.versiegelt:
            raise VersiegelungsFehler("test-Split ist bereits versiegelt")
        zuv = self.zuverlaessigkeit()
        if not ohne_zuverlaessigkeit:
            gelabelt = zuv["faelle_gelabelt"]
            if zuv["faelle_mehrfach"] < 0.2 * gelabelt - 1e-9:
                raise AufrufFehler("weniger als 20 % der Fälle zweitgelabelt (B3)")
            if zuv["alpha_masi"] is None or zuv["alpha_masi"] < ALPHA_MIN:
                raise AufrufFehler(
                    "Krippendorff's α < 0,667: Musterbeschreibungen schärfen und neu labeln"
                )
        dev, test, reserve = self.plane_split(regeln, seed)
        faelle = {f["id"]: f for f in self.faelle()}
        label = self.endlabel()
        alle_labels = self.labels()

        def mit_label(ids: list[str]) -> list[dict[str, Any]]:
            return [{**faelle[i], "zulaessig": sorted(label[i])} for i in ids]

        test_text = jsonl_text(mit_label(test))
        reserve_text = jsonl_text(mit_label(reserve)) if reserve else ""
        stat_test = {
            "faelle": len(test),
            "verteilung": _verteilung(label[i] for i in test),
            "synthetisch": _synth([faelle[i] for i in test]),
        }
        info = {
            "seed": seed,
            "regeln": regeln.__dict__,
            "dev": dev,
            "test_anzahl": len(test),
            "test_sha256": sha256_bytes(test_text.encode()),
            "reserve_anzahl": len(reserve),
            "reserve_sha256": sha256_bytes(reserve_text.encode()) if reserve else None,
            "versiegelt_am": jetzt().isoformat(timespec="seconds"),
            "statistik_test": stat_test,
            "zuverlaessigkeit": zuv,
            "ohne_zuverlaessigkeitspruefung": ohne_zuverlaessigkeit,
        }
        versiegelt = self.ordner / "versiegelt"
        _schreibe_schreibgeschuetzt(versiegelt / "test.jsonl", test_text)
        if reserve:
            _schreibe_schreibgeschuetzt(versiegelt / "reserve.jsonl", reserve_text)
        geheim = set(test) | set(reserve)
        _schreibe_schreibgeschuetzt(
            versiegelt / "labels.jsonl", jsonl_text(z for z in alle_labels if z["fall"] in geheim)
        )
        schreibe_atomar(
            self.ordner / "faelle.jsonl",
            jsonl_text(f for i, f in faelle.items() if i not in geheim),
        )
        schreibe_atomar(
            self.ordner / "labels.jsonl",
            jsonl_text(z for z in alle_labels if z["fall"] not in geheim),
        )
        schreibe_atomar(
            self.ordner / "split.json",
            json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True),
        )
        log.ereignis("gold_versiegelt", set=self.name, anzahl=len(test), hash=info["test_sha256"])
        return info

    def split_info(self) -> dict[str, Any]:
        pfad = self.ordner / "split.json"
        if not pfad.exists():
            raise AufrufFehler(f"{self.name}: noch kein Split")
        daten: dict[str, Any] = json.loads(pfad.read_text(encoding="utf-8"))
        return daten

    def dev_faelle(self) -> list[dict[str, Any]]:
        """dev-Fälle mit Gold-Label; nach dem Split nur die dev-Liste."""
        label = self.endlabel()
        faelle = [f for f in self.faelle() if f["id"] in label]
        if self.versiegelt:
            dev = set(self.split_info()["dev"])
            faelle = [f for f in faelle if f["id"] in dev or f.get("nur_dev")]
        stories = {
            z["fall"]: z["story_text"] for z in lies_jsonl(self.ordner / "stories-dev.jsonl")
        }
        return [
            {**f, "zulaessig": sorted(label[f["id"]]),
             **({"story": stories[f["id"]]} if f["id"] in stories else {})}
            for f in faelle
        ]  # fmt: skip

    def _lies_test_roh(self) -> list[dict[str, Any]]:
        return list(lies_jsonl(self._test_pfad))

    def test_faelle(self, zweck: Zweck) -> list[dict[str, Any]]:
        """Einziger Lesezugriff auf den test-Split: nur im Endlauf, protokolliert, hashgeprüft."""
        if zweck not in ZWECKE_TEST:
            raise VersiegelungsFehler("test-Split ist versiegelt; Zugriff nur im Endlauf")
        if not self.versiegelt:
            raise VersiegelungsFehler("test-Split existiert nicht oder ist nicht versiegelt")
        erwartet = self.split_info()["test_sha256"]
        ist = sha256_datei(self._test_pfad)
        if ist != erwartet:
            raise VersiegelungsFehler("Hash des test-Splits weicht ab: Datei verändert")
        haenge_jsonl(
            self.ordner / "zugriffe.jsonl",
            {"zweck": zweck, "am": jetzt().isoformat(timespec="seconds"), "hash": ist},
        )
        log.ereignis("gold_test_gelesen", set=self.name, status=zweck)
        return self._lies_test_roh()

    # Blinde Urteile -----------------------------------------------------------------------

    def urteile(self, runde: str, konsole: Konsole, *, seed: int = 0) -> int:
        """Vorschläge gemischt, ohne Systemkennung und ohne Gold-Label bewerten (B5)."""
        ordner = self.ordner / "urteile" / pruefe_id(runde)
        vorschlaege = list(lies_jsonl(ordner / "vorschlaege.jsonl"))
        if not vorschlaege:
            raise AufrufFehler(f"keine Vorschläge in urteile/{runde}")
        erledigt = {(u["fall"], u["option"]) for u in lies_jsonl(ordner / "urteile.jsonl")}
        texte = {f["id"]: f["text"] for f in self.test_faelle("endlauf-urteile")}
        texte.update({f["id"]: f["text"] for f in self.faelle()})
        je_fall: dict[str, set[str]] = {}
        for v in vorschlaege:
            je_fall.setdefault(v["fall"], set()).add(v["option"])
        rng = random.Random(seed)
        fall_ids = sorted(je_fall)
        rng.shuffle(fall_ids)
        besch = self.beschreibungen
        anzahl = 0
        for fid in fall_ids:
            offen = sorted(o for o in je_fall[fid] if (fid, o) not in erledigt)
            if not offen:
                continue
            rng.shuffle(offen)
            konsole.zeige(f"\n── Plan ──\n{texte[fid]}\n")
            for o in offen:
                if o == self.keine_option:
                    frage = "Vorschlag: keines der Muster. Trägt wirklich keines? (j/n/q): "
                    gueltig = {"j": "keines_richtig", "n": "keines_falsch"}
                else:
                    konsole.zeige(f"Vorschlag: {o}" + (f" – {besch[o]}" if o in besch else ""))
                    frage = "1 trägt · 2 teilweise · 3 oberflächlich · q beenden: "
                    gueltig = {"1": "traegt", "2": "teilweise", "3": "oberflaechlich"}
                while True:
                    a = konsole.lies(frage).strip().lower()
                    if a == "q":
                        log.ereignis("gold_urteile", set=self.name, anzahl=anzahl)
                        return anzahl
                    if a in gueltig:
                        break
                haenge_jsonl(
                    ordner / "urteile.jsonl",
                    {
                        "fall": fid,
                        "option": o,
                        "urteil": gueltig[a],
                        "am": jetzt().isoformat(timespec="seconds"),
                    },
                )
                anzahl += 1
        log.ereignis("gold_urteile", set=self.name, anzahl=anzahl)
        return anzahl

    def urteile_vollstaendig(self, runde: str) -> bool:
        ordner = self.ordner / "urteile" / pruefe_id(runde)
        noetig = {(v["fall"], v["option"]) for v in lies_jsonl(ordner / "vorschlaege.jsonl")}
        erledigt = {(u["fall"], u["option"]) for u in lies_jsonl(ordner / "urteile.jsonl")}
        return bool(noetig) and noetig <= erledigt


def _text_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).lower().encode()).hexdigest()


def _anzahl_synth(faelle: Iterable[dict[str, Any]]) -> int:
    return sum(1 for f in faelle if f["quelle"] == "synthetisch")


def _verteilung(labels: Iterable[frozenset[str]]) -> dict[str, int]:
    zaehler: Counter[str] = Counter()
    for ls in labels:
        zaehler.update(ls)
    return dict(sorted(zaehler.items()))


def _synth(faelle: list[dict[str, Any]]) -> dict[str, Any]:
    gen: Counter[str] = Counter(
        f.get("generator", "?") for f in faelle if f["quelle"] == "synthetisch"
    )
    n = len(faelle)
    return {"anteil": _anzahl_synth(faelle) / n if n else 0.0, "je_generator": dict(gen)}


def _schreibe_schreibgeschuetzt(pfad: Path, text: str) -> None:
    schreibe_atomar(pfad, text)
    os.chmod(pfad, stat.S_IRUSR | stat.S_IRGRP)
