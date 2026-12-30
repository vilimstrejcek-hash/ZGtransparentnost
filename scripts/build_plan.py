#!/usr/bin/env python3
"""Usporedba proračunskog plana sa stvarnim isplatama s gradskog računa.

Plan dolazi s data.zagreb.hr (konsolidirani plan rashoda), isplate iz
predmemorija API-ja.

Portal objavljuje samo izvorni plan, a Grad ga tijekom godine mijenja
rebalansom koji izlazi isključivo u PDF-u. Kad za godinu postoji
rebalans_<godina>.pdf, uspoređuje se s planom nakon rebalansa (vidi
scripts/rebalans.py). Rebalans daje ekonomsku klasifikaciju samo na dvije
znamenke, pa se tada i isplate grupiraju na tu razinu. Bez rebalansa se
uspoređuje s izvornim planom na četiri znamenke.

    .venv/bin/python scripts/build_plan.py
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

import pandas as pd

import granica
import izvor
import rebalans

ROOT = Path(__file__).resolve().parent.parent
PLANOVI = ROOT / "Data za prototip" / "proracun"
IZLAZ = ROOT / "public" / "data" / "plan.json"

PRAG_BEZ_PLANA = 100_000.0


# Grad je 2024. objavljivao plan u drugoj shemi (stupci "Plan 2024." i sl.,
# bez programske klasifikacije); obrađuju se samo datoteke koje imaju program.
OBVEZNI_STUPCI = ["OznakaAktivnostiProjekta", "OznakaOdjeljka", "Plan"]


def _iznos(s: str) -> float:
    """Plan za 2025. piše "2715000", a usvojeni za 2026. "4165000,00"."""
    s = (s or "").strip().replace("\u00a0", "").replace(" ", "").replace("€", "")
    if not s:
        return 0.0
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def ucitaj_plan(putanja: Path) -> tuple[dict, dict] | None:
    t = pd.read_csv(putanja, sep=";", encoding="utf-8-sig", dtype=str)
    if any(c not in t.columns for c in OBVEZNI_STUPCI):
        return None
    t["Plan"] = t["Plan"].fillna("").astype(str).map(_iznos)
    for c in ["OznakaAktivnostiProjekta", "OznakaOdjeljka",
              "NazivAktivnostiProjekta", "NazivOdjeljka", "NazivRazdjela"]:
        t[c] = t[c].fillna("").astype(str).str.strip()

    plan: dict[tuple[str, str], float] = collections.defaultdict(float)
    nazivi: dict[tuple[str, str], tuple[str, str, str]] = {}
    for prog, ek, iznos, np_, ne, nr in zip(
        t["OznakaAktivnostiProjekta"], t["OznakaOdjeljka"], t["Plan"],
        t["NazivAktivnostiProjekta"], t["NazivOdjeljka"], t["NazivRazdjela"],
    ):
        plan[(prog, ek)] += float(iznos)
        nazivi[(prog, ek)] = (np_, ne, nr)
    return plan, nazivi


# Dnevni se zapis čita jednom za sve godine; inače bi se tisuću datoteka
# otvaralo iznova za svaku godinu plana.
_po_godini: dict[str, dict[tuple[str, str], float]] | None = None
# Naziv ekonomske klasifikacije kako ga pišu same isplate. Treba kao zamjena
# za stavke kojih u planu nema, pa im naziv nije odakle uzeti — a to su baš
# krivo šifrirane stavke poput 9999 i 23111 (vidi
# docs/nedosljednosti-klasifikacija.md). Bez ovoga izlaze bez imena.
_naziv_iz_isplata: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)


def _sve_isplate() -> dict[str, dict[tuple[str, str], float]]:
    global _po_godini
    if _po_godini is not None:
        return _po_godini
    _po_godini = collections.defaultdict(lambda: collections.defaultdict(float))
    for r in izvor.redci(dopuni_ugovore=False):
        datum = r.get("Datum") or ""
        if not granica.unutar(datum):
            continue
        iznos = (r.get("Iznos na poziciji") or "").strip()
        if not iznos:
            continue
        prog = izvor.sifra(r.get("Programska klasifikacija"))
        tekst = (r.get("Ekonomska klasifikacija") or "").strip()
        ek = izvor.sifra(tekst)
        ime = tekst[len(ek):].strip()
        if ime:
            _naziv_iz_isplata[ek][ime] += 1
        _po_godini[datum[:4]][(prog, ek)] += float(iznos)
    return _po_godini


def _zamjenski_naziv(ek: str) -> str:
    """Najčešći naziv koji same isplate koriste za tu šifru."""
    _sve_isplate()
    izbor = _naziv_iz_isplata.get(ek)
    if not izbor:
        return ""
    ime = izbor.most_common(1)[0][0]
    return ime.capitalize() if ime.isupper() else ime


def ucitaj_isplate(godina: str) -> dict[tuple[str, str], float]:
    return _sve_isplate().get(godina, {})


def _po_rebalansu(godina: str, put: Path) -> tuple[dict, dict, dict] | None:
    """Plan nakon rebalansa, s isplatama svedenima na istu razinu."""
    if not put.exists():
        return None
    r = rebalans.ucitaj(put)
    plan = r["novi"]
    isplate: dict[tuple[str, str], float] = collections.defaultdict(float)
    for (prog, ek), v in ucitaj_isplate(godina).items():
        # Aktivnost u planu nosi i šifru programa (A011101A110101); rebalans
        # piše samo aktivnost (A110101). Ekonomska ide na dvije znamenke.
        isplate[(prog[-7:], ek[:2])] += v
    nazivi = {
        k: (r["naziv_aktivnosti"].get(k[0], ""),
            r["naziv_skupine"].get(k[1], ""),
            r["razdjel"].get(k[0], ""))
        for k in plan
    }
    return plan, dict(isplate), nazivi


def za_godinu(godina: str, putanja: Path) -> dict | None:
    po_reb = _po_rebalansu(godina, PLANOVI / f"rebalans_{godina}.pdf")
    if po_reb is not None:
        plan, isplate, nazivi = po_reb
        osnova = "rebalans"
    else:
        ucitano = ucitaj_plan(putanja)
        if ucitano is None:
            return None
        plan, nazivi = ucitano
        isplate = ucitaj_isplate(godina)
        osnova = "izvorni plan"

    # Isplaćeno više nego što je planirano.
    prekoracenja = []
    for k in set(isplate) & set(plan):
        if plan[k] > 0 and isplate[k] > plan[k]:
            np_, ne, nr = nazivi.get(k, ("", "", ""))
            prekoracenja.append({
                "program_sifra": k[0], "program_naziv": np_,
                "ekonomska_sifra": k[1], "ekonomska_naziv": ne, "razdjel": nr,
                "plan": round(plan[k], 2),
                "isplaceno": round(isplate[k], 2),
                "razlika": round(isplate[k] - plan[k], 2),
                "omjer": round(isplate[k] / plan[k] * 100, 1),
            })
    prekoracenja.sort(key=lambda r: -r["razlika"])

    # Isplaćeno, a u planu nema takve stavke.
    bez_plana = []
    for k, v in isplate.items():
        if k not in plan and v >= PRAG_BEZ_PLANA:
            bez_plana.append({
                "program_sifra": k[0], "ekonomska_sifra": k[1],
                "isplaceno": round(v, 2),
            })
    bez_plana.sort(key=lambda r: -r["isplaceno"])

    return {
        "osnova": osnova,
        "plan_ukupno": round(sum(plan.values()), 2),
        "isplaceno_ukupno": round(sum(isplate.values()), 2),
        "prekoracenja_broj": len(prekoracenja),
        "prekoracenja_iznos": round(sum(r["razlika"] for r in prekoracenja), 2),
        # Cijeli popis, ne samo najveći: tablica se pretražuje i preuzima kao
        # CSV, pa bi odrezan popis davao nepotpun izvoz.
        "prekoracenja": prekoracenja,
        "bez_plana_broj": len(bez_plana),
        "bez_plana_iznos": round(sum(r["isplaceno"] for r in bez_plana), 2),
        "bez_plana": bez_plana,
    }


def main() -> None:
    godine = {}
    for putanja in sorted(PLANOVI.glob("rashodi_*.csv")):
        godina = putanja.stem.split("_")[-1]
        if not godina.isdigit():
            continue
        blok = za_godinu(godina, putanja)
        if blok is None:
            print(f"{godina}: preskačem — datoteka ne koristi aktualnu shemu stupaca.")
            continue
        godine[godina] = blok
        b = blok
        print(f"{godina}: plan {b['plan_ukupno']:,.0f} € | isplaćeno {b['isplaceno_ukupno']:,.0f} € | "
              f"prekoračenja {b['prekoracenja_broj']} ({b['prekoracenja_iznos']:,.0f} €) | "
              f"bez plana {b['bez_plana_broj']} ({b['bez_plana_iznos']:,.0f} €)")

    izlaz = {
        "godine": godine,
        "napomene": [
            "Plan je onaj nakon rebalansa, prepisan iz posebnog dijela odluke o "
            "izmjenama i dopunama proračuna; portal otvorenih podataka objavljuje samo "
            "izvorni plan.",
            "Rebalans daje ekonomsku klasifikaciju na dvije znamenke, pa se usporedba "
            "radi na toj razini, zbrojeno preko svih izvora financiranja. Prekoračenje "
            "unutar skupine koje se poništava s uštedom na drugom izvoru tako se ne "
            "prikazuje.",
        ],
    }
    IZLAZ.parent.mkdir(parents=True, exist_ok=True)
    IZLAZ.write_text(json.dumps(izlaz, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\nZapisano: {IZLAZ.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
