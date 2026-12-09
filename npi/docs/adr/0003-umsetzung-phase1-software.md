# ADR 0003 – Annahmen und Präzisierungen bei der Umsetzung der Phase-1-Software

Status: angenommen · Datum: 2026-12-09 · Bezug: Gesamtspezifikation 3.1, Versuchsplan 1.1

Die Nummern 0001 (Spike, US-5.0) und 0002 (Thesen-Ergebnis, US-T.2) sind von der
Spezifikation reserviert. Dieses ADR hält fest, wo die Umsetzung Annahmen treffen oder die
Spezifikation präzisieren musste. Jede Annahme mit „Spike“ ist in US-5.0 auf dem Mac mini M4
zu prüfen; die Stellen im Code sind gekapselt, damit eine Korrektur lokal bleibt.

## A-1 Drahtformat von `/v1/systemone` (Spike)

Die Spezifikation nennt `state`, `questions` und die Fragetypen, aber kein Drahtformat.
Annahme in `npi/llm.py::_systemone`:

```json
{"model": "lev", "state": "…", "seed": 42,
 "questions": [{"id": "N1", "type": "choice", "question": "…", "ordered": false,
                "options": [{"id": "lotr_coalition_burden", "criterion": "…"}]}]}
→ {"answers": [{"id": "N1", "distribution": {"lotr_coalition_burden": 0.61, …}}]}
```

`answers` darf auch ein Objekt `{id: {...}}` sein. Eine Verteilung muss alle Optionen
enthalten, endlich und nicht negativ sein und auf 1 ± 0,05 summieren (wird dann normiert);
sonst `KeineVerteilung` → K4. Weicht der Build ab, ändert sich nur diese Funktion und die
Attrappe.

## A-2 Marken-Verfahren über Chat-Log-Wahrscheinlichkeiten (Spike)

`marken` nutzt `/v1/chat/completions` mit `grammar` auf genau eine Marke (A, B, …),
`max_tokens = 1`, `logprobs`/`top_logprobs`. Die Masse je Marke wird über die
`top_logprobs` summiert und renormiert. `npi modelle pruefen` stellt über `/tokenize` sicher,
dass jede Marke ein einzelnes Token ist. `n_probs` von `/completion` ist nicht umgesetzt.

## A-3 Format von `presets.ini` (Spike)

Je Modell eine Sektion `[<id>]` mit `model = <pfad>` und `ctx-size`; weitere Schlüssel aus
`server_args` im Register. Das genaue Schlüsselvokabular des Router-Modus ist im Spike zu
bestätigen.

## A-4 Schmiede prüft auf einem festen Teil von dev, nicht auf dem test-Split

D3 Schritt 4 prüft „auf dem test-Split der Weiche“, F1 Regel 4 verbietet jeden Lesezugriff
auf den test-Split außer im Endlauf. Für N1 ist der test-Split der Weiche der Thesen-Split.
Entscheidung: `teile_dev` trennt dev deterministisch (Seed, sha256 der Fall-ID) in
*train* (80 %, Optimierung, Lehrer sieht Fehler) und *val* (20 %, nur Prüfung). Der Lehrer
sieht val nie. Bei allgemeinen Weichen ohne Thesenbezug (Phase 2b) kann später ein eigener
test-Split je Weiche hinzukommen.

## A-5 Messgrößen bei mehreren zulässigen Optionen

Ein Gold-Label ist eine Menge. Festlegungen in `npi/metriken.py`:

- Top-1: richtig, wenn die gewählte Option zulässig ist (B4).
- Klassenmetriken (F1, Präzision, Makro-F1): „effektives Gold“ ist die gewählte Option, wenn
  sie zulässig ist, sonst die erste zulässige in kanonischer Reihenfolge. Für `keines` ist das
  exakt, weil `keines` nur allein vorkommt (B3).
- NLL: −log der Wahrscheinlichkeitsmasse auf der zulässigen Menge.
- Brier: Zielverteilung gleichmäßig über die zulässigen Optionen.
- Positions-Bias: Anteil der Fälle, deren Top-1 nicht in allen drei Reihenfolgen
  (kanonisch, umgekehrt, um die Hälfte rotiert) gleich ist.
- ECE mit adaptiven Klassen (gleich viele Fälle je Klasse).
- Krippendorff's α mit MASI-Distanz (Passonneau 2006) über alle Fälle mit mindestens zwei
  Kodierungen; κ je Option zwischen erster und zweiter Kodierung.
- „Präzision `keines`“ in der Abnahme (D3): wählt eine Weiche nie `keines`, obwohl
  `keines`-Fälle existieren, gilt die Präzision als 0 (nicht „nicht anwendbar“).
