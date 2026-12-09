"""Architekturregeln als Tests: A5 Regel 2, F2.4, F3, L8."""

from __future__ import annotations

import ast
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
NPI = WURZEL / "backend" / "npi"
REGISTER_IDS = ("lev", "clef-flash", "clef_flash", "gemma", "qwen", "ministral", "h2o")


def _quellen(ordner: Path) -> list[Path]:
    return sorted(ordner.rglob("*.py"))


def test_npi_importiert_nichts_aus_app_oder_eval() -> None:
    for pfad in _quellen(NPI):
        baum = ast.parse(pfad.read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            namen: list[str] = []
            if isinstance(knoten, ast.Import):
                namen = [a.name for a in knoten.names]
            elif isinstance(knoten, ast.ImportFrom):
                namen = [knoten.module or ""]
            for n in namen:
                assert not n.startswith(("app", "eval")), f"{pfad.name} importiert {n}"


def test_nur_erlaubte_fremdpakete() -> None:
    import sys  # noqa: PLC0415

    erlaubt = set(sys.stdlib_module_names) | {"httpx", "npi", "eval"}
    for ordner in (NPI, WURZEL / "eval"):
        for pfad in _quellen(ordner):
            for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
                if isinstance(knoten, ast.Import):
                    namen = [a.name for a in knoten.names]
                elif isinstance(knoten, ast.ImportFrom) and knoten.level == 0:
                    namen = [knoten.module or ""]
                else:
                    continue
                for n in namen:
                    assert n.split(".")[0] in erlaubt, f"{pfad.name}: {n}"


def test_keine_modellnamen_im_code() -> None:
    for pfad in _quellen(NPI) + _quellen(WURZEL / "eval"):
        for knoten in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
                wert = knoten.value.lower()
                for mid in REGISTER_IDS:
                    assert mid not in wert.split(), f"{pfad.name}: Modellname {mid!r} im Code"
                    assert f'"{mid}' not in wert


def test_kein_eval_exec_und_keine_shell() -> None:
    for pfad in _quellen(NPI) + _quellen(WURZEL / "eval"):
        baum = ast.parse(pfad.read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            if isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name):
                assert knoten.func.id not in {"eval", "exec", "compile"}, pfad.name
            if isinstance(knoten, ast.keyword) and knoten.arg == "shell":
                raise AssertionError(f"{pfad.name}: shell=")
