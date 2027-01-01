#!/usr/bin/env python3
"""Dohvat isplata dan po dan, sa samoprovjerom prema iznosu koji API prijavljuje.

Zašto ovako, a ne listanjem po offsetu:

* Nefiltrirani popis nema stabilan poredak — ista stranica s drugim limitom
  vraća druge zapise, pa duboko straničenje tiho preskače isplate.
* Filtrirani upit staje na offsetu 1000, pa se prometniji dan ne može prelistati.
* Popis stavki i `Sum` za isti filtar znaju se razilaziti (24. 12. 2026.:
  `Sum` 16.835.494,92 €, stavke 3.462.705,84 €).

Pouzdan jest `Sum` za bilo koju kombinaciju filtara, i izvoz `format=csv`, koji
jednim zahtjevom vrati do ~1000 isplata sa svim poljima — uključujući programsku
klasifikaciju, izvor financiranja, datum računa i datum dospijeća, kojih u
običnom popisu nema.

Postupak je zato: za svaki dan dohvati CSV, zbroji ga i usporedi sa `Sum`. Ako
se poklopi, dan je **dokazano** potpun. Ako ne, raspon iznosa se prepolovi i
svaki se komad provjerava zasebno, sve dok se svi ne poklope.

Dan se sprema cijel i piše iznova, pa se ispravci i povučene isplate iz izvora
prenose — za razliku od starog predmemorija, koji je samo dopisivao.

Sirovi CSV se čuva doslovno, bez pretvorbe. Grad je u studenome 2025. ugovorio
novi sustav riznice, pa se oblik odgovora može promijeniti; sirov zapis
preživljava takvu promjenu, izvedeni oblik ne bi.

    .venv/bin/python scripts/dohvat.py --zadnjih 30
    .venv/bin/python scripts/dohvat.py --od 2026-12-01 --do 2026-12-23
    .venv/bin/python scripts/dohvat.py --sve              # cijela povijest
    .venv/bin/python scripts/dohvat.py --zadnjih 7 --iznova
"""
from __future__ import annotations

import argparse
import csv
import datetime
import gzip
import io
import json
import http.client
import os
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DANI = ROOT / "Data za prototip" / "api" / "dani"
POTVRDA = DANI / "potvrda.json"

POSLUZITELJ = "api.otvorenigrad.hr"
PUTANJA = "/itransparentnost/isplate"
# Poslužitelj traži točno ovakvo pisanje zaglavlja — urllib bi ga pretvorio u
# "Lc-Tenant" i vratio "Stage is not defined", pa ide preko http.client.
TENANT_ZAGLAVLJE = "LC-Tenant"
TENANT = "grad-zagreb"
KORISNIK = "Transparentnost+/1.0 (otvoreni podaci Grada Zagreba)"

# Kad je zadan RELEJ, zahtjevi idu kroz Cloudflare Worker u Europi umjesto
# izravno (vidi relej/). Izvor odbija sjevernoameričke adrese s HTTP 403, pa
# GitHub Actions bez releja ne prolazi. Prazno = izravno, kao i dosad.
RELEJ = os.environ.get("RELEJ", "").strip()
RELEJ_KLJUC = os.environ.get("RELEJ_KLJUC", "").strip()

PRVI_DAN = datetime.date(2024, 1, 1)   # Naputak NN 59/2023, prva objava za 1/2024
PAUZA = 0.8            # sekundi između zahtjeva; kraće vodi na HTTP 403 po IP-u
POKUSAJA = 3
CEKANJA_NA_403 = (60, 180, 420)
TOLERANCIJA = 0.01     # zbrajamo novčane iznose, pa je jedan cent dovoljan
NAJVECA_DUBINA = 26   # dovoljno da se raspon prepolovi do centa; krupan manjak to zna tražiti
# Raspon mora obuhvatiti i storna, koja su negativna.
DONJA_GRANICA = -10_000_000.0
GORNJA_GRANICA = 100_000_000.0

