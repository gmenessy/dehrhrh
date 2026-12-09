"""Fehlerarten und Exit-Codes der CLI."""

from __future__ import annotations

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    FEHLER = 1
    AUFRUF = 2
    RUECKFRAGE = 10  # K4: Mensch muss entscheiden (C2)
    VERSIEGELT = 20  # Zugriff auf versiegelten test-Split
    ROLLE_VERFEHLT = 30  # npi modelle pruefen (D2)
    HASH_ABWEICHUNG = 31  # npi modelle hole


class NpiFehler(Exception):
    """Basisfehler; `exit_code` bestimmt den Rückgabewert der CLI."""

    exit_code: ExitCode = ExitCode.FEHLER


class AufrufFehler(NpiFehler):
    exit_code = ExitCode.AUFRUF


class KonfigFehler(NpiFehler):
    exit_code = ExitCode.AUFRUF


class KeineVerteilung(NpiFehler):
    """Kein Backend lieferte eine Verteilung; die Weiche geht an K4."""

    exit_code = ExitCode.RUECKFRAGE


class SchemaFehler(NpiFehler):
    """Modellausgabe verletzt das Schema auch nach dem einen Reparaturversuch."""


class ModellFehler(NpiFehler):
    """Technischer Fehler beim Aufruf von llama-server."""


class VersiegelungsFehler(NpiFehler):
    exit_code = ExitCode.VERSIEGELT


class HashFehler(NpiFehler):
    exit_code = ExitCode.HASH_ABWEICHUNG
