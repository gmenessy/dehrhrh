# NPI – Phase 1: Werkzeuge `npi` und Thesen-Lauf

Narrative Planning Intelligence (NPI) prüft in Phase 1 die These **H1**: Ein kleines
Decision-Modell (lev, 4B) wählt mit Kriterien aus der System-One-Prompt-Schmiede strukturell
passende Analogien besser als der heutige Freitext-Matcher und erkennt besser, wann keines der
Muster passt. Spezifikation: [`docs/GESAMTSPEC.md`](docs/GESAMTSPEC.md); Versuchsplan:
[`docs/these.md`](docs/these.md); Annahmen der Umsetzung:
[`docs/adr/0003-umsetzung-phase1-software.md`](docs/adr/0003-umsetzung-phase1-software.md);
Stand der Stories: [`BACKLOG.md`](BACKLOG.md).

Dieses Unterprojekt ist eigenständig (eigenes `pyproject.toml`, eigenes `make check`) und
berührt die Use-Case-Plattform im übergeordneten Repository nicht.

## Aufbau

```
backend/npi/        CLI-Werkzeuge (stdlib + httpx), importieren nichts aus app/ oder eval/
  llm.py            entscheide() (systemone | marken), schema() mit einem Reparaturversuch
  attrappe.py       Modell-Attrappe für /v1/systemone, /v1/chat/completions, /tokenize
  modelle.py        npi modelle: liste, hole (sha256), presets (Budget), pruefen (Exit 30)
  gold.py           npi gold: neu, import, labeln --blind, zweitlabel, statistik, split, urteile
  schmiede/         npi schmiede: neu, entwurf, faelle, optimieren, pruefen, freigeben, alle
  leiter.py         npi leiter: kleinste bestehende Stufe → modelle/zuordnung.toml
  weiche.py         weiche.toml, prompt_hash, Bewertung nach D3
  metriken.py       F1, Makro-F1, NLL, Brier, ECE, AUROC, Bias, McNemar exakt, α (MASI), κ
  spike.py          Entwurf docs/adr/0001-modelle-m4.md aus gemessenen Werten (US-5.0)
eval/these/         Thesen-Lauf: einfrieren, stories, lauf, auswerten (darf npi nutzen)
werkzeuge/demo.py   Phase-1-Ablauf Ende zu Ende gegen die Attrappe (make demo)
modelle/            register.toml, zuordnung.toml, presets.ini, faehigkeiten.json, gguf/
weichen/<id>/       beschreibung.toml, kandidaten/, weiche.toml, marken-prompt.md, bericht.md
gold/<set>/         manifest.toml, faelle.jsonl, labels.jsonl, split.json, versiegelt/
eval/berichte/      Leiter- und Thesenberichte
```

## Einrichtung

```bash
cd npi && make setup
```

```bash
make check
```

`make check` führt ruff, mypy `--strict` und pytest mit Abdeckung ≥ 85 % aus. Kein Test ruft
ein echtes Modell; alle laufen gegen die Modell-Attrappe.

### Demo ohne Modell

```bash
make demo
```

Startet die Attrappe als HTTP-Server auf 127.0.0.1 und spielt mit einem kleinen, erfundenen
Goldset (4 Muster + `keines`, 55 Fälle) alle Schritte über die echten Befehle durch:
Modelle prüfen mit Spike-Bericht, Goldset anlegen, blind labeln, Bereitschaft, Versiegeln,
Schmiede, Leiter, Thesen-Lauf, blinde Urteile und Auswertung nach B6. Kurator und Lehrer sind
Skripte; Ergebnisse liegen in `demo-lauf/` (nicht eingecheckt). Abweichungen von B3, die nur
die Demo macht: Zweitlabel ohne 7 Tage Abstand, kleinerer Split, Freigabe ohne Durchsicht.
Alle Zahlen stammen aus der Attrappe und sagen nichts über echte Modelle.

## Umgebungsvariablen

| Variable | Bedeutung | Standard |
| --- | --- | --- |
| `NPI_WURZEL` | Projektwurzel mit `modelle/`, `weichen/`, `gold/` | `.` |
| `NPI_LLAMA_URL` | llama-server; nur `127.0.0.1`, `localhost` oder `::1` | `http://127.0.0.1:8080` |
| `NPI_LLAMA_KEY` | API-Schlüssel von llama-server (`--api-key`); nie in Logs | – |

## Exit-Codes

| Code | Bedeutung |
| --- | --- |
| 0 | ok |
| 2 | Aufruf- oder Konfigurationsfehler, Regel verletzt (z. B. Split, Budget) |
| 10 | K4: keine Verteilung, Mensch entscheidet |
| 20 | Zugriff auf versiegelten test-Split verweigert |
| 30 | Modell erfüllt seine Rolle nicht (`modelle pruefen`, `leiter`) |
| 31 | sha256 weicht vom Register ab |

## Ablauf Phase 1

Die Befehle entsprechen Teil F §5 der Spezifikation; `NPI_WURZEL` zeigt auf dieses Verzeichnis.

**Sprint 5 – Modelle und Client (US-5.0, US-13.1, US-5.1)**

```bash
uv run npi modelle hole lev --nur-hash-ermitteln
```

Den ausgegebenen Hash prüfen und in `modelle/register.toml` eintragen, dann:

