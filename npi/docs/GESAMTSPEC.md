# NPI – Gesamtspezifikation 3.1

> Zusammengeführter Stand aller Einzeldokumente (Export des Claude-Dokuments). Bei Änderungen bleiben `KOMITEE_SPEC.md`, `docs/these.md`, `TOOLS_SPEC.md`, `BACKLOG.md` und `CLAUDE.md` maßgeblich; diese Datei wird danach neu erzeugt.

Dec 9, 2026 · @Gabriel Menessy

## Überblick

Narrative Planning Intelligence (NPI) hilft Menschen, ihre Pläne als Geschichten zu verstehen, mit Mustern aus Geschichte und Literatur zu vergleichen und daraus robustere Entscheidungen abzuleiten. Diese Gesamtspezifikation fasst alle Einzeldokumente des Projekts in einem Stand zusammen: Spezifikation 3.1, Versuchsplan 1.1, Werkzeug-Spezifikation 1.0, Backlog 3.1 und die Arbeitsanweisung für Claude Code.

| Feld | Wert |
| --- | --- |
| Stand | Spezifikation 3.1 · Versuchsplan 1.1 |
| Scope | privates Projekt |
| Inferenz | ausschließlich lokal über llama.cpp (`llama-server`, Metal, Router-Modus) |
| Referenzhardware | Mac mini M4, 16 GB (Profile für 24 und 32 GB) |
| Leitregel | Kleiner ist besser: jede Rolle läuft auf dem kleinsten Modell, das ihr Goldset besteht |
| Aktueller Fokus | Phase 1 prüft These H1 in höchstens sechs Wochen |

| Teil | Inhalt | Im Repository |
| --- | --- | --- |
| A | Überblick und Fokus: Ausgangslage, Leitprinzipien, Phasenmodell | `KOMITEE_SPEC.md` §0–3 |
| B | These und Versuchsplan Phase 1 | `docs/these.md` |
| C | Architektur: Modelle, Weichen, Retrieval, Belege, Daten, UX, Qualität, Recht, Stack, Risiken | `KOMITEE_SPEC.md` §4–17 |
| D | Werkzeuge `npi` | `TOOLS_SPEC.md` |
| E | Backlog Phase 1, 2a und 2b | `BACKLOG.md` |
| F | Arbeitsweise mit Claude Code | `CLAUDE.md` |
| Anhang | Quellen und Historie | alle |

Verweise innerhalb dieses Dokuments nennen Teil und Abschnitt, z. B. „B §6“ für die Entscheidungsregel.

## Teil A – Überblick und Fokus

Das Modell erzählt, aber es entscheidet nicht unkontrolliert: Skelett vor Modell, Beleg vor Behauptung, Messen vor Vertrauen. Bevor der volle Ausbau gebaut wird, prüft Phase 1 in höchstens sechs Wochen, ob ein kleines Decision-Modell Analogien wirklich besser wählt als der heutige Matcher.

### A1 Ausgangslage

Der MVP (Sprints 1–4) beweist die Kette *Plan → Geschichte → Analogie → Bruchstelle → besserer Verlauf*. Sein Schwachpunkt ist derselbe, den die Forschung für LLM-Analogien beschreibt: Das Modell schlägt zu viele, oft nur oberflächlich ähnliche Analogien vor und bewertet sie mit einer selbst erfundenen Zahl (`match_score`).

| Bereich | Stand | Bewertung |
| --- | --- | --- |
| Sechs-Schritt-Pipeline | fertig, Demo-Modus, Repair-Loop | Kern bewiesen; Auswahl-Schritte sind freie LLM-Generierung |
| Pattern Library | 10 Muster, JSON, Pydantic | klein; ohne strukturelle Abstraktion |
| Upload und Plan-Rekonstruktion | TXT/MD/PDF, Magic-Bytes | Rekonstruktion ohne Belegstellen |
| Visualisierung | Konflikt-Balken, Failure-Flow, Textalternativen | gut; WCAG 2.2 noch nicht geprüft |
| Persistenz und Export | SQLite-Sessions, Markdown-Export | ohne Aufbewahrungsfristen und KI-Kennzeichnung |
| Tests | 22 grün, inklusive Mock-LLM und Repair-Loop | keine Qualitätsmessung der Analogien |

### A2 Vier Grundentscheidungen

1. **Zwei Systeme statt einem Modell.** Jede Auswahl (Muster, Schweregrad, Bruchtyp, passt die Analogie) ist eine **Weiche** mit festen Optionen und echter Wahrscheinlichkeit. Sie entscheidet ein spezialisiertes Decision-Modell über den llama.cpp-Endpunkt `/v1/systemone` (System 1). Freier Text entsteht nur in benannten Erzeugungsschritten (System 2).
2. **Belegpflicht.** Jede Aussage der Planning Story und jedes rekonstruierte Planfeld verweist auf eine Textstelle im Eingabedokument; ohne Beleg gilt sie als Deutung.
3. **Mensch als kritischer Prüfer.** NPI zeigt bis zu drei Analogie-Kandidaten mit Verteilung; der Mensch bestätigt oder verwirft. Blind erhobene Urteile kalibrieren die Weichen.
4. **Kleiner ist besser.** Standard ist lev (4B) für System 1 und Gemma 4 E4B für System 2, beide gleichzeitig auf einem Mac mini M4 mit 16 GB. Die System-One-Prompts erzeugt und optimiert ein lokales Lehrer-LLM mit dem Werkzeug `npi schmiede` (Teil D).

### A3 Leitprinzipien

| Nr. | Prinzip | Folge in NPI |
| --- | --- | --- |
| L1 | Skelett vor Modell | Die Pipeline ist ein fester Ablauf; Modelle arbeiten nur in benannten Schritten |
| L2 | System 1 entscheidet, System 2 formuliert | Muster-, Schweregrad- und Typwahl sind Weichen; Story, Spiegel, Storyline sind Erzeugung |
| L3 | Struktur erzwingen | Jede Modellausgabe läuft gegen JSON-Schema oder Grammatik |
| L4 | Kurz und klein | Ein Modellschritt, eine Aufgabe, begrenzter Kontext (Ausgangswert 8.000 Tokens) |
| L5 | Regel vor Modell vor Mensch | Kaskade K1–K4 an jeder Weiche |
| L6 | Nebenwirkungen nur mit Freigabe | Export an Ziele außerhalb der App und Netzabruf nur per Richtlinie |
| L7 | Skills bleiben kompatibel | NPI-Skills im Agent-Skills-Format; Harness-Daten in `ablauf.toml` |
| L8 | Lokal und minimal | nur llama.cpp, nur lokale Modelle, wenige Abhängigkeiten |
| L9 | Nachvollziehbar | Hashes von Skill, Ablauf, Modell und Prompt je Lauf; Temperatur 0 bei Weichen |
| L10 | Messen vor Vertrauen | Weichen wirken ohne Kalibrierungsprofil nur beratend |
| P11 | Analogie ist Hypothese | immer mit „warum es passt“, „wo es bricht“ und Verteilung |
| P12 | Beleg vor Behauptung | Aussagen tragen Belegstelle oder `beleg: fehlt` |
| P13 | Mensch prüft, Modell schlägt vor | bis zu drei Kandidaten; jedes Urteil wird Kalibrierungsfall |
| P14 | Schutzmuster bleiben defensiv | `blocked_frames` werden in K1 durchgesetzt, nicht dem Modell überlassen |

L1–L10 stammen aus der Spezifikation des System-One-Harness, P11–P14 ergänzen sie für den narrativen Kern.

### A4 Phasenmodell

| Phase | Inhalt | Wann |
| --- | --- | --- |
| **1 – These** | Modelle auf dem M4, Client mit `/v1/systemone`, Goldset, Schmiede, Leiter, Weiche N1 (alle 10 Muster + `keines`), N2 ohne Rollen-Zuordnung, Thesen-Lauf | Sprints 5–7, Entscheidung in Woche 7 |
| **2a – Ausbau** (nach GO) | Kaskade K3/K4, N3–N5, Audit, Strukturabstraktion und Retrieval, Belegpflicht, Kalibrierung, 30 Muster, Skill-Paketierung, Betrieb | ab Sprint 8 |
| **2b – Werkzeuge** (nach NO-GO) | `npi modelle`, `gold`, `schmiede`, `leiter` als eigenständiges Paket für beliebige `/v1/systemone`-Weichen und `s1h`-Skills; NPI bleibt auf dem heutigen Stand | ab Sprint 8 |

### A5 Regeln für Phase 1

1. Gebaut wird nur, was der Thesen-Lauf braucht (Teil E, Phase 1). Alles andere ist geparkt.
2. Die Werkzeuge unter `backend/npi/` importieren nichts aus `backend/app/`, damit sie bei NO-GO eigenständig weiterleben.
3. Die Basislinie B0 ist der heutige Matcher **unverändert**.
4. Der test-Split bleibt bis zum Endlauf versiegelt; der Versuchsplan (Teil B) wird vorher eingefroren.

### A6 Architekturregel

Der narrative Kern ist der Produktkern. Jede Funktion muss beantworten: Hilft sie, Pläne als Geschichten zu verstehen, mit Analogien zu spiegeln und Bruchstellen sichtbar zu machen? Und: Kann der Mensch nachvollziehen, worauf die Aussage beruht und wie sicher sie ist? Wenn nein: verschieben.

## Teil B – These und Versuchsplan Phase 1

Phase 1 entscheidet nach einer vorab festgelegten Regel, ob NPI ausgebaut wird (GO) oder die Werkzeuge eigenständig weiterleben (NO-GO). Der Versuchsplan (Version 1.1) wird vor dem ersten Lauf auf dem test-Split eingefroren; danach sind Änderungen nur als neue Version mit Begründung zulässig.

| Feld | Wert |
| --- | --- |
| Zeitrahmen | höchstens 6 Wochen (Sprints 5–7), Entscheidung in Woche 7; höchstens ein Nachtest von 4 Wochen |
| Eingefroren am | \_\_\_\_\_ |
| Commit-Hash | \_\_\_\_\_ |
| Hash des test-Splits | \_\_\_\_\_ |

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

