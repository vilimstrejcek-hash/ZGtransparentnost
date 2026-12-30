#!/usr/bin/env python3
"""Posebni dio rebalansa proračuna iz PDF-a.

Grad na portalu otvorenih podataka objavljuje samo izvorni plan. Rebalans,
kojim se plan tijekom godine mijenja, ide isključivo u PDF na zagreb.hr. Bez
njega se isplate uspoređuju s planom koji više ne vrijedi: za 2026. je izvorni
plan 3.149.638.460 €, a nakon rebalansa 3.332.839.250 €.

Vraća plan po paru (šifra aktivnosti, dvoznamenkasta ekonomska skupina). To je
najfinija razina koju rebalans daje — četveroznamenkaste odjeljke ne navodi.

PDF nije podatkovni format, pa se svaki dokument provjerava kontrolnim zbrojem
koji sam navodi. Tri zamke koje su se pokazale:
  - iza posebnog dijela slijedi obrazloženje s tablicama istog oblika;
  - u glavi 00502 redci gradskih četvrti počinju brojem ("01 GRADSKA ČETVRT
    DONJI GRAD"), što izgleda kao ekonomska skupina;
  - kontrolni redak 2025. ima naziv, a 2026. je goli niz iznosa.

    .venv/bin/python scripts/rebalans.py "Data za prototip/proracun/rebalans_2026.pdf"
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

from pypdf import PdfReader

IZNOS = r"-?\d[\d.]*"
TRI = r"\s+(" + IZNOS + r")\s+(" + IZNOS + r")\s+(" + IZNOS + r")\s+[\d.,]+$"

AKTIVNOST = re.compile(
    r"^(?:Aktivnost|Projekt|Tekući projekt|Kapitalni projekt)\s+([A-ZČĆŠĐŽ]\d{6})\s+(.*?)" + TRI)
RAZDJEL = re.compile(r"^Razdjel\s+\d{3}\s+(.*?)" + TRI)
RAZRED = re.compile(r"^([345])\s+\D.*?" + TRI)
SKUPINA = re.compile(r"^(\d{2})\s+(\D.*?)" + TRI)
STRUKTURA = re.compile(r"^(Razdjel|Glava|Program|Glavni program|Izvor)\b")
UKUPNO = re.compile(r"^UKUPNO RASHODI\s*/?\s*IZDACI" + TRI)
UKUPNO_GOLI = re.compile(r"^(" + IZNOS + r")\s+(" + IZNOS + r")\s+(" + IZNOS + r")\s+\d+,\d\d$")

TOLERANCIJA = 1.0


def _broj(s: str) -> float:
    return float(s.replace(".", ""))


def _granice(r: PdfReader) -> tuple[int, int]:
    pocetak = next((i + 1 for i, s in enumerate(r.pages)
                    if re.search(r"POSEBNI\s*DIO", s.extract_text() or "", re.I)), None)
    if pocetak is None:
        raise ValueError("ne nalazim posebni dio")
    kraj = next((i for i in range(pocetak, len(r.pages))
                 if re.search(r"O\s*B\s*R\s*A\s*Z\s*L\s*O\s*Ž\s*E\s*N\s*J\s*E",
                              r.pages[i].extract_text() or "")), len(r.pages))
    return pocetak, kraj


def ucitaj(put: Path | str) -> dict:
    """Plan nakon rebalansa, uz provjeru kontrolnim zbrojem iz dokumenta."""
    r = PdfReader(str(put))
    pocetak, kraj = _granice(r)

    novi: dict[tuple[str, str], float] = collections.defaultdict(float)
    stari: dict[tuple[str, str], float] = collections.defaultdict(float)
    naziv_aktivnosti: dict[str, str] = {}
    naziv_skupine: dict[str, str] = {}
    razdjel_aktivnosti: dict[str, str] = {}

    kontrola = None
    aktivnost = razred = None
    razdjel = ""
    redaka = 0

    for s in r.pages[pocetak:kraj]:
        for red in (s.extract_text() or "").splitlines():
            red = re.sub(r"\s+", " ", red).strip()
            if not red:
                continue
            if kontrola is None:
                m = UKUPNO.match(red) or UKUPNO_GOLI.match(red)
                if m:
                    kontrola = (_broj(m.group(1)), _broj(m.group(3)))
                    continue
            m = RAZDJEL.match(red)
            if m:
                razdjel, razred = m.group(1).strip(), None
                continue
            m = AKTIVNOST.match(red)
            if m:
                aktivnost, razred = m.group(1), None
                naziv_aktivnosti[aktivnost] = m.group(2).strip()
                razdjel_aktivnosti[aktivnost] = razdjel
                continue
            if STRUKTURA.match(red):
                razred = None
                continue
            m = RAZRED.match(red)
            if m:
                razred = m.group(1)
                continue
            m = SKUPINA.match(red)
            # Prva znamenka mora odgovarati razredu iznad; inače je to redak
            # gradske četvrti, ne ekonomska skupina.
            if m and aktivnost and razred and m.group(1)[0] == razred:
                kljuc = (aktivnost, m.group(1))
                stari[kljuc] += _broj(m.group(3))
                novi[kljuc] += _broj(m.group(5))
                naziv_skupine.setdefault(m.group(1), m.group(2).strip())
                redaka += 1

    if kontrola is None:
        raise ValueError(f"{put}: nema kontrolnog zbroja, raščlamba se ne može provjeriti")
    for oznaka, zbroj, ocekivano in (("stari", sum(stari.values()), kontrola[0]),
                                     ("novi", sum(novi.values()), kontrola[1])):
        if abs(zbroj - ocekivano) > TOLERANCIJA:
            raise ValueError(
                f"{put}: {oznaka} plan ne odgovara kontrolnom zbroju "
                f"({zbroj:,.2f} prema {ocekivano:,.2f})")

    return {
        "novi": dict(novi),
        "stari": dict(stari),
        "naziv_aktivnosti": naziv_aktivnosti,
        "naziv_skupine": naziv_skupine,
        "razdjel": razdjel_aktivnosti,
        "kontrola": {"stari": kontrola[0], "novi": kontrola[1]},
        "stranice": {"od": pocetak + 1, "do": kraj},
        "redaka": redaka,
    }


if __name__ == "__main__":
    d = ucitaj(sys.argv[1])
    print(f"posebni dio: str. {d['stranice']['od']}–{d['stranice']['do']}, "
          f"{d['redaka']:,} redaka, {len(d['novi']):,} parova")
    print(f"  izvorni plan {sum(d['stari'].values()):>18,.0f} €")
    print(f"  novi plan    {sum(d['novi'].values()):>18,.0f} €   (kontrolni zbroj se poklapa)")
