"""Prüft JSON-Daten gegen die Untermenge von JSON-Schema, die NPI nutzt (stdlib, ohne Fremdpaket).

Unterstützt: type, enum, const, properties, required, additionalProperties (bool),
items, minItems, maxItems, minLength, maxLength, minimum, maximum, anyOf.
Fehlermeldungen nennen nur Pfade und Regeln, nie Werte.
"""

from __future__ import annotations

from typing import Any

_TYPEN: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


def _passt_typ(wert: Any, typ: str) -> bool:
    if typ in {"integer", "number"} and isinstance(wert, bool):
        return False
    return isinstance(wert, _TYPEN[typ])


def pruefe(daten: Any, schema: dict[str, Any], pfad: str = "$") -> list[str]:
    fehler: list[str] = []
    if "anyOf" in schema:
        if all(pruefe(daten, s, pfad) for s in schema["anyOf"]):
            fehler.append(f"{pfad}: passt zu keiner anyOf-Variante")
        return fehler
    typ = schema.get("type")
    if typ is not None:
        typen = typ if isinstance(typ, list) else [typ]
        if not any(_passt_typ(daten, t) for t in typen):
            return [f"{pfad}: Typ erwartet {'|'.join(typen)}"]
    if "enum" in schema and daten not in schema["enum"]:
        fehler.append(f"{pfad}: Wert nicht in enum")
    if "const" in schema and daten != schema["const"]:
        fehler.append(f"{pfad}: Wert ungleich const")
    if isinstance(daten, dict):
        props: dict[str, Any] = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in daten:
                fehler.append(f"{pfad}.{name}: fehlt")
        for name, wert in daten.items():
            if name in props:
                fehler.extend(pruefe(wert, props[name], f"{pfad}.{name}"))
            elif schema.get("additionalProperties", True) is False:
                fehler.append(f"{pfad}: zusätzliches Feld nicht erlaubt")
            elif isinstance(schema.get("additionalProperties"), dict):
                fehler.extend(pruefe(wert, schema["additionalProperties"], f"{pfad}.{name}"))
    if isinstance(daten, list):
        if "minItems" in schema and len(daten) < schema["minItems"]:
            fehler.append(f"{pfad}: weniger als {schema['minItems']} Einträge")
        if "maxItems" in schema and len(daten) > schema["maxItems"]:
            fehler.append(f"{pfad}: mehr als {schema['maxItems']} Einträge")
        if "items" in schema:
            for i, wert in enumerate(daten):
                fehler.extend(pruefe(wert, schema["items"], f"{pfad}[{i}]"))
    if isinstance(daten, str):
        if "minLength" in schema and len(daten) < schema["minLength"]:
            fehler.append(f"{pfad}: kürzer als {schema['minLength']}")
        if "maxLength" in schema and len(daten) > schema["maxLength"]:
            fehler.append(f"{pfad}: länger als {schema['maxLength']}")
    if isinstance(daten, int | float) and not isinstance(daten, bool):
        if "minimum" in schema and daten < schema["minimum"]:
            fehler.append(f"{pfad}: kleiner als minimum")
        if "maximum" in schema and daten > schema["maximum"]:
            fehler.append(f"{pfad}: größer als maximum")
    return fehler