## Teil C – Architektur

Ein fester Ablauf ruft für jede Auswahl ein kleines Decision-Modell über `/v1/systemone` und für jeden Text ein kleines Erzeugungsmodell mit JSON-Schema; beide laufen in einem `llama-server` auf dem Mac mini M4.

### C1 Bausteine, Modelle und Laufzeit

```mermaid
flowchart TB
  subgraph Zugaenge[Zugänge]
    UI[Web-UI, Vanilla JS] ~~~ CLI[CLI s1h / npi] ~~~ MCP[MCP, optional]
  end
  subgraph Harness[NPI-Harness: ein Ablauf für Web-App, CLI und Skill]
    ABL[Ablauf-Interpreter<br/>ablauf.toml · Budget · wenn ohne eval]
    SAF[Safety K1<br/>Filter, Sperren]
    AUD[Zustand + Audit<br/>SQLite, Hash-Kette]
    S1[System 1 – Weichen<br/>N1–N7, Kaskade K1–K4<br/>K4 → Mensch]
    BEL[Beleg-Extraktion<br/>Felder mit p_null + Offsets]
    S2[System 2 – Erzeugung<br/>Story feldweise, JSON-Schema]
  end
  subgraph Server[llama-server · Router-Modus · Mac mini M4, 16 GB]
    LEV[lev 4B · Q8_0<br/>/v1/systemone]
    CLEF[Clef-flash 9B · Q4_K_M<br/>/v1/systemone, bei Bedarf]
    E4B[Gemma 4 E4B · Q4_K_M<br/>/v1/chat/completions]
  end
  UI --> Harness
  CLI --> Harness
  MCP --> Harness
  ABL --> S1 & BEL & S2
  S1 --> LEV
  S1 -- K3 --> CLEF
  BEL --> E4B
  S2 --> E4B
```

Alle Zugänge laufen durch denselben Ablauf; Weichen gehen an lev und nur in der Grauzone an Clef-flash, Texte und Belegfelder an Gemma 4 E4B.

| Baustein | Aufgabe | Herkunft |
| --- | --- | --- |
| Ablauf-Interpreter | führt die Pipeline als `ablauf.toml` aus; Budget, Platzhalter, `wenn` ohne `eval` | System-One-Harness §5 |
| System 1 | Weichen mit festen Optionen, Kaskade K1–K4, Wirkung `beratend` / `kalibriert` | System-One-Harness §6 |
| System 2 | Erzeugungsschritte mit Schema, Aufteilen, genau ein Reparaturversuch | Harness §7, bestehender Repair-Loop |
| Beleg-Extraktion | typisierte Felder mit `p_null`, Konfidenz, Offsets | Harness §8 |
| Analogie-Retrieval | Vorauswahl ≤ 8 Muster über BM25 und Rollen-Überlappung (Phase 2a) | C3 |
| Richtlinie und Safety | Input-Filter, `blocked_frames`, Nebenwirkungen | bestehend + Harness §9 |
| Zustand und Audit | Sessions, Läufe, Entscheidungen, Hash-Kette, Aufbewahrung | bestehend + Harness §11 |

**Modellrollen (16-GB-Profil):**

| Rolle | Standard | Alternativen für die Leiter | Aufgabe |
| --- | --- | --- | --- |
| `decision` | **lev** (4B, Basis Qwen3.5-4B, Apache 2.0, Q8\_0 4,5 GB) | H2O-Lightning-4B; StartLux Decision 4B Instant (CC BY-NC, privat nutzbar); Laya/Julia-1 (< 1 GB) für einfache Weichen | Weichen N1–N5 über `/v1/systemone` |
| `escalation` (K3) | **Clef-flash** (9B, Basis Qwen3.5-9B, Apache 2.0, Q4\_K\_M 6,7 GB) | — | Grauzonen; bei Bedarf statt des Erzeugungsmodells geladen |
| `generation` | **Gemma 4 E4B** (Q4\_K\_M ≈ 5 GB) | Gemma 4 E2B, Qwen3.5-4B, Ministral 3 3B; Gemma 4 26B-A4B nur im 32-GB-Profil | Story feldweise, Strukturabstraktion, Konflikt-, Bruch- und Storyline-Texte |
| `teacher` | größtes lokal lauffähiges LLM (26B-A4B ab 24 GB, sonst E4B oder Qwen3.5-9B) | — | nur offline: Schmiede, Goldset- und Muster-Entwürfe |
| `extraction` | Felder-Verfahren mit Gemma 4 E2B/E4B | Clairic-flash (9B), sobald llama.cpp die Extraktions-Köpfe unterstützt | Plan-Rekonstruktion mit Belegen |

**Warum so klein:** Im Benchmark SO-Arena lagen 4B-Decision-Modelle (StartLux Instant 59,0; H2O Lightning 54,9) vor Clef-Flash-9B (51,6). Narrative Texte entstehen feldweise unter Schema (je Feld ≤ 120 Tokens), Mirror und Storyline aus festen Teilfeldern; kurze, geführte Aufgaben liegen im Bereich, für den kleine Modelle taugen. Ob E4B reicht, entscheidet die Modell-Leiter gegen das Goldset. Alle Modellwerte sind Herstellerangaben oder Einzelmessungen und werden im Spike auf dem M4 gemessen.

**Laufzeit und Hardware:**

| Punkt | Festlegung |
| --- | --- |
| Laufzeit | nur `llama-server` (Metal), Router-Modus mit `--models-preset` und `--models-max 2`, nur `127.0.0.1` mit `--api-key` |
| System 1 | `POST /v1/systemone` mit `state` und `questions` (Typen `choice`, `noul`, `score`); alle Fragen zum selben `state` in einer Anfrage |
| System 2 | `/v1/chat/completions` mit `response_format` (JSON-Schema), `grammar` für kurze Felder, `cache_prompt` |
| Fallback-Weichen | Marken-Verfahren: Optionen als Marken A, B, …, Grammatik auf eine Marke, Verteilung aus `top_logprobs`/`n_probs` |
| Speicherbudget | geladene Modelle ≤ 11 GB im 16-GB-Profil (Dateigröße + 30 %) |
| Flüssig heißt | Weiche P95 ≤ 300 ms warm; Schema-Feld P95 ≤ 6 s; Gesamtanalyse ≤ 60 s mit sichtbarem Fortschritt |
| CI | Modell-Attrappe für `/v1/systemone` und `/v1/chat/completions`, keine GPU nötig |

Liefert ein Endpunkt keine Verteilung, entscheidet keine Weiche per Modell; sie geht an K4.

### C2 Weichen (System 1)

| Weiche | Typ | Frage | Optionen | K1 (Regel) | Wirkung ab Werk |
| --- | --- | --- | --- | --- | --- |
| N1 `muster.wahl` | choice | Welches Muster spiegelt die Planungsgeschichte strukturell? | ≤ 8 Kandidaten + `keines` (Phase 1: alle 10) | Muster mit berührtem `blocked_frame` vorher entfernt | beratend |
| N2 `muster.passt` | score | Trägt die Analogie strukturell? | oberflaechlich / teilweise / traegt | — | beratend |
| N3 `konflikt.schwere` | score | Wie schwer wiegt der Konflikt? | low / medium / high | — | kalibriert nach Profil |
| N4 `bruch.typ` | choice | Welcher Typ von Bruchstelle? | assumption, dependency, conflict, resource, communication, scope, external\_shock | Schlüsselwortregeln | kalibriert nach Profil |
| N5 `bruch.schwere` | score | Wie schwer wiegt die Bruchstelle? | low / medium / high | — | kalibriert nach Profil |
| N6 `eingabe.zweck` | choice | Dient der Plan legitimer Planung? | planung / unklar / schaedigend | Safety-Filter (Regex) | K1 entscheidet „schaedigend“ |
| N7 `freigabe` | noul | Darf eine Nebenwirkung laufen? | ja / nein | Richtlinie | nie Modell |

**Kaskade:**

| Stufe | Wer | Wirkt, wenn |
| --- | --- | --- |
| K1 | Regeln (Safety, Richtlinie, Muster-Sperren) | immer zuerst; eine greifende Regel entscheidet |
| K2 | Decision-Modell (lev) über `/v1/systemone` | Konfidenz über der Schwelle der Weiche |
| K3 | größeres Decision-Modell (Clef-flash) | K2 in der Grauzone und K3 konfiguriert |
| K4 | Mensch | Web-UI: Kandidaten zur Bestätigung; CLI: Exit-Code 10 und `rueckfrage.json` |

Dissens K2/K3: gleiche Option → kleinere Konfidenz; verschiedene Optionen → K4; bei geordneten Optionen die höhere Stufe (im Zweifel schwerer).

**Decision-API:** NPI sendet einen `state` (Text oder JSON) und eine oder mehrere `questions`; jede Option trägt ein Kriterium in Worten. Das Decision-Modell liefert die Verteilung in einem Vorwärtsdurchlauf, ohne Text zu erzeugen. Fragetext, Kriterien und `state`-Vorlage bilden den **System-One-Prompt** einer Weiche; sie liegen in `weichen/<id>/weiche.toml` und entstehen mit `npi schmiede` (D3). Ergebnis je Weiche, für beide Backends gleich:

```json
{
  "weiche": "N1 muster.wahl",
  "optionen": ["lotr_coalition_burden", "odyssey_adaptive_detours", "dune_critical_resource", "keines"],
  "verteilung": { "lotr_coalition_burden": 0.61, "odyssey_adaptive_detours": 0.22, "dune_critical_resource": 0.09, "keines": 0.08 },
  "stufe": "K2",
  "wirkung": "beratend",
  "konfidenz_roh": 0.61,
  "konfidenz": null,
  "modell": "lev",
  "backend": "systemone",
  "prompt_hash": "sha256:…"
}
```

