#!/usr/bin/env python3
"""Čitanje dnevnog zapisa isplata, zajedničko svim graditeljima.

`scripts/dohvat.py` sprema svaki dan kao sirovi CSV izvoza, s potvrdom da se
zbroj poklapa s onim što API prijavljuje. Ovaj modul te dane čita i vraća redke
u obliku u kojem ih graditelji već očekuju — isti nazivi stupaca koje ima i
izvoz s portala.

Redak je **pozicija**, ne isplata: jedna isplata razdijeljena na dvije namjene
dolazi kao dva retka, svaki sa svojim dijelom iznosa. Tako je bilo i dosad.

Jedno polje izvoz nema, a imao ga je stari predmemorij: **broj ugovora**. Nosi
ga 24,3 % isplata i prikazuje se na profilu primatelja, pa se dopunjuje iz
starog predmemorija gdje se zapis pronađe. To je privremeno rješenje — trajno
bi bilo dohvaćati ga uz dnevni zapis.

    import izvor
    for red in izvor.redci():
        ...
"""
from __future__ import annotations

import csv
import gzip
import json
import re
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parent.parent
DANI = ROOT / "Data za prototip" / "api" / "dani"
POTVRDA = DANI / "potvrda.json"
STARI = ROOT / "Data za prototip" / "api" / "isplate.jsonl"

DATOTEKA = re.compile(r"\d{4}-\d{2}-\d{2}\.csv\.gz$")
# Klasifikacije dolaze kao "ŠIFRA NAZIV" u jednom polju, npr. "0111 Izvršna i
# zakonodavna tijela". Isti rastav koristi i build_data.py.
SIFRA_RE = re.compile(r"^\s*([A-Za-z0-9]+)\s+(.*\S)\s*$")

# Stupac po stupac onako kako ih izvoz imenuje; "Broj ugovora" dolazi iz dopune.
STUPCI = [
    "Naziv isplatitelja", "Datum", "Primatelj", "OIB", "Mjesto",
    "Proračunski korisnik", "Valuta", "Iznos na poziciji", "Pozicija",
    "Organizacijska klasifikacija", "Programska klasifikacija",
    "Izvor financiranja", "Ekonomska klasifikacija", "Funkcijska klasifikacija",
    "Broj računa", "Opis", "Datum računa", "Datum dospijeća",
    "IBAN", "Poziv na broj",
]


def rastavi(vrijednost: str | None) -> tuple[str, str]:
    """Razdvoji 'ŠIFRA NAZIV' na (šifra, naziv). Prazno daje ('', '')."""
    if not vrijednost or not vrijednost.strip():
        return "", ""
    m = SIFRA_RE.match(vrijednost)
    if not m:
        return "", vrijednost.strip()
    return m.group(1), m.group(2)


def sifra(vrijednost: str | None) -> str:
    """Samo šifra iz 'ŠIFRA NAZIV'."""
    return rastavi(vrijednost)[0]


def kljuc_isplate(red: dict) -> str:
    """Oznaka isplate kojoj redak pripada.

    Izvoz nema oznaku isplate, a redak je pozicija, pa se isplate razlikuju po
    poljima koja ih zajedno određuju. Služi za brojanje isplata, da broj ne
    naraste na broj pozicija.
    """
    return "|".join([
        (red.get("Datum") or "")[:10],
        (red.get("OIB") or "").strip(),
        (red.get("Broj računa") or "").strip(),
        (red.get("Poziv na broj") or "").strip(),
        (red.get("Datum računa") or "")[:10],
    ])


def dostupan() -> bool:
    """Postoji li dnevni zapis s barem jednim potvrđenim danom."""
    return POTVRDA.exists() and bool(potvrde().get("dani"))


def potvrde() -> dict:
    if not POTVRDA.exists():
        return {"dani": {}}
    return json.loads(POTVRDA.read_text(encoding="utf-8"))


def datoteke() -> list[Path]:
    """Sve dnevne datoteke, poredane po datumu."""
    return sorted(p for p in DANI.rglob("*.csv.gz") if DATOTEKA.search(p.name))


def _dopuna_dana(put: Path) -> dict | None:
    """Ono što je dohvat pokupio iz JSON popisa uz taj dan, ili None ako nije.

    Sadrži brojeve ugovora (kojih izvoz nema) i, za ključeve iza kojih stoji
    više od jedne isplate, koliko ih je — izvoz ih po ključu ne razlikuje.
    """
    uz = put.with_name(put.name.replace(".csv.gz", ".ugovori.json.gz"))
    if not uz.exists():
        return None
    with gzip.open(uz, "rt", encoding="utf-8") as f:
        d = json.load(f)
    if "ugovori" in d:
        return d
    # Prvi prolaz je spremao samo ugovore, bez broja isplata.
    return {"ugovori": d, "isplata_po_kljucu": {}}


