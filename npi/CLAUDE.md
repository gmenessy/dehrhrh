# CLAUDE.md – NPI Phase 1

Gilt für das Unterprojekt `npi/`. Maßgeblich ist `docs/GESAMTSPEC.md` (Teil F); Annahmen der
Umsetzung stehen in `docs/adr/0003-umsetzung-phase1-software.md`, der Stand in `BACKLOG.md`.

## Fokusregeln Phase 1

1. Nur Phase-1-Stories: US-5.0, US-13.1, US-5.1, US-13.3, US-8.1, US-13.4, US-13.5, US-13.6,
   US-5.3, US-T.1, US-T.2.
2. `backend/npi/` importiert nichts aus `backend/app/` oder `eval/` (Architekturtest).
3. B0 ist eingefroren: `PatternMatcherStep` und `prompts/pattern_matcher.md` nicht ändern.
4. Den test-Split nie lesen außer über `GoldSet.test_faelle()` im Endlauf.
5. Den Versuchsplan `docs/these.md` nach dem Einfrieren nicht ändern.

## Grundregeln

1. Jede Auswahl läuft über `Client.entscheide()` mit Verteilung; kein Modell erfindet eine Zahl.
2. Belege setzt der Code, nicht das Modell.
3. JSON-Schema per `response_format`, Prüfung mit `schemapruefung`, genau ein Reparaturversuch.
4. Modellnamen nur in `modelle/zuordnung.toml`; ein größeres Modell nur mit Leiter-Bericht.
5. Keine Inhalte und keine Schlüssel in Logs (`npi.log` mit Allowlist).

Eine `weiche.toml` nie ohne `npi schmiede freigeben … --bestaetigt` überschreiben. Ohne
Rückfrage nicht einführen: Frontend-Frameworks, ORM, Vektordatenbank, Agenten- oder
Prompt-Frameworks, weitere Inferenz-Laufzeiten. Abhängigkeiten: stdlib + httpx.

## Konventionen

ruff (Zeilenlänge 100), mypy `--strict`, Type-Hints, `async` für I/O, kein `eval`/`exec`,
keine Shell aus Modellausgaben, Aufrufe an llama-server nur über Loopback ohne Proxy.
Tests laufen gegen `npi.attrappe`; Bezeichner ASCII, Kommentare deutsch und knapp.

## Befehle

```bash
make setup
```

```bash
make check
```
