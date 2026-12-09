# Versuchsplan Phase 1 – These H1 (Version 1.1)

> Auszug aus `docs/GESAMTSPEC.md`, Teil B. Wird vor dem ersten Lauf auf dem test-Split mit
> `python -m eval.these einfrieren` per Hash festgeschrieben; danach nur als neue Version mit
> Begründung änderbar. Datum, Commit und Hashes der Einfrierung stehen in
> `eval/these/einfrierung.toml` (nicht hier, weil jede Änderung dieser Datei den Hash bricht).

## Teil B – These und Versuchsplan Phase 1

Phase 1 entscheidet nach einer vorab festgelegten Regel, ob NPI ausgebaut wird (GO) oder die Werkzeuge eigenständig weiterleben (NO-GO). Der Versuchsplan (Version 1.1) wird vor dem ersten Lauf auf dem test-Split eingefroren; danach sind Änderungen nur als neue Version mit Begründung zulässig.

| Feld | Wert |
| --- | --- |
| Zeitrahmen | höchstens 6 Wochen (Sprints 5–7), Entscheidung in Woche 7; höchstens ein Nachtest von 4 Wochen |
| Eingefroren am | siehe `eval/these/einfrierung.toml` |
| Commit-Hash | siehe `eval/these/einfrierung.toml` |
| Hash des test-Splits | siehe `eval/these/einfrierung.toml` |

### B1 These

**H1:** Ein kleines Decision-Modell (lev, 4B) mit Kriterien aus der System-One-Prompt-Schmiede wählt für einen Plan strukturell passende Analogien besser als Gemma 4 E4B mit dem heutigen Freitext-Matcher — und erkennt besser, wann keines der Muster passt.

Begründung: Studien zu LLM-Analogien zeigen hohe Trefferquote bei geringer Präzision, getrieben von Oberflächenähnlichkeit. Ein Decision-Modell mit expliziten Kriterien je Muster und echter Verteilung sollte genau dort besser sein.

Nebenfragen (berichtet, nicht entscheidungsrelevant):

- N-a: Wie viel bringt die Optimierung? (lev mit Schmiede-Entwurf v0 gegen lev optimiert)
- N-b: Hilft größer? (Clef-flash 9B mit denselben Kriterien)
- N-c: Liegt der Gewinn am Decision-Modell oder an den Kriterien? (E4B im Marken-Verfahren mit denselben Kriterien, optional)

### B2 Vergleichssysteme

| Kürzel | System | Modell | Verfahren |
| --- | --- | --- | --- |
| **B0** | heutiger Matcher (Basislinie) | Gemma 4 E4B, Q4\_K\_M | `prompts/pattern_matcher.md` unverändert, JSON-Schema, selbst gemeldeter `match_score`, Schwelle 0,4 → `keines` |
| **B1** | Schmiede-Entwurf | lev, Q8\_0 | N1 über `/v1/systemone` mit Kriterien v0 (Lehrer-Entwurf, nicht optimiert) |
| **T** | These | lev, Q8\_0 | N1 mit optimierten Kriterien (Schmiede auf dev) |
| R | Referenz größer | Clef-flash, Q4\_K\_M | wie T, gleiche `weiche.toml` |
| E | Referenz Verfahren (optional) | Gemma 4 E4B | wie T, Backend `marken` |

Alle Systeme laufen auf demselben Mac mini M4 über denselben `llama-server`, Temperatur 0, fester Seed. Eingabe ist für alle die gleiche Planning Story; sie wird einmal mit E4B erzeugt und eingefroren, damit nur das Matching verglichen wird.

- **Weiche N1 in Phase 1:** Optionen = alle 10 Muster + `keines` (Typ `choice`, 11 Optionen, keine Vorauswahl). Das Kriterium je Muster ist eine verdichtete Beschreibung seines Planungsmusters; genau diese Texte optimiert die Schmiede.
- **Kanonische Reihenfolge:** Muster sortiert nach `pattern_id`, `keines` zuletzt; bei B0 entspricht das der Reihenfolge in `patterns_summary`. Nur dieser Lauf geht in Primärwert, McNemar-Test und Sekundärwerte ein. Zwei weitere Reihenfolgen dienen ausschließlich dem Positions-Bias.

### B3 Daten

