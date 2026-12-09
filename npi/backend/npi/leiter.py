"""`npi leiter` (D4, US-13.6): misst eine Weiche von der kleinsten Stufe aufwärts und
schreibt die Modellwahl nach modelle/zuordnung.toml – nur auf dev-Fällen."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from pathlib import Path

from npi import log
from npi.berichte import bewertung_md, tabelle
from npi.dateien import schreibe_atomar
from npi.gold import GoldSet
from npi.konfig import Ablage
from npi.llm import Client
from npi.modelle import Register, lies_zuordnung, schreibe_zuordnung
from npi.weiche import Bewertung, Weiche, bewerte


async def leiter(
    client: Client,
    ablage: Ablage,
    register: Register,
    weiche_id: str,
    goldset: GoldSet,
    modelle: Sequence[str],
    *,
    voll: bool = False,
    heute: dt.date | None = None,
) -> tuple[Bewertung | None, list[Bewertung], Path]:
    w = Weiche.lade(ablage.weiche(weiche_id) / "weiche.toml")
    faelle = goldset.dev_faelle()
    reihe = sorted((register.modell(m) for m in modelle), key=lambda m: (m.rang, m.groesse_gb))
    bewertungen: list[Bewertung] = []
    gewaehlt: Bewertung | None = None
    for m in reihe:
        b = await bewerte(client, w, m.id, faelle, backend=m.backend)
        bewertungen.append(b)
        log.ereignis("leiter_stufe", weiche=w.id, modell=m.id, stufe=m.stufe, status=b.bestanden)
        if b.bestanden and gewaehlt is None:
            gewaehlt = b
            if not voll:
                break
    datum = (heute or dt.date.today()).isoformat()
    bericht = ablage.berichte / f"{datum}-leiter-{w.id}.md"
    schreibe_atomar(bericht, _bericht(w, goldset, bewertungen, gewaehlt, voll))
    if gewaehlt is not None:
        rolle = f"weiche:{w.id}"
        alt = lies_zuordnung(ablage).get(rolle, {})
        eintrag = {
            "modell": gewaehlt.modell,
            "backend": gewaehlt.backend,
            "prompt_hash": w.prompt_hash,
            "grund": str(bericht.relative_to(ablage.wurzel)),
        }
        k3 = alt.get("k3") or lies_zuordnung(ablage).get("escalation", {}).get("modell")
        if k3 and k3 != gewaehlt.modell:
            eintrag["k3"] = k3
        schreibe_zuordnung(ablage, rolle, eintrag)
    return gewaehlt, bewertungen, bericht


def _bericht(
    w: Weiche, g: GoldSet, bew: list[Bewertung], gewaehlt: Bewertung | None, voll: bool
) -> str:
    kopf = ["Modell", "Backend", "Genauigkeit", "Makro-F1", "NLL", "Bias", "P95 ms", "bestanden"]
    zeilen = [
        [b.modell, b.backend, b.werte["genauigkeit"], b.werte["makro_f1"], b.werte["nll"],
         b.werte["positions_bias"], b.werte["latenz_p95_ms"], "ja" if b.bestanden else "nein"]
        for b in bew
    ]  # fmt: skip
    teile = [
        f"# Leiter {w.id}",
        "",
        f"- Goldset: `{g.name}` (nur dev, {len(bew[0].faelle) if bew else 0} Fälle)",
        f"- prompt_hash: `{w.prompt_hash}`",
        f"- Modus: {'voll' if voll else 'bis zur ersten bestehenden Stufe'}",
        f"- Ergebnis: **{gewaehlt.modell if gewaehlt else 'keine Stufe besteht'}**",
        "",
        tabelle(kopf, zeilen),
    ]
    for b in bew:
        teile += ["", bewertung_md(b)]
    return "\n".join(teile) + "\n"
