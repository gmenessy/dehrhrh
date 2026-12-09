"""Modell-Attrappe für llama-server: /v1/systemone, /v1/chat/completions, /tokenize, /props.

Deterministisch und ohne GPU (C1 „CI“). Verteilungen entstehen aus Wortüberlappung zwischen
`state` und Kriterium; Schärfe, Positions-Bias und fehlende Fähigkeiten sind je Modell
einstellbar. Läuft als httpx-Transport (Tests) oder als HTTP-Server (`npi attrappe`).
"""

from __future__ import annotations

import json
import math
import re
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx

from npi.llm import DATEN_ANFANG, DATEN_ENDE

_WORT = re.compile(r"[a-zäöüß0-9]+")
_STOPP = frozenset(
    "der die das und oder ein eine einer eines ist sind wird werden mit von zu im in auf "
    "für nicht nur als auch an dem den des sich es wie bei aus".split()
)
_MARKE = re.compile(r"^([A-Z]): (\S+) – (.*)$", re.MULTILINE)

Skript = Callable[[list[dict[str, Any]], dict[str, Any]], dict[str, Any] | str]


def woerter(text: str) -> set[str]:
    return {w for w in _WORT.findall(text.lower()) if len(w) > 2 and w not in _STOPP}  # noqa: PLR2004


@dataclass
class Verhalten:
    """Eigenschaften eines simulierten Modells."""

    schaerfe: float = 3.0
    positions_bias: float = 0.0
    keines_basis: float = 0.35
    ids_beachten: bool = True  # Wörter der Options-ID zählen wie Kriterium
    systemone: bool = True
    logprobs: bool = True
    json_schema: bool = True
    grammatik: bool = True
    rss_mb: int = 4600