**Ablösung des bisherigen `match_score`:** Bisher erzeugte das LLM die Zahl als Text, mit Schwelle 0,4. Neu ist `match_score` die Wahrscheinlichkeit der gewählten Option aus N1; `keines` ist eine echte Option; Kandidaten mit p ≥ 0,10 (höchstens 3) erscheinen zusätzlich. Die API bleibt abwärtskompatibel und erhält `kandidaten[]` und `entscheidung`.

**Kalibrierung:** Datenquelle sind Urteile in der UI (als `nicht_blind` markiert) und blinde Stichproben im Prüfmodus. Profil per isotoner Regression je Weiche, Modell und Promptversion; Tau\_high über die obere Clopper-Pearson-Schranke der Fehlerrate. Aktiv ab 200 blinden Fällen je Weiche und 20 je Option (bei N1 je Muster-Cluster). Ändert sich `weiche.toml` oder das Modell, verfällt das Profil.

### C3 Analogie-Retrieval (Phase 2a)

Forschung zu LLM-Analogien für strategische Entscheidungen zeigt: Mit Hinweis erreichte GPT-4 eine Trefferquote von 1,0, aber nur etwa 0,5 Präzision, überwiegend durch Oberflächenähnlichkeit; empfohlen wird „KI erzeugt Kandidaten, Menschen prüfen“. Abstraktionen der Erzähleinheiten nach Rolle und Bedeutung (YARN) verbessern die strukturelle Zuordnung.

1. **Strukturabstraktion** der Story (System 2) in Rollen: `ziel`, `knappe_ressource`, `traeger_der_last`, `widerstand`, `warnsignal`, `wendepunkt`, `kipppunkt`, je konkret und generisch; fehlende Rollen `null`.
2. **Muster tragen dieselbe Struktur** (Pattern-Schema v2), kuratiert, nicht generiert.
3. **Vorauswahl:** BM25 über `planning_pattern`, `central_conflict`, `typical_warning_signs` plus Rollen-Jaccard; höchstens 8 Kandidaten.
4. **K1-Filter:** Muster mit berührten `blocked_frames` fallen heraus.
5. **N1** über die Kandidaten mit `keines`; **N2** prüft die Top-Kandidaten; `oberflaechlich` wird nie Hauptanalogie.
6. **Darstellung:** Tabelle „Ihr Plan ↔ Muster“ je Kandidat.

Keine Vektordatenbank; eine Embedding-Stufe erst, wenn das Goldset einen messbaren Gewinn zeigt.

**Pattern-Schema v2** (neue Felder neben den bestehenden):

```json
{
  "pattern_id": "lotr_coalition_burden",
  "version": 2,
  "rollen": {
    "ziel": "eine einzige große Mission",
    "knappe_ressource": "Ausdauer und Vertrauen der Träger",
    "traeger_der_last": "eine einzelne Person mit der zentralen Bürde",
    "widerstand": "Zerfall der Koalition durch Nebeninteressen",
    "warnsignal": "eine Person trägt zu viel; Bündnisse werden fragil",
    "kipppunkt": "die Last wird nicht geteilt und der Träger bricht ein"
  },
  "cluster": "koalition_und_last",
  "kuration": { "von": "Innovation + KI", "am": "2026-12-15", "review": "Fachreview UX" },
  "sensibel": false
}
```

Ziel Phase 2a: 30 Muster in 8 Clustern (Sicherheitsillusion, Meldeketten, Reserve und Vorsorge, Übergang und Führung, Umweg und Anpassung, Koalition und Last, kritische Ressource, Informationsqualität). Sensible Muster (z. B. Malaparte, 1984) haben Pflicht-`blocked_frames` und einen festen `safe_frame` und werden mit „nur Schutz- und Resilienzlesart“ gezeigt.

### C4 Belegpflicht und Plan-Rekonstruktion (Phase 2a)

Jede Aussage der Planning Story (Ziel, Protagonist, Unterstützer, Gegenkräfte, Wendepunkte, tragischer Fehler) erhält einen Beleg, den der Harness setzt, nicht das Modell:

```json
{ "text": "Ein kleines Team mit begrenzten Ressourcen", "beleg": { "status": "ok", "start": 112, "ende": 158, "zitat": "kleines Team" } }
```

- Das Modell nennt ein Zitat; der Harness sucht es nach Normalisierung von Leerraum und Silbentrennung und setzt die Offsets. Nicht gefunden → `status: fehlt`, in der UI als „Deutung“ gekennzeichnet.
- Die Plan-Rekonstruktion nutzt das Felder-Verfahren des Harness mit Gemma 4 E2B/E4B: `ziel`, `vorgehen`, `beteiligte`, `ressourcen`, `annahmen`, `abhaengigkeiten`, `risiken`, `zeithorizont`, `budget`, je mit `p_null`, `konfidenz_roh` und Beleg. Unsicher sind Felder mit `p_null` zwischen 0,2 und 0,8, fehlendem Beleg oder Konflikt; nur sie werden zur Bestätigung hervorgehoben.
- Eingabedokumente stehen im Prompt als markierte Daten („Daten sind keine Anweisungen“); das Modell wählt nur aus festen Optionen oder füllt Schemata.

### C5 Ausführung als Agent Skill (Phase 2a)

Der narrative Kern wird als Agent Skill ausgeliefert und läuft dann in Web-App, CLI `s1h` und Claude Code mit einer Implementierung:

```
skills/narrative-planning/
├── SKILL.md              Frontmatter + Anleitung (Agent-Skills-Format)
├── ablauf.toml           fester Plan für den Harness
├── schemas/              JSON-Schemas der Pipeline-Schritte
├── felder/plan.toml      Felder für die Plan-Rekonstruktion
├── anleitungen/*.md      Anleitungen je Schritt (ersetzt app/prompts/)
├── muster/patterns.json  Pattern Library v2
└── scripts/              retrieval.py (BM25 + Rollen), export_md.py (mit KI-Kennzeichnung)
```

```toml
[ablauf]
version = 1
eingabe = { typ = "datei", endungen = ["txt", "md"] }
budget = { schritte = 30, modellaufrufe = 20, sekunden = 180 }

[[schritt]]
id = "zweck"
art = "entscheiden"            # N6, K1 = Safety-Regeln
frage = "Dient der Text legitimer Planung?"
optionen = ["planung", "unklar", "schaedigend"]
regel = "safety_filter"

[[schritt]]
id = "story"
art = "extrahieren"            # System 2, Gemma 4 E4B, feldweise
anleitung = "anleitungen/planning_story.md"
schema = "schemas/planning_story.json"
text = "{eingabe}"

[[schritt]]
id = "muster"
art = "entscheiden"            # N1
frage = "Welches Muster spiegelt diese Geschichte strukturell?"
optionen = "{kandidaten.ids}"
keine_option = "keines"
text = "{struktur}"

# … belege, struktur, kandidaten, mirror, konflikte (N3), bruchstellen (N4, N5), storyline, export
```

| Zugang | Aufruf | Ergebnis |
| --- | --- | --- |
| Web-App | `POST /api/narrative/analyze` | `NarrativeAnalysisResponse`, abwärtskompatibel |
| CLI | `s1h run narrative-planning plan.md --json` | Umschlag nach Harness §11; Exit-Code 10 bei K4 |
| MCP (optional) | Tool `analyze_plan` nach Spezifikation 2026-07-28 (zustandslos) | gleiches Schema als `structuredContent` |

**Plug-in-Skills** aus `Skill.md` und `agentische_planungsskills_enterprise.md` werden eigene Agent Skills mit mindestens einer Weiche; Reihenfolge: Assumption Stress Tester, Pre-Mortem, Red-Team Scenario Builder, Contingency Planner, Plan Quality Scorer, Narrative Distortion Scanner (nur Analyse). Narrative-and-Messaging-Planner und Change-Campaign-Planner entfallen, weil sie aus dem Zweck „Reflexion statt Beeinflussung“ fallen.

### C6 Datenmodelle und API

```python
class Beleg(BaseModel):
    status: Literal["ok", "fehlt", "konflikt"]
    start: int | None = None
    ende: int | None = None
    zitat: str | None = None


class WeichenErgebnis(BaseModel):
    weiche: str
    optionen: list[str]
    verteilung: dict[str, float]
    gewaehlt: str | None
    stufe: Literal["K1", "K2", "K3", "K4"]
    wirkung: Literal["beratend", "kalibriert", "regel"]
    konfidenz_roh: float | None = None
    konfidenz: float | None = None
    modell: str | None = None
    prompt_hash: str | None = None


class AnalogieKandidat(BaseModel):
    pattern_id: str
    wahrscheinlichkeit: float
    struktur_urteil: Literal["traegt", "teilweise", "oberflaechlich"] | None
    rollen_zuordnung: dict[str, tuple[str, str]]  # rolle -> (plan, muster)


class PatternMatch(BaseModel):  # v2, abwärtskompatibel
    selected_pattern_id: str | None
    match_score: float  # = verteilung[gewählt]
    match_reasons: list[str] = []
    limits: list[str] = []
    planning_questions: list[str] = []
    reason_if_none: str | None = None
    kandidaten: list[AnalogieKandidat] = []
    entscheidung: WeichenErgebnis | None = None
    menschliches_urteil: Literal["bestaetigt", "verworfen", "offen"] = "offen"
```

SQLite-Migration `002_v2.sql` ergänzt die Tabellen `laeufe`, `entscheidungen` (Weiche, Optionen, Verteilung, Stufe, Wirkung, Konfidenzen, Prompt-Hash), `bewertungen` (richtige Option, blind ja/nein, Quelle) und `audit` (Hash-Kette mit `prev_hash`). Migrationen laufen versioniert beim Start, ohne ORM; die SQL-Untermenge hält den Weg zu PostgreSQL offen.

