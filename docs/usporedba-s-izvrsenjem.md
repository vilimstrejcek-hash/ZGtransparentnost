# Usporedba s izvršenjem proračuna Grada Zagreba

Podloga za izvještaj o kvaliteti podataka (faza 1). Naše brojke proizvodi
`scripts/usporedba_izvrsenje.py`; službene su prepisane iz izvornih izvještaja
uz naznaku stranice.

Stanje na dan 29. 12. 2026.

## 1. Zašto usporedba s ukupnim proračunom nije smislena

Prvo što usporedba mora riješiti jest **što se s čime uspoređuje**, jer se dvije
brojke mjere na različite načine:

- iTransparentnost objavljuje **isplate s računa Grada**.
- Godišnji izvještaj o izvršenju iskazuje **konsolidirani proračun** — Grad
  zajedno s proračunskim korisnicima (škole, vrtići, ustanove), koji velik dio
  svojih rashoda plaćaju sa svojih računa.

Usporedimo li naše isplate s konsolidiranim iznosom, ispadne da nedostaje oko
36 % novca. Taj novac zapravo nikad ne prođe kroz račun Grada.

Najjasnije se to vidi na skupini 31, rashodima za zaposlene. Službeno je za
2025. iskazano 1.151.157.258,09 €, a kroz naš skup prolazi 486.536.495,97 €.
Razlika nije rupa u podacima: deset najvećih primatelja u toj skupini su
Javna vatrogasna postrojba, Knjižnice grada Zagreba, kazališta i dječji vrtići.
Grad ustanovi doznači sredstva, ustanova sa svog računa isplati plaće. Račun
Grada vidi doznaku, konsolidirani proračun vidi plaću.

Sam izvještaj to razdvaja, u poglavlju **„Rashodi i izdaci koji se izvršavaju
preko računa proračuna"**. To je ispravna osnova i nju koristimo.

## 2. Rezultat

Razredi 1, 2 i 9 (novac, obveze, vlastiti izvori) su bilančna kretanja, ne
rashodi, pa su izostavljeni.

### 2024.

| | službeno € | naše € | pokriveno |
|---|---:|---:|---:|
| 3 Rashodi poslovanja | 1.513.869.553 | 1.286.477.011 | 85,0 % |
| 4 Nabava nefinancijske imovine | 221.343.605 | 199.327.390 | 90,1 % |
| 5 Izdaci za financijsku imovinu | 92.929.205 | 79.584.263 | 85,6 % |
| **Ukupno** | **1.828.142.363** | **1.565.388.664** | **85,6 %** |

Razlika: −262.753.699 €

### 2025.

| | službeno € | naše € | pokriveno |
|---|---:|---:|---:|
| 3 Rashodi poslovanja | 1.477.510.131 | 1.438.421.779 | 97,4 % |
| 4 Nabava nefinancijske imovine | 303.018.701 | 238.552.960 | 78,7 % |
| 5 Izdaci za financijsku imovinu | 67.707.923 | 67.689.934 | 100,0 % |
| **Ukupno** | **1.848.236.755** | **1.744.664.673** | **94,4 %** |

Razlika: −103.572.082 €

### Siječanj–lipanj 2026.

Polugodišnji izvještaj daje samo zbirni iznos preko računa proračuna.

| | službeno € | naše € | pokriveno |
|---|---:|---:|---:|
| **Ukupno (3+4+5)** | **848.502.787** | **875.688.917** | **103,2 %** |

Razlika: +27.186.130 €

## 3. Što iz toga slijedi

**Osnova je ispravno odabrana.** Na njoj se poklapamo unutar nekoliko postotaka,
a ne unutar trećine. Najuvjerljiviji je razred 5 u 2025.: službeno
67.707.923,02 €, naših 67.689.933,76 €, razlika 17.989,26 € na 67 milijuna.

**Pokrivenost raste kroz vrijeme:** 85,6 % → 94,4 % → 103,2 %. To je dosljedan
smjer kroz tri razdoblja i teško ga je objasniti slučajem.

**Prekoračenje u 2026. je očekivano.** Mi mjerimo plaćanja, izvještaj mjeri
rashode po obračunskom načelu. Obveza nastala u lipnju a plaćena u srpnju ulazi
u njihovo polugodište, ne u naše. Razlika od 3,2 % u tim je granicama uobičajena
i nije znak greške ni kod nas ni kod njih.

**Manjak u 2024. nije objašnjen.** Provjerili smo pretpostavku da su rani
mjeseci nepotpuni — nisu: 2024. po mjesecima ide u rasponu 81–115 % prosjeka, s
uobičajenim prosinačkim vrhom. Manjak od 263 milijuna je raspršen kroz godinu.
Dio otpada na obračunsko načelo, ali ne cijeli. Ovo je pitanje za Grad.

**Odstupanje razreda 4 u 2025. (78,7 %) traži objašnjenje.** U 2024. je isti
razred na 90,1 %, pa pad nije sustavan. Vrijedi provjeriti radi li se o
kapitalnim projektima plaćenim izvan računa Grada.

## 4. Nalazi o objavi podataka

**Izvršenje proračuna nije strojno čitljivo.** Portal otvorenih podataka ima
izvršenje kao CSV samo za 2016. i 2017.; za 2024. i dalje objavljuje se u PDF-u
od preko 400 stranica. Članak 7. stavak 1. Naputka (NN 59/2023) traži da podaci
budu „lako dostupni, pretraživi i strojno čitljivi". Brojke u ovom dokumentu
morali smo izvaditi raščlambom PDF-a, što nije postupak koji bi građanin trebao
provoditi.

**Opseg iTransparentnosti nigdje nije jasno naznačen.** Portal ne kaže
posjetitelju da prikazuje isplate s računa Grada, a ne cijeli proračun. Zbroj
koji korisnik tamo vidi manji je od proračuna za oko trećinu, bez objašnjenja.
Isto vrijedi i za našu stranicu dok to ne navedemo — vidi točku 6.

## 5. Izvori

- Godišnji izvještaj o izvršenju Proračuna Grada Zagreba za 2024., str. 199,
  201, 202 — rashodi preko računa proračuna po razredima.
- Godišnji izvještaj o izvršenju Proračuna Grada Zagreba za 2025., str. 223,
  225, 226 — isto; str. 8 i 9 — konsolidirani iznosi po skupinama.
- Polugodišnji izvještaj o izvršenju Proračuna Grada Zagreba za 2026. — zbirni
  iznos preko računa proračuna.

Dokumenti su objavljeni na zagreb.hr. Obje godišnje inačice nose oznaku
prijedloga odnosno „za potpis"; brojke treba provjeriti prema usvojenom tekstu
prije slanja izvješća.

## 6. Što ostaje učiniti

- Navesti opseg na samoj stranici: isplate s računa Grada, ne konsolidirani
  proračun, s udjelom koji to čini.
- Dobiti objašnjenje manjka u 2024. i odstupanja razreda 4 u 2025.
- Provjeriti brojke prema usvojenim, ne predloženim izvještajima.
- `build_plan.py` preskače 2024. jer `rashodi_2024.csv` ne koristi aktualnu
  shemu stupaca, pa ta godina nije pokrivena usporedbom plana i izvršenja.
