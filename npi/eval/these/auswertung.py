"""`python -m eval.these auswerten`: Messgrößen nach B4, Entscheidung nach B6, Bericht nach B7."""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from eval.these.entscheidung import Eingang, Entscheidung, entscheide
from eval.these.konfig import TheseKonfig, pruefe_eingefroren
from eval.these.systeme import KEINES
from npi import log, metriken
from npi.berichte import tabelle, zahl
from npi.dateien import lies_jsonl, lies_toml, schreibe_atomar
from npi.fehler import AufrufFehler, KonfigFehler
from npi.modelle import Register

S1_MIN = 0.70
S1_ABSTAND = 0.10
S2_FAKTOR = 0.5
S2_MIN_B0 = 0.10
S2_MIN_VORSCHLAEGE = 20
S3_ABSTAND = 0.05
LUECKEN_GRENZE = 5
BEISPIELE = 10


@dataclass
class SystemWerte:
    kuerzel: str
    faelle: int
    richtig: dict[str, bool]
    gewaehlt: dict[str, str | None]
    konfidenz: dict[str, float | None]
    top1: float
    keines: metriken.KlassenWerte
    auroc: float | None
    auroc_ausgenommen: int
    oberflaechlich: float | None
    vorschlaege_beurteilt: int
    latenz_p95_ms: float | None
    gescheitert: int
    top3: float | None
    makro_f1: float
    nll: float | None
    eindeutige: int
    positions_bias: float
    label_luecken: int
    teil: dict[str, dict[str, float]] = field(default_factory=dict)


def _werte(
    kuerzel: str,
    zeilen: Sequence[Mapping[str, Any]],
    faelle: Sequence[Mapping[str, Any]],
    urteile: Mapping[tuple[str, str], str],
    optionen: Sequence[str],
) -> SystemWerte:
    eigene = [z for z in zeilen if z["system"] == kuerzel]
    kan = {z["fall"]: z for z in eigene if z["reihenfolge"] == "kanonisch"}
    ids = [str(f["id"]) for f in faelle]
    gold = {str(f["id"]): frozenset(f["zulaessig"]) for f in faelle}
    gewaehlt = {i: kan[i]["gewaehlt"] if i in kan else None for i in ids}
    konf = {i: kan[i]["konfidenz"] if i in kan else None for i in ids}
    richtig = {i: metriken.treffer(gewaehlt[i], gold[i]) for i in ids}
    ok = [i for i in ids if gewaehlt[i] is not None and konf[i] is not None]
    vorschlaege = [i for i in ok if gewaehlt[i] != KEINES]
    beurteilt = [i for i in vorschlaege if (i, gewaehlt[i]) in urteile]
    ober = sum(1 for i in beurteilt if urteile[(i, gewaehlt[i] or "")] == "oberflaechlich")
    luecken = sum(
        1
        for i in beurteilt
        if urteile[(i, gewaehlt[i] or "")] == "traegt" and gewaehlt[i] not in gold[i]
    )
    dauern = [float(kan[i]["dauer_ms"]) for i in ok if kan[i].get("dauer_ms") is not None]
    verteilungen: dict[str, dict[str, float]] = {
        i: kan[i]["verteilung"] for i in ok if kan[i].get("verteilung")
    }
    wahlen: dict[str, list[str | None]] = {}
    for z in eigene:
        wahlen.setdefault(z["fall"], []).append(z["gewaehlt"])
    werte = SystemWerte(
        kuerzel=kuerzel, faelle=len(ids), richtig=richtig, gewaehlt=gewaehlt, konfidenz=konf,
        top1=metriken.top1([gewaehlt[i] for i in ids], [gold[i] for i in ids]),
        keines=metriken.klassen_werte([gewaehlt[i] for i in ids], [gold[i] for i in ids],
                                      KEINES, optionen),
        auroc=metriken.auroc([float(konf[i] or 0) for i in ok], [richtig[i] for i in ok]),
        auroc_ausgenommen=len(ids) - len(ok),
        oberflaechlich=ober / len(beurteilt) if beurteilt else None,
        vorschlaege_beurteilt=len(beurteilt),
        latenz_p95_ms=metriken.perzentil(dauern, 95) if dauern else None,
        gescheitert=len(ids) - len(ok),
        top3=(metriken.top_k([verteilungen.get(i) for i in ids], [gold[i] for i in ids], 3)
              if verteilungen else None),
        makro_f1=metriken.makro_f1([gewaehlt[i] for i in ids], [gold[i] for i in ids], optionen),
        nll=(metriken.nll([verteilungen[i] for i in verteilungen],
                          [gold[i] for i in verteilungen]) if verteilungen else None),
        eindeutige=metriken.eindeutige_konfidenzen([float(konf[i] or 0) for i in ok]),
        positions_bias=metriken.positions_bias([wahlen.get(i, []) for i in ids]),
        label_luecken=luecken,
    )  # fmt: skip
    for teil in ("echt", "synthetisch"):
        t_ids = [str(f["id"]) for f in faelle if f.get("quelle") == teil]
        if t_ids:
            werte.teil[teil] = {
                "faelle": float(len(t_ids)),
                "top1": metriken.top1([gewaehlt[i] for i in t_ids], [gold[i] for i in t_ids]),
                "f1_keines": metriken.klassen_werte(
                    [gewaehlt[i] for i in t_ids], [gold[i] for i in t_ids], KEINES, optionen
                ).f1,
            }
    return werte


