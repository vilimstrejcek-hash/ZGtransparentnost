#!/usr/bin/env python3
"""Usporedba naših isplata sa službenim izvršenjem proračuna Grada Zagreba.

Faza 1 projekta traži usporedbu svih izračuna sa službenim izvršenjem. Ključ te
usporedbe je odabir ispravne osnove, jer se dvije brojke mjere na razne načine:

* iTransparentnost objavljuje **isplate s računa Grada**.
* Godišnji izvještaj o izvršenju iskazuje **konsolidirani proračun**, dakle Grad
  zajedno s proračunskim korisnicima (škole, vrtići, ustanove), koji velik dio
  svojih rashoda plaćaju sa svojih računa.

Usporedba s konsolidiranim iznosom zato nije smislena — ispadne da nedostaje
oko 36 % novca, a zapravo taj novac nikad ne prođe kroz račun Grada. Sam
izvještaj to razdvaja, u poglavlju „Rashodi i izdaci koji se izvršavaju preko
računa proračuna", i to je osnova koja se ovdje koristi.

Službene brojke su prepisane iz izvornih izvještaja; uz svaku stoji stranica.
Pokreni bez argumenata za ispis tablice.
"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import izvor  # noqa: E402

# Razredi ekonomske klasifikacije koji čine „rashode i izdatke”. Razredi 1, 2 i
# 9 su bilančna kretanja (novac, obveze, vlastiti izvori), ne rashodi, pa u
# usporedbu ne ulaze.
RASHODOVNI_RAZREDI = ("3", "4", "5")

NAZIV_RAZREDA = {
    "3": "Rashodi poslovanja",
    "4": "Rashodi za nabavu nefinancijske imovine",
    "5": "Izdaci za financijsku imovinu i otplate zajmova",
}

# Službeno izvršenje, samo dio koji ide preko računa proračuna.
SLUZBENO = {
    "2024": {
        "izvor": "Godišnji izvještaj o izvršenju Proračuna Grada Zagreba za 2024.",
        "od": "2024-01-01", "do": "2024-12-31",
        "razredi": {"3": 1_513_869_552.57, "4": 221_343_605.40, "5": 92_929_204.87},
        "stranice": {"3": 199, "4": 201, "5": 202},
    },
    "2025": {
        "izvor": "Godišnji izvještaj o izvršenju Proračuna Grada Zagreba za 2025.",
        "od": "2025-01-01", "do": "2025-12-31",
        "razredi": {"3": 1_477_510_130.61, "4": 303_018_701.15, "5": 67_707_923.02},
        "stranice": {"3": 223, "4": 225, "5": 226},
    },
    "2026-H1": {
        "izvor": "Polugodišnji izvještaj o izvršenju Proračuna Grada Zagreba za 2026.",
        "od": "2026-01-01", "do": "2026-06-30",
        # Polugodišnji izvještaj daje samo zbirni iznos preko računa proračuna.
        "ukupno": 848_502_786.82,
    },
}


def nase() -> dict[str, dict[str, float]]:
    """Naše isplate po razdoblju i razredu ekonomske klasifikacije."""
    zbroj: dict[str, dict[str, float]] = {
        k: collections.defaultdict(float) for k in SLUZBENO
    }
    for red in izvor.redci(dopuni_ugovore=False):
        datum = (red.get("Datum") or "")[:10]
        iznos = (red.get("Iznos na poziciji") or "").strip()
        if not datum or not iznos:
            continue
        razred = izvor.sifra(red.get("Ekonomska klasifikacija"))[:1]
        if razred not in RASHODOVNI_RAZREDI:
            continue
        for kljuc, s in SLUZBENO.items():
            if s["od"] <= datum <= s["do"]:
                zbroj[kljuc][razred] += float(iznos)
    return {k: dict(v) for k, v in zbroj.items()}


def ispisi() -> None:
    nasi = nase()
    print("Usporedba sa službenim izvršenjem — osnova: rashodi i izdaci koji se")
    print("izvršavaju preko računa proračuna (bez proračunskih korisnika).\n")

    for kljuc, s in SLUZBENO.items():
        n = nasi[kljuc]
        nase_uk = sum(n.values())
        print(f"{'=' * 78}\n{kljuc}  —  {s['izvor']}")
        print(f"{'':44}{'službeno €':>16}{'naše €':>16}")

        if "razredi" in s:
            for razred in RASHODOVNI_RAZREDI:
                sl = s["razredi"][razred]
                print(f"  {razred} {NAZIV_RAZREDA[razred]:<40.40}"
                      f"{sl:>16,.0f}{n.get(razred, 0.0):>16,.0f}"
                      f"  {n.get(razred, 0.0) / sl * 100:>6.1f} %")
            sluzbeno_uk = sum(s["razredi"].values())
        else:
            for razred in RASHODOVNI_RAZREDI:
                print(f"  {razred} {NAZIV_RAZREDA[razred]:<40.40}"
                      f"{'—':>16}{n.get(razred, 0.0):>16,.0f}")
            sluzbeno_uk = s["ukupno"]

        print(f"  {'UKUPNO':<42}{sluzbeno_uk:>16,.0f}{nase_uk:>16,.0f}"
              f"  {nase_uk / sluzbeno_uk * 100:>6.1f} %")
        print(f"  {'razlika':<42}{'':>16}{nase_uk - sluzbeno_uk:>+16,.0f}")

    print(f"\n{'=' * 78}")
    print("Razredi 1, 2 i 9 su bilančna kretanja i nisu rashodi, pa su izostavljeni.")


if __name__ == "__main__":
    ispisi()