STUPAC_IZNOSA = "Iznos na poziciji"
# Broj ugovora postoji samo u JSON popisu, ne i u CSV izvozu, pa se dohvaća
# zasebno. Popis je nepouzdan za potpunost (zna vratiti prazno uz Sum različit
# od nule), ali za dopunu je dovoljan: zapis koji izostane ostaje bez ugovora,
# a nijedan iznos se zbog toga ne gubi.
UGOVORI_LIMIT = 250          # iznad 250 se popis uz filtre raspada
UGOVORI_OFFSETI = (0, 250, 500, 750, 1000)   # dalje od 1000 poslužitelj ne ide
# JSON popis služi samo za dopunu — broj ugovora i stvaran broj isplata. Iznosi
# se ne oslanjaju na njega, pa se u njega ne ulaže puno zahtjeva: plitko se
# dijeli i uzme što se dobije. Ono što izostane izgubi samo broj ugovora.
UGOVORI_DUBINA = 4
# Isplata nema oznaku u izvozu, pa se prepoznaje po ovim poljima zajedno.
# Služi samo za izvještavanje: za odluku o potpunosti nije pouzdan, jer više
# isplata zna dijeliti isti broj računa pa brojka ispadne manja od stvarne.
# (12. 4. 2024. ima 1000 isplata, a po ovom ključu ih se izbroji 863.)
KLJUC_ISPLATE = ("Datum", "OIB", "Broj računa", "Poziv na broj", "Datum računa")

# Zbroj pozicija ne mora odgovarati `Sum`-u ni kad je dohvat potpun, jer `Sum`
# zbraja iznose isplata. Takav nesklad izvora je sitan — mjeren u eurima. Odrez
# na 1000 isplata guta cijele isplate, pa je manjak reda veličine tisuća naviše.
# Iznad ovog praga se zato nikad ne odustaje, nego se raspon dijeli dalje.
PRAG_ODSTUPANJA = 1000.0
# Sitan se manjak ne lovi do kraja: izolirati jedan iznos iz raspona od sto
# milijuna traži tridesetak razina, a ne vrijedi toliko zahtjeva.
DUBINA_ZA_SITNO = 6

ceka = {"puta": 0}


class Odbijeno(SystemExit):
    """Poslužitelj uporno odbija zahtjeve."""


def _odrediste(prihvat: str) -> tuple[str, dict]:
    """Poslužitelj i zaglavlja — izravno ili kroz relej. Tenant kroz relej ne
    ide jer ga relej sam postavlja."""
    zaglavlja = {"Accept": prihvat, "User-Agent": KORISNIK}
    if RELEJ:
        zaglavlja["X-Relej-Kljuc"] = RELEJ_KLJUC
        return RELEJ, zaglavlja
    zaglavlja[TENANT_ZAGLAVLJE] = TENANT
    return POSLUZITELJ, zaglavlja


def _zovi(parametri: dict, prihvat: str) -> tuple[int, bytes]:
    """Jedan zahtjev na API, uz ponavljanje i čekanje na ograničenje po IP-u."""
    upit = urllib.parse.urlencode(parametri)
    domacin, zaglavlja = _odrediste(prihvat)
    zadnja: Exception | None = None
    for pokusaj in range(POKUSAJA):
        veza = http.client.HTTPSConnection(domacin, timeout=120)
        try:
            veza.request("GET", f"{PUTANJA}?{upit}", headers=zaglavlja)
            odg = veza.getresponse()
            tijelo = odg.read()
            if odg.status == 403:
                if ceka["puta"] >= len(CEKANJA_NA_403):
                    raise Odbijeno(
                        "Poslužitelj i dalje vraća HTTP 403 nakon čekanja. "
                        "Potvrđeni dani su sačuvani; pokušaj za koji sat."
                    )
                cekaj = CEKANJA_NA_403[ceka["puta"]]
                ceka["puta"] += 1
                print(f"      ograničenje po IP-u, čekam {cekaj}s", file=sys.stderr)
                time.sleep(cekaj)
                continue
            if odg.status == 204:          # prazan rezultat, nije greška
                return 204, b""
            if odg.status != 200:
                raise RuntimeError(f"HTTP {odg.status}")
            return 200, tijelo
        except Odbijeno:
            raise
        except Exception as greska:
            zadnja = greska
            time.sleep(2 ** pokusaj)
        finally:
            veza.close()
            time.sleep(PAUZA)
    raise RuntimeError(f"zahtjev nije uspio nakon {POKUSAJA} pokušaja: {zadnja}")


