"""Uklanjanje podataka koji se ne smiju objaviti.

Izvor povremeno u polje "brojRacuna" (broj računa kao broj fakture) upiše
pravi IBAN primatelja. IBAN se ne objavljuje, pa se takva vrijednost prije
zapisivanja zamjenjuje oznakom.
"""
from __future__ import annotations

import re

OZNAKA = "(uklonjeno)"

# IBAN: dvoslovna oznaka države, dvije kontrolne znamenke i 11–30 znakova
# računa. Razmaci i crtice se zanemaruju jer ih izvor ponekad ubaci.
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")


def bez_ibana(tekst: str) -> str:
    """Vrati tekst bez IBAN-a; prazan niz i None prolaze nepromijenjeni."""
    if not tekst:
        return tekst
    zbijeno = re.sub(r"[\s-]", "", tekst)
    if _IBAN.fullmatch(zbijeno):
        return OZNAKA
    return _IBAN.sub(OZNAKA, tekst)