- „eindeutige Konfidenzwerte ≥ 50“ ist erst ab 50 Fällen anwendbar.

## A-6 Speicherbudget: Widerspruch in der Spezifikation (Spike)

C1 schätzt geladene Modelle als Dateigröße + 30 % und setzt ≤ 11 GB im 16-GB-Profil.
Für das Standard-Setup ergibt das lev Q8_0 4,48 × 1,3 = 5,82 GB plus Gemma 4 E4B
5,0 × 1,3 = 6,5 GB, zusammen **12,3 GB > 11 GB**. `npi modelle presets --hardware m4-16` lehnt
diese Belegung deshalb mit der Standard-Schätzung ab. Entscheidung: Die Regel bleibt so
streng wie spezifiziert. Das Hardware-Profil hat einen Schlüssel `aufschlag`, in den der im
Spike gemessene Faktor eingetragen wird (ADR 0001). Maßgeblich für die These bleibt S4b
(gemessene RSS ≤ 11 GB). Wenn die Messung das Budget verfehlt, sieht die Spezifikation bereits
vor: „GO mit technischer Auflage“ (B6 Zeile 4); als Rückfall steht `lev-q4` (Q4_K_M, 3,03 GB →
zusammen 10,4 GB) im Register. Clef-flash (8,75 GB geschätzt) passt mit keinem
Decision-Modell gemeinsam ins 16-GB-Budget; R läuft im Thesen-Lauf allein (Belegung
`["clef-flash"]`), K3 im Betrieb erst ab 24 GB.

Budgets der Profile 24 und 32 GB sind nicht spezifiziert; angesetzt ist dasselbe Verhältnis
wie bei 16 GB (11/16): 16,5 GB und 22 GB.

## A-7 B0 ohne MVP-Code im Repository

B0 ist laut A5 der heutige `PatternMatcherStep` mit `prompts/pattern_matcher.md`
unverändert. Der MVP-Code (`backend/app/`) liegt nicht in diesem Repository. `eval/these`
bildet B0 über den dokumentierten Vertrag nach: Prompt-Datei wird unverändert gelesen
(Platzhalter `{{planning_story}}`, `{{patterns_summary}}`), JSON-Schema mit
`selected_pattern_id` und `match_score`, Schwelle 0,4 → `keines`, Konfidenz nach B4. Pfade
in `eval/these/these.toml` zeigen auf die MVP-Dateien; ihr sha256 wird eingefroren.
**Offen:** Sobald der MVP im Repository liegt, ruft `systeme.FreitextMatcher` den echten
`PatternMatcherStep` auf, damit B0 auch im Code und nicht nur im Prompt unverändert ist.
Dasselbe gilt für die Planning Story: `eval/these/stories.py` nutzt ein eigenes, kleines
Schema; mit dem MVP wird dessen Story-Schritt verwendet.

## A-8 Blinde Bewertung: Vorschläge ohne Systemkennung

`python -m eval.these lauf` schreibt `gold/<set>/urteile/<runde>/vorschlaege.jsonl` nur mit
`(fall, option)`; die Zuordnung zu den Systemen steht ausschließlich in den Laufergebnissen
unter `eval/these/laeufe/`. `npi gold urteile --blind` zeigt Plantext und Vorschläge gemischt,
ohne Gold-Label und ohne System; `--aufdecken` und `auswerten` funktionieren erst, wenn alle
Urteile vorliegen.

## A-9 Versiegelung technisch

`npi gold split --versiegeln` verschiebt test (und optional reserve) mit Gold-Labels nach
`gold/<set>/versiegelt/` (Rechte 0440), entfernt sie aus `faelle.jsonl` und `labels.jsonl`
und schreibt den Hash in `split.json`. Der einzige Lesepfad ist
`GoldSet.test_faelle(zweck)` mit einem Endlauf-Zweck; jeder Zugriff wird mit Hash in
`zugriffe.jsonl` protokolliert, eine veränderte Datei bricht ab. Versiegeln setzt voraus:
alle Fälle gelabelt, ≥ 20 % zweitgelabelt, α ≥ 0,667. Der Schalter
`--ohne-zuverlaessigkeitspruefung` existiert für den dokumentierten Notfall und wird in
`split.json` festgehalten.

## A-10 Laufzeit

Die Spezifikation nennt Python 3.14 (unterstützt 3.12–3.15). Das Paket verlangt
`>= 3.12` und läuft in CI mit 3.13; auf dem Mac mini wird 3.14 empfohlen.
State-Tokens schätzt die Schmiede mit 4 Zeichen je Token; die Messung mit `/tokenize` folgt
mit dem Spike.