@dataclass(frozen=True)
class Sekundaer:
    s1: bool | None
    s2: bool | None
    s3: bool | None
    s2_grund: str


def sekundaer(t: SystemWerte, b0: SystemWerte) -> Sekundaer:
    s1 = t.keines.f1 >= S1_MIN and t.keines.f1 >= b0.keines.f1 + S1_ABSTAND
    if b0.oberflaechlich is None or t.oberflaechlich is None:
        s2, grund = None, "keine Urteile"
    elif b0.oberflaechlich < S2_MIN_B0:
        s2, grund = None, "Quote(B0) < 0,10"
    elif min(t.vorschlaege_beurteilt, b0.vorschlaege_beurteilt) < S2_MIN_VORSCHLAEGE:
        s2, grund = None, "weniger als 20 Muster-Vorschläge"
    else:
        s2, grund = t.oberflaechlich <= S2_FAKTOR * b0.oberflaechlich, ""
    s3 = None if t.auroc is None or b0.auroc is None else t.auroc >= b0.auroc + S3_ABSTAND
    return Sekundaer(s1, s2, s3, grund)


def delta_pp(a: SystemWerte, b: SystemWerte, ids: Sequence[str] | None = None) -> float:
    ids = list(ids) if ids is not None else list(a.richtig)
    if not ids:
        return 0.0
    return 100 * (sum(a.richtig[i] for i in ids) - sum(b.richtig[i] for i in ids)) / len(ids)


def vergleich(a: SystemWerte, b: SystemWerte) -> tuple[float, metriken.McNemar]:
    ids = sorted(a.richtig)
    return delta_pp(a, b), metriken.mcnemar_exakt(
        [b.richtig[i] for i in ids], [a.richtig[i] for i in ids]
    )


@dataclass
class Ergebnis:
    werte: dict[str, SystemWerte]
    entscheidung: Entscheidung
    mcnemar: metriken.McNemar
    delta_pp: float
    delta_echt_pp: float | None
    sek: Sekundaer
    s4a: bool
    s4b: bool
    rss_gb: float | None
    bericht: Path