_stari_ugovori: dict[str, str] | None = None


def _ugovori_iz_starog() -> dict[str, str]:
    """Zamjena za dane koje dohvat još nije dopunio: stari predmemorij.

    Ključ se gradi kao u kljuc_isplate. Stari zapis fizičkim osobama ostavlja
    prazan OIB, a izvoz na istom mjestu piše "GDPR", pa se prazno preslikava.
    """
    global _stari_ugovori
    if _stari_ugovori is not None:
        return _stari_ugovori
    _stari_ugovori = {}
    if not STARI.exists():
        return _stari_ugovori
    with STARI.open(encoding="utf-8") as f:
        for linija in f:
            if '"brojUgovora": ""' in linija:
                continue
            try:
                r = json.loads(linija)
            except ValueError:
                continue
            ugovor = (r.get("brojUgovora") or "").strip()
            if not ugovor:
                continue
            _stari_ugovori["|".join([
                (r.get("datum") or "")[:10],
                (r.get("oib") or "").strip() or "GDPR",
                (r.get("brojRacuna") or "").strip(),
                (r.get("pozivNaBroj") or "").strip(),
                (r.get("datumRacuna") or "")[:10],
            ])] = ugovor
    return _stari_ugovori


def redci(dopuni_ugovore: bool = True) -> Iterator[dict]:
    """Svi redci svih dana, s dodanim "Broj ugovora" i jedinstvenim "_uuid".

    Svaki redak nosi dvije oznake:

    * `_uuid` — oznaka **isplate** kojoj redak pripada, da se isplate mogu
      prebrojati (redaka je više nego isplata, jer je redak pozicija).
    * `_redak` — jedinstvena oznaka **retka**, po kojoj deduplikacija nizvodno
      ništa ne odbacuje. Dnevni je zapis provjeren prema iznosu koji API
      prijavljuje, pa bi izbacivanje redaka razišlo objavljeni zbroj s potvrdom.
    """
    for put in datoteke():
        dan = put.name[:10]
        ugovori: dict[str, str] = {}
        koliko: dict[str, int] = {}
        if dopuni_ugovore:
            # Stari predmemorij zna ugovore za isplate koje je zatekao, novi
            # JSON popis za one koje je zatekao on, a nijedan ih nema sve.
            # Spoj je potpuniji od oba; gdje se preklapaju, noviji ima zadnju
            # riječ, jer stari zapis može držati i povučene isplate.
            ugovori = dict(_ugovori_iz_starog())
            dopuna = _dopuna_dana(put)
            if dopuna is not None:
                ugovori.update(dopuna["ugovori"])
                koliko = dopuna.get("isplata_po_kljucu") or {}
        vidjeno: dict[str, int] = {}
        with gzip.open(put, "rt", encoding="utf-8", newline="") as f:
            for i, red in enumerate(csv.DictReader(f, delimiter=";", quotechar='"')):
                k = kljuc_isplate(red)
                n = koliko.get(k, 1)
                if n > 1:
                    # Iza ovog ključa stoji više isplata; redci se raspoređuju
                    # po njima da ih prebrojavanje nizvodno sve vidi.
                    j = vidjeno.get(k, 0)
                    vidjeno[k] = j + 1
                    red["_uuid"] = f"{k}#{j % n}"
                else:
                    red["_uuid"] = k
                red["_redak"] = f"{dan}#{i}"
                red["_izvor"] = put.name
                red["Broj ugovora"] = ugovori.get(k, "")
                yield red


def opis() -> list[dict]:
    """Popis izvora za meta.json — po mjesecu, da ne bude tisuću redaka."""
    po_mjesecu: dict[str, dict] = {}
    p = potvrde().get("dani", {})
    for dan, z in sorted(p.items()):
        m = dan[:7]
        s = po_mjesecu.setdefault(m, {"datoteka": f"dani/{m}", "dana": 0,
                                      "redaka": 0, "potvrdjeno": 0})
        s["dana"] += 1
        s["redaka"] += z.get("redaka", 0)
        s["potvrdjeno"] += 1 if z.get("potvrdjen") else 0
    return list(po_mjesecu.values())


def sinkronizacija() -> str:
    """Kad je Grad zadnji put sinkronizirao izvor, po njegovoj vlastitoj oznaci.

    Dohvat uz svaki dan zapiše što `/itransparentnost/sync-info` javlja, pa je
    najsvježija od tih oznaka ujedno i najbliže što imamo stvarnoj svježini
    podataka — za razliku od vremena kad smo mi gradili stranicu.
    """
    oznake = [z.get("sinkronizacija") or "" for z in potvrde().get("dani", {}).values()]
    return max((o for o in oznake if o), default="")


def nepotvrdjeni() -> list[str]:
    return sorted(d for d, z in potvrde().get("dani", {}).items()
                  if not z.get("potvrdjen"))