| Teil | Fälle | Synthetisch höchstens | Erzeugt von | Zweck | Wer sieht ihn |
| --- | --- | --- | --- | --- | --- |
| dev | 40 | 50 % | Lehrer erlaubt | Schmiede-Optimierung | Lehrer, Schüler, Entwickler |
| test | 60 | 20 % (≤ 12 Fälle) | Modell einer anderen Familie als der Lehrer (z. B. Lehrer Gemma 4 → Generator Qwen3.5 oder Ministral 3) | Thesenprüfung | niemand bis zum Endlauf; per Hash versiegelt |

- Je Fall: Plantext (½–1 Seite), zulässige Muster (eines oder mehrere) **oder** ausschließlich `keines`.
- Mindestens 20 `keines`-Fälle, davon mindestens 12 im test; jedes Muster im test mindestens dreimal zulässig.
- Reale Fälle: eigene Pläne oder in eigenen Worten zusammengefasste öffentliche Projekt- und Lessons-Learned-Berichte. Phase 1 braucht damit mindestens 68 reale Pläne (≥ 48 im test, ≥ 20 in dev).
- Rückfall bei Zeitnot, nur vor dem Einfrieren und hier einzutragen: 30 dev / 50 test, im test weiterhin ≤ 20 % synthetisch.

**Labeln und Zuverlässigkeit:** Labeln blind mit `npi gold labeln --blind`. 20 % der Fälle werden nach mindestens 7 Tagen von derselben Person erneut gelabelt (Intra-Rater-Reliabilität; mit zweiter Person zusätzlich Inter-Rater). Weil ein Fall mehrere zulässige Muster haben kann, ist das Maß **Krippendorff's α mit MASI-Distanz**; dazu mittlere Jaccard-Übereinstimmung und binäres κ je Muster. Bei α < 0,667 werden die Musterbeschreibungen geschärft und neu gelabelt, bevor die Schmiede läuft.

### B4 Messgrößen

Alle Werte stammen aus dem Lauf in kanonischer Reihenfolge auf den 60 test-Fällen. Technisch gescheiterte Antworten zählen als falsch; aus der AUROC-Berechnung werden sie ausgenommen und gezählt.

**Primär – Top-1-Treffer:** Die gewählte Option ist im Gold-Label zulässig. Δ = Top-1(T) − Top-1(B0) in Prozentpunkten; exakter McNemar-Test auf den gepaarten richtig/falsch-Ergebnissen.

| Kürzel | Sekundär | Definition | „T besser“ heißt |
| --- | --- | --- | --- |
| S1 | Erkennen von `keines` | F1 auf der Klasse `keines` (Präzision und Recall zusätzlich berichtet; wählt ein System nie `keines`, ist F1 = 0) | F1(T) ≥ 0,70 und F1(T) ≥ F1(B0) + 0,10 |
| S2 | Oberflächlichkeitsquote | Anteil `oberflaechlich` an allen Muster-Vorschlägen des Systems (Top-1, ohne `keines`) aus der blinden Bewertung | Quote(T) ≤ 0,5 × Quote(B0); nicht anwendbar, wenn Quote(B0) < 0,10 oder ein System < 20 Muster-Vorschläge hat |
| S3 | Güte der Konfidenz | AUROC der Konfidenz *c* für „Top-1 richtig“ | AUROC(T) ≥ AUROC(B0) + 0,05 |

| Kürzel | Technisch | Definition | Ziel |
| --- | --- | --- | --- |
| S4a | Latenz | P95 einer N1-Anfrage, warm mit Präfix-Cache, über die 60 test-Fälle | ≤ 300 ms |
| S4b | Speicher | RSS von `llama-server` im Produktiv-Setup von T: lev Q8\_0 + E4B Q4\_K\_M gleichzeitig, Kontext 8192; Vergleichsmodelle zählen nicht | ≤ 11 GB |

Nur berichtet: Top-3, Makro-F1, NLL, Zahl eindeutiger Konfidenzwerte, Positions-Bias, Latenz von B0, alle Werte getrennt nach echt und synthetisch.

**Konfidenz *c* je System** (Konfidenz, dass die gewählte Antwort richtig ist, begrenzt auf \[0, 1\]):

| System | Antwort | *c* |
| --- | --- | --- |
| B0 | ein Muster | `match_score` |
| B0 | `keines` (Modell gab `null` oder Score < 0,4) | 1 − `match_score` des besten genannten Musters; ohne Score 1 |
| T, B1, R, E | jede Option, auch `keines` | Wahrscheinlichkeit der gewählten Option |

Die Umrechnung bei B0 verhindert, dass richtige `keines`-Antworten mit niedrigem Score als unsicher zählen und den AUROC gegen B0 verschieben.

### B5 Blinde Bewertung