```bash
uv run npi modelle hole lev && uv run npi modelle hole gemma-4-e4b
```

```bash
uv run npi modelle presets --hardware m4-16
```

```bash
llama-server --models-preset modelle/presets.ini --models-max 2 --host 127.0.0.1 --port 8080 --api-key "$NPI_LLAMA_KEY"
```

```bash
uv run npi modelle pruefen --hardware m4-16 --pid "$(pgrep -f llama-server | head -1)" --bericht
```

`--bericht` schreibt den Entwurf `docs/adr/0001-modelle-m4.md`: llama.cpp-Build, Fähigkeiten,
Latenz kalt/P50/P95, GGUF-Hashes (aus dem Register oder aus der lokalen Datei berechnet, nie
erfunden), geplante und gemessene Speicherbelegung und offene Punkte. Ein ADR, dessen Status
nicht mehr „Entwurf“ ist, wird nicht überschrieben.

Ohne Mac mini lässt sich jeder Schritt gegen die Attrappe ausprobieren (`make attrappe`).

**Sprint 6 – Goldset und Schmiede-Entwurf (US-13.3, US-8.1, US-13.4)**

```bash
uv run npi gold neu g-analogie --optionen-datei ../backend/app/data_seed/patterns.json --lehrer-familie gemma
```

```bash
uv run npi gold import g-analogie plaene-echt.jsonl --quelle echt
```

```bash
uv run npi gold labeln g-analogie --blind
```

Nach mindestens 7 Tagen:

```bash
uv run npi gold zweitlabel g-analogie
```

```bash
uv run npi gold statistik g-analogie
```

Vor dem Versiegeln enthält die Statistik die Bereitschaft nach B3 (`bereit`, `bereitschaft`):
Fälle gesamt, gelabelt, echte Pläne (≥ 68, davon ≥ 48 test-geeignet), synthetischer Anteil,
`keines` gesamt (≥ 20) und test-geeignet (≥ 12), jedes Muster test-geeignet ≥ 3-mal, Anteil
zweitgelabelt (≥ 20 %) und Krippendorff's α (≥ 0,667), je mit Ist, Soll und erfüllt. Für den
Rückfall aus B3 (30 dev / 50 test, vor dem Einfrieren festhalten): `--dev 30 --test 50`.

```bash
uv run npi gold split g-analogie --seed 42 --versiegeln
```

```bash
uv run python -m eval.these stories --teil dev
```

```bash
uv run npi schmiede neu N1_muster_wahl --typ choice --frage "Welches Muster spiegelt die Planungsgeschichte strukturell?" --optionen-datei ../backend/app/data_seed/patterns.json --keine-option keines --state-felder story
```

```bash
uv run npi schmiede entwurf N1_muster_wahl
```

Der Entwurf `weichen/N1_muster_wahl/kandidaten/v0.toml` ist System B1.

**Sprint 7 – Optimierung, Leiter, Thesen-Lauf (US-13.5, US-13.6, US-5.3, US-T.1)**

```bash
uv run npi schmiede optimieren N1_muster_wahl --set g-analogie --schueler lev
```

```bash
uv run npi schmiede pruefen N1_muster_wahl --set g-analogie --modelle lev,clef-flash
```

```bash
uv run npi schmiede freigeben N1_muster_wahl --set g-analogie
```

Bericht lesen, dann mit `--bestaetigt` freigeben; erst damit entsteht `weiche.toml` (System T).

```bash
uv run npi leiter N1_muster_wahl --set g-analogie --modelle lev,clef-flash --voll
```

```bash
uv run python -m eval.these einfrieren
```

```bash
uv run python -m eval.these stories
```

```bash
uv run python -m eval.these lauf --llama-pid "$(pgrep -f llama-server | head -1)"
```

```bash
uv run npi gold urteile g-analogie --runde these-v1 --blind
```

```bash
uv run python -m eval.these auswerten
```

Der Bericht `eval/berichte/<datum>-these-v1.md` enthält Kopf, alle Systeme, McNemar-Tafel,
die Entscheidung nach B6 mit Zeilennummer und Herabstufung, zehn Fälle mit verschiedenem
Ergebnis, Label-Lücken und die Nebenfragen N-a bis N-c.

## Schutzregeln im Code

- `GoldSet.test_faelle()` ist der einzige Lesepfad auf test; nur Endlauf-Zwecke, hashgeprüft,
  protokolliert. Die Schmiede liest nur dev und zeigt dem Lehrer nur den train-Teil.
- Die Optionsliste einer Weiche ist unveränderlich; `weiche.toml` entsteht nur mit
  `--bestaetigt`; ein Kalibrierungsprofil verfällt bei jeder Freigabe.
- `python -m eval.these einfrieren` hält Versuchsplan, test-Split, B0-Prompt, Muster,
  Weichen und Modelle per Hash fest; `lauf` und `auswerten` brechen bei jeder Abweichung ab.
- Logs sind JSON-Zeilen mit einer Feld-Allowlist: keine Prompts, Pläne, Modellausgaben,
  Schlüssel. Eingabedaten stehen im Prompt als markierte Daten.
- Modellnamen stehen nur in `modelle/zuordnung.toml` (und im Register), nie im Code;
  ein Architekturtest prüft das.