def filtri_za(dan: datetime.date, lo: float | None, hi: float | None) -> str:
    """Filtar za jedan dan; gornja granica datuma je isključiva, pa ide sutra."""
    f: dict = {
        "datum": {
            "values": [dan.isoformat(), (dan + datetime.timedelta(days=1)).isoformat()],
            "op": "BETWEEN",
        }
    }
    if lo is not None:
        f["iznos"] = {"values": [round(lo, 2), round(hi, 2)], "op": "BETWEEN"}
    return json.dumps(f, separators=(",", ":"))


def ocekivani_zbroj(dan: datetime.date, lo: float | None, hi: float | None) -> float:
    """Iznos koji API sam prijavljuje za taj filtar — naša kontrolna suma."""
    _, tijelo = _zovi(
        {"filters": filtri_za(dan, lo, hi), "page": '{"limit":1,"offset":0}'},
        "application/json",
    )
    return float(json.loads(tijelo or b"{}").get("Sum") or 0)


def csv_redci(dan: datetime.date, lo: float | None, hi: float | None
              ) -> tuple[list[str], list[list[str]]]:
    """Redci izvoza za taj filtar, kao zaglavlje i popis redaka."""
    status, tijelo = _zovi(
        {"format": "csv", "lang": "hr", "filters": filtri_za(dan, lo, hi)}, "*/*"
    )
    if status == 204 or not tijelo.strip():
        return [], []
    citac = csv.reader(io.StringIO(tijelo.decode("utf-8-sig")),
                       delimiter=";", quotechar='"')
    redci = list(citac)
    if not redci:
        return [], []
    return redci[0], redci[1:]


def zbroji(zaglavlje: list[str], redci: list[list[str]]) -> float:
    """Zbroj iznosa u redcima; nepoznato zaglavlje daje 0 i time pokreće dijeljenje."""
    if STUPAC_IZNOSA not in zaglavlje:
        return 0.0
    i = zaglavlje.index(STUPAC_IZNOSA)
    ukupno = 0.0
    for r in redci:
        if i < len(r) and r[i].strip():
            try:
                ukupno += float(r[i])
            except ValueError:
                pass
    return round(ukupno, 2)


def broj_isplata(zaglavlje: list[str], redci: list[list[str]]) -> int:
    """Koliko je različitih isplata u redcima.

    Redak izvoza je pozicija, ne isplata, pa se isplate broje po poljima koja ih
    zajedno razlikuju. Služi za prepoznavanje odreza na 1000 isplata, jer zbroj
    za to nije pouzdan — vidi dohvati_raspon.
    """
    stupci = [zaglavlje.index(k) for k in KLJUC_ISPLATE if k in zaglavlje]
    if not stupci:
        return len(redci)
    return len({tuple(r[i] if i < len(r) else "" for i in stupci) for r in redci})


