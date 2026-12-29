#!/usr/bin/env python3
"""Dijeli isplate po mjesecima da se mogu pregledavati pojedinačno.

Redak je proračunska pozicija, ne isplata — isto kao u svim zbrojevima, pa se
filtrirani zbroj uvijek poklapa s brojkama na ostalim prikazima. Jedna isplata
razdijeljena na dvije namjene pojavljuje se dvaput, sa svojim dijelom iznosa.

Zapis je niz nizova, a nazivi primatelja i klasifikacije idu u rječnik na vrhu
datoteke. S objektima po retku i ponovljenim nazivima izlaz je 85 MB; ovako je
oko trećine toga, uz isti sadržaj.

    .venv/bin/python scripts/build_isplate.py
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

import granica
import izvor
import zastita

ROOT = Path(__file__).resolve().parent.parent
IZLAZ = ROOT / "public" / "data" / "isplate"

GDPR_NAZIV = "Fizičke osobe (anonimizirano)"
COFOG = {
    "01": "Opće javne usluge", "02": "Obrana", "03": "Javni red i sigurnost",
    "04": "Ekonomski poslovi", "05": "Zaštita okoliša",
    "06": "Stanovanje i komunalne pogodnosti", "07": "Zdravstvo",
    "08": "Rekreacija, kultura i religija", "09": "Obrazovanje",
    "10": "Socijalna zaštita",
}


def odjeljak(sifra: str) -> str:
    sifra = (sifra or "").strip()
    if sifra == "999999":
        return "98"
    return sifra[:2] if sifra[:2] in COFOG else "99"


def sazmi(tekst: str, najvise: int) -> str:
    t = re.sub(r"\s+", " ", (tekst or "").strip())
    return t if len(t) <= najvise else t[: najvise - 1] + "…"


def main() -> None:
    IZLAZ.mkdir(parents=True, exist_ok=True)
    for stara in IZLAZ.glob("*.json"):
        stara.unlink()

    po_mjesecu: dict[str, list[dict]] = collections.defaultdict(list)

    # Redak dnevnog zapisa je već proračunska pozicija, pa se ništa ne razgrće.
    for r in izvor.redci():
        if not granica.unutar(r.get("Datum")):
            continue
        iznos = (r.get("Iznos na poziciji") or "").strip()
        if not iznos:
            continue
        datum = (r.get("Datum") or "")[:10]
        # Izvor fizičke osobe označava s "GDPR" u OIB-u; ime zna procuriti
        # (npr. javni bilježnici), pa se ide po OIB-u, ne po imenu.
        fizicka = (r.get("OIB") or "").strip() == "GDPR"
        funk = izvor.sifra(r.get("Funkcijska klasifikacija"))
        po_mjesecu[datum[:7]].append({
            "d": datum,
            "n": GDPR_NAZIV if fizicka else sazmi(r.get("Primatelj") or "", 70),
            "o": "" if fizicka else (r.get("OIB") or "").strip(),
            "i": round(float(iznos), 2),
            "t": sazmi(r.get("Opis") or "", 110),
            "u": izvor.sifra(r.get("Organizacijska klasifikacija")),
            "f": odjeljak(funk),
            "fs": funk,
            "e": izvor.sifra(r.get("Ekonomska klasifikacija")),
            "r": sazmi(zastita.bez_ibana(r.get("Broj računa") or ""), 30),
            "g": sazmi(r.get("Broj ugovora") or "", 24),
        })

    popis = []
    ukupno_bajtova = 0
    for mjesec in sorted(po_mjesecu):
        redci = sorted(po_mjesecu[mjesec], key=lambda x: (x["d"], -x["i"]))

        # Rječnik primatelja: naziv i OIB se u mjesecu ponavljaju stotinama puta.
        kljucevi: dict[tuple[str, str], int] = {}
        primatelji: list[list[str]] = []
        for x in redci:
            k = (x["n"], x["o"])
            if k not in kljucevi:
                kljucevi[k] = len(primatelji)
                primatelji.append([x["n"], x["o"]])

        put = IZLAZ / f"{mjesec}.json"
        put.write_text(json.dumps({
            "mjesec": mjesec,
            "primatelji": primatelji,
            # [dan, indeks primatelja, iznos, opis, ured, odjeljak namjene,
            #  puna šifra namjene, ekonomska, račun, ugovor]
            "redci": [[int(x["d"][8:]), kljucevi[(x["n"], x["o"])], x["i"], x["t"],
                       x["u"], x["f"], x["fs"], x["e"], x["r"], x["g"]] for x in redci],
        }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        velicina = put.stat().st_size
        ukupno_bajtova += velicina
        popis.append({
            "mjesec": mjesec,
            "redaka": len(redci),
            "ukupno": round(sum(x["i"] for x in redci), 2),
            "dana": len({x["d"] for x in redci}),
            "bajtova": velicina,
        })

    (IZLAZ / "index.json").write_text(
        json.dumps({"mjeseci": popis}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")

    print(f"Mjeseci: {len(popis)} | redaka: {sum(p['redaka'] for p in popis):,} | "
          f"ukupno {ukupno_bajtova / 1024 / 1024:.0f} MB".replace(",", "."))
    naj = max(popis, key=lambda p: p["bajtova"])
    print(f"Najveći mjesec: {naj['mjesec']} — {naj['redaka']:,} redaka, "
          f"{naj['bajtova'] / 1024:.0f} KB".replace(",", "."))
    print(f"Prosjek: {ukupno_bajtova / len(popis) / 1024:.0f} KB po mjesecu")
    print(f"Zbroj svih mjeseci: {sum(p['ukupno'] for p in popis):,.2f} €")


if __name__ == "__main__":
    main()