def auswerten(
    k: TheseKonfig,
    lauf_ordner: Path,
    *,
    s4b_gb: float | None = None,
    ohne_urteile: bool = False,
    heute: dt.date | None = None,
) -> Ergebnis:
    pruefe_eingefroren(k)
    meta = lies_toml(lauf_ordner / "lauf.toml")
    zeilen = list(lies_jsonl(lauf_ordner / "ergebnisse.jsonl"))
    faelle = sorted(k.goldset.test_faelle("endlauf-auswertung"), key=lambda f: str(f["id"]))
    runde = str(meta["lauf"]["urteile_runde"])
    if not ohne_urteile and not k.goldset.urteile_vollstaendig(runde):
        raise AufrufFehler(
            f"blinde Urteile unvollständig: npi gold urteile {k.goldset.name} "
            f"--runde {runde} --blind (oder --ohne-urteile)"
        )
    urteile: dict[tuple[str, str], str] = {}
    if not ohne_urteile:
        for u in lies_jsonl(k.goldset.ordner / "urteile" / runde / "urteile.jsonl"):
            urteile[(u["fall"], u["option"])] = u["urteil"]
    optionen = k.goldset.optionen
    werte = {s: _werte(s, zeilen, faelle, urteile, optionen) for s in meta["lauf"]["systeme"]}
    t, b0 = werte["T"], werte["B0"]
    d, mc = vergleich(t, b0)
    echt = [str(f["id"]) for f in faelle if f.get("quelle") == "echt"]
    d_echt = delta_pp(t, b0, echt) if echt else None
    sek = sekundaer(t, b0)
    s4a = t.latenz_p95_ms is not None and t.latenz_p95_ms <= k.latenz_ziel_ms
    rss = s4b_gb if s4b_gb is not None else meta["lauf"].get("rss_gb")
    s4b = rss is not None and float(rss) <= k.speicher_budget_gb
    ent = entscheide(Eingang(d, mc.p, [sek.s1, sek.s2, sek.s3], s4a, s4b, d_echt))
    datum = (heute or dt.date.today()).isoformat()
    bericht = k.ablage.berichte / f"{datum}-these-v{k.version.split('.')[0]}.md"
    ergebnis = Ergebnis(
        werte, ent, mc, d, d_echt, sek, s4a, s4b, None if rss is None else float(rss), bericht
    )
    schreibe_atomar(bericht, bericht_md(k, meta, faelle, ergebnis, ohne_urteile))
    log.ereignis("these_auswertung", status=ent.ergebnis, lauf_id=meta["lauf"]["id"])
    return ergebnis


# Bericht ------------------------------------------------------------------------------------


def _ja(x: bool | None) -> str:
    return "n. a." if x is None else ("ja" if x else "nein")