- Je test-Fall werden die Top-1-Muster-Vorschläge aller Systeme gesammelt, Dubletten zusammengefasst, gemischt und **ohne Systemkennung und ohne Gold-Label** gezeigt (`npi gold urteile these-v1 --blind`).
- Je Vorschlag ein Urteil: `traegt`, `teilweise` oder `oberflaechlich`; bei `keines` die Frage, ob wirklich keines der 10 Muster trägt.
- Die Zuordnung zu den Systemen wird erst nach allen Urteilen aufgedeckt.
- **Gold-Label vs. Bewertung:** Der Primärwert beruht nur auf dem Gold-Label; die Bewertung speist nur S2. Ein nicht zulässiges Muster, das blind als `traegt` gilt, ist eine **Label-Lücke**: je System gezählt und berichtet, im laufenden Test aber nicht korrigiert. Unterscheiden sich die Lücken zwischen B0 und T um mehr als 5 Fälle, wird das als Grenze der Aussage genannt.

### B6 Entscheidungsregel

Die Zeilen werden von oben nach unten geprüft; die erste zutreffende entscheidet. „Sekundär besser“ zählt erfüllte Kriterien aus B4 unter den anwendbaren; sind nur zwei anwendbar, müssen beide erfüllt sein, um als „zwei“ zu gelten.

| Nr. | Ergebnis | Bedingung | Folge |
| --- | --- | --- | --- |
| 1 | **NO-GO** | Δ ≤ 0 pp | Phase 2b; kein Nachtest |
| 2 | **NO-GO** | Δ < +5 pp und höchstens ein Sekundärkriterium besser | Phase 2b; kein Nachtest |
| 3 | **GO** | Δ ≥ +10 pp und p < 0,05 und S4a, S4b erfüllt | Phase 2a |
| 4 | **GO mit technischer Auflage** | Δ ≥ +10 pp und p < 0,05, aber S4a oder S4b verfehlt | Phase 2a beginnt mit Leistungspaket (Quantisierung, kürzerer `state`, Präfix-Cache, kleineres Decision-Modell); kein Nachtest. Ziel in 2 Wochen verfehlt → 24-GB-Profil wird per ADR Referenz |
| 5 | **GO unter Vorbehalt** | Δ ≥ +10 pp, p ≥ 0,05, mindestens zwei Sekundärkriterien besser | Nachtest |
| 6 | **unentschieden** | alle übrigen Fälle | Nachtest |

- **Echt vs. synthetisch:** Ergibt Zeile 3 oder 4, aber Δ auf den echten test-Fällen ist ≤ 0 pp, wird auf Zeile 5 herabgestuft.
- **Statistik:** Mit 60 gepaarten Fällen erkennt der exakte McNemar-Test nur deutliche Unterschiede, grob ab 15–20 Prozentpunkten Netto-Vorsprung; kleinere gelten als „nicht belegt“.

**Nachtest (höchstens einmal):** 4 Wochen; neuer test-Split mit 40 Fällen nach denselben Regeln wie B3. Die Schmiede darf zusätzliche dev-Fälle nutzen, aber keine Fälle des alten test-Splits und keine Fallbeispiele aus dem Bericht. Entscheidung auf dem neuen Split allein: Δ ≥ +10 pp und S4 erfüllt → GO („bestätigt, statistisch schwach“); Δ ≥ +10 pp und S4 verfehlt → Zeile 4; sonst NO-GO. Empfehlung: In Phase 1 vorab bis zu 40 Reservefälle labeln und getrennt versiegeln.

### B7 Auswertung

`python -m eval.these auswerten` erzeugt `eval/berichte/<datum>-these-v1.md` mit:

1. Kopf: eingefrorene Version, Hashes, Modell-Dateien, llama.cpp-Build, Zuverlässigkeit (α, Jaccard).
2. Alle Systeme mit Primär-, Sekundär- und technischen Werten, gesamt und getrennt nach echt/synthetisch.
3. McNemar-Tafel B0 vs. T und exakter p-Wert.
4. Entscheidung mit Nummer der zutreffenden Zeile und Prüfung echt vs. synthetisch.
5. Zehn Fälle, in denen T und B0 verschieden lagen — erst nach der Entscheidung einsehen, nicht für einen Nachtest verwenden.
6. Label-Lücken je System.
7. Nebenfragen N-a bis N-c.

In beiden Ausgängen entsteht ein kurzer Ergebnistext (z. B. Blogpost) mit Methode, Zahlen und Grenzen.
