#!/usr/bin/env python3
"""Prijenos dnevnog zapisa između laptopa, releja i GitHub Actionsa.

Zašto postoji: povijest od tri godine (oko 28 MB gzipanih dnevnih datoteka)
ne smije u repozitorij, a međuspremnik GitHub Actionsa nije pohrana — istekne
nakon sedam dana nekorištenja, nakon čega bi se sve moralo ponovno dohvaćati
s gradskog API-ja. Zato zapis stoji u Cloudflare KV-u iza releja.

KV ograničava vrijednost na 25 MiB, pa zapis ide u dijelovima. Worker nikad ne
drži cijeli zapis u memoriji: svaki dio putuje zasebnim zahtjevom.

    python scripts/zapis.py posalji    # laptop → KV
    python scripts/zapis.py preuzmi    # KV → runner
"""
from __future__ import annotations

import http.client
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DANI = ROOT / "Data za prototip" / "api" / "dani"
KOMAD = 10 * 1024 * 1024        # 10 MiB, udobno ispod granice KV-a od 25 MiB

RELEJ = os.environ.get("RELEJ", "").strip()
KLJUC = os.environ.get("RELEJ_KLJUC", "").strip()


def _zahtjev(metoda: str, put: str, tijelo: bytes | None = None) -> tuple[int, bytes]:
    if not RELEJ or not KLJUC:
        sys.exit("Nedostaje RELEJ ili RELEJ_KLJUC.")
    veza = http.client.HTTPSConnection(RELEJ, timeout=300)
    try:
        zaglavlja = {"X-Relej-Kljuc": KLJUC}
        if tijelo is not None:
            zaglavlja["Content-Length"] = str(len(tijelo))
        veza.request(metoda, put, body=tijelo, headers=zaglavlja)
        odg = veza.getresponse()
        return odg.status, odg.read()
    finally:
        veza.close()


def posalji() -> None:
    if not DANI.exists():
        sys.exit(f"Nema dnevnog zapisa u {DANI}.")
    with tempfile.TemporaryDirectory() as privremeno:
        arhiva = Path(privremeno) / "dani.tar"
        # Datoteke su već gzipane, pa tar ide bez dodatne kompresije.
        with tarfile.open(arhiva, "w") as t:
            t.add(DANI, arcname="dani")
        velicina = arhiva.stat().st_size
        dijelova = (velicina + KOMAD - 1) // KOMAD
        print(f"Zapis: {velicina/1024/1024:.1f} MB u {dijelova} dijelova")
        with arhiva.open("rb") as f:
            for n in range(dijelova):
                komad = f.read(KOMAD)
                s, t = _zahtjev("PUT", f"/zapis/dio/{n}", komad)
                if s != 200:
                    sys.exit(f"Dio {n} nije poslan: HTTP {s} {t[:120]!r}")
                print(f"  dio {n + 1}/{dijelova} poslan ({len(komad)/1024/1024:.1f} MB)")
        s, t = _zahtjev("PUT", "/zapis/popis", str(dijelova).encode())
        if s != 200:
            sys.exit(f"Popis nije poslan: HTTP {s} {t[:120]!r}")
    print("Zapis je pohranjen.")


def preuzmi() -> None:
    s, t = _zahtjev("GET", "/zapis/popis")
    if s == 404:
        sys.exit("U pohrani nema zapisa. Pošalji ga prvo s laptopa: "
                 "python scripts/zapis.py posalji")
    if s != 200:
        sys.exit(f"Popis se ne može pročitati: HTTP {s} {t[:120]!r}")
    dijelova = int(t.decode().strip())
    print(f"Zapis ima {dijelova} dijelova")
    with tempfile.TemporaryDirectory() as privremeno:
        arhiva = Path(privremeno) / "dani.tar"
        with arhiva.open("wb") as f:
            for n in range(dijelova):
                s, komad = _zahtjev("GET", f"/zapis/dio/{n}")
                if s != 200:
                    sys.exit(f"Dio {n} nedostaje: HTTP {s}")
                f.write(komad)
                print(f"  dio {n + 1}/{dijelova} preuzet ({len(komad)/1024/1024:.1f} MB)")
        if DANI.exists():
            shutil.rmtree(DANI)
        DANI.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(arhiva, "r") as tar:
            # filter= postoji od 3.12 (i zakrpa 3.9.17+); bez njega radi po starom.
            try:
                tar.extractall(DANI.parent, filter="data")
            except TypeError:
                tar.extractall(DANI.parent)
    broj = sum(1 for _ in DANI.rglob("*") if _.is_file())
    print(f"Raspakirano: {broj} datoteka u {DANI.relative_to(ROOT)}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("posalji", "preuzmi"):
        sys.exit(__doc__)
    (posalji if sys.argv[1] == "posalji" else preuzmi)()
