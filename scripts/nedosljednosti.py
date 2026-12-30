#!/usr/bin/env python3
"""Nedosljednosti u klasifikacijama izvora.

Mjeri ono što je opisano u docs/nedosljednosti-klasifikacija.md: šifre s više
naziva, bilančne razrede među isplatama, šifre pogrešne duljine i prazan
stupac proračunskog korisnika.

Ne mijenja podatke niti išta zapisuje — samo ispisuje nalaz.

    .venv/bin/python scripts/nedosljednosti.py
"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import izvor  # noqa: E402

KLASIFIKACIJE = (
    "Organizacijska klasifikacija",
    "Programska klasifikacija",
    "Ekonomska klasifikacija",
    "Funkcijska klasifikacija",
    "Izvor financiranja",
    "Pozicija",
)
# Rashodi su razredi 3, 4 i 5; 1, 2 i 9 su bilančni i ovdje ne bi trebali biti.
RASHODOVNI = ("3", "4", "5")
NAZIV_RAZREDA = {
    "1": "financijska imovina (bilanca)",
    "2": "obveze (bilanca)",
    "3": "rashodi poslovanja",
    "4": "nefinancijska imovina",
    "5": "izdaci za financijsku imovinu",
    "9": "nedefinirano",
}
# Očekivana duljina šifre; sve drugo je iznimka koju treba vidjeti.
DULJINA = {
    "Organizacijska klasifikacija": (3,),
    "Programska klasifikacija": (14,),
    "Ekonomska klasifikacija": (4,),
    "Funkcijska klasifikacija": (4, 6),
    "Izvor financiranja": (2, 3, 4),
    "Pozicija": (8,),
}


def eur(x: float) -> str:
    """Hrvatski zapis: točka za tisuće, zarez za decimale."""
    return f"{x:,.2f}".replace(",", "\u00a0").replace(".", ",").replace("\u00a0", ".") + " €"


def broj(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def main() -> None:
    naz = {s: collections.defaultdict(set) for s in KLASIFIKACIJE}
    razred: dict[str, list] = collections.defaultdict(lambda: [0, 0.0])
    duljine = {s: collections.defaultdict(lambda: [0, set()]) for s in KLASIFIKACIJE}
    org = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0.0]))
    pk = prazan_pk = 0
    isplatitelji: collections.Counter = collections.Counter()
    n = 0
    ukupno = 0.0

    for red in izvor.redci(dopuni_ugovore=False):
        iznos = (red.get("Iznos na poziciji") or "").strip()
        if not iznos:
            continue
        v = float(iznos)
        n += 1
        ukupno += v

        for stupac in KLASIFIKACIJE:
            tekst = (red.get(stupac) or "").strip()
            sifra = izvor.sifra(tekst)
            if not sifra:
                continue
            ime = tekst[len(sifra):].strip()
            naz[stupac][sifra].add(ime)
            if len(sifra) not in DULJINA[stupac]:
                z = duljine[stupac][len(sifra)]
                z[0] += 1
                if len(z[1]) < 6:
                    z[1].add((sifra, ime[:44]))

        r = izvor.sifra(red.get("Ekonomska klasifikacija"))[:1]
        razred[r][0] += 1
        razred[r][1] += v

        o = (red.get("Organizacijska klasifikacija") or "").strip()
        s_o = izvor.sifra(o)
        z = org[s_o][o[len(s_o):].strip()]
        z[0] += 1
        z[1] += v

        if (red.get("Proračunski korisnik") or "").strip():
            pk += 1
        else:
            prazan_pk += 1
        isplatitelji[(red.get("Naziv isplatitelja") or "").strip()] += 1

    print(f"{broj(n)} stavki, {eur(ukupno)}\n")

    print("— šifre s više od jednog naziva —")
    for stupac in KLASIFIKACIJE:
        v = sum(1 for x in naz[stupac].values() if len(x) > 1)
        print(f"  {stupac:32}{v:>6} od {len(naz[stupac]):>5}")

    print("\n— razredi ekonomske klasifikacije —")
    bilanca = 0.0
    for r in sorted(razred):
        koliko, zbroj = razred[r]
        oznaka = "" if r in RASHODOVNI else "  ← nije rashod"
        if r not in RASHODOVNI:
            bilanca += zbroj
        print(f"  {r}  {broj(koliko):>9}  {eur(zbroj):>22}  {zbroj / ukupno * 100:>6.2f} %"
              f"  {NAZIV_RAZREDA.get(r, '?'):<30}{oznaka}")
    print(f"  bilančno ukupno: {eur(bilanca)} ({bilanca / ukupno * 100:.2f} %)")

    print("\n— šifre neočekivane duljine —")
    for stupac in KLASIFIKACIJE:
        for d, (koliko, primjeri) in sorted(duljine[stupac].items()):
            ocekivano = "/".join(str(x) for x in DULJINA[stupac])
            print(f"  {stupac:32} {d} umjesto {ocekivano}: {broj(koliko):>8} redaka")
            for sifra, ime in sorted(primjeri):
                print(f"      {sifra:<16}{ime}")

    print("\n— organizacijska klasifikacija: šifre s više značenja —")
    for sifra, imena in sorted(org.items()):
        if len(imena) < 2:
            continue
        print(f"  {sifra}")
        for ime, (koliko, zbroj) in sorted(imena.items(), key=lambda x: -x[1][1]):
            print(f"      {broj(koliko):>9}  {eur(zbroj):>22}  {ime[:58]}")

    print("\n— proračunski korisnik —")
    print(f"  popunjeno: {broj(pk)}   prazno: {broj(prazan_pk)}")
    for ime, koliko in isplatitelji.most_common(5):
        print(f"  isplatitelj: {ime!r} ({broj(koliko)})")


if __name__ == "__main__":
    main()
