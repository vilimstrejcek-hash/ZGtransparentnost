#!/usr/bin/env python3
"""Gradi JSON-ove za frontend iz CSV izvoza iTransparentnosti.

Ulaz:  Data za prototip/*.csv
Izlaz: public/data/{summary,top_primatelji,po_uredu,po_ekonomskoj,meta}.json
       public/data/primatelji/{OIB}.json

Pokretanje:
    .venv/bin/python scripts/build_data.py
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import granica
import izvor
import zastita

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "Data za prototip"
API_CACHE = DATA_DIR / "api" / "isplate.jsonl"
OUT_DIR = ROOT / "public" / "data"

# Ključ za deduplikaciju. Primatelj je uključen jer redci s praznim brojem
# računa (0000000000) inače spajaju legitimne različite isplate — npr. isti
# povrat od -9,29 € trima različitim osobama istog dana.
DEDUP_KEY = ["Broj računa", "OIB", "Iznos na poziciji", "Datum", "Primatelj"]

# Stupci koje nikad ne iznosimo u JSON (brief: ne prikazivati).
DROP_COLS = ["IBAN", "Poziv na broj"]

GDPR = "GDPR"
GDPR_NAZIV = "Fizičke osobe (anonimizirano)"
MIN_ISPLATA_ZA_PROFIL = 5
# Najveći primatelji imaju desetke tisuća isplata; cijeli popis bi bio više
# megabajta po profilu. Zbirni podaci se računaju iz svih isplata, a u popis
# ide najvećih NAJVISE_ISPLATA — ostatak je vidljiv na izvornom portalu.
NAJVISE_ISPLATA = 400

# Popis stanovništva 2021., konačni rezultati za Grad Zagreb (DZS, objavljeno na
# zagreb.hr). Koristi se za iznos po stanovniku.
STANOVNIKA = 767131
IZVOR_STANOVNISTVA = "Popis stanovništva 2021., Državni zavod za statistiku"

# Funkcijska klasifikacija je COFOG — međunarodni standard, pa su odjeljci
# usporedivi s drugim europskim gradovima.
COFOG = {
    "01": "Opće javne usluge",
    "02": "Obrana",
    "03": "Javni red i sigurnost",
    "04": "Ekonomski poslovi",
    "05": "Zaštita okoliša",
    "06": "Stanovanje i komunalne pogodnosti",
    "07": "Zdravstvo",
    "08": "Rekreacija, kultura i religija",
    "09": "Obrazovanje",
    "10": "Socijalna zaštita",
}
NERAZVRSTANO = "Bez oznake namjene"
PRETHODNA_GODINA = "Računi iz prethodne godine"

# Skupine izvora financiranja po prvoj znamenki šifre — za prikaz toka novca
# od izvora prema namjeni.
IZVORI = {
    "1": "Opći prihodi i primici",
    "3": "Vlastiti prihodi",
    "4": "Prihodi za posebne namjene",
    "5": "Pomoći i EU sredstva",
    "6": "Donacije",
    "7": "Prihodi od nefinancijske imovine",
    "8": "Primici od zaduživanja",
}

# "3239 OSTALE USLUGE" -> ("3239", "OSTALE USLUGE"); "A011120A112004 POSLOVI ..." isto.
SIFRA_RE = re.compile(r"^\s*([A-Za-z0-9]+)\s+(.*\S)\s*$")


def split_klasifikacija(value: str) -> tuple[str, str]:
    """Razdvoji 'ŠIFRA NAZIV' na (šifra, naziv). Vrati ('', '') za prazno."""
    if not isinstance(value, str) or not value.strip():
        return "", ""
    m = SIFRA_RE.match(value)
    if not m:
        return "", value.strip()
    return m.group(1), m.group(2)


def spoji_klasifikaciju(sifra: str | None, naziv: str | None) -> str:
    """Sastavi "ŠIFRA NAZIV" kakav dolazi iz CSV-a, da obrada ostane jedinstvena."""
    sifra = (sifra or "").strip()
    naziv = (naziv or "").strip()
    return f"{sifra} {naziv}".strip()


def ucitaj_dane() -> tuple[pd.DataFrame, list[dict]]:
    """Učitaj dnevni zapis iz scripts/dohvat.py.

    Redci već dolaze u obliku koji clean() očekuje — izvoz s portala i naš
    razgrnuti oblik imaju iste nazive stupaca. Posla ostaje samo granica
    posljednjeg potpunog dana i uklanjanje IBAN-a iz broja računa.

    Deduplikacija se ovdje ne smije dogoditi: svaki dan je provjeren prema
    iznosu koji API prijavljuje, pa bi izbacivanje redaka razišlo objavljeni
    zbroj s potvrdom. Zato svaki redak nosi vlastiti _uuid.
    """
    redci = []
    for r in izvor.redci():
        if not granica.unutar(r.get("Datum")):
            continue
        r = dict(r)
        r["Broj računa"] = zastita.bez_ibana((r.get("Broj računa") or "").strip())
        redci.append(r)
    if not redci:
        raise SystemExit("Dnevni zapis je prazan — pokreni scripts/dohvat.py.")
    return pd.DataFrame(redci, dtype=str), izvor.opis()


def ucitaj_api() -> tuple[pd.DataFrame, list[dict]]:
    """Učitaj predmemorij API-ja i razgrni ga na retke po proračunskoj poziciji.

    API vraća jednu stavku po isplati s ugniježđenim pozicijama; CSV ima jedan
    redak po poziciji. Razgrtanjem dobivamo isti oblik pa ostatak obrade ostaje
    zajednički za oba izvora.
    """
    redci: list[dict] = []
    bez_pozicija = 0

    with API_CACHE.open(encoding="utf-8") as ulaz:
        for linija in ulaz:
            linija = linija.strip()
            if not linija:
                continue
            r = json.loads(linija)
            if not granica.unutar(r.get("datum")):
                continue

            # Fizičke osobe su u izvoru anonimizirane. Oslanjamo se na tipOsobe,
            # ne na sadržaj polja: kod dijela zapisa ime ipak procuri u
            # "primatelj" (npr. javni bilježnici), a to ne objavljujemo.
            fizicka = r.get("tipOsobe") == "F" or r.get("primatelj") == GDPR
            oib = GDPR if fizicka else (r.get("oib") or "").strip()
            primatelj = GDPR_NAZIV if fizicka else (r.get("primatelj") or "").strip()
            mjesto = "" if fizicka else (r.get("mjesto") or "").strip()

            zajednicko = {
                "Naziv isplatitelja": "GRAD ZAGREB",
                "Datum": r.get("datum") or "",
                "Primatelj": primatelj,
                "OIB": oib,
                "Mjesto": mjesto,
                "Valuta": r.get("valuta") or "EUR",
                "Broj računa": zastita.bez_ibana((r.get("brojRacuna") or "").strip()),
                "Broj ugovora": (r.get("brojUgovora") or "").strip(),
                "Opis": (r.get("opis") or "").strip(),
                "Datum računa": r.get("datumRacuna") or "",
                "Datum dospijeća": r.get("datumDospijeca") or "",
                "_izvor": "api",
                "_uuid": r.get("isplateUuid") or "",
            }

            pozicije = [p for p in (r.get("dodatniPodaci") or []) if p.get("iznosPozicija") is not None]
            if not pozicije:
                # Bez razrade po pozicijama zadržavamo isplatu s ukupnim iznosom,
                # a klasifikacije ostaju prazne — bolje nego izgubiti novac iz zbroja.
                bez_pozicija += 1
                redci.append({**zajednicko,
                              "Iznos na poziciji": r.get("iznos") or "0",
                              "Pozicija": "",
                              "Organizacijska klasifikacija": "",
                              "Programska klasifikacija": "",
                              "Izvor financiranja": "",
                              "Ekonomska klasifikacija": "",
                              "Funkcijska klasifikacija": ""})
                continue

            for p in pozicije:
                redci.append({
                    **zajednicko,
                    "Iznos na poziciji": str(p["iznosPozicija"]),
                    "Pozicija": spoji_klasifikaciju(p.get("pozicijaSifra"), p.get("pozicijaNaziv")),
                    "Organizacijska klasifikacija": spoji_klasifikaciju(
                        p.get("orgKlasifikacijaSifra"), p.get("orgKlasifikacijaNaziv")),
                    "Programska klasifikacija": spoji_klasifikaciju(
                        p.get("progKlasifikacijaSifra"), p.get("progKlasifikacijaNaziv")),
                    "Izvor financiranja": spoji_klasifikaciju(
                        p.get("izvorKlasifikacijaSifra"), p.get("izvorKlasifikacijaNaziv")),
                    "Ekonomska klasifikacija": spoji_klasifikaciju(
                        p.get("kontoKlasifikacijaSifra"), p.get("kontoKlasifikacijaNaziv")),
                    "Funkcijska klasifikacija": spoji_klasifikaciju(
                        p.get("funkKlasifikacijaSifra"), p.get("funkKlasifikacijaNaziv")),
                })

    df = pd.DataFrame(redci)
    izvori = [{
        "datoteka": str(API_CACHE.relative_to(ROOT)),
        "redaka": len(df),
        "isplata": int(df["_uuid"].nunique()) if len(df) else 0,
        "bez_razrade_po_pozicijama": bez_pozicija,
        "podrijetlo": "API platforme Otvoreno (api.otvorenigrad.hr, tenant grad-zagreb)",
    }]
    return df, izvori


def load_all() -> tuple[pd.DataFrame, list[dict]]:
    files = sorted(DATA_DIR.glob("*.csv"))
    if not files:
        raise SystemExit(f"Nema CSV-ova u {DATA_DIR}")

    frames, izvori = [], []
    for f in files:
        df = pd.read_csv(f, sep=";", encoding="utf-8-sig", dtype=str, quotechar='"')
        df["_izvor"] = f.name
        izvori.append({"datoteka": f.name, "redaka": len(df)})
        frames.append(df)
    return pd.concat(frames, ignore_index=True), izvori


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    n_ulaz = len(df)
    df = df.drop(columns=[c for c in DROP_COLS if c in df.columns])

    df["iznos"] = pd.to_numeric(df["Iznos na poziciji"], errors="coerce")
    df["datum"] = pd.to_datetime(df["Datum"], errors="coerce", utc=True, format="mixed")

    n_bez_iznosa = int(df["iznos"].isna().sum())
    n_bez_datuma = int(df["datum"].isna().sum())
    df = df.dropna(subset=["iznos", "datum"])

    kljuc = DEDUP_KEY
    if "_redak" in df.columns:
        # Dnevni je zapis provjeren prema iznosu koji API prijavljuje, pa se
        # redci ne smiju izbacivati — ključ je jedinstven po retku.
        kljuc = ["_redak"]
    elif "_uuid" in df.columns and df["_uuid"].notna().any():
        # API već daje jedinstvenu oznaku isplate, pa je dovoljna ona plus pozicija.
        kljuc = ["_uuid", "Pozicija", "Iznos na poziciji"]
    df = df.drop_duplicates(subset=kljuc)
    n_dupl = n_ulaz - n_bez_iznosa - n_bez_datuma - len(df)

    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].fillna("").str.strip()

    # Fizičke osobe se grupiraju u jedan subjekt — imena se ne iznose.
    je_gdpr = df["OIB"] == GDPR
    df["oib"] = df["OIB"].where(~je_gdpr, GDPR)
    df["primatelj"] = df["Primatelj"].where(~je_gdpr, GDPR_NAZIV)
    df["mjesto"] = df["Mjesto"].where(~je_gdpr, "")

    for col, prefix in [
        ("Organizacijska klasifikacija", "ured"),
        ("Ekonomska klasifikacija", "ekonomska"),
        ("Programska klasifikacija", "programska"),
        ("Funkcijska klasifikacija", "funkcijska"),
        ("Izvor financiranja", "izvor"),
        ("Pozicija", "pozicija"),
    ]:
        parts = df[col].apply(split_klasifikacija)
        df[f"{prefix}_sifra"] = [p[0] for p in parts]
        df[f"{prefix}_naziv"] = [p[1] for p in parts]

    df["godina"] = df["datum"].dt.year.astype(int)
    df["mjesec"] = df["datum"].dt.strftime("%Y-%m")
    df["datum_iso"] = df["datum"].dt.strftime("%Y-%m-%d")

    # Isti OIB ponekad ima varijante naziva — uzmi najčešći kao kanonski.
    kanon = (
        df.groupby(["oib", "primatelj"]).size().reset_index(name="n")
        .sort_values("n", ascending=False).drop_duplicates("oib")
        .set_index("oib")["primatelj"]
    )
    df["primatelj"] = df["oib"].map(kanon)

    stats = {
        "redaka_ulaz": n_ulaz,
        "redaka_izlaz": len(df),
        "uklonjeno_duplikata": int(n_dupl),
        "uklonjeno_bez_iznosa": n_bez_iznosa,
        "uklonjeno_bez_datuma": n_bez_datuma,
    }
    return df, stats


def r2(x) -> float:
    return round(float(x), 2)


def build_summary(df: pd.DataFrame) -> dict:
    def bloc(g: pd.DataFrame) -> dict:
        top10 = g.groupby("oib")["iznos"].sum().sort_values(ascending=False).head(10).sum()
        ukupno = g["iznos"].sum()
        return {
            "ukupno": r2(ukupno),
            # Jedna isplata može biti razdijeljena na više proračunskih pozicija.
            "broj_isplata": int(g["_uuid"].nunique()) if "_uuid" in g.columns else int(len(g)),
            "broj_stavki": int(len(g)),
            "broj_primatelja": int(g["oib"].nunique()),
            "udio_top10": r2(top10 / ukupno * 100) if ukupno else 0.0,
            "povrati_iznos": r2(g.loc[g["iznos"] < 0, "iznos"].sum()),
            "povrati_broj": int((g["iznos"] < 0).sum()),
        }

    po_mjesecu = (
        df.groupby("mjesec")
        .agg(sum=("iznos", "sum"), count=("iznos", "size"), dana=("datum_iso", "nunique"))
        .reset_index().sort_values("mjesec")
    )
    return {
        "ukupno": bloc(df),
        "po_godini": {str(y): bloc(g) for y, g in df.groupby("godina")},
        "po_mjesecu": [
            {
                "mjesec": r["mjesec"],
                "godina": int(r["mjesec"][:4]),
                "mjesec_broj": int(r["mjesec"][5:]),
                "ukupno": r2(r["sum"]),
                "broj_isplata": int(r["count"]),
                "broj_dana": int(r["dana"]),
            }
            for _, r in po_mjesecu.iterrows()
        ],
        "godine": sorted(str(y) for y in df["godina"].unique()),
    }


def build_fizicke(df: pd.DataFrame) -> dict:
    """Razrada isplata fizičkim osobama po vrsti rashoda.

    U izvoru su anonimizirane, pa se ne mogu rangirati kao primatelji — ali se
    zna za što su. Bez te razrade zbirni iznos izgleda kao neobjašnjena stavka,
    a zapravo su to većinom plaće zaposlenika i naknade građanima.
    """
    def za(g: pd.DataFrame) -> dict:
        f = g[g["oib"] == GDPR]
        if f.empty:
            return {"ukupno": 0.0, "broj_isplata": 0, "udio": 0.0, "vrste": []}
        ukupno = f["iznos"].sum()
        vrste = (f.groupby(["ekonomska_sifra", "ekonomska_naziv"])["iznos"]
                  .sum().sort_values(ascending=False))
        sve = g["iznos"].sum()
        return {
            "ukupno": r2(ukupno),
            "broj_isplata": int(f["_uuid"].nunique()) if "_uuid" in f.columns else int(len(f)),
            "udio": r2(ukupno / sve * 100) if sve else 0.0,
            "vrste": [
                {"sifra": sif, "naziv": nz, "ukupno": r2(v),
                 "udio": r2(v / ukupno * 100) if ukupno else 0.0}
                for (sif, nz), v in vrste.items()
            ][:10],
        }

    rezultat = {str(y): za(g) for y, g in df.groupby("godina")}
    rezultat["sve"] = za(df)
    return rezultat


def build_primatelji(df: pd.DataFrame) -> dict:
    """Svi primatelji po godini, ne samo najveći.

    Popis od nekoliko tisuća redaka je i dalje mala datoteka, a odsijecanje na
    pedeset skrivalo je dugi rep u kojem su male tvrtke, udruge i ustanove.
    """
    def top_for(g: pd.DataFrame) -> list[dict]:
        # Udio se računa prema svim isplatama, ali se fizičke osobe ne rangiraju
        # kao primatelj — u izvoru su anonimizirane i prikazuju se odvojeno.
        ukupno_sve = g["iznos"].sum()
        g = g[g["oib"] != GDPR]
        agg = (
            g.groupby(["oib", "primatelj"])
            .agg(ukupno=("iznos", "sum"), broj_isplata=("_uuid", "nunique"))
            .reset_index().sort_values("ukupno", ascending=False)
        )
        out = []
        for _, r in agg.iterrows():
            out.append({
                "oib": r["oib"],
                "naziv": r["primatelj"],
                "ukupno": r2(r["ukupno"]),
                "broj_isplata": int(r["broj_isplata"]),
                "udio": r2(r["ukupno"] / ukupno_sve * 100) if ukupno_sve else 0.0,
                "ima_profil": bool(r["oib"] != GDPR and r["broj_isplata"] >= MIN_ISPLATA_ZA_PROFIL),
            })
        return out

    res = {str(y): top_for(g) for y, g in df.groupby("godina")}
    res["sve"] = top_for(df)
    return res


# Ista šifra ureda nosi više naziva: dijelom stvarna preimenovanja (012, 033),
# dijelom podjedinice pod istim razdjelom (ustanove pod 009, 021, 024).
# Grupiramo po šifri, a kao naziv biramo tijelo uprave iz najnovijih podataka.
TIJELO_UPRAVE_RE = re.compile(
    r"^(GRADSKI URED|URED |STRUČNA SLUŽBA|SLUŽBA ZA|GRADSKI ZAVOD)", re.IGNORECASE
)


def kanonski_nazivi(df: pd.DataFrame, prefix: str) -> dict[str, str]:
    """Za svaku šifru odaberi naziv: tijelo uprave ispred podjedinice,
    a među njima onaj iz najnovijih podataka."""
    g = (
        df.groupby([f"{prefix}_sifra", f"{prefix}_naziv"])
        .agg(zadnji=("datum", "max"), ukupno=("iznos", "sum"))
        .reset_index()
    )
    g["_rang"] = g[f"{prefix}_naziv"].apply(
        lambda n: 0 if TIJELO_UPRAVE_RE.match(n or "") else 1
    )
    g = g.sort_values(["_rang", "zadnji", "ukupno"], ascending=[True, False, False])
    return g.drop_duplicates(f"{prefix}_sifra").set_index(f"{prefix}_sifra")[f"{prefix}_naziv"].to_dict()


def build_po_klasifikaciji(df: pd.DataFrame, prefix: str) -> dict:
    kanon = kanonski_nazivi(df, prefix)

    def agg_for(g: pd.DataFrame) -> list[dict]:
        ukupno_sve = g["iznos"].sum()
        a = (
            g.groupby(f"{prefix}_sifra")
            .agg(ukupno=("iznos", "sum"), broj_isplata=("_uuid", "nunique"),
                 broj_primatelja=("oib", "nunique"))
            .reset_index().sort_values("ukupno", ascending=False)
        )
        out = []
        for _, r in a.iterrows():
            sifra = r[f"{prefix}_sifra"]
            pod = (
                g[g[f"{prefix}_sifra"] == sifra].groupby(f"{prefix}_naziv")["iznos"]
                .agg(["sum", "size"]).reset_index().sort_values("sum", ascending=False)
            )
            out.append({
                "sifra": sifra,
                "naziv": kanon.get(sifra, ""),
                "ukupno": r2(r["ukupno"]),
                "broj_isplata": int(r["broj_isplata"]),
                "broj_primatelja": int(r["broj_primatelja"]),
                "udio": r2(r["ukupno"] / ukupno_sve * 100) if ukupno_sve else 0.0,
                "podjedinice": [
                    {"naziv": pr[f"{prefix}_naziv"], "ukupno": r2(pr["sum"]),
                     "broj_isplata": int(pr["size"])}
                    for _, pr in pod.iterrows()
                ] if len(pod) > 1 else [],
            })
        return out

    res = {str(y): agg_for(g) for y, g in df.groupby("godina")}
    res["sve"] = agg_for(df)
    return res


def build_sifarnici(df: pd.DataFrame) -> dict:
    """Šifra -> naziv, da se dugi nazivi ne ponavljaju u svakoj isplati."""
    def mapa(prefix: str, naziv_stupac: str | None = None) -> dict[str, str]:
        stupac = naziv_stupac or f"{prefix}_naziv"
        par = df[[f"{prefix}_sifra", stupac]].dropna()
        par = par[par[f"{prefix}_sifra"] != ""]
        return (par.drop_duplicates(f"{prefix}_sifra")
                   .set_index(f"{prefix}_sifra")[stupac].to_dict())

    return {
        "ured": mapa("ured", "ured_naziv_kanon"),
        "ekonomska": mapa("ekonomska"),
        "pozicija": mapa("pozicija"),
        "funkcijska": mapa("funkcijska"),
        "izvor": mapa("izvor"),
    }


def cofog_odjeljak(sifra: str) -> tuple[str, str]:
    """Šifra funkcijske klasifikacije -> (šifra odjeljka, naziv odjeljka).

    Izvor koristi tri oznake izvan COFOG-a. „Račun prethodne godine” je zaseban
    slučaj i prikazuje se odvojeno od zapisa koji doista nemaju oznaku namjene.
    """
    sifra = (sifra or "").strip()
    if sifra == "999999":
        return "98", PRETHODNA_GODINA
    odjeljak = sifra[:2]
    if odjeljak in COFOG:
        return odjeljak, COFOG[odjeljak]
    return "99", NERAZVRSTANO


def build_po_namjeni(df: pd.DataFrame) -> dict:
    """Razlaganje isplata po namjeni (COFOG), s iznosom po stanovniku.

    Ovo je osnova prikaza „Kamo ide tvoj euro” — isti pristup koji koriste
    Pariz i austrijski Offener Haushalt.
    """
    df = df.copy()
    par = df["funkcijska_sifra"].apply(cofog_odjeljak)
    df["odjeljak_sifra"] = [x[0] for x in par]
    df["odjeljak_naziv"] = [x[1] for x in par]

    def za(g: pd.DataFrame) -> dict:
        ukupno = g["iznos"].sum()
        odjeljci = []
        agg = (g.groupby(["odjeljak_sifra", "odjeljak_naziv"])["iznos"]
                 .agg(["sum", "size"]).reset_index().sort_values("sum", ascending=False))
        for _, r in agg.iterrows():
            pod = g[g["odjeljak_sifra"] == r["odjeljak_sifra"]]
            skupine = (pod.groupby(["funkcijska_sifra", "funkcijska_naziv"])["iznos"]
                          .sum().sort_values(ascending=False))

            def razrada(sifra: str) -> dict:
                """Tko je dobio novac te podskupine i na koju vrstu rashoda."""
                dio = pod[pod["funkcijska_sifra"] == sifra]
                zbroj = dio["iznos"].sum()
                prim = (dio.groupby(["oib", "primatelj"])
                          .agg(iznos=("iznos", "sum"), isplata=("_uuid", "nunique"))
                          .reset_index().sort_values("iznos", ascending=False).head(8))
                vrste = (dio.groupby(["ekonomska_sifra", "ekonomska_naziv"])["iznos"]
                            .sum().sort_values(ascending=False).head(6))
                return {
                    "primatelji": [
                        {"oib": r["oib"], "naziv": r["primatelj"], "ukupno": r2(r["iznos"]),
                         "broj_isplata": int(r["isplata"]),
                         "udio": r2(r["iznos"] / zbroj * 100) if zbroj else 0.0,
                         "ima_profil": bool(r["oib"] != GDPR and r["isplata"] >= MIN_ISPLATA_ZA_PROFIL)}
                        for _, r in prim.iterrows()
                    ],
                    "vrste": [
                        {"sifra": sif, "naziv": nz, "ukupno": r2(v),
                         "udio": r2(v / zbroj * 100) if zbroj else 0.0}
                        for (sif, nz), v in vrste.items()
                    ],
                }
            odjeljci.append({
                "sifra": r["odjeljak_sifra"],
                "naziv": r["odjeljak_naziv"],
                "ukupno": r2(r["sum"]),
                "udio": r2(r["sum"] / ukupno * 100) if ukupno else 0.0,
                "po_stanovniku": r2(r["sum"] / STANOVNIKA),
                "eura_od_sto": r2(r["sum"] / ukupno * 100) if ukupno else 0.0,
                "broj_stavki": int(r["size"]),
                "skupine": [
                    {"sifra": sif, "naziv": nz, "ukupno": r2(v),
                     "udio": r2(v / r["sum"] * 100) if r["sum"] else 0.0,
                     **razrada(sif)}
                    for (sif, nz), v in list(skupine.items())[:12]
                ],
            })
        return {
            "ukupno": r2(ukupno),
            "po_stanovniku": r2(ukupno / STANOVNIKA),
            "odjeljci": odjeljci,
        }

    rezultat = {str(y): za(g) for y, g in df.groupby("godina")}
    rezultat["sve"] = za(df)
    rezultat["_stanovnika"] = STANOVNIKA
    rezultat["_izvor_stanovnistva"] = IZVOR_STANOVNISTVA
    return rezultat


def skupina_izvora(sifra: str) -> str:
    sifra = (sifra or "").strip()
    if not sifra or set(sifra) <= {"0"} or sifra.startswith("9"):
        return NERAZVRSTANO
    return IZVORI.get(sifra[0], NERAZVRSTANO)


def build_tok(df: pd.DataFrame) -> dict:
    """Tok novca od izvora financiranja prema namjeni (za Sankey prikaz)."""
    df = df.copy()
    df["izvor_skupina"] = df["izvor_sifra"].apply(skupina_izvora)
    par = df["funkcijska_sifra"].apply(cofog_odjeljak)
    df["namjena"] = [x[1] for x in par]

    def za(g: pd.DataFrame) -> dict:
        veze = (g.groupby(["izvor_skupina", "namjena"])["iznos"].sum()
                 .reset_index().sort_values("iznos", ascending=False))
        veze = veze[veze["iznos"] > 0]
        izvori = (g.groupby("izvor_skupina")["iznos"].sum()
                   .sort_values(ascending=False))
        namjene = (g.groupby("namjena")["iznos"].sum()
                    .sort_values(ascending=False))
        return {
            "izvori": [{"naziv": k, "iznos": r2(v)} for k, v in izvori.items() if v > 0],
            "namjene": [{"naziv": k, "iznos": r2(v)} for k, v in namjene.items() if v > 0],
            "veze": [{"izvor": r["izvor_skupina"], "namjena": r["namjena"], "iznos": r2(r["iznos"])}
                     for _, r in veze.iterrows()],
            "ukupno": r2(g["iznos"].sum()),
        }

    rezultat = {str(y): za(g) for y, g in df.groupby("godina")}
    rezultat["sve"] = za(df)
    return rezultat


def build_profili(df: pd.DataFrame, out_dir: Path) -> int:
    # Fizičke osobe nemaju profil — u tom bi se popisu iznosila osobna imena.
    kandidati = df[df["oib"] != GDPR]
    brojevi = kandidati.groupby("oib").size()
    oibi = brojevi[brojevi >= MIN_ISPLATA_ZA_PROFIL].index

    out_dir.mkdir(parents=True, exist_ok=True)
    for oib in oibi:
        g = kandidati[kandidati["oib"] == oib].sort_values("datum", ascending=False)
        po_mjesecu = g.groupby("mjesec")["iznos"].agg(["sum", "count"]).reset_index().sort_values("mjesec")
        po_uredu = (
            g.groupby(["ured_sifra", "ured_naziv_kanon"])["iznos"]
            .agg(["sum", "count"]).reset_index().sort_values("sum", ascending=False)
        )
        # U popis idu najveće isplate; zbirni podaci ostaju iz svih.
        prikazane = g.reindex(g["iznos"].abs().sort_values(ascending=False).index).head(NAJVISE_ISPLATA)
        prikazane = prikazane.sort_values("datum", ascending=False)

        profil = {
            "oib": oib,
            "naziv": g["primatelj"].iloc[0],
            "mjesto": next((m for m in g["mjesto"] if m), ""),
            "ukupno": r2(g["iznos"].sum()),
            "broj_isplata": int(len(g)),
            "prikazano_isplata": int(len(prikazane)),
            "popis_potpun": bool(len(prikazane) == len(g)),
            "prva_isplata": g["datum_iso"].min(),
            "zadnja_isplata": g["datum_iso"].max(),
            "po_godini": {
                str(y): {"ukupno": r2(gg["iznos"].sum()), "broj_isplata": int(len(gg))}
                for y, gg in g.groupby("godina")
            },
            "po_mjesecu": [
                {"mjesec": r["mjesec"], "ukupno": r2(r["sum"]), "broj_isplata": int(r["count"])}
                for _, r in po_mjesecu.iterrows()
            ],
            "po_uredu": [
                {"sifra": r["ured_sifra"], "naziv": r["ured_naziv_kanon"],
                 "ukupno": r2(r["sum"]), "broj_isplata": int(r["count"])}
                for _, r in po_uredu.iterrows()
            ],
            "isplate": [
                {
                    "d": r["datum_iso"],
                    "i": r2(r["iznos"]),
                    "u": r["ured_sifra"],
                    "p": r["pozicija_sifra"],
                    "e": r["ekonomska_sifra"],
                    "o": r["Opis"],
                    "br": r["Broj računa"],
                    "ug": r.get("Broj ugovora", ""),
                    "dr": r["Datum računa"][:10] if r["Datum računa"] else "",
                }
                for _, r in prikazane.iterrows()
            ],
        }
        write_json(out_dir / f"{oib}.json", profil)
    return len(oibi)


def build_meta(df: pd.DataFrame, stats: dict, izvori: list[dict], n_profila: int) -> dict:
    dani = sorted(df["datum_iso"].unique())
    zadnji = datetime.strptime(dani[-1], "%Y-%m-%d").date()
    tekuca_godina = zadnji.year

    pokrivenost = []
    for y, g in df.groupby("godina"):
        mjeseci = sorted(g["mjesec"].unique())
        # Tekuća godina je očekivano nepotpuna — to nije nedostatak podataka.
        ocekivano_mjeseci = zadnji.month if y == tekuca_godina else 12
        pokrivenost.append({
            "godina": str(y),
            "mjeseci": mjeseci,
            "broj_mjeseci": len(mjeseci),
            "potpuna": len(mjeseci) >= ocekivano_mjeseci,
            "tekuca": bool(y == tekuca_godina),
            "broj_dana": int(g["datum_iso"].nunique()),
            "broj_isplata": int(len(g)),
            "ukupno": r2(g["iznos"].sum()),
        })

    manjkave = [p["godina"] for p in pokrivenost if not p["potpuna"] and not p["tekuca"]]
    prvi_d = datetime.strptime(dani[0], "%Y-%m-%d").date()
    raspon = f"{prvi_d.strftime('%d.%m.%Y.')} do {zadnji.strftime('%d.%m.%Y.')}"

    if manjkave:
        upozorenje = (
            f"Podaci pokrivaju razdoblje od {raspon}, ali u godinama "
            f"{', '.join(manjkave)}. nedostaju pojedini mjeseci."
        )
    else:
        upozorenje = (
            f"Podaci pokrivaju sve isplate objavljene na portalu iTransparentnost "
            f"od {raspon} Tekuća {tekuca_godina}. godina prirodno je nepotpuna."
        )

    # `datum_obrade` je samo datum i ostaje radi zatečene sheme; `osvjezeno`
    # nosi i vrijeme, a `izvor_sinkroniziran` govori koliko je svjež sam izvor,
    # što je posjetitelju važnije od toga kad smo mi gradili stranicu.
    sinkronizacija = izvor.sinkronizacija() if izvor.dostupan() else ""
    sada = datetime.now(timezone.utc)

    return {
        "datum_obrade": sada.strftime("%Y-%m-%d"),
        "osvjezeno": sada.replace(microsecond=0).isoformat(),
        **({"izvor_sinkroniziran": sinkronizacija} if sinkronizacija else {}),
        "prvi_datum": dani[0],
        "zadnji_datum": dani[-1],
        "broj_isplata": int(df["_uuid"].nunique()) if "_uuid" in df.columns else stats["redaka_izlaz"],
        "broj_stavki": stats["redaka_izlaz"],
        "broj_primatelja": int(df["oib"].nunique()),
        "broj_profila": n_profila,
        "broj_dana": len(dani),
        "puna_pokrivenost": not manjkave,
        "upozorenje": upozorenje,
        "pokrivenost": pokrivenost,
        "izvori": izvori,
        "obrada": stats,
        "napomene": [
            "IBAN i poziv na broj nisu uključeni u objavljene podatke.",
            f"Isplate fizičkim osobama u izvoru su anonimizirane i prikazane zbirno kao „{GDPR_NAZIV}”; pojedinačni profil se ne generira.",
            "Jedna isplata može biti razdijeljena na više proračunskih pozicija; zbrojevi se računaju po pozicijama.",
            f"U profilu primatelja prikazuje se najviše {NAJVISE_ISPLATA} najvećih isplata; zbirni iznosi računaju se iz svih.",
        ],
    }


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    if izvor.dostupan():
        nepotvrdjeni = izvor.nepotvrdjeni()
        print(f"Izvor: dnevni zapis, {len(izvor.datoteke())} dana.")
        if nepotvrdjeni:
            print(f"  UPOZORENJE: {len(nepotvrdjeni)} dana nije potvrđeno "
                  f"(prvi: {nepotvrdjeni[0]}).")
        raw, izvori = ucitaj_dane()
    elif API_CACHE.exists():
        print(f"Izvor: predmemorij API-ja ({API_CACHE.relative_to(ROOT)}).")
        raw, izvori = ucitaj_api()
    else:
        print(f"Izvor: CSV izvozi iz {DATA_DIR.name}/. "
              f"(Za pune podatke pokreni scripts/fetch_api.py.)")
        raw, izvori = load_all()
    df, stats = clean(raw)
    df["ured_naziv_kanon"] = df["ured_sifra"].map(kanonski_nazivi(df, "ured")).fillna("")
    print(f"Učitano {stats['redaka_ulaz']} redaka iz {len(izvori)} datoteka.")
    print(f"Nakon čišćenja: {stats['redaka_izlaz']} (duplikata: {stats['uklonjeno_duplikata']}, "
          f"bez iznosa: {stats['uklonjeno_bez_iznosa']}, bez datuma: {stats['uklonjeno_bez_datuma']})")

    if (OUT_DIR / "primatelji").exists():
        shutil.rmtree(OUT_DIR / "primatelji")

    write_json(OUT_DIR / "summary.json", build_summary(df))
    write_json(OUT_DIR / "primatelji.json", build_primatelji(df))
    write_json(OUT_DIR / "po_uredu.json", build_po_klasifikaciji(df, "ured"))
    write_json(OUT_DIR / "po_ekonomskoj.json", build_po_klasifikaciji(df, "ekonomska"))
    write_json(OUT_DIR / "po_namjeni.json", build_po_namjeni(df))
    write_json(OUT_DIR / "fizicke.json", build_fizicke(df))
    write_json(OUT_DIR / "tok.json", build_tok(df))
    write_json(OUT_DIR / "sifarnici.json", build_sifarnici(df))
    n_profila = build_profili(df, OUT_DIR / "primatelji")
    write_json(OUT_DIR / "meta.json", build_meta(df, stats, izvori, n_profila))

    print(f"Zapisano u {OUT_DIR.relative_to(ROOT)}/: summary, po_namjeni, top_primatelji, "
          f"po_uredu, po_ekonomskoj, sifarnici, meta + {n_profila} profila.")


if __name__ == "__main__":
    main()
