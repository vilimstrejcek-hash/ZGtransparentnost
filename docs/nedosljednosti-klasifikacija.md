# Nedosljednosti u klasifikacijama

Dio faze 1 („dokumentiranje nedosljednosti u klasifikacijama"). Mjereno nad
svih 602.387 stavki isplata, 2. 1. 2024. – 28. 12. 2026., ukupno
5.507.805.034,54 €.

Reproducira se s `scripts/nedosljednosti.py`.

Ništa od navedenog nije greška u našem dohvatu — sve su vrijednosti prepisane
iz izvora onakve kakve jesu. Nijedan stupac nije prazan, što je dobro;
problemi su u sadržaju.

## 1. Organizacijska klasifikacija je neupotrebljiva za grupiranje

Objavljuje se samo **tri znamenke**, pa cijeli Grad stane u 17 šifri. Devet ih
nosi više od jednog značenja, i to **istovremeno**, ne kao preimenovanje kroz
vrijeme:

| Šifra | Različitih naziva |
|---|---:|
| `021` | 13 |
| `005` | 7 |
| `009` | 5 |
| `008`, `017`, `020`, `024` | 3 |
| `012`, `033` | 2 |

Pod šifrom `021` vode se Gradski ured za socijalnu zaštitu, domovi za starije
osobe, javnozdravstvene ustanove, Dobri dom, četiri centra za pružanje usluga u
zajednici, Centar za rehabilitaciju Silver, Duga, Mali dom i ustanova Tigrovi —
trinaest različitih subjekata, zajedno 503,2 milijuna €.

Šifra `009` pokriva cijelo obrazovanje:

| Redaka | Iznos | Naziv |
|---:|---:|---|
| 56.275 | 700.467.673,04 € | Ustanove u predškolskom odgoju i obrazovanju |
| 22.280 | 356.683.701,51 € | Gradski ured za obrazovanje, sport i mlade |
| 136.124 | 263.970.674,53 € | Ustanove u osnovnoškolskom obrazovanju |
| 954 | 95.102.100,00 € | Ustanova upravljanje sportskim objektima |
| 70.333 | 78.959.555,02 € | Ustanove u srednjoškolskom obrazovanju |

Ukupno 1.495.183.704,10 € pod jednom šifrom.

Posljedica: tko grupira po šifri organizacijske klasifikacije, dobiva besmislen
rezultat. Grupirati se mora po **nazivu**, a naziv nije šifrarnik.

A ni naziv nije pouzdan. Ustanova za sveobuhvatnu skrb Tigrovi pojavljuje se
dvaput, jednom s navodnicima `"TIGROVI"` i jednom s apostrofima `'TIGROVI'`, pa
se broji kao dva subjekta. Šifra `005` uz to kroz razdoblje mijenja naziv ureda
više puta zbog preustroja, što samo po sebi nije greška — ali znači da ni šifra
ni naziv nisu stabilni.

## 2. U isplatama ima bilančnih stavki

Ekonomska klasifikacija bi za rashode trebala biti razred 3, 4 ili 5. U podacima
su i razredi 1, 2 i 9, koji su bilančni, a ne rashodovni:

| Razred | Redaka | Iznos | Udio | Što je |
|---|---:|---:|---:|---|
| 1 | 826 | −1.132.447,80 € | −0,02 % | financijska imovina |
| 2 | 7.053 | 93.666.116,16 € | 1,70 % | obveze |
| 9 | 159 | 164.127.965,84 € | 2,98 % | nedefinirano |
| | **8.038** | **256.661.634,20 €** | **4,66 %** | |

Razred 9 je u cijelosti šifra `9999 NIJE DEFINIRANO`, 159 isplata u vrijednosti
164,1 milijuna €; najčešći primatelj je Ministarstvo financija. Isti ti redci
nose i izvor financiranja `0000 NIJE DEFINIRANO`.

To znači da zbroj svih isplata **nije** zbroj rashoda. Usporedba s izvršenjem
proračuna (`docs/usporedba-s-izvrsenjem.md`) zato filtrira na razrede 3–5 i
njezini su postoci ispravni, ali naslovni iznos na stranici te stavke uključuje.

## 3. Šifre s pogrešnim brojem znamenki

Ekonomska klasifikacija ima 4 znamenke, uz 7.060 iznimki s 5 znamenki. Dvije
od njih su očito iskvarene — nose naziv koji pripada četveroznamenkastoj šifri:

| Šifra | Naziv u podacima | Naziv pripada |
|---|---|---|
| `23221` | Uredski materijal i ostali materijalni rashodi | `3221` |
| `32999` | Ostali nespomenuti rashodi poslovanja | `3299` |

Funkcijska klasifikacija ima 4 znamenke (581.101 redak) ili 6 (21.284), a dva
retka imaju 3: `062 Razvj zajednice`. Naziv je uz to skraćen („Razvj" umjesto
„Razvoj"), što drugdje u podacima ne postoji.

Izvor financiranja ima 2, 3 ili 4 znamenke, a jedan redak ima jednu: `0`.

## 4. Isti pojam pod dva naziva

Pet šifri ekonomske klasifikacije mijenja naziv s godinom. Dio je uredno
preimenovanje, dio nije:

| Šifra | Do kraja 2024. | Od 2025. |
|---|---|---|
| `3225` | Sitni inventar i auto gume | Sitni inventar i autogume |
| `3231` | Usluge telefona, pošte i prijevoza | Usluge telefona, interneta, pošte i prijevoza |
| `3131` | Doprinosi za mirovinsko osiguranje | …za staž s povećanim trajanjem |

Kod `3631` dva naziva teku **usporedno**: „Tekuće pomoći unutar općeg
proračuna" (2024.–2026.) i „Tekuće pomoći drugom proračunu i izvanproračunskim
korisnicima" (2025.).

Programska klasifikacija ima 19 šifri s više naziva i 39 naziva pod više šifri.
Kod `A011210A121015` naziv se mijenja iz „Program promicanja dojenja" u
„Trudnički tečajevi", što nije isti program.

Pozicija je najgora: od 4.321 šifre njih 2.018 nosi više naziva.

## 5. Stupac „Proračunski korisnik" je prazan

Izvoz ima stupac `Proračunski korisnik`, a korisničke upute platforme navode da
se popunjava „u slučaju da Grad ima ustrojenu lokalnu riznicu proračuna".
U svih 602.387 redaka stupac je **prazan**, a `Naziv isplatitelja` je uvijek
`GRAD ZAGREB`.

Postavka `prikazProracunskihKorisnika` na API-ju je uključena, a ruta
`/itransparentnost/proracunski-korisnici` postoji, ali vraća HTTP 502.

Zato se isplate ustanova s njihovih vlastitih računa — oko trećine proračunskih
rashoda — ne vide nigdje. Nije riječ o funkcionalnosti koju treba razviti, nego
o praznom stupcu u postojećem izvozu.

## Što od ovoga ide Gradu

1. Objaviti organizacijsku klasifikaciju u punoj duljini, a ne skraćenu na tri
   znamenke.
2. Popuniti stupac „Proračunski korisnik" i popraviti rutu koja vraća 502.
3. Razvrstati 164,1 milijuna € sada označenih kao `9999 NIJE DEFINIRANO`.
4. Ispraviti šifre `23221` i `32999`, te `062 Razvj zajednice`.
5. Objaviti šifrarnike, da se nazivi ne moraju rekonstruirati iz podataka.