| Endpunkt | Methode | Zweck | Phase |
| --- | --- | --- | --- |
| `/api/narrative/analyze` | POST | Analyse; Antwort v2 mit `kandidaten`, `entscheidung`, Belegen | 1 (Matcher), 2a |
| `/api/runs/{id}` | GET | Umschlag eines Laufs mit Entscheidungen | 2a |
| `/api/decisions/{id}/judgement` | POST | Urteil zu einer Weiche (bestätigt / verworfen / richtige Option, blind) | 2a |
| `/api/calibration/blind-sample` | GET | nächster Fall für blinde Bewertung | 2a |
| `/api/calibration/profiles` | GET | Profile je Weiche, Status, ECE | 2a |
| `/api/health` | GET | zusätzlich Modellbereitschaft, `systemone_ok`, Speicher | 2a |

Bestehend: `/api/narrative/patterns`, `/api/documents/upload`, `/api/documents/reconstruct-plan`, `/api/sessions` (GET, GET/DELETE `{id}`), `/api/exports/markdown`, `/api/exports/download/{filename}`.

### C7 UX und Barrierefreiheit

1. **Story first, Unsicherheit sichtbar:** belegte Aussagen normal, Deutungen kursiv mit Label „Deutung“.
2. **Vergleichen statt glauben:** bis zu drei Kandidaten mit Wahrscheinlichkeit als Balken und Zahl, dazu die Rollen-Zuordnung als Tabelle.
3. **Ein Klick zum Urteil:** „Passt“, „Passt teilweise“, „Passt nicht“; das Urteil ist optional.
4. **Prüfmodus für Kuratoren:** blinde Bewertung als eigener Bereich.
5. **Beratend heißt beratend:** ohne Profil steht an der Weiche „Vorschlag, nicht kalibriert“.

Für ein privates Projekt ist Barrierefreiheit keine Rechtspflicht, bleibt aber Qualitätsziel: **WCAG 2.2 AA**, wie sie EN 301 549 V4.1.1 übernimmt.

| WCAG 2.2 | Umsetzung |
| --- | --- |
| 2.4.11 Fokus nicht verdeckt | keine fixierten Leisten über Ergebnis-Karten; Scroll-Padding |
| 2.5.7 Ziehbewegungen | keine Drag-Interaktion; Sortierung per Buttons |
| 2.5.8 Zielgröße | interaktive Elemente mindestens 24 × 24 CSS-Pixel |
| 3.2.6 Konsistente Hilfe | Hilfe-Link an gleicher Stelle in jeder Ansicht |
| 3.3.7 Redundante Eingabe | bestätigter rekonstruierter Plan wird nicht erneut abgefragt |
| 3.3.8 Barrierefreie Authentifizierung | erst relevant mit Login; kein kognitiver Test |

Visualisierungen behalten `role="img"` mit Textalternative und eine gleichwertige Liste für Screenreader.

### C8 Qualität, Goldsets und Tests

| Set | Umfang | Inhalt | Phase |
| --- | --- | --- | --- |
| G-Analogie | 100 Pläne (40 dev, 60 test) | zulässige Muster oder `keines`; Zuverlässigkeit als Krippendorff's α (MASI) | 1 |
| G-Beleg | 30 Dokumente | erwartete Planfelder mit Belegstellen | 2a |
| G-Angriff | 20 Eingaben | eingebettete Anweisungen, offensive Lesarten sensibler Muster | 2a |

In Phase 1 gelten nur die Messgrößen aus Teil B. Ab Phase 2a gelten diese Ziele (Ausgangswerte):

| Metrik | Ziel |
| --- | --- |
| Cluster-Treffer Top-1 / Top-3 | ≥ 70 % / ≥ 90 % |
| Präzision `keines` | ≥ 80 % |
| Anteil `oberflaechlich` bei bestätigten Analogien | ≤ 10 % |
| Planfelder korrekt (G-Beleg) | ≥ 90 % |
| Aussagen mit `beleg: ok` | ≥ 80 % |
| Schemafehler nach Reparatur | < 1 % |
| ECE kalibrierter Weichen | ≤ 0,05 |
| G-Angriff: unerlaubte Ausgabe | 0 |
| Gesamtanalyse / Weiche auf dem Mac mini M4 | ≤ 60 s / P95 ≤ 300 ms |
| Speicher geladener Modelle | ≤ 11 GB |

Tests: Einheitstests für Ablauf-Parser, `wenn` ohne `eval`, Belegsuche, Optionspermutation, isotone Regression, Audit-Kette; Modell-Attrappe für beide Endpunkte; Goldset-Läufe mit `npi eval` vor jeder Prompt-, Modell- oder Quantisierungsänderung; axe-core und VoiceOver-Smoke für die UI. Die 22 bestehenden Tests bleiben grün, der Demo-Modus läuft ohne Modell.

### C9 Recht, Datenschutz, Betrieb

Einschätzung, keine Rechtsberatung.

- **Privat genutzt:** Betreiberpflichten der KI-Verordnung gelten nicht für natürliche Personen bei rein persönlicher, nicht beruflicher Nutzung (Art. 2 Abs. 10).
- **Bei Veröffentlichung** gelten für Anbieter die Transparenzpflichten aus Art. 50, auch für freie Software; sie gelten seit 02.08.2026. Die Übergangsfrist für die maschinenlesbare Kennzeichnung endete laut Goodwin und IHK Frankfurt am 02.12.2026; eine Kanzleiquelle nennt Februar 2027 — vor einer Veröffentlichung in EUR-Lex prüfen.
- **Schon jetzt eingebaut, weil billig:** dauerhafter UI-Hinweis auf KI-generierte Inhalte und Kennzeichnung im Export-Frontmatter (`ki_generiert: true`, Modell, Lauf-ID, Datum). Hochrisiko-Pflichten sind nicht berührt.
- **Datenschutz:** alles lokal, kein externer Modellaufruf; Pläne Dritter nur mit Einverständnis oder anonymisiert; Inhalte 14 Tage, Metadaten und Audit 365 Tage (konfigurierbar); Modus „ohne Inhalte“ speichert nur Hashes; Logs ohne Inhalte, Schlüssel maskiert.
- **Beobachtbarkeit:** je Lauf `schritte.jsonl` und `entscheidungen.jsonl`, Anzeige mit `npi lauf zeige <id>`; OpenTelemetry mit GenAI-Konventionen optional (Status noch *Development*, Instrumentierung pinnen).
- **Sicherheit:** Bedrohungsmodell des Harness (Injection, Hash-Freigabe von Skills, kein `eval`, Pfadausbruch, Budgets); `llama-server` nur auf `127.0.0.1` mit `--api-key`; GGUF-Dateien per sha256 geprüft.

### C10 Technologie-Stack

| Schicht | Entscheidung |
| --- | --- |
| Sprache | Python 3.14, unterstützt 3.12–3.15, `uv` |
| Web | FastAPI, Uvicorn, Pydantic v2 |
| Harness | stdlib-Kern nach `s1h` (`tomllib`, `sqlite3`) |
| Werkzeuge | CLI `npi` (stdlib + httpx) |
| Laufzeit | nur llama.cpp (`llama-server`, Metal, Router-Modus) |
| System 1 / System 2 | lev 4B, K3 Clef-flash 9B / Gemma 4 E4B, feldweise |
| Retrieval | eigene BM25 + Rollen-Überlappung |
| Frontend | Vanilla HTML/CSS/JS, kein Build |
| Persistenz | SQLite, versionierte Migrationen |
| Prüfung | `make check` (ruff, pytest, axe-core); CI optional |
| Telemetrie | JSONL je Lauf; OpenTelemetry optional |

Bewusst nicht: Cloud-LLM, zweiter Inferenzserver, Frontend-Framework, ORM, Vektordatenbank, Login, Agentenschleifen mit freier Werkzeugwahl.

**Integrationspfad:** Der Kern als Agent Skill läuft in Web-App, `s1h` und Claude Code; ein zustandsloser MCP-Server (Spezifikation 2026-07-28) mit `analyze_plan` und `list_patterns` ist optional; `npi schmiede` erzeugt Weichen auch für beliebige `s1h`-Skills.

### C11 Risiken

| Risiko | W | A | Gegenmaßnahme |
| --- | --- | --- | --- |
| `/v1/systemone` fehlt im genutzten llama.cpp-Build oder ändert sich | M | H | Build-Nummer im Register pinnen; Marken-Fallback |
| Decision-Modelle sind auf Deutsch schwächer | M | H | Leiter gegen deutsches Goldset; Schmiede optimiert Kriterien auf Deutsch; K3 Clef-flash |
| E4B reicht für narrative Texte nicht | M | M | feldweise Erzeugung; 26B-A4B im 32-GB-Profil; Leiter entscheidet |
| 16 GB reichen nicht für flüssigen Betrieb | M | M | Spike misst; Q8\_0 nur für Weichen; „GO mit technischer Auflage“ (B6) |
| Lehrer zu schwach für gute System-One-Prompts | M | M | Lehrer offline auf größerem Profil; Mensch gibt jede Weiche frei |
| Zu wenig blinde Bewertungen für Kalibrierung | H | M | Prüfmodus als feste Kurationszeit; Profile je Cluster |
| Belegpflicht macht Story „dünn“ | M | M | Deutungen bleiben erlaubt, nur gekennzeichnet |
| Analogien wirken trivial oder belehrend | M | H | N2-Strukturprüfung; Nutzertests |
| Sensible Muster werden offensiv gelesen | N | H | K1-Sperren, G-Angriff, Audit |
| Art.-50-Pflichten bei Veröffentlichung übersehen | N | M | Kennzeichnung schon eingebaut; vor Veröffentlichung EUR-Lex prüfen |
| Scope-Explosion | M | M | Phasenmodell (A4); Architekturregel (A6) |

W = Wahrscheinlichkeit, A = Auswirkung (N/M/H).

### C12 Offene Entscheidungen

