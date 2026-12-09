"""`python -m eval.these einfrieren | stories [--teil dev] | lauf | auswerten`."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

import httpx

from eval.these import konfig, lauf, stories
from eval.these.auswertung import auswerten
from npi import log
from npi.fehler import NpiFehler
from npi.konfig import Ablage, Verbindung
from npi.llm import Client


def main(
    argv: Sequence[str] | None = None, *, transport: httpx.AsyncBaseTransport | None = None
) -> int:
    p = argparse.ArgumentParser(prog="python -m eval.these")
    p.add_argument("--wurzel")
    sub = p.add_subparsers(dest="befehl", required=True)
    sub.add_parser("einfrieren", help="Versuchsplan, Split und Systeme per Hash einfrieren")
    st = sub.add_parser("stories", help="Planning Stories erzeugen und einfrieren")
    st.add_argument("--teil", choices=["dev", "test"], default="test")
    st.add_argument("--neu", action="store_true", help="nur dev: neu erzeugen")
    la = sub.add_parser("lauf", help="Endlauf auf dem versiegelten test-Split")
    la.add_argument("--llama-pid", type=int)
    au = sub.add_parser("auswerten", help="Bericht nach B7")
    au.add_argument("--lauf")
    au.add_argument("--s4b-gb", type=float, help="gemessene RSS in GB, falls nicht im Lauf")
    au.add_argument("--ohne-urteile", action="store_true")
    a = p.parse_args(argv)
    ablage = Ablage(Path(a.wurzel).resolve()) if a.wurzel else Ablage.aus_umgebung()

    async def mit_client[T](arbeit: Callable[[Client], Awaitable[T]]) -> T:
        async with Client(Verbindung.aus_umgebung(), transport=transport) as c:
            return await arbeit(c)

    try:
        k = konfig.lade(ablage)
        if a.befehl == "einfrieren":
            d = konfig.einfrieren(k)
            print(
                f"eingefroren: {d['einfrierung']['am']}, test {d['fingerabdruck']['test_sha256']}"
            )
        elif a.befehl == "stories":
            if a.teil == "dev":
                n = asyncio.run(mit_client(lambda c: stories.stories_dev(c, k, neu=a.neu)))
            else:
                n = asyncio.run(mit_client(lambda c: stories.stories_test(c, k)))
            print(f"{n} Stories ({a.teil})")
        elif a.befehl == "lauf":
            ordner = asyncio.run(mit_client(lambda c: lauf.lauf(c, k, llama_pid=a.llama_pid)))
            print(f"Lauf abgelegt: {ordner}")
            print(
                f"Nächster Schritt: npi gold urteile {k.goldset.name} --runde {k.urteile_runde} "
                "--blind"
            )
        else:
            ordner = Path(a.lauf) if a.lauf else lauf.letzter_lauf(k)
            e = auswerten(k, ordner, s4b_gb=a.s4b_gb, ohne_urteile=a.ohne_urteile)
            print(f"Zeile {e.entscheidung.zeile}: {e.entscheidung.ergebnis} – Bericht {e.bericht}")
        return 0
    except NpiFehler as e:
        print(f"eval.these: {e}", file=sys.stderr)
        log.ereignis("befehl_ende", befehl=a.befehl, exit_code=int(e.exit_code))
        return int(e.exit_code)


if __name__ == "__main__":
    sys.exit(main())