def tocka_dijeljenja(zaglavlje: list[str], redci: list[list[str]],
                     lo: float, hi: float) -> float:
    """Gdje prepoloviti raspon.

    Iznosi su jako neravnomjerni — mnogo sitnih, malo krupnih — pa aritmetička
    sredina raspona dijeli loše. Uzima se medijan onoga što je stvarno stiglo,
    jer bolje prati razdiobu; ako ga nema ili ispadne izvan raspona, pada se
    natrag na sredinu.
    """
    sredina = round((lo + hi) / 2, 2)
    if STUPAC_IZNOSA not in zaglavlje or not redci:
        return sredina
    i = zaglavlje.index(STUPAC_IZNOSA)
    iznosi = []
    for r in redci:
        if i < len(r) and r[i].strip():
            try:
                iznosi.append(float(r[i]))
            except ValueError:
                pass
    if not iznosi:
        return sredina
    iznosi.sort()
    medijan = round(iznosi[len(iznosi) // 2], 2)
    if lo + 0.01 <= medijan < hi:
        return medijan
    return sredina


def dohvati_raspon(dan: datetime.date, lo: float, hi: float, dubina: int,
                   izvjesce: dict) -> tuple[list[str], list[list[str]]]:
    """Dohvati raspon iznosa jednog dana; podijeli ga ako se zbroj ne poklopi."""
    ocekivano = ocekivani_zbroj(dan, lo, hi)
    zaglavlje, redci = csv_redci(dan, lo, hi)
    izvjesce["zahtjeva"] += 2
    dobiveno = zbroji(zaglavlje, redci)
    razlika = round(ocekivano - dobiveno, 2)

    # Najjači dokaz: zbroj se poklapa s onim što API sam prijavljuje.
    if abs(razlika) <= TOLERANCIJA:
        return zaglavlje, redci

    # Višak nikad nije odrez: odrez isplate samo oduzima, pa zbroj ne može
    # premašiti `Sum`. Negativna razlika je dakle uvijek nesklad izvora i nema
    # smisla dijeliti raspon tražeći je — to je 6 dana u povijesti stajalo
    # 72 zahtjeva svaki, bez ikakvog pomaka.
    if razlika < -TOLERANCIJA:
        izvjesce["odstupanja"].append({
            "od": round(lo, 2), "do": round(hi, 2), "razlika": razlika,
            "isplata": broj_isplata(zaglavlje, redci),
        })
        return zaglavlje, redci

    # Sitan manjak je nesklad izvora (pozicije ne daju iznos isplate); krupan je
    # odrez na 1000 isplata. Prema tome se odlučuje koliko se duboko traži.
    sitno = razlika <= PRAG_ODSTUPANJA
    najdublje = DUBINA_ZA_SITNO if sitno else NAJVECA_DUBINA

    if dubina >= najdublje or hi - lo < 0.02:
        zapis = {"od": round(lo, 2), "do": round(hi, 2),
                 "razlika" if sitno else "manjak": razlika,
                 "isplata": broj_isplata(zaglavlje, redci)}
        izvjesce["odstupanja" if sitno else "nepotpuno"].append(zapis)
        return zaglavlje, redci

    sredina = tocka_dijeljenja(zaglavlje, redci, lo, hi)
    lijevo_z, lijevo = dohvati_raspon(dan, lo, sredina, dubina + 1, izvjesce)
    # BETWEEN je uključiv s obje strane, pa desni raspon kreće cent više.
    desno_z, desno = dohvati_raspon(dan, round(sredina + 0.01, 2), hi,
                                    dubina + 1, izvjesce)
    return (lijevo_z or desno_z), (lijevo + desno)


def dohvati_dan(dan: datetime.date, s_ugovorima: bool = True) -> dict:
    """Dohvati i potvrdi jedan dan. Vrati zapis za popis potvrda."""
    izvjesce: dict = {"zahtjeva": 0, "nepotpuno": [], "odstupanja": [],
                      "ugovori_nepotpuno": []}
    ukupno = ocekivani_zbroj(dan, None, None)
    izvjesce["zahtjeva"] += 1

    if abs(ukupno) < TOLERANCIJA:
        # Neradni dan: provjeri da izvoz doista nema redaka, pa upiši prazan dan.
        zaglavlje, redci = csv_redci(dan, None, None)
        izvjesce["zahtjeva"] += 1
        if not redci:
            spremi_dan(dan, zaglavlje, [])
            spremi_ugovore(dan, {"ugovori": {}, "isplata_po_kljucu": {}, "isplata": 0})
            return {"zbroj": 0.0, "ocekivano": 0.0, "redaka": 0, "isplata": 0,
                    "ugovora": 0, "potvrdjen": True,
                    "zahtjeva": izvjesce["zahtjeva"]}

    zaglavlje, redci = dohvati_raspon(dan, DONJA_GRANICA, GORNJA_GRANICA, 0, izvjesce)
    dobiveno = zbroji(zaglavlje, redci)
    # Dan je potvrđen kad nijedan raspon nije ostao odrezan i kad ukupna razlika
    # prema `Sum`-u ostane u granicama nesklada izvora. Drugi uvjet je zaštita:
    # bez njega je 12. 4. 2024. prošao kao potvrđen uz manjak od 9,17 milijuna.
    potvrdjen = (not izvjesce["nepotpuno"]
                 and (ukupno - dobiveno) <= PRAG_ODSTUPANJA)

    if zaglavlje:
        spremi_dan(dan, zaglavlje, redci)

    ugovora = None
    if s_ugovorima:
        mapa = dohvati_ugovore(dan, izvjesce)
        spremi_ugovore(dan, mapa)
        ugovora = len(mapa["ugovori"])

    zapis = {
        "zbroj": round(dobiveno, 2),
        "ocekivano": round(ukupno, 2),
        "redaka": len(redci),
        "isplata": broj_isplata(zaglavlje, redci),
        "ugovora": ugovora,
        "potvrdjen": potvrdjen,
        "zahtjeva": izvjesce["zahtjeva"],
    }
    if izvjesce["odstupanja"]:
        zapis["odstupanje"] = round(
            sum(o["razlika"] for o in izvjesce["odstupanja"]), 2)
        zapis["odstupanja"] = izvjesce["odstupanja"][:20]
    if not potvrdjen:
        zapis["manjak"] = round(sum(r["manjak"] for r in izvjesce["nepotpuno"]), 2)
        zapis["rupe"] = izvjesce["nepotpuno"][:20]
    return zapis


def kljuc_isplate_json(r: dict) -> str:
    """Oznaka isplate iz JSON zapisa, u obliku u kojem je gradi i izvor.py.

    Fizičkim osobama JSON ostavlja prazan OIB, a izvoz na istom mjestu piše
    "GDPR", pa se prazno preslikava u "GDPR" da se ključevi poklope.
    """
    return "|".join([
        (r.get("datum") or "")[:10],
        (r.get("oib") or "").strip() or "GDPR",
        (r.get("brojRacuna") or "").strip(),
        (r.get("pozivNaBroj") or "").strip(),
        (r.get("datumRacuna") or "")[:10],
    ])


def json_isplate(dan: datetime.date, lo: float | None, hi: float | None,
                 izvjesce: dict) -> tuple[dict, float]:
    """Isplate iz JSON popisa za taj filtar i iznos koji API javlja za njega."""
    nadeno: dict[str, dict] = {}
    ocekivano = 0.0
    for offset in UGOVORI_OFFSETI:
        stranica = json.dumps({"limit": UGOVORI_LIMIT, "offset": offset},
                              separators=(",", ":"))
        _, tijelo = _zovi(
            {"filters": filtri_za(dan, lo, hi), "page": stranica}, "application/json")
        izvjesce["zahtjeva"] += 1
        odgovor = (json.loads(tijelo or b"{}") if tijelo else {})
        if offset == 0:
            ocekivano = float(odgovor.get("Sum") or 0)
        stavke = odgovor.get("Items") or []
        for s in stavke:
            oznaka = s.get("isplateUuid")
            if oznaka:
                nadeno[oznaka] = s
        # Poslužitelj vraća jednu stavku više od traženog; kraća stranica je
        # zadnja, pa nema smisla tražiti sljedeću.
        if len(stavke) <= UGOVORI_LIMIT:
            break
    return nadeno, ocekivano


def ugovori_raspon(dan: datetime.date, lo: float, hi: float, dubina: int,
                   izvjesce: dict) -> dict:
    """Isplate iz JSON popisa za raspon iznosa; dijeli dok se zbroj ne složi.

    Popis zna biti odrezan i kad stranicanje uredno dođe do kraja, i to znatno
    ispod tisuću isplata — 15. 12. 2026. vrati 581 od 826. Zato se potpunost ne
    mjeri brojem stavki nego zbrojem: i `Sum` i `iznos` su na razini isplate,
    pa se moraju poklopiti kad popis nije krnj. To je čvršća provjera nego kod
    izvoza, gdje su redci pozicije pa se zbrojevi ne moraju složiti.
    """
    nadeno, ocekivano = json_isplate(dan, lo, hi, izvjesce)

    # Popis zna vratiti nula stavki uz iznos koji nije nula — 15. 11. 2026.
    # javlja 540,92 € i nijednu isplatu. To nije odrez nego odbijanje, i
    # dijeljenje raspona tu ne pomaže: prije ove provjere je takav dan s pet
    # isplata trošio 132 zahtjeva i opet ostao prazan.
    if not nadeno:
        if abs(ocekivano) > TOLERANCIJA:
            izvjesce["ugovori_nepotpuno"].append(
                {"od": round(lo, 2), "do": round(hi, 2), "prazno": ocekivano})
        return nadeno

    dobiveno = round(sum(float(s.get("iznos") or 0) for s in nadeno.values()), 2)
    if abs(round(ocekivano - dobiveno, 2)) <= TOLERANCIJA:
        return nadeno

    if dubina >= UGOVORI_DUBINA or hi - lo < 0.02:
        izvjesce["ugovori_nepotpuno"].append({
            "od": round(lo, 2), "do": round(hi, 2),
            "manjak": round(ocekivano - dobiveno, 2),
        })
        return nadeno

    iznosi = sorted(float(s.get("iznos") or 0) for s in nadeno.values())
    sredina = round(iznosi[len(iznosi) // 2], 2)
    if not lo < sredina < hi:
        sredina = round((lo + hi) / 2, 2)
    spojeno = {**ugovori_raspon(dan, lo, sredina, dubina + 1, izvjesce),
               **ugovori_raspon(dan, round(sredina + 0.01, 2), hi, dubina + 1, izvjesce)}
    # Dijeljenje koje ne donese nijednu novu isplatu nema smisla ponavljati.
    return spojeno if len(spojeno) > len(nadeno) else nadeno


def dohvati_ugovore(dan: datetime.date, izvjesce: dict) -> dict:
    """Ono što JSON popis zna, a izvoz ne: broj ugovora i koliko je isplata.

    Izvoz nema oznaku isplate, pa se isplate u njemu prepoznaju po složenom
    ključu, a taj ključ zna spojiti dvije isplate u jednu (isti broj računa).
    JSON ima pravu oznaku, pa se uz ugovore pamti i koliko isplata stoji iza
    svakog ključa — bez toga bi prikazani broj isplata bio oko 7 % premali.
    """
    nadeno = ugovori_raspon(dan, DONJA_GRANICA, GORNJA_GRANICA, 0, izvjesce)
    ugovori: dict[str, str] = {}
    koliko: dict[str, int] = {}
    for s in nadeno.values():
        k = kljuc_isplate_json(s)
        koliko[k] = koliko.get(k, 0) + 1
        ugovor = (s.get("brojUgovora") or "").strip()
        if ugovor:
            ugovori[k] = ugovor
    return {
        "ugovori": ugovori,
        # Pamte se samo ključevi iza kojih stoji više od jedne isplate.
        "isplata_po_kljucu": {k: n for k, n in koliko.items() if n > 1},
        "isplata": len(nadeno),
    }


def putanja_ugovora(dan: datetime.date) -> Path:
    return DANI / f"{dan:%Y-%m}" / f"{dan:%Y-%m-%d}.ugovori.json.gz"


def spremi_ugovore(dan: datetime.date, mapa: dict) -> None:
    put = putanja_ugovora(dan)
    put.parent.mkdir(parents=True, exist_ok=True)
    privremeno = put.with_suffix(f".{os.getpid()}.tmp")
    with gzip.open(privremeno, "wt", encoding="utf-8") as f:
        json.dump(mapa, f, ensure_ascii=False, sort_keys=True)
    privremeno.replace(put)


def putanja_dana(dan: datetime.date) -> Path:
    return DANI / f"{dan:%Y-%m}" / f"{dan:%Y-%m-%d}.csv.gz"


def spremi_dan(dan: datetime.date, zaglavlje: list[str],
               redci: list[list[str]]) -> None:
    """Zapiši dan cijel, pišući preko starog — tako ispravci dolaze do nas."""
    put = putanja_dana(dan)
    put.parent.mkdir(parents=True, exist_ok=True)
    spremnik = io.StringIO()
    pisac = csv.writer(spremnik, delimiter=";", quotechar='"',
                       quoting=csv.QUOTE_ALL, lineterminator="\n")
    if zaglavlje:
        pisac.writerow(zaglavlje)
    pisac.writerows(redci)
    # Privremeno ime nosi PID, da se dva usporedna dohvata ne gaze.
    privremeno = put.with_suffix(f".{os.getpid()}.tmp")
    with gzip.open(privremeno, "wt", encoding="utf-8", newline="") as f:
        f.write(spremnik.getvalue())
    privremeno.replace(put)


def ucitaj_potvrde() -> dict:
    if POTVRDA.exists():
        return json.loads(POTVRDA.read_text(encoding="utf-8"))
    return {"sinkronizacija": None, "dani": {}}


def spremi_potvrde(potvrde: dict) -> None:
    POTVRDA.parent.mkdir(parents=True, exist_ok=True)
    privremeno = POTVRDA.with_suffix(f".{os.getpid()}.tmp")
    privremeno.write_text(
        json.dumps(potvrde, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
    )
    privremeno.replace(POTVRDA)


def sinkronizacija() -> str | None:
    """Vrijeme zadnje sinkronizacije na izvoru — jedan jeftin zahtjev."""
    domacin, zaglavlja = _odrediste("application/json")
    veza = http.client.HTTPSConnection(domacin, timeout=30)
    try:
        veza.request("GET", "/itransparentnost/sync-info", headers=zaglavlja)
        odg = veza.getresponse()
        tijelo = odg.read().decode("utf-8", "replace").strip()
        return json.loads(tijelo) if odg.status == 200 else None
    except Exception:
        return None
    finally:
        veza.close()


def hrv(broj: float, decimala: int = 2) -> str:
    s = f"{broj:,.{decimala}f}"
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def main() -> None:
    p = argparse.ArgumentParser(
        description="Dohvat isplata dan po dan, sa samoprovjerom prema API-ju.")
    p.add_argument("--od", help="početni datum (YYYY-MM-DD)")
    p.add_argument("--do", help="završni datum (YYYY-MM-DD)")
    p.add_argument("--zadnjih", type=int, help="broj dana unatrag od danas")
    p.add_argument("--sve", action="store_true",
                   help=f"cijela povijest od {PRVI_DAN}")
    p.add_argument("--iznova", action="store_true",
                   help="dohvati i dane koji su već potvrđeni")
    p.add_argument("--bez-ugovora", action="store_true", dest="bez_ugovora",
                   help="preskoči dopunu brojeva ugovora iz JSON popisa")
    p.add_argument("--popravi", action="store_true",
                   help="ponovno dohvati samo dane koji nisu potvrđeni ili im "
                        "manjak prelazi prag nesklada")
    args = p.parse_args()

    danas = datetime.date.today()
    za_popravak: set[str] | None = None
    if args.popravi:
        p_dani = ucitaj_potvrde().get("dani", {})
        za_popravak = {
            d for d, z in p_dani.items()
            if not z.get("potvrdjen")
            or (z.get("ocekivano", 0) - z.get("zbroj", 0)) > PRAG_ODSTUPANJA
        }
        if not za_popravak:
            print("Nema dana za popravak — svi su potvrđeni.")
            return
        prvi = datetime.date.fromisoformat(min(za_popravak))
        zadnji = datetime.date.fromisoformat(max(za_popravak))
        print(f"Za popravak: {len(za_popravak)} dana.")
    elif args.sve:
        prvi, zadnji = PRVI_DAN, danas
    elif args.zadnjih:
        prvi, zadnji = danas - datetime.timedelta(days=args.zadnjih - 1), danas
    elif args.od:
        prvi = datetime.date.fromisoformat(args.od)
        zadnji = datetime.date.fromisoformat(args.do) if args.do else danas
    else:
        p.error("zadaj --zadnjih, --od, --sve ili --popravi")
    if prvi < PRVI_DAN:
        prvi = PRVI_DAN

    potvrde = ucitaj_potvrde()
    sinkro = sinkronizacija()
    if sinkro:
        print(f"Izvor zadnji put sinkroniziran: {sinkro}")
        if potvrde.get("sinkronizacija") == sinkro and not args.iznova:
            print("Od zadnjeg dohvata izvor se nije mijenjao.")
    print(f"Raspon: {prvi} … {zadnji}\n")

    zahtjeva = 0
    potvrdjenih = 0
    nepotvrdjenih: list[str] = []
    odstupanja: list[str] = []
    preskocenih = 0
    dopunjenih = 0
    pocetak = time.time()

    dan = prvi
    try:
        while dan <= zadnji:
            kljuc = dan.isoformat()
            if za_popravak is not None and kljuc not in za_popravak:
                dan += datetime.timedelta(days=1)
                continue
            staro = potvrde["dani"].get(kljuc)
            vec_potvrdjen = (bool(staro and staro.get("potvrdjen"))
                             and not args.iznova and za_popravak is None)
            # Dan može biti potvrđen od prije, a bez ugovora — tada se dopuni
            # samo njih, bez ponovnog dohvata izvoza.
            treba_ugovore = (not args.bez_ugovora
                             and not putanja_ugovora(dan).exists())

            if vec_potvrdjen and not treba_ugovore:
                preskocenih += 1
                dan += datetime.timedelta(days=1)
                continue

            if vec_potvrdjen:
                dopuna: dict = {"zahtjeva": 0, "ugovori_nepotpuno": []}
                mapa = dohvati_ugovore(dan, dopuna)
                spremi_ugovore(dan, mapa)
                staro["ugovora"] = len(mapa["ugovori"])
                staro["isplata_json"] = mapa["isplata"]
                potvrde["dani"][kljuc] = staro
                zahtjeva += dopuna["zahtjeva"]
                dopunjenih += 1
                print(f"  ++ {kljuc}  {mapa['isplata']:>4} isplata, "
                      f"{len(mapa['ugovori']):>4} ugovora  "
                      f"({dopuna['zahtjeva']} zahtj.)", flush=True)
                spremi_potvrde(potvrde)
                dan += datetime.timedelta(days=1)
                continue

            zapis = dohvati_dan(dan, s_ugovorima=not args.bez_ugovora)
            zapis["dohvat"] = datetime.datetime.now(
                datetime.timezone.utc).isoformat(timespec="seconds")
            zapis["sinkronizacija"] = sinkro
            potvrde["dani"][kljuc] = zapis
            zahtjeva += zapis["zahtjeva"]

            oznaka = "OK " if zapis["potvrdjen"] else "!! "
            red = (f"  {oznaka}{kljuc}  {zapis['isplata']:>4} isplata  "
                   f"{zapis['redaka']:>5} redaka  {hrv(zapis['zbroj']):>18} €  "
                   f"{zapis.get('ugovora') or 0:>4} ugov.  "
                   f"({zapis['zahtjeva']} zahtj.)")
            if zapis.get("odstupanje"):
                red += f"  nesklad izvora {hrv(zapis['odstupanje'])} €"
                odstupanja.append(kljuc)
            if not zapis["potvrdjen"]:
                red += f"  MANJAK {hrv(zapis['manjak'])} €"
                nepotvrdjenih.append(kljuc)
            else:
                potvrdjenih += 1
            print(red, flush=True)

            # Popis potvrda se piše nakon svakog dana, da prekid ništa ne izgubi.
            spremi_potvrde(potvrde)
            dan += datetime.timedelta(days=1)
    except (KeyboardInterrupt, Odbijeno) as kraj:
        potvrde["sinkronizacija"] = None
        spremi_potvrde(potvrde)
        print(f"\nPrekinuto: {kraj or 'na zahtjev korisnika'}", file=sys.stderr)
        print(f"Dovde potvrđeno: {potvrdjenih} dana.", file=sys.stderr)
        raise SystemExit(1)

    if not nepotvrdjenih and sinkro:
        potvrde["sinkronizacija"] = sinkro
    spremi_potvrde(potvrde)

    trajanje = time.time() - pocetak
    print(f"\nPotvrđeno: {potvrdjenih} dana"
          + (f", dopunjeno ugovorima: {dopunjenih}" if dopunjenih else "")
          + (f", preskočeno već potvrđenih: {preskocenih}" if preskocenih else ""))
    print(f"Zahtjeva: {zahtjeva}, trajanje: {trajanje/60:.1f} min")
    if odstupanja:
        ukupno_odstupanje = sum(potvrde["dani"][k].get("odstupanje", 0)
                                for k in odstupanja)
        print(f"\nNesklad u izvoru na {len(odstupanja)} dana, "
              f"ukupno {hrv(ukupno_odstupanje)} €.")
        print("Zbroj pozicija ne odgovara iznosu isplate — to je greška izvora, "
              "ne rupa u dohvatu. Za izvješće Gradu.")
    if nepotvrdjenih:
        print(f"\nNIJE POTVRĐENO {len(nepotvrdjenih)} dana:")
        for k in nepotvrdjenih[:20]:
            z = potvrde["dani"][k]
            print(f"  {k}  manjak {hrv(z['manjak'])} €  "
                  f"({z['redaka']} redaka od očekivanih {hrv(z['ocekivano'])} €)")
        if len(nepotvrdjenih) > 20:
            print(f"  …i još {len(nepotvrdjenih) - 20}")
        raise SystemExit(2)


if __name__ == "__main__":
    main()