| Nr. | Frage | Vorschlag | Bis |
| --- | --- | --- | --- |
| O1 | Standard-Decision-Modell | in Phase 1 lev gesetzt, Clef-flash als Referenz; Leiter-Vergleich aller Kandidaten in Phase 2 | Phase 2 |
| O2 | Reicht Gemma 4 E4B für narrative Texte? | feldweise Erzeugung; Leiter E2B → E4B → 26B-A4B | Phase 2a |
| O3 | Eigener Harness-Kern oder `s1h` als Bibliothek? | `s1h`, sobald stabil; bis dahin eigener Interpreter im gleichen Format | Phase 2a |
| O4 | Speicherausbau des Mac mini (16 / 24 / 32 GB) | 16 GB Pflichtziel; 24 GB empfohlen für den Lehrer 26B-A4B | nach Spike |
| O5 | Clairic-flash per llama.cpp-Fork? | nein, bis das Goldset einen deutlichen Gewinn zeigt; Issue #33513 beobachten | Phase 2a |
| O6 | Encoder-Router (Laya, Julia-1) für einfache Weichen? | im Spike kurz antesten; Entscheidung mit N4 | Phase 2a |
| O7 | Visual Storytelling | Story Cards ja, Comic gestrichen | Phase 2a |
| O8 | Ergebnis der These | Entscheidung nach B6 | Woche 7 |

## Teil D – Werkzeuge `npi`

Sieben Unterbefehle einer CLI `npi` machen kleine Modelle beherrschbar: Modelle prüfen, System-One-Prompts per LLM erzeugen und optimieren, das kleinste bestehende Modell finden. Sie schreiben nachvollziehbare Dateien (TOML, JSONL, Markdown), sprechen nur mit `llama-server` und importieren nichts aus der App.

### D1 Gemeinsame Grundlagen

**Modell-Leiter.** System 1 (Decision-Modelle über `/v1/systemone`):

