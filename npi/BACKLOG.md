# Backlog Phase 1 – Stand der Umsetzung

Stand: 2026-12-09. Software-Stand der Phase 1; Stories, die Hardware oder menschliche Arbeit
brauchen, sind vorbereitet und hier als offen geführt.

| Story | Inhalt | Status | Bemerkung |
| --- | --- | --- | --- |
| US-5.0 | Spike auf dem Mac mini M4 | offen (Hardware) | Werkzeuge bereit: `modelle hole --nur-hash-ermitteln`, `presets`, `pruefen --pid --bericht` schreibt den Entwurf `docs/adr/0001-modelle-m4.md` aus Messwerten; Annahmen A-1 bis A-3, A-6 prüfen |
| US-13.1 | `npi modelle` (Phase-1-Umfang) | fertig | liste mit NC-Markierung, hole mit sha256, presets mit Budget, pruefen mit `systemone_ok`, `json_schema_ok`, `logprobs_ok`, Einzeltoken-Marken, Latenz P50/P95, RSS, Exit 30 |
| US-5.1 | Client `npi/llm.py` | fertig | systemone (alle Fragen in einer Anfrage), marken, schema mit einem Reparaturversuch, `KeineVerteilung`, Loopback ohne Proxy, Attrappe für beide Endpunkte |
| US-13.3 | `npi gold` | fertig | neu, import, labeln `--blind`, zweitlabel (≥ 20 %, ≥ 7 Tage), statistik (α MASI, Jaccard, κ), split `--seed --versiegeln`, urteile `--blind` |
| US-8.1 | Goldset G-Analogie, 100 Pläne | offen (Kurator) | ≥ 68 reale Pläne in eigenen Worten und blinde Labels sind menschliche Arbeit; die Werkzeuge erzwingen die Regeln aus B3, `gold statistik` zeigt die Bereitschaft je Kriterium |
| US-13.4 | Schmiede: Entwurf und Fälle | fertig | Lehrer per JSON-Schema; v0 = System B1; synthetische Fälle nur dev und ohne Label |
| US-13.5 | Schmiede: Optimierung, Prüfung, Freigabe | fertig | GEPA-artig mit Pareto-Front, Kreuzung, Abbruchregeln, Protokoll; Prüfung auf dev-val (A-4); Freigabe nur mit Bestätigung |
| US-13.6 | `npi leiter` | fertig | nur dev; schreibt `modelle/zuordnung.toml` und Bericht |
| US-5.3 | N1/N2 in der Pipeline | offen (MVP fehlt) | braucht `backend/app/` aus Phase 0 (nicht in diesem Repository); die Weiche selbst und B0-Vertrag sind fertig (A-7) |
| US-T.1 | Thesen-Lauf und Auswertung | fertig | einfrieren, stories, lauf (3 Reihenfolgen, Warmlauf, RSS), auswerten nach B4/B6/B7; Tests für McNemar, AUROC, F1, Konfidenz-Umrechnung und jede Zeile B6 |
| US-T.2 | Entscheidung und Ergebnisbericht | offen (nach dem Lauf) | `docs/adr/0002-these-ergebnis.md` aus dem Bericht |

Demo ohne Modell: `make demo` spielt den ganzen Ablauf gegen die Attrappe durch (Test `tests/test_demo.py`).

## Offene Punkte

| Punkt | Grund | vorgesehen in |
| --- | --- | --- |
| Drahtformat `/v1/systemone`, Router-Presets, Marken-Tokenisierung bestätigen | nur mit echtem llama.cpp-Build prüfbar | US-5.0 |
| Dateinamen und sha256 der GGUF-Dateien eintragen | Hashes werden im Spike erfasst, nie erfunden | US-5.0 |
| Speicherbudget lev Q8_0 + E4B: Schätzung 12,3 GB > 11 GB | Widerspruch in C1 (ADR 0003, A-6) | US-5.0, ggf. Leistungspaket |
| B0 und Planning Story über den echten MVP-Code statt über den Vertrag | MVP nicht im Repository | sobald `backend/app/` vorliegt |
| Determinismus, Quantisierungstreue, weitere Profile in `modelle pruefen` | Phase-1-Umfang ohne US-13.1b | Phase 2a / 2b |
