#!/usr/bin/env python3
"""Granica posljednjeg potpunog dana, zajednička svim graditeljima podataka.

Portal objavljuje isplate s nekoliko dana zadrške, pa zadnji dan ili dva u
predmemoriju redovito budu nepotpuni: dnevni zbroj ne odgovara onome što API
prijavljuje kao Sum. Takvi se dani ne objavljuju, inače bi stranica za njih
prikazivala premale iznose.

Granicu utvrđuje scripts/verify_api.py — uzme se zadnji dan koji se slaže s
API-jem — i preda se varijablom okoline:

    ZADNJI_DAN=2026-12-14 .venv/bin/python scripts/build_data.py

Bez te varijable objavljuje se sve što je u predmemoriju. Nepotpuni dani
ostaju u predmemoriju i dopunit će se pri sljedećem dohvatu, samo se do tada
ne prikazuju.
"""
from __future__ import annotations

import os

ZADNJI_DAN = (os.environ.get("ZADNJI_DAN") or "").strip() or None


def unutar(datum: str | None) -> bool:
    """Je li zapis s tim datumom unutar raspona koji se objavljuje."""
    if ZADNJI_DAN is None:
        return True
    return bool(datum) and datum[:10] <= ZADNJI_DAN