@dataclass
class Attrappe:
    modelle: dict[str, Verhalten] = field(default_factory=dict)
    api_key: str | None = None
    keine_option: str = "keines"
    skripte: dict[str, Skript] = field(default_factory=dict)  # Schema-Name -> Antwort
    anfragen: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def verhalten(self, modell: str) -> Verhalten | None:
        if not self.modelle:
            return Verhalten()
        return self.modelle.get(modell)

    # Kern ---------------------------------------------------------------------------------

    def verteilung(
        self, v: Verhalten, state: str, optionen: list[tuple[str, str]]
    ) -> dict[str, float]:
        w_state = woerter(state)
        n = len(optionen)
        punkte: list[float] = []
        for i, (oid, kriterium) in enumerate(optionen):
            w_k = woerter(kriterium)
            if v.ids_beachten:
                w_k |= woerter(oid.replace("_", " "))
            treffer = len(w_state & w_k) / math.sqrt(len(w_k) + 1)
            if oid == self.keine_option:
                treffer = v.keines_basis
            punkte.append(v.schaerfe * treffer + v.positions_bias * (n - i) / n)
        hoechster = max(punkte)
        exp = [math.exp(p - hoechster) for p in punkte]
        summe = sum(exp)
        return {oid: e / summe for (oid, _), e in zip(optionen, exp, strict=True)}

    def bearbeite(
        self, methode: str, pfad: str, kopf: dict[str, str], koerper: bytes
    ) -> tuple[int, dict[str, Any]]:
        if self.api_key and kopf.get("authorization") != f"Bearer {self.api_key}":
            return 401, {"error": {"message": "invalid api key"}}
        if methode == "GET" and pfad in {"/health", "/v1/health"}:
            return 200, {"status": "ok"}
        if methode == "GET" and pfad == "/props":
            return 200, {"build_info": "attrappe-0", "model_path": "attrappe"}
        if methode == "GET" and pfad == "/v1/models":
            return 200, {"data": [{"id": m} for m in self.modelle] or [{"id": "attrappe"}]}
        if methode != "POST":
            return 404, {"error": {"message": "not found"}}
        try:
            daten = json.loads(koerper or b"{}")
        except json.JSONDecodeError:
            return 400, {"error": {"message": "invalid json"}}
        self.anfragen.append((pfad, daten))
        modell = str(daten.get("model", ""))
        v = self.verhalten(modell)
        if v is None:
            return 404, {"error": {"message": "model not found"}}
        if pfad == "/v1/systemone":
            return self._systemone(v, daten)
        if pfad == "/v1/chat/completions":
            return self._chat(v, modell, daten)
        if pfad == "/tokenize":
            text = str(daten.get("content", ""))
            teile = re.findall(r"\w+|[^\w\s]", text)
            return 200, {"tokens": [zlib.crc32(t.encode()) % 50000 for t in teile]}
        return 404, {"error": {"message": "not found"}}

    def _systemone(self, v: Verhalten, daten: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if not v.systemone:
            return 404, {"error": {"message": "endpoint not supported"}}
        state = str(daten.get("state", ""))
        antworten = []
        for frage in daten.get("questions", []):
            optionen = [(o["id"], o.get("criterion", "")) for o in frage["options"]]
            antworten.append(
                {"id": frage["id"], "distribution": self.verteilung(v, state, optionen)}
            )
        return 200, {"model": daten.get("model"), "answers": antworten}

    def _chat(self, v: Verhalten, modell: str, daten: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        nachrichten: list[dict[str, Any]] = daten.get("messages", [])
        format_ = daten.get("response_format") or {}
        if "grammar" in daten and not v.grammatik:
            return 400, {"error": {"message": "grammar not supported"}}
        if daten.get("logprobs") and "grammar" in daten:
            if not v.logprobs:
                return _chat_antwort("A", None)
            nutzer = str(nachrichten[-1].get("content", ""))
            marken = _MARKE.findall(nutzer)
            state = nutzer.split(DATEN_ANFANG, 1)[-1].split(DATEN_ENDE, 1)[0]
            vert = self.verteilung(v, state, [(o, k) for _, o, k in marken])
            top = [{"token": m, "logprob": math.log(max(vert[o], 1e-12))} for m, o, _ in marken]
            top.sort(key=lambda e: -float(e["logprob"]))
            return _chat_antwort(top[0]["token"] if top else "A", top)
        if format_.get("type") == "json_schema":
            if not v.json_schema:
                return 400, {"error": {"message": "json_schema not supported"}}
            js = format_["json_schema"]
            skript = self.skripte.get(js.get("name", ""))
            if skript is not None:
                ergebnis = skript(nachrichten, js["schema"])
                text = ergebnis if isinstance(ergebnis, str) else json.dumps(ergebnis)
            else:
                text = json.dumps(beispiel(js["schema"]), ensure_ascii=False)
            return _chat_antwort(text, None)
        return _chat_antwort(f"Antwort von {modell}", None)

    # Anbindung ----------------------------------------------------------------------------

    def transport(self) -> httpx.MockTransport:
        def handler(anfrage: httpx.Request) -> httpx.Response:
            kopf = {k.lower(): v for k, v in anfrage.headers.items()}
            status, daten = self.bearbeite(anfrage.method, anfrage.url.path, kopf, anfrage.content)
            return httpx.Response(status, json=daten)

        return httpx.MockTransport(handler)

    def server(self, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
        attrappe = self

        class Handler(BaseHTTPRequestHandler):
            def _antworte(self) -> None:
                laenge = int(self.headers.get("Content-Length") or 0)
                koerper = self.rfile.read(laenge) if laenge else b""
                kopf = {k.lower(): v for k, v in self.headers.items()}
                status, daten = attrappe.bearbeite(self.command, self.path, kopf, koerper)
                roh = json.dumps(daten).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            do_GET = _antworte
            do_POST = _antworte

            def log_message(self, *_: Any) -> None:  # keine Inhalte in Logs
                return

        return ThreadingHTTPServer((host, port), Handler)


def _chat_antwort(text: str, top: list[dict[str, Any]] | None) -> tuple[int, dict[str, Any]]:
    wahl: dict[str, Any] = {"index": 0, "message": {"role": "assistant", "content": text}}
    if top is not None:
        wahl["logprobs"] = {
            "content": [{"token": text, "logprob": top[0]["logprob"], "top_logprobs": top}]
        }
    return 200, {"choices": [wahl], "usage": {"completion_tokens": 1}}


def beispiel(schema: dict[str, Any]) -> Any:
    """Kleinstes deterministisches Beispiel, das das Schema erfüllt."""
    if "anyOf" in schema:
        return beispiel(schema["anyOf"][0])
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    typ = schema.get("type", "object")
    if isinstance(typ, list):
        typ = typ[0]
    if typ == "object":
        props: dict[str, Any] = schema.get("properties", {})
        return {k: beispiel(s) for k, s in props.items()}
    if typ == "array":
        anzahl = max(int(schema.get("minItems", 1)), 1)
        return [beispiel(schema.get("items", {"type": "string"})) for _ in range(anzahl)]
    if typ == "string":
        return "b" * max(int(schema.get("minLength", 8)), 1)
    if typ in {"integer", "number"}:
        return schema.get("minimum", 0)
    if typ == "boolean":
        return False
    return None