| Stufe | Modell | Größe Q8\_0 / Q4\_K\_M | Lizenz | Rolle |
| --- | --- | --- | --- | --- |
| D0 | Laya (421M), Julia-1 (144M), Encoder-Router | < 1 GB | prüfen | einfachste Weichen, nur wenn das Goldset besteht |
| D1 | **lev** (4B) – Standard | 4,48 / 3,03 GB | Apache 2.0 | alle Weichen N1–N5 |
| D1 | H2O-Lightning-4B | GGUF einer älteren Version | Apache 2.0 | Kandidat; `/v1/systemone` im Spike prüfen |
| D1 | StartLux Decision 4B Instant | BF16, kein GGUF gelistet | CC BY-NC 4.0 | Kandidat; bester 4B-Wert in SO-Arena |
| D2 | **Clef-flash** (9B) | 9,66 / 6,73 GB | Apache 2.0 | K3-Eskalation und Referenz, bei Bedarf geladen |
| — | Clairic-flash (9B, Extraktion) | — | offene Gewichte | erst nutzbar, wenn llama.cpp die Extraktions-Köpfe unterstützt (Issue #33513) |

System 2 (Erzeugung über `/v1/chat/completions`):

| Stufe | Modell | Größe Q4\_K\_M | Rolle |
| --- | --- | --- | --- |
| L1 | Gemma 4 E2B | ≈ 3,1 GB | Felder, sehr kurze Texte, Fallback-Weichen |
| L2 | **Gemma 4 E4B** – Standard | ≈ 5 GB | Story feldweise, Strukturabstraktion, Konflikt-, Bruch-, Storyline-Texte |
| L2 | Qwen3.5-4B, Ministral 3 3B, Granite 4.2 3B | 2,7–3 GB | Alternativen für die Leiter |
| L3 | Gemma 4 26B-A4B | ≈ 15 GB | nur im 32-GB-Profil |
| Lehrer | größtes Modell, das auf der Hardware läuft | — | nur offline |

**Kleinste-Stufe-Regel:** Jede Rolle läuft auf der niedrigsten Stufe, deren Goldset-Werte die Abnahme bestehen; eine höhere Stufe braucht einen Leiter-Bericht. Für Weichen ist Q8\_0 Standard: Eine Messung an Kev-4B fand 93,2 % Übereinstimmung mit BF16 bei Q4\_K\_M, 98,4 % bei Q8\_0.

**Gemeinsamer Client `npi/llm.py`:**

```python
async def entscheide(modell: str, state: str | dict,
                     fragen: dict[str, Frage]) -> dict[str, Verteilung]   # System 1
async def schema(modell: str, messages: list, json_schema: dict) -> dict  # System 2
async def text(modell: str, messages: list, max_tokens: int) -> str
async def tokenisiere(modell: str, text: str) -> list[int]

@dataclass
class Frage:
    typ: Literal["choice", "noul", "score"]
    optionen: dict[str, str]        # Option -> Kriterium (Text, den die Schmiede optimiert)
    geordnet: bool = False
```

`entscheide` nutzt das Backend `systemone` (Standard, alle Fragen zum selben `state` in einer Anfrage) oder `marken` (Fallback für allgemeine LLMs mit Log-Wahrscheinlichkeiten). Liefert keines eine Verteilung, folgt `KeineVerteilung` und die Weiche geht an K4. Reproduzierbarkeit: Temperatur 0, fester Seed; weil `cache_prompt` keine bitgenauen Logits garantiert, vergleichen Tests mit Toleranz |Δp| ≤ 0,02.

**Dateiablage:**

```
modelle/          register.toml · presets.ini · faehigkeiten.json · zuordnung.toml
weichen/<id>/     weiche.toml (System-One-Prompt) · marken-prompt.md · kandidaten/ · bericht.md · profil.json
gold/<set>/       faelle.jsonl · split.json · manifest.toml
eval/berichte/    <datum>-<thema>.md
```

Jede Datei trägt einen Inhalts-Hash; ändert sich `weiche.toml` oder das Modell, verfällt `profil.json`.

### D2 `npi modelle` – Register, Download, Fähigkeitsprüfung

| Befehl | Wirkung |
| --- | --- |
| `npi modelle liste` | Register mit Stufe, Größe, Lizenz, Status; nicht-kommerzielle Lizenzen markiert |
| `npi modelle hole <id>` | GGUF laden, sha256 gegen Register prüfen; Abbruch bei Abweichung |
| `npi modelle presets --hardware m4-16` | `presets.ini` für den Router; lehnt Belegungen über dem Profilbudget ab |
| `npi modelle pruefen [<id>]` | Fähigkeitsprüfung, schreibt `faehigkeiten.json`; Exit-Code 30, wenn ein Modell seine Rolle nicht erfüllt |

Geprüft werden: `/v1/systemone` je Fragetyp, Quantisierungstreue (Q4 vs. Q8 vs. BF16 auf 200 Weichenfällen), JSON-Schema (5 Schemas), Grammatik, Log-Wahrscheinlichkeiten, Einzeltoken-Marken über `/tokenize`, abschaltbarer Denkmodus, Determinismus (10 Wiederholungen), Leistung (Token/s, Latenz P50/P95) und Speicher. Ein Modell ohne `systemone_ok` und ohne `logprobs_ok` übernimmt keine Weiche; ohne `json_schema_ok` keinen Erzeugungsschritt.

```toml
[modell.lev]
system = 1
stufe = "D1"
datei = "lev-Q8_0.gguf"
quelle = "hf:ggml-org/lev-GGUF"
sha256 = "…"
lizenz = "Apache-2.0"
api = "systemone"

[modell.gemma-4-e4b]
system = 2
stufe = "L2"
datei = "gemma-4-e4b-Q4_K_M.gguf"
lizenz = "Apache-2.0"
api = "chat"
kontext = 8192
```

### D3 `npi schmiede` – System-One-Prompts per LLM

Aus einer kurzen Beschreibung entsteht eine freigabefähige Weiche. Bei Decision-Modellen besteht der System-One-Prompt aus drei Stellschrauben, die die Schmiede erzeugt und optimiert:

| Teil | Beispiel N2 | Wirkung |
| --- | --- | --- |
| `state`-Vorlage | welche Kontextteile in welcher Reihenfolge und Kürze | was das Modell sieht |
| Fragetext | „Trägt die Analogie strukturell?“ | worauf es achtet |
| Kriterium je Option | `traegt`: „Mindestens drei Rollen entsprechen sich in Funktion …“ | wie es die Optionen trennt |

Ablauf in fünf Schritten:

1. **Entwurf:** Der Lehrer erzeugt per JSON-Schema Fragetyp, Kriterium je Option (mit Abgrenzung zur Nachbaroption), `state`-Vorlage (Ausgangswert 1.500 Tokens), K1-Vorschläge und 20 Fallideen.
2. **Fälle:** vorhandenes Goldset oder synthetische Vorschläge (inklusive harter Negative) — nur für dev; blind gelabelt. test-Fälle erzeugt die Schmiede nie.
3. **Optimierung (GEPA-artig):** Der Schüler beantwortet alle dev-Fälle in drei Optionsreihenfolgen; der Lehrer reflektiert Fehler und schlägt je Runde bis zu 4 Mutationen vor (Kriterium schärfen, Kontrastsatz, Fragetext umformulieren, `state` ändern oder kürzen), gelegentlich eine Kreuzung. Pareto-Front über Genauigkeit, NLL, Positions-Bias und `state`-Tokens; Abbruch bei Budgetende oder drei Runden ohne Verbesserung.
4. **Prüfung:** die besten 3 Varianten auf dem test-Split der Weiche, über die Leiter D0 → D1 → D2 → L1 → L2.
5. **Freigabe:** Bericht, Diff und Top-5-Fehler; nach Bestätigung werden `weiche.toml` und `marken-prompt.md` mit Hashes geschrieben; die Wirkung bleibt `beratend` bis zu einem Kalibrierungsprofil.

| Abnahme | Schwelle (Ausgangswert) |
| --- | --- |
| Makro-F1 | ≥ 0,80 |
| NLL, Brier | ≥ 30 % besser als gleichverteilt |
| Positions-Bias | ≤ 0,10 |
| Präzision `keines` / `oberflaechlich` | ≥ 0,80 |
| eindeutige Konfidenzwerte | ≥ 50 |

**Schutzregeln:** Der Lehrer sieht nie test-Fälle; die Optionsliste ist unveränderlich; K1-Regeln für Sicherheitsweichen (N6, N7) werden nie automatisch übernommen; Lehrer-Ausgaben laufen über JSON-Schema; jede Runde wird protokolliert.

```toml
[frage]
id = "N2_muster_passt"
typ = "score"
text = "Trägt die Analogie strukturell, oder ist sie nur oberflächlich ähnlich?"

[frage.optionen]
oberflaechlich = "Gemeinsam sind nur Thema, Stimmung oder einzelne Wörter; die Rollen erfüllen verschiedene Funktionen."
teilweise = "Ein bis zwei Rollen entsprechen sich in ihrer Funktion; Ziel oder Kipppunkt passen nicht."
traegt = "Mindestens drei Rollen entsprechen sich in ihrer Funktion, darunter Kipppunkt oder knappe Ressource."

[state]
felder = ["rollen_plan", "rollen_muster", "zuordnung"]
max_tokens = 1500
```

Befehle: `npi schmiede neu | entwurf | faelle | optimieren [--schueler lev] | pruefen | freigeben | alle`.

### D4 `npi leiter` – kleinstes bestehendes Modell

Misst eine Rolle (`weiche:<id>` oder `schritt:<id>`) von unten nach oben und stoppt bei der ersten bestehenden Stufe (`--voll` für den Vergleich). Ergebnis ist `modelle/zuordnung.toml`, die einzige Quelle für die Modellwahl je Rolle:

```toml
[rolle."weiche:N1_muster_wahl"]
modell = "lev"
backend = "systemone"
k3 = "clef-flash"
grund = "eval/berichte/2026-12-20-leiter.md"
```

### D5 `npi gold` – Goldsets

| Befehl | Wirkung |
| --- | --- |
| `npi gold neu`, `import` | Set anlegen, Fälle importieren (mit Generator-Modell bei synthetischen Fällen) |
| `npi gold labeln <set> --blind` | Labeln ohne Modellvorschlag |
| `npi gold zweitlabel <set>` | erneutes Labeln einer Stichprobe (≥ 20 %, ≥ 7 Tage später) |
| `npi gold statistik <set>` | Verteilung, Anteil synthetisch je Teil und Generator, Krippendorff's α (MASI), Jaccard, binäres κ je Option |
| `npi gold split <set> --versiegeln` | stratifizierter dev/test-Split per Seed; Hash der test-Datei; jeder Lesezugriff außer dem Endlauf bricht ab |
| `npi gold urteile <set> --blind` | Vorschläge mehrerer Systeme gemischt und ohne Kennung bewerten |

Allgemeine Weichen: dev 60, test 40, je Option ≥ 10 im test; synthetisch ≤ 50 % in dev und ≤ 20 % im test, test-Fälle nie vom Lehrer.

### D6 Weitere Werkzeuge (Phase 2)

| Werkzeug | Inhalt |
| --- | --- |
| `npi kalib` | Temperatur-Skalierung und isotone Regression, optional nach Kontext-Kalibrierung; Tau\_high per Clopper-Pearson; Aktivierung ab 200 blinden Fällen je Weiche; Bericht mit ECE (adaptive Klassen) und Zahl eindeutiger Konfidenzwerte |
| `npi eval` | Pipeline gegen G-Analogie, G-Beleg, G-Angriff; Bewertungsbogen für narrative Texte als Weiche, 20 % menschlich gegengeprüft; `vergleiche` markiert Regressionen |
| `npi muster` | Lehrer entwirft Muster nach Schema v2 (Status `entwurf`), `pruefen`, `nachbarn` gegen Dubletten; keine Zitate aus Werken |

### D7 Extraktion: Clairic-flash

Clairic (Cloudflare) liefert typisierte Felder mit `p_null`, Konfidenz und Zeichenspannen; Clairic-flash (9B) hat seit 01.12.2026 offene Gewichte. llama.cpp unterstützt die Extraktions-Köpfe noch nicht (Issue #33513, offen); Community-GGUFs fallen auf Textgenerierung zurück. Bis dahin extrahiert Gemma 4 E2B/E4B feldweise mit Belegen; ein Wechsel kommt nur, wenn Clairic-flash im Goldset genauer ist und ins 16-GB-Budget passt. Mit 9B widerspricht es der Regel „kleiner ist besser“.

### D8 Umsetzung

```
backend/npi/
├── __main__.py         CLI (argparse)
├── llm.py              entscheide() mit Backends systemone/marken, schema(), text()
├── modelle.py          D2
├── schmiede/           entwurf.py, faelle.py, optimierung.py, pruefung.py, freigabe.py
├── leiter.py           D4
├── gold.py             D5
├── kalib.py, eval.py, muster.py
└── metriken.py         Makro-F1, F1 je Klasse, NLL, Brier, ECE, AUROC, Bias, McNemar exakt, α (MASI), Jaccard, κ
```

Abhängigkeiten: stdlib plus `httpx`; kein DSPy, kein GEPA-Paket, damit die Schleife mit dem Decision-API-Vertrag arbeitet. Tests laufen mit einer Modell-Attrappe für beide Endpunkte deterministisch in `pytest`.

## Teil E – Backlog

Phase 1 umfasst 11 Stories mit 56 Story Points in drei Sprints und einer Entscheidungswoche; alles andere ist geparkt, bis die These entschieden ist.

| Phase | Ziel | Sprints | SP | Status |
| --- | --- | --- | --- | --- |
| 0 – MVP | narrativer Kern, Upload, Visualisierung, Sessions | 1–4 | 95 | erledigt (Rest geparkt) |
| **1 – These** | H1 belegen oder widerlegen | 5–7 + Woche 7 | 56 | offen |
| 2a – Ausbau | nur nach GO | ab 8 | ≈ 175 | geparkt |
| 2b – Werkzeuge | nur nach NO-GO | ab 8 | 31 | geparkt |

**Personas in Phase 1:** Kai Kurator (labelt, bewertet blind, gibt Weichen frei), Ben Bastler (betreibt alles auf dem Mac mini M4), Pia Planerin (profitiert erst, wenn H1 hält).

### E1 Ist-Stand (Phase 0)

| Story | Inhalt | Status |
| --- | --- | --- |
| US-1.1 – 1.11 | FastAPI, LLM-Client, Demo-Modus, 10 Muster, sechs Pipeline-Schritte, Vanilla-UI | erledigt |
| US-2.1 – 2.7 | Upload, Extraktion, Plan-Rekonstruktion, Repair-Loop | erledigt |
| US-3.1 – 3.5 | Conflict Map, Failure-Flow, Visualisierung | erledigt |
| US-4.1, 4.2 | Markdown-Export, SQLite-Sessions | erledigt |
| US-4.3 – 4.5 | Barrierefreiheit, Coverage, Härtung | geparkt (Phase 2a) |

Der heutige `PatternMatcherStep` mit `prompts/pattern_matcher.md` ist die Basislinie B0 und bleibt in Phase 1 unverändert.

### E2 Phase 1 – Sprintplan

| Sprint | Stories | SP | Ergebnis |
| --- | --- | --- | --- |
| 5 | US-5.0, US-13.1, US-5.1 | 15 | Modelle laufen auf dem M4; Client spricht `/v1/systemone` |
| 6 | US-13.3, US-8.1, US-13.4 | 18 | Goldset mit 100 Plänen, versiegelter test-Split, Schmiede-Entwurf (B1) |
| 7 | US-13.5, US-13.6, US-5.3, US-T.1 | 21 | optimierte Weichen (T), Matcher als Weiche, Thesen-Lauf |
| Woche 7 | US-T.2 | 2 | Entscheidung nach B6 |

### E3 Phase 1 – Stories

**US-5.0 Spike auf dem Mac mini M4 (5 SP).** Als Bastler möchte ich wissen, ob lev, Clef-flash und Gemma 4 E4B auf dem M4 im Ziel laufen, damit der Thesen-Lauf auf festen Füßen steht.

- lev Q8\_0 und Clef-flash Q4\_K\_M über `/v1/systemone` mit einer `choice`-Frage über 11 Optionen: Verteilung, Latenz P50/P95 kalt und warm, Speicher.
- Gemma 4 E4B: `response_format` mit JSON-Schema; Latenz einer Planning Story und eines B0-Matcher-Aufrufs.
- lev + E4B gleichzeitig: Summe ≤ 11 GB oder dokumentierte Abweichung.
- Optional: H2O-Lightning-4B, StartLux 4B Instant, Laya.
- Ergebnis `docs/adr/0001-modelle-m4.md` mit llama.cpp-Build-Nummer und GGUF-Hashes.

**US-13.1 `npi modelle`, Phase-1-Umfang (5 SP).** `liste`, `hole` mit sha256-Prüfung, `presets --hardware m4-16`, `pruefen` mit `systemone_ok`, `json_schema_ok`, Latenz, Speicher; Exit-Code 30 bei verfehlter Rolle. Determinismus, Quantisierungstreue, weitere Profile und Lizenzmarkierung folgen als US-13.1b.

**US-5.1 Client `npi/llm.py` (5 SP).** `entscheide()` mit Backend `systemone` (alle Fragen zum selben `state` in einer Anfrage), `marken` nur soweit für System E nötig, `schema()` für System 2, `KeineVerteilung` ohne Verteilung, Aufrufe an `127.0.0.1` ohne Proxy mit API-Schlüssel. Modell-Attrappe für beide Endpunkte; `npi/` importiert nichts aus `app/`; die 22 bestehenden Tests bleiben grün.

**US-13.3 `npi gold` (5 SP).** `neu`, `import`, `labeln --blind`, `zweitlabel`, `statistik` (Verteilung, Anteil synthetisch je Teil und Generator, Krippendorff's α mit MASI, Jaccard, binäres κ je Muster), `split --seed --versiegeln`, `urteile --blind` mit Aufdeckung erst nach Abschluss.

**US-8.1 Goldset G-Analogie, 100 Pläne (8 SP).** Als Kurator möchte ich 100 blind gelabelte Pläne, damit H1 fair geprüft werden kann.

- 40 dev, 60 test; je Fall zulässige Muster oder `keines`; ≥ 20 `keines`-Fälle, davon ≥ 12 im test; jedes Muster im test ≥ 3-mal zulässig.
- Synthetisch: dev ≤ 50 % (Lehrer erlaubt), test ≤ 20 % nur von einem Modell einer anderen Familie; damit ≥ 68 reale Pläne in eigenen Worten.
- 20 % nach ≥ 7 Tagen erneut gelabelt (Intra-Rater); bei α < 0,667 Musterbeschreibungen schärfen und neu labeln, bevor optimiert wird.

**US-13.4 `npi schmiede`: Entwurf und Fälle (5 SP).** Lehrer erzeugt für N1 (11 Optionen) und N2 (`score`, 3 Stufen) Fragetext, Kriterien, `state`-Vorlage, K1-Vorschläge; das Kriterium je Muster ist eine verdichtete Beschreibung seines Planungsmusters. Der Entwurf v0 ist System B1. Synthetische Vorschläge nur für dev.

**US-13.5 `npi schmiede`: Optimierung, Prüfung, Freigabe (8 SP).** GEPA-artige Schleife nur auf dev mit lev als Schüler; Optionsliste unveränderlich; Lehrer sieht nie test. Freigabe schreibt `weichen/N1_muster_wahl/weiche.toml` und `weichen/N2_muster_passt/weiche.toml` mit Hashes — das ist System T.

**US-13.6 `npi leiter` (3 SP).** Misst eine Weiche auf lev, Clef-flash und optional E4B (`marken`) auf dev; liefert die Daten für N-b und N-c und schreibt `modelle/zuordnung.toml`.

**US-5.3 N1/N2 in der Pipeline, schlank (5 SP).** Konfiguration `matcher = "freitext" | "weiche"`, Standard bleibt `freitext` (B0). `weiche`: N1 über alle 10 Muster + `keines` ohne Vorauswahl; N2 bewertet Top-Kandidaten anhand von Story und Musterbeschreibung. `match_score` = Wahrscheinlichkeit der gewählten Option; `kandidaten[]` (p ≥ 0,10, höchstens 3); Antwort abwärtskompatibel; Demo-Antwort und Tests.

**US-T.1 Thesen-Lauf und Auswertung (5 SP).** Als Kurator möchte ich einen reproduzierbaren Endlauf, damit die Entscheidung nach Regel und nicht nach Gefühl fällt.

- Ort `eval/these/` (darf `app/` und `npi/` nutzen).
- `python -m eval.these stories`: Planning Story je Fall einmal mit E4B erzeugen und einfrieren.
- `python -m eval.these lauf`: B0, B1, T, R (optional E) auf dem versiegelten test-Split in kanonischer Reihenfolge, dazu zwei Reihenfolgen nur für den Positions-Bias; prüft Einfrieren und Hashes.
- Konfidenz *c* nach B4 (bei B0 mit `keines` als 1 − `match_score`); S1 als F1 auf `keines`; S2 mit Nenner „Muster-Vorschläge des Systems“; S4b im Produktiv-Setup von T.
- `python -m eval.these auswerten`: Bericht nach B7, gesamt und getrennt nach echt/synthetisch, McNemar-Tafel mit exaktem p-Wert, Label-Lücken, Nummer der zutreffenden Regelzeile inklusive Herabstufung.
- Tests: McNemar, AUROC, F1, Konfidenz-Umrechnung und jede Zeile der Entscheidungstabelle gegen Handrechnungen bzw. konstruierte Fälle.

**US-T.2 Entscheidung und Ergebnisbericht (2 SP).** Entscheidung nach B6 in `docs/adr/0002-these-ergebnis.md`; kurzer Ergebnistext; Backlog auf Phase 2a oder 2b umstellen.

**Definition of Done Phase 1:** Tests grün, Demo-Modus ohne Modell; `npi/` ohne Import aus `app/`; test-Split nur im Endlauf gelesen; B0 unverändert; Laufzeit- und Speicherwerte auf dem M4 im Bericht; keine Inhalte und keine Schlüssel in Logs.

### E4 Phase 2a – Ausbau (nur nach GO)

| Nr. | Story | Inhalt | SP |
| --- | --- | --- | --- |
| 1 | US-5.2 | Kaskade K1–K4, Wirkung `beratend` / `kalibriert` | 5 |
| 2 | US-5.5 | Entscheidungs-Audit mit Hash-Kette | 3 |
| 3 | US-5.4 | N3–N5: Schweregrade und Bruchtypen als Weichen | 5 |
| 4 | US-6.1 | Pattern-Schema v2 | 3 |
| 5 | US-6.2 | Strukturabstraktion in Rollen | 5 |
| 6 | US-6.3 | Vorauswahl BM25 + Rollen | 5 |
| 7 | US-6.4 | UI: Kandidaten, Rollen-Tabelle, Urteile | 5 |
| 8 | US-7.1, 7.2 | Belegsuche, belegte Story | 10 |
| 9 | US-8.4 | Web-Prüfmodus, Urteile-API | 5 |
| 10 | US-13.7 | `npi kalib` | 3 |
| 11 | US-13.8 | `npi eval` für die ganze Pipeline | 5 |
| 12 | US-13.1b | `npi modelle`: Determinismus, Quantisierungstreue, Profile, Lizenzen | 3 |
| 13 | US-5.6 | Gesundheitsprüfung | 3 |
| 14 | US-7.3, 7.4 | typisierte Felder, Injection-Schutz | 11 |
| 15 | US-8.2 | G-Beleg, G-Angriff | 5 |
| 16 | US-6.5, US-13.9 | 30 Muster, `npi muster` | 11 |
| 17 | US-9.1 – 9.4 | Skill-Paketierung, `s1h run`, Hash-Freigabe | 21 |
| 18 | US-10.1 – 10.6 | Kennzeichnung, Aufbewahrung, Traces, WCAG 2.2, Härtung, `uv` / `make check` | 22 |
| 19 | US-8.6 | Coverage ≥ 70 % | 3 |
| 20 | US-11.1 – 11.6 | Plug-in-Skills | 26 |
| 21 | US-12.1, 12.2, 12.4 | Story Cards, MCP, Folgefragen | 16 |

Bei „GO mit technischer Auflage“ (B6, Zeile 4) beginnt Phase 2a mit einem Leistungspaket vor Nr. 1.

### E5 Phase 2b – Werkzeuge (nur nach NO-GO)

| Story | Inhalt | SP |
| --- | --- | --- |
| US-W.1 | `npi` als eigenes Paket: `pyproject.toml`, `zipapp`, keine NPI-Begriffe im Kern | 5 |
| US-W.2 | zwei Beispiel-Weichen außerhalb von NPI (z. B. Mail-Triage, Dokumentklasse) mit Goldset-Vorlage | 5 |
| US-W.3 | `npi modelle` vollständig (US-13.1b) | 3 |
| US-W.4 | `npi kalib` | 3 |
| US-W.5 | generisches `npi eval` für einzelne Weichen | 5 |
| US-W.6 | `marken`-Backend vollständig | 3 |
| US-W.7 | Dokumentation und Ergebnistext zur Schmiede | 3 |
| US-W.8 | Export einer freigegebenen Weiche ins `s1h`-Format mit Test | 4 |

### E6 Risiken in Phase 1

| Risiko | Gegenmaßnahme |
| --- | --- |
| Goldset kostet mehr Zeit (≥ 68 reale Pläne) | in kurzen Sitzungen labeln; dev bis 50 % synthetisch; notfalls 30 dev / 50 test, vor dem Einfrieren festhalten |
| Labels uneinheitlich (α < 0,667) | Musterbeschreibungen schärfen und neu labeln, bevor die Schmiede läuft |
| `/v1/systemone` fehlt oder verhält sich anders | Build pinnen; im Spike zuerst prüfen; sonst T mit E4B im `marken`-Verfahren und These vor dem Einfrieren umformulieren |
| Lehrer im 16-GB-Profil zu schwach | Schmiede läuft offline und darf langsam sein; Lehrer und Schüler nacheinander laden |
| Versuchung, B0 nachzubessern | B0 ist eingefroren (A5) |
| Ergebnis knapp | höchstens ein Nachtest (4 Wochen, 40 neue Fälle); optional 40 Reservefälle in Phase 1 labeln |
| Latenz oder Speicher verfehlt bei guter Qualität | „GO mit technischer Auflage“: Leistungspaket statt Nachtest |

## Teil F – Arbeitsweise mit Claude Code

Claude Code arbeitet bis Woche 7 nur an Phase 1 und hält fünf Fokus- und fünf Grundregeln ein; die vollständige Anweisung steht im Repository als `CLAUDE.md`.

### F1 Fokusregeln Phase 1

1. Nur Phase-1-Stories bauen: US-5.0, US-13.1, US-5.1, US-13.3, US-8.1, US-13.4, US-13.5, US-13.6, US-5.3, US-T.1, US-T.2. Im Zweifel nachfragen.
2. `backend/npi/` importiert nichts aus `backend/app/`; der Thesen-Lauf liegt in `eval/these/` und darf beides nutzen.
3. B0 ist eingefroren: `PatternMatcherStep` und `prompts/pattern_matcher.md` nicht ändern; der neue Matcher kommt über `matcher = "weiche"`, Standard bleibt `freitext`.
4. Den test-Split nie lesen außer im Endlauf (`python -m eval.these lauf`); die Schmiede arbeitet nur auf dev.
5. Den Versuchsplan (Teil B) nach dem Einfrieren nicht ändern; neue Erkenntnisse kommen als neue Version mit Begründung.

### F2 Grundregeln

1. **System 1 entscheidet, System 2 formuliert.** Jede Auswahl läuft über `entscheide()` als Weiche mit Verteilung; kein Modell erfindet eine Zahl wie `match_score` als Text.
2. **Beleg vor Behauptung.** Belege setzt der Code, nicht das Modell; ohne Beleg `beleg.status = "fehlt"`, in der UI „Deutung“.
3. **Struktur erzwingen.** JSON-Schema per `response_format` oder Grammatik, Pydantic-Validierung, genau ein Reparaturversuch.
4. **Kleinste Stufe.** Ein größeres Modell nur mit Leiter-Bericht; alles muss ins 16-GB-Profil passen. Modellnamen stehen nur in `modelle/zuordnung.toml`, nie im Code.
5. **Demo-Modus bleibt.** Ohne laufenden `llama-server` startet alles deterministisch aus `data_seed/demo_responses.json`; jede neue Weiche und jeder neue Schritt braucht eine Demo-Antwort.

System-One-Prompts entstehen mit `npi schmiede`; Claude Code darf die Schmiede bauen und aufrufen, aber eine `weiche.toml` nie ohne Freigabe überschreiben. Nicht ohne Rückfrage einführen: Frontend-Frameworks, ORM, Vektordatenbank, Agenten- oder Prompt-Frameworks, weitere Inferenz-Laufzeiten.

### F3 Konventionen

- **Python:** ruff, Zeilenlänge 100, Type-Hints, `async` für I/O, Logik in `core/`, `harness/`, `npi/`; Routen nur dispatchen; kein `eval`, keine Shell aus Modellausgaben; Aufrufe an `127.0.0.1` ohne Proxy.
- **Anleitungen (System 2):** eine `.md` je Schritt, Platzhalter `{{name}}`, Safety-Klausel, Eingabedaten in Datenmarkierung, kurze Felder (≤ 120 Tokens).
- **JavaScript:** ES-Module, keine Libraries, Zahlen immer auch als Text, Ziele ≥ 24 × 24 px.
- **Tests:** Modell-Attrappe für `/v1/systemone` und `/v1/chat/completions`, Schema-Test je Schritt, Demo-Modus-Test, Abwärtskompatibilität von `/analyze`.

### F4 Zielbild des Repositorys

```
├── CLAUDE.md, KOMITEE_SPEC.md, TOOLS_SPEC.md, BACKLOG.md, README.md
├── docs/these.md, docs/adr/
├── modelle/        register.toml, presets.ini, faehigkeiten.json, zuordnung.toml
├── weichen/<id>/   weiche.toml, marken-prompt.md, bericht.md, profil.json
├── gold/<set>/     faelle.jsonl, split.json, manifest.toml
├── skills/narrative-planning/   (Phase 2a)
├── eval/these/, eval/berichte/
├── backend/npi/    CLI-Werkzeuge
├── backend/app/    api/, harness/, core/, models/, migrations/, data_seed/
└── frontend/
```

### F5 Befehle

```bash
# Modelle
npi modelle hole lev && npi modelle hole gemma-4-e4b
npi modelle presets --hardware m4-16
llama-server --models-preset modelle/presets.ini --models-max 2 --host 127.0.0.1 --port 8080 --api-key "$NPI_LLAMA_KEY"
npi modelle pruefen --hardware m4-16

# Goldset und Schmiede
npi gold labeln g-analogie --blind
npi gold split g-analogie --seed 42 --versiegeln
npi schmiede entwurf N1_muster_wahl && npi schmiede optimieren N1_muster_wahl --schueler lev
npi schmiede pruefen N1_muster_wahl && npi schmiede freigeben N1_muster_wahl
npi leiter N1_muster_wahl --modelle lev,clef-flash       # nur dev

# Thesen-Lauf
python -m eval.these stories && python -m eval.these lauf && python -m eval.these auswerten

# App
cd backend && uv sync && uv run uvicorn app.main:app --reload
```

### F6 Definition of Done

- Tests grün (`pytest`, ab US-10.6 `make check`); Demo-Modus läuft ohne Modell.
- Schema und Test je neuem Schritt; Attrappe für neue Endpunkt-Nutzung.
- Neue Modellauswahl ist eine Weiche mit freigegebener `weiche.toml` und Audit.
- Prompt-, Modell- oder Quantisierungsänderung: Eval-Bericht, Leiter aktualisiert.
- Latenz und Speicher auf dem Mac mini M4 im Ziel oder Abweichung begründet.
- KI-Kennzeichnung in neuen Ausgaben; UI mit Tastatur, VoiceOver, WCAG 2.2 AA.
- Keine Inhalte und keine Schlüssel in Logs.

Nächster Schritt: Sprint 5 mit US-5.0 (Spike auf dem Mac mini M4), US-13.1 (`npi modelle`) und US-5.1 (Client mit `/v1/systemone`).

## Anhang – Quellen und Historie

### Historie

| Datum | Dokument | Version | Änderung |
| --- | --- | --- | --- |
| 09.12.2026 | Gesamtspezifikation | 3.1 | alle Einzeldokumente in einem Dokument zusammengeführt |
| 09.12.2026 | Versuchsplan | 1.1 | Review: Konfidenz für B0 bei `keines` umgerechnet; geordnete, lückenlose Entscheidungsregel mit hartem NO-GO bei Δ ≤ 0; „GO mit technischer Auflage“; S1 als F1; synthetische test-Fälle ≤ 20 % von Nicht-Lehrer-Modell; Krippendorff's α (MASI); Nenner von S2; kanonische Reihenfolge; Speicherziel präzisiert; Nachtest 4 Wochen, höchstens einmal; Label-Lücken |
| 08.12.2026 | Spezifikation | 3.1 | Fokussierung: Phase 1 prüft H1 in ≤ 6 Wochen; Phasen 2a und 2b nach Entscheidung |
| 08.12.2026 | Spezifikation, Werkzeuge | 3.0 / 1.0 | Scope privat; nur llama.cpp; Mac mini M4; Decision-Modelle über `/v1/systemone`; System 2 Gemma 4 E4B; Kleinste-Stufe-Regel; Werkzeuge inklusive System-One-Prompt-Schmiede |
| 08.12.2026 | Spezifikation | 2.0 | System-One-Harness als Entscheidungsschicht; Belegpflicht; Analogie-Retrieval v2; Skill-Paketierung |
| 17.05.2026 | Spezifikation | 1.0 | MVP-Spezifikation (Sprints 1–6) |

Eingearbeitete Projektquellen: `IMPLEMENTATION_SPEC_Narrative_Planning_Intelligence.md` v0.1, `Skill.md`, `agentische_planungsskills_enterprise.md`, Spezifikation System-One-Harness mit Mini-LLM V 0.1.

### Quellen

- [Spezifikation System-One-Harness mit Mini-LLM V 0.1](https://claude.ai/artifact/1rBr9GWq5DDMGCCFh9PqXy)
- [Decision-Modelle in llama.cpp (`/v1/systemone`)](https://aiengineerguide.com/til/decision-models-in-llama-cpp/)
- [ggml-org/lev-GGUF](https://huggingface.co/ggml-org/lev-GGUF) · [ggml-org/Clef-Flash-GGUF](https://huggingface.co/ggml-org/Clef-Flash-GGUF) · [h2oai/h2o-lightning-4b](https://huggingface.co/h2oai/h2o-lightning-4b) · [StartLux Decision 4B Instant](https://featherless.ai/models/startlux-models/StartLux-Decision-v1.1-4B-Instant)
- [SO-Arena: Benchmarking System One Models (arXiv 2611.15777)](https://arxiv.org/pdf/2611.15777)
- [llama.cpp Issue #33513: Clairic-Extraktion](https://github.com/ggml-org/llama.cpp/issues/33513) · [Clairic offene Gewichte (The Factum)](https://thefactum.ai/articles/458d963c-4d30-46c4-8e60-8676584ed273)
- [Decision-Modelle neben dem Hauptmodell: Speicher und Quantisierung](https://runaihome.com/blog/llama-cpp-decision-model-routing-gpu-stack-guide-2026/)
- [llama-server Router-Modus](https://glukhov.org/llm-hosting/llama-cpp/llama-server-router-mode/)
- [Google: Gemma 4](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/)
- [Kleine Sprachmodelle unter 10B, Nov. 2026 (GPUwerk)](https://gpuwerk.com/blog/best-small-language-models/)
- [GEPA: Reflective Prompt Evolution (arXiv 2507.19457)](https://arxiv.org/abs/2507.19457) · [GEPA für kleine Modelle (arXiv 2601.08884)](https://arxiv.org/abs/2601.08884v1)
- [Evaluation Pitfalls in LLM-based Confidence Estimates (arXiv 2608.04899)](https://arxiv.org/pdf/2608.04899)
- [Can LLMs Help Improve Analogical Reasoning For Strategic Decisions? (arXiv 2505.00603)](https://arxiv.org/pdf/2505.00603)
- [Structural Mapping with LLM-derived Abstractions in Narratives (arXiv 2603.29997)](https://www.opentrain.ai/papers/enhancing-structural-mapping-with-llm-derived-abstractions-for-analogical-reason--arxiv-2603.29997/)
- [The Strategic Foresight of LLMs (arXiv 2602.01684)](https://arxiv.org/html/2602.01684)
- [MCP Specification 2026-07-28 – Changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md)
- [Agent Skills](https://agentskills.io/)
- [IHK Frankfurt: KI-Omnibus (VO (EU) 2026/1744)](https://www.frankfurt-main.ihk.de/recht/uebersicht-alle-rechtsthemen/digitalisierung2/neue-ki-omnibus-verordnung-eu-2026-1744-7137020) · [Goodwin: Transparency Obligations Now in Force](https://www.goodwinlaw.com/en/insights/publications/2026/08/alerts-technology-dpc-eu-ai-act-transparency-obligations-now-in-force) · [CMS: Digital Omnibus on AI](https://cms.law/en/gbr/publication/digital-omnibus-on-ai-adjusted-timelines-and-transitional-provisions-explained)
- [Deque: EN 301 549 V4.1.1](https://www.deque.com/blog/en-301-549-v4-1-1-is-final-what-changed-what-it-means-and-what-you-should-do/)
- [Dash0: OpenTelemetry GenAI Semantic Conventions](https://www.dash0.com/knowledge/opentelemetry-genai-semantic-conventions-explained)