def bericht_md(
    k: TheseKonfig,
    meta: Mapping[str, Any],
    faelle: Sequence[Mapping[str, Any]],
    e: Ergebnis,
    ohne_urteile: bool,
) -> str:
    fp = meta["fingerabdruck"]
    split = k.goldset.split_info()
    zuv = split.get("zuverlaessigkeit", {})
    try:
        register = Register(k.ablage)
        modelle = [
            [
                s,
                sys.modell,
                register.modelle[sys.modell].datei,
                register.modelle[sys.modell].sha256 or "–",
            ]
            for s, sys in k.systeme.items()
            if sys.modell in register.modelle
        ]
    except KonfigFehler:  # Register optional für den Bericht
        modelle = []
    w = e.werte
    teile = [
        f"# Thesen-Lauf H1 – Versuchsplan {k.version}",
        "",
        "## 1. Kopf",
        "",
        tabelle(["Feld", "Wert"], [
            ["Eingefroren am", meta["einfrierung"]["am"]],
            ["Commit", meta["einfrierung"]["commit"]],
            ["Versuchsplan sha256", fp["versuchsplan_sha256"]],
            ["test-Split sha256", fp["test_sha256"]],
            ["Lauf", meta["lauf"]["id"]],
            ["llama.cpp-Build", meta["lauf"].get("build_info", "unbekannt")],
            ["Fälle", meta["lauf"]["faelle"]],
            ["Krippendorff's α (MASI)", zuv.get("alpha_masi")],
            ["Jaccard (Mittel)", zuv.get("jaccard_mittel")],
        ]),
        "",
        tabelle(["System", "Modell", "Datei", "sha256"], modelle) if modelle else "",
        "",
        "## 2. Systeme",
        "",
        tabelle(
            ["System", "Top-1", "F1 keines", "P keines", "R keines", "oberfl.", "AUROC",
             "P95 ms", "gescheitert", "Top-3", "Makro-F1", "NLL", "eindeutige c", "Pos.-Bias"],
            [[s, v.top1, v.keines.f1, v.keines.praezision, v.keines.recall, v.oberflaechlich,
              v.auroc, v.latenz_p95_ms, v.gescheitert, v.top3, v.makro_f1, v.nll, v.eindeutige,
              v.positions_bias] for s, v in w.items()],
        ),
        "",
        "Getrennt nach echt und synthetisch:",
        "",
        tabelle(["System", "Teil", "Fälle", "Top-1", "F1 keines"],
                [[s, teil, int(x["faelle"]), x["top1"], x["f1_keines"]]
                 for s, v in w.items() for teil, x in v.teil.items()]),
        "",
        "AUROC ohne technisch gescheiterte Antworten (ausgenommen: "
        + ", ".join(f"{s} {v.auroc_ausgenommen}" for s, v in w.items()) + ").",
        "",
        "## 3. McNemar B0 vs. T",
        "",
        tabelle(["", "T richtig", "T falsch"], [
            ["B0 richtig", e.mcnemar.beide_richtig, e.mcnemar.nur_a],
            ["B0 falsch", e.mcnemar.nur_b, e.mcnemar.beide_falsch],
        ]),
        "",
        f"Δ = {e.delta_pp:+.1f} pp; exakter p-Wert = {e.mcnemar.p:.4f}.",
        "",
        "## 4. Entscheidung",
        "",
        tabelle(["Kriterium", "erfüllt", "Hinweis"], [
            ["S1 keines (F1 ≥ 0,70 und ≥ B0 + 0,10)", _ja(e.sek.s1), ""],
            ["S2 Oberflächlichkeit (≤ 0,5 × B0)", _ja(e.sek.s2),
             "ohne Urteile" if ohne_urteile else e.sek.s2_grund],
            ["S3 AUROC (≥ B0 + 0,05)", _ja(e.sek.s3), ""],
            ["S4a Latenz P95 ≤ 300 ms", _ja(e.s4a), zahl(w["T"].latenz_p95_ms)],
            ["S4b Speicher ≤ 11 GB", _ja(e.s4b),
             "nicht gemessen" if e.rss_gb is None else f"{e.rss_gb:.2f} GB"],
        ]),
        "",
        f"**Zeile {e.entscheidung.zeile}: {e.entscheidung.ergebnis}** → {e.entscheidung.folge}.",
        "",
        f"Begründung: {e.entscheidung.begruendung}.",
        "",
        "Echt vs. synthetisch: " + (
            "keine echten Fälle" if e.delta_echt_pp is None
            else f"Δ echt = {e.delta_echt_pp:+.1f} pp"
            + (" → herabgestuft" if e.entscheidung.herabgestuft else "")),
        "",
        "## 5. Fälle mit verschiedenem Ergebnis (erst nach der Entscheidung lesen)",
        "",
        "Nicht für einen Nachtest verwenden.",
        "",
        tabelle(["Fall", "zulässig", "B0", "T"], _verschieden(faelle, w["B0"], w["T"])),
        "",
        "## 6. Label-Lücken",
        "",
        tabelle(["System", "Lücken"], [[s, v.label_luecken] for s, v in w.items()]),
        "",
        _luecken_hinweis(w["B0"], w["T"]),
        "",
        "## 7. Nebenfragen",
        "",
        tabelle(["Frage", "Vergleich", "Δ pp", "p"], _nebenfragen(w)),
        "",
        "---",
        "",
        "KI-Kennzeichnung: Werte beruhen auf Ausgaben lokaler Sprachmodelle; die Entscheidung "
        "folgt der vorab eingefrorenen Regel B6.",
    ]  # fmt: skip
    return "\n".join(teile) + "\n"


def _verschieden(
    faelle: Sequence[Mapping[str, Any]], b0: SystemWerte, t: SystemWerte
) -> list[list[Any]]:
    zeilen = []
    for f in faelle:
        i = str(f["id"])
        if b0.richtig[i] != t.richtig[i]:
            zeilen.append([i, ", ".join(f["zulaessig"]), b0.gewaehlt[i], t.gewaehlt[i]])
    return zeilen[:BEISPIELE]


def _luecken_hinweis(b0: SystemWerte, t: SystemWerte) -> str:
    if abs(b0.label_luecken - t.label_luecken) > LUECKEN_GRENZE:
        return (
            "**Grenze der Aussage:** Die Label-Lücken von B0 und T unterscheiden sich um mehr "
            f"als {LUECKEN_GRENZE} Fälle."
        )
    return "Label-Lücken werden berichtet, im laufenden Test aber nicht korrigiert."


def _nebenfragen(w: Mapping[str, SystemWerte]) -> list[list[Any]]:
    zeilen = []
    for frage, a, b in (
        ("N-a Optimierung", "T", "B1"),
        ("N-b größer", "R", "T"),
        ("N-c Verfahren", "T", "E"),
    ):
        if a in w and b in w:
            d, mc = vergleich(w[a], w[b])
            zeilen.append([frage, f"{a} vs. {b}", d, mc.p])
        else:
            zeilen.append([frage, f"{a} vs. {b}", "nicht gelaufen", None])
    return zeilen
