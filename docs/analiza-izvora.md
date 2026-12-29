# Analiza izvora i službenog portala

Istraženo 29. 12. 2026. Sve tvrdnje provjerene izravno na `transparentnost.zagreb.hr`
i `api.otvorenigrad.hr`, a ne preuzete iz dokumentacije.

## 1. Tko stoji iza portala

Portal **iTransparentnost** nije proizvod Grada Zagreba nego modul komercijalne
platforme **Otvoreno** tvrtke **LIBUSOFT CICOM d.o.o.** (Remetinečka cesta 7a,
Zagreb, `info@spi.hr`, www.spi.hr). Odatle i „LC" u zaglavlju `LC-Tenant`.

- Impressum: „Stranice platforme Otvoreno izrađuje i održava LIBUSOFT CICOM d.o.o."
- Voditelj obrade osobnih podataka je **Libusoft Cicom, a ne Grad Zagreb**.
- Službenik za zaštitu podataka: `dpo@in2.eu` (IN2 Grupa).
- Platforma je višenajmoprimna: test okolina je `api.zaj.test.spi.hr`, a zaglavlje
  `LC-Tenant: grad-zagreb` bira grad. Isti sustav vrti i drugim JLP(R)S-ima.
- Korisničke upute: verzija 4.2 od 1. 12. 2025.,
  `https://assets.otvorenigrad.hr/shared/transparentno/hr/user-manual.pdf`

Nesuglasice u njihovim vlastitim dokumentima: adresa je 10000 Zagreb u politici
privatnosti i 10020 Zagreb u impressumu.

## 2. Arhitektura izvora

| Dio | Adresa |
| --- | --- |
| API | `https://api.otvorenigrad.hr` |
| Statički sadržaji | `https://assets.otvorenigrad.hr` |
| WebSocket | `wss://ws.otvorenigrad.hr` |
| Konfiguracija grada | `assets.otvorenigrad.hr/{domena}/config.json` + `shared/defaults.json` |
| Sučelje | Angular, prefiks `transparentno` |

Obavezno zaglavlje: `LC-Tenant: grad-zagreb`. Mora biti točno tako napisano —
`urllib` ga normalizira u `Lc-Tenant` i poslužitelj odgovori „Stage is not defined".

### Endpointi

| Putanja | Što daje | Stanje |
| --- | --- | --- |
| `/itransparentnost/isplate` | isplate; podržava `filters`, `page`, `group`, `format=csv` | radi |
| `/itransparentnost/parametri` | koji su moduli uključeni za grad | radi |
| `/itransparentnost/sync-info` | vrijeme zadnje sinkronizacije podataka | radi |
| `/itransparentnost/proracunski-korisnici` | proračunski korisnici | — |
| `/itransparentnost/vizualizacija/{tip}/{naziv}` | datoteke za vizualizacije | — |
| `/itransparentnost/grupe` | grupiranje | **HTTP 502** |

**Koristimo isti izvor kao i portal.** Nema dubljeg javnog sloja — portal je i sam
samo klijent ovog API-ja. Gradska riznica iza toga nije javno dostupna.

`sync-info` vraća npr. `"2026-12-29T00:00:08.862644556Z"`. Jedan jeftin zahtjev
kaže ima li uopće smisla osvježavati. **Treba ga ugraditi u naš dohvat.**

## 3. Što Grad ne objavljuje, a platforma to može

`/itransparentnost/parametri` za `grad-zagreb`:

| Modul | Uključen |
| --- | --- |
| Isplate po dnevnim izvatcima | **da** |
| OIB primatelja | **da** |
| Proračunski korisnici | **da** |
| Ugovori | ne |
| Narudžbenice | ne |
| Ulazni računi | ne |
| Plaće | ne |
| Drugi dohodak | ne |
| Putni nalozi | ne |
| Blagajna | ne |
| Socijalne pomoći | ne |

Grad već plaća platformu koja podržava registar ugovora, narudžbenica i ulaznih
računa, ali ih drži isključenima. To je konkretna preporuka za izvješće o kvaliteti
podataka iz Faze 1.

## 4. Ograničenja API-ja — izmjereno

### Straničenje bez filtra
Poredak nije stabilan; ista stranica s drugim limitom vraća druge zapise. Zato
duboko straničenje preskače zapise — uzrok onih ~1 % povijesne vrijednosti koja
nam nedostaje.

### Straničenje s filtrom po datumu
Limit iznad 250 se raspada, a vraćeni broj je uvijek `limit + 1`:

| Limit | Vraćeno (8. 12. 2026.) |
| --- | --- |
| 1000 | **0** |
| 500 | 53 |
| 250 | 251 |
| 125 | 126 |
| 50 | 51 |

Filtrirani upit k tome **staje na offsetu 1000**, pa se dan s više od ~1000 isplata
ne može prelistati do kraja.

### API si proturječi
Za 24. 12. 2026. `Sum` javlja 16.835.494,92 €, a popis stavki isporuči 3.462.705,84 €.

### Iznosi mogu biti negativni
U podacima postoje storna (npr. `-799.43`). Negativna je **pozicija**, ne isplata:
u predmemoriji nema nijedne isplate s negativnim `iznos`, a objavljeni studeni 2026.
ima 289 negativnih redaka. Naš build ih dakle već prenosi ispravno.

## 5. CSV izvoz — ključno otkriće

Portalov gumb „Preuzmi .csv" zove isti endpoint s `format=csv` i **bez `page`
parametra**:

```
GET /itransparentnost/isplate?format=csv&lang=hr&filters={...}
LC-Tenant: grad-zagreb
```

Vraća `text/csv` s **više polja nego što ih prikazuje tablica**:

```
Naziv isplatitelja; Datum; Primatelj; OIB; Mjesto; Proračunski korisnik; Valuta;
Iznos na poziciji; Pozicija; Organizacijska klasifikacija; Programska klasifikacija;
Izvor financiranja; Ekonomska klasifikacija; Funkcijska klasifikacija; Broj računa;
Opis; Datum računa; Datum dospijeća; IBAN; Poziv na broj
```

Redak je **pozicija**, ne isplata — jedna isplata s više pozicija daje više redaka.

Izvoz je i dalje ograničen na ~1000 isplata, sortirano silazno po datumu. Upit za
cijelu 2024. vratio je samo 31. 12. 2024.

**Ali kad dan stane ispod granice, poklapa se do centa:**

| Dan | Redaka | Zbroj pozicija | API `Sum` | Razlika |
| --- | ---: | ---: | ---: | ---: |
| 8. 12. 2026. | 737 | 5.189.323,06 | 5.189.323,06 | **0,00** |
| 15. 12. 2026. | 973 | 12.860.583,32 | 12.860.583,32 | **0,00** |
| 23. 12. 2026. | 2097 | 9.542.302,09 | 9.827.042,32 | −284.740,23 |
| 9. 12. 2026. | 1412 | 20.090.641,09 | 41.775.825,51 | −21.685.184,42 |
| 24. 12. 2026. | 1216 | 13.372.789,08 | 16.835.494,92 | −3.462.705,84 |

Jedan dan: ~0,7 MB, ~1 sekunda.

## 6. Dohvat — kako je izveden

Provedeno u `scripts/dohvat.py`.

### Zašto `Sum` sam nije dovoljan

Prva zamisao bila je provjeravati zbroj CSV-a prema `Sum`-u. Ne valja, jer
**`Sum` zbraja iznose isplata, a izvoz iznose pozicija, i u izvoru se to ne
poklapa uvijek.**

Primjer, 10. 12. 2026., raspon iznosa 58,56–58,58:

| Izvor | Rezultat |
| --- | --- |
| `Sum` | 58,56 € |
| JSON popis stavki | **0 stavki** |
| CSV izvoz | 3 pozicije: 73,04 + (−22,33) + 0,00 = **50,71 €** |

Jedna isplata od 58,56 € ima pozicije koje daju 50,71 €. Razlika od 7,85 € nije
rupa u dohvatu nego nesklad u izvoru. Da se provjeravalo samo zbrojem, dohvat bi
tu beskonačno dijelio raspon tražeći novac kojeg nema — u pokusu je na to
potrošio 55 zahtjeva umjesto 3.

Usput, isti primjer pokazuje i da **JSON popis zna vratiti nula stavki uz
`Sum` različit od nule.**

### Granica odreza — izmjerena

Izvoz vraća najviše **1000 isplata**. Broj različitih isplata u odgovoru:

| Dan | Isplata u odgovoru | Odrezano |
| --- | ---: | --- |
| 9. 12. | 983 | da |
| 23. 12. | 974 | da |
| 24. 12. | 966 | da |
| 15. 12. | 826 | ne |
| 8. 12. | 470 | ne |

Odrez se dakle pouzdano prepoznaje po broju isplata, a ne po zbroju. Prag je
postavljen na 900.

### Postupak

```
dohvati(dan, raspon_iznosa):
    ocekivano = API.Sum(dan, raspon_iznosa)
    redci     = API.csv(dan, raspon_iznosa)

    ako zbroj(redci) == ocekivano:        potpuno — najjači dokaz
    inace ako isplata(redci) < 900:       potpuno, ali zabilježi nesklad izvora
    inace:                                podijeli raspon iznosa i rekurziraj
```

Raspon se ne dijeli na pola nego na **medijanu stvarno dobivenih iznosa**, jer su
iznosi jako neravnomjerni. Granice su razmaknute za cent jer je `BETWEEN`
uključiv s obje strane, a donja granica ide ispod nule zbog storna.

### Izmjereno u radu

Prosjek je **3 zahtjeva po danu**; prometan dan traži 7 do 11.

| Dan | Isplata | Redaka | Zahtjeva |
| --- | ---: | ---: | ---: |
| 21. 12. | 1525 | 3840 | 11 |
| 24. 12. | 1011 | 1266 | 7 |
| 9. 12. | 1111 | 1546 | 7 |
| 15. 12. | 826 | 973 | 3 |
| neradni dan | 0 | 0 | 2 |

### Što je dohvat donio, prosinac 2026.

| Dan | Stari predmemorij | Novi dohvat | Razlika |
| --- | ---: | ---: | ---: |
| 24. 12. | 3.462.705,84 | 16.835.494,92 | **+13.372.789,08** |
| 11. 12. | 26.626.065,39 | 26.685.292,94 | +59.227,55 |
| 8. 12. | 5.191.413,02 | 5.189.323,06 | −2.089,96 |
| 10. 12. | 5.379.707,08 | 5.379.640,67 | −66,41 |
| 14. 12. | 6.866.205,81 | 6.866.199,19 | −6,62 |
| ostali | — | — | 0,00 |

Tri negativne razlike su **povučene isplate**: Grad ih je naknadno maknuo, a stari
predmemorij ih je zauvijek čuvao jer je samo dopisivao. Novi dan se piše iznova,
pa povlačenja dolaze do nas.

### Pohrana

`Data za prototip/api/dani/YYYY-MM/YYYY-MM-DD.csv.gz` — sirovi CSV doslovno, bez
pretvorbe, jer se oblik odgovora može promijeniti s novom riznicom.
`Data za prototip/api/dani/potvrda.json` drži po danu zbroj, očekivano, broj
isplata, broj zahtjeva, vrijeme dohvata i je li dan potvrđen. Piše se nakon
svakog dana, pa se prekinut dohvat nastavlja bez gubitka.

### Zrno zapisa se poklapa s postojećim

Novi je zapis na razini **pozicije**. To je i dosadašnje zrno: `build_isplate.py`
već raspisuje `iznosPozicija` po pozicijama, a na payment-level iznos pada samo
kad pozicija nema. Objavljeni ukupni iznos je dakle oduvijek zbroj pozicija i
prelazak na novi izvor ga ne mijenja.

Ostaje provjeriti jedno: pojavljuje li se u izvozu isplata koja uopće nema
pozicija, i kako. Stari je graditelj za takav slučaj imao zamjenu.

Što to rješava odjednom:

- dokaz potpunosti po danu, umjesto nade
- propagaciju ispravaka i povučenih isplata, jer se dan gradi iznova
- stabilno straničenje
- **nova polja**: programska klasifikacija, izvor financiranja, datum računa,
  datum dospijeća, pozicija, proračunski korisnik
- oko pet puta manje zahtjeva nego listanje

Procjena za cijelu povijest: ~1100 dana × 2–4 zahtjeva ≈ 45 minuta uz pauzu od 0,8 s.

### Što već imamo, a ne koristimo

Predmemorija već sadrži `progKlasifikacijaSifra`, `izvorKlasifikacijaSifra`,
`datumRacuna`, `datumDospijeca`, `brojUgovora`, `pozicijaSifra`. Za programsku
klasifikaciju iz prijave **ne treba novi izvor** — treba samo build.

`datumRacuna` i `datumDospijeca` omogućuju analizu kašnjenja plaćanja, što nitko
drugi ne prikazuje.

## 7. Pravni dokumenti portala

Portal ima četiri dokumenta, sve kao modale bez vlastitog URL-a, plus korisničke
upute u PDF-u.

### Proturječje koje nas se tiče

**Impressum dopušta:**

> Podatke je dozvoljeno dijeliti i objavljivati uz obavezno navođenje izvora.
> Dozvoljeno je kopiranje, objavljivanje, distribuiranje i javno priopćavanje
> informacija kao i obrađivanje i analiza te korištenje informacija u komercijalne
> i nekomercijalne svrhe pa i u kombinaciji s drugim informacijama.

**Uvjeti korištenja zabranjuju:**

> korištenje automatiziranih alata za preuzimanje sadržaja

i

> Zabranjeno je reproducirati, distribuirati, mijenjati ili koristiti sadržaj
> Platforme u komercijalne svrhe bez izričitog pisanog odobrenja administratora.

Razlika je u predmetu: impressum govori o **podacima i informacijama**, a uvjeti o
**sadržaju Platforme**, što u odjeljku o autorskim pravima znači dizajn, programski
kod, tekstove, grafiku i logotipe. Zabrana automatiziranog preuzimanja stoji pod
„Pristup i korištenje" kao odredba protiv zlouporabe i opterećenja sustava.

Naše je čitanje da impressum pokriva ono što radimo. Uz to stoji i da su to
informacije javnog sektora podložne ponovnoj uporabi, te da nam je Grad dao potporu
upravo za ovo. **Ipak preporučujem zatražiti pisanu potvrdu prava na ponovnu
uporabu** od Gradskog ureda za digitalizaciju. Jeftino osiguranje, a kontakt već
imamo.

### Izjava o pristupačnosti — njihova je zastarjela

- Datirana 26. svibnja 2025.
- „djelomično usklađena", samoprocjena alatom WAVE
- Nabraja: slike bez opisa, gumbi i poveznice bez opisa, slab kontrast, nepravilna
  hijerarhija naslova, obrasci bez opisa polja
- Obećava popravak „u sklopu planiranog rebrandinga… do kraja 2025. godine" —
  **rok je prošao prije godinu dana**
- Zadnji odlomak je slučajno otisnut dvaput

Naša prijava obećava WCAG 2.1 AA. Tu možemo biti stvarno bolji, i to je mjerljivo.

### Politika privatnosti — ne odgovara ovom servisu

Govori o NIAS prijavi, vjerodajnicama i e-uslugama, čega na javnom pregledu isplata
nema. Riječ je o općoj politici za cijelu platformu, nategnutoj na ovaj modul.

## 8. Što moramo složiti mi

| Dokument | Obvezno? | Napomena |
| --- | --- | --- |
| **Impressum** | **da** | Zakon o elektroničkoj trgovini, čl. 6: naziv, sjedište, OIB, kontakt, registar |
| **Politika privatnosti** | **da** | GDPR — zbog posjeta, zapisa poslužitelja i eventualne analitike |
| **Uvjeti korištenja** | preporučeno | ograničenje odgovornosti za točnost obrađenih podataka |
| **Izjava o pristupačnosti** | nije obvezna | NN 17/19 veže tijela javnog sektora, a STRX je obrt — ali dobrovoljna izjava je prednost i prijava je obećava |
| **Korisničke upute** | obećano prijavom | dokumentacija i videovodič |
| **Metodologija i izvor podataka** | ključno | ovo nas razlikuje: odakle podaci, kako se računa, što nedostaje i zašto |

Dvije stvari u kojima smo već stroži od Grada:

1. **Fizičke osobe.** Grad objavljuje OIB primatelja; mi imena fizičkih osoba
   grupiramo kao „Fizičke osobe (anonimizirano)" i ne objavljujemo im OIB.
2. **IBAN i poziv na broj.** Grad ih objavljuje otvoreno, u tablici i u CSV-u.
   Mi ih ne objavljujemo — `scripts/zastita.py` ih uklanja iz polja broja računa.
   To je naša odluka o minimizaciji, stroža od izvora, i treba je obrazložiti u
   metodologiji.

## 9. Otvorena pitanja

- Zatražiti od Grada pisanu potvrdu prava na ponovnu uporabu podataka.
- Pitati Grad za pristup bez ograničenja offseta ili za skupni izvoz — time bi
  problem potpunosti nestao u cijelosti.
- Predložiti Gradu uključivanje modula ugovora, narudžbenica i ulaznih računa.
- Jesu li isplate Grada Zagreba objavljene i na `data.gov.hr` kao službeni skup.

## 10. Zakonska osnova objave

**Naputak o okvirnom sadržaju, minimalnom skupu podataka te načinu javne objave
informacija o trošenju sredstava** (NN 59/2023), Ministarstvo financija, 31. 5. 2023.
Provjereno u izvorniku na narodne-novine.nn.hr.

Što obvezuje Grad:

- **čl. 7. st. 1.** — informacije moraju biti „lako dostupne, pretražive i
  **strojno čitljive** kako je definirano zakonom koji uređuje pravo na pristup
  informacijama"
- **čl. 7. st. 2.** — objava **najmanje jednom mjesečno, do 20. u mjesecu za
  prethodni mjesec**
- **čl. 7. st. 3.** — objavljeno mora ostati dostupno **najmanje 10 godina**
- **čl. 8.** — prva objava za siječanj 2024., do 20. 2. 2024. Odatle i početak
  podataka 1. 1. 2024.

Grad objavljuje dnevno, dakle više nego što mora.

### Fizičke osobe — naša anonimizacija je propisana, ne izbor

**čl. 3.** dijeli primatelje na Kategoriju 1 (pravne osobe, obrti, OPG-ovi te
fizičke osobe koje isporučuju dobra i usluge ili primaju bespovratna sredstva po
javnom pozivu) i Kategoriju 2 (ostale fizičke osobe).

**čl. 4.** za Kategoriju 2 izričito traži: naziv **NE**, OIB **NE**, sjedište **NE**,
a iznos samo kao „ukupan iznos **zbirne** isplate po vrsti primanja u razdoblju
izvještavanja".

Naše grupiranje u „Fizičke osobe (anonimizirano)" je dakle usklađeno s Naputkom.
Treba tako i napisati u metodologiji.

### Zašto portal objavljuje IBAN

**čl. 5.** dopušta objavu šireg skupa od minimalnoga. IBAN i poziv na broj nisu
propisani — to je odluka Grada. Naša odluka da ih ne preuzimamo je minimizacija
stroža od izvora i savršeno dopuštena.

### Čime možemo argumentirati zahtjev za bolji pristup

Zahtjev „strojne čitljivosti" iz čl. 7. st. 1. teško se pomiruje s time što se
filtrirani upit zaustavlja na offsetu 1000, što `Sum` i popis stavki ne daju isti
iznos i što skupno preuzimanje cijele godine vraća samo zadnji dan. To je pristojan
i utemeljen temelj za zahtjev Gradu za pristup bez ograničenja ili za skupni izvoz.

## 11. Nabava i rizik promjene izvora

Istraženo odvojeno; izvori navedeni uz svaku tvrdnju.

- **Portal je stajao 37.550,81 €.** Priopćio Grad Zagreb pri predstavljanju
  6. 2. 2024., preneseno na Dnevnik.hr. Nije provjereno u primarnom izvoru —
  zaseban postupak za iTransparentnost nije nađen ni u EOJN-u ni u planovima
  nabave za 2024. i 2025., pa je vjerojatno riječ o jednostavnoj nabavi iz 2023.
- **Libusoft Cicom je u Zagrebu od ranije.** SPI/KOMIS od 2018.; održavanje
  „SPI digitalnog sustava konsolidiranog planiranja" ~195–216 tis. €/god.
  (ugovori 954/2024 i 995/2025). Dva novija ugovora sklopljena su
  **pregovaračkim postupkom bez prethodne objave**, uz obrazloženje da je
  Libusoft „izvorni proizvođač i vlasnik izvornog koda".
- **Rizik koji nas se izravno tiče:** Grad je 3. 11. 2025. ugovorio
  **novi integrirani informacijski sustav riznice** (ugovor 1389/2025,
  863.240 € bez PDV-a, Libusoft, TED 742625-2025). Shema i semantika odgovora na
  `/itransparentnost/isplate` mogu se tijekom migracije promijeniti.
  **Zato dohvat mora biti otporan na promjenu oblika odgovora, a snimke
  verzionirane.**
- **Hosting izvora:** portal i API nisu na infrastrukturi Grada ni APIS IT-a nego
  na dobavljačevom AWS-u (CloudFront, PoP Beč). Zagreb je jedini s vlastitom
  domenom; ostali gradovi su na `*.otvorenigrad.hr` (potvrđeni Samobor, Pazin,
  Bjelovar, Kastav, Vrgorac, Ivanec, Garešnica, Ludbreg).
- **Javne dokumentacije API-ja nema.** `/swagger`, `/openapi.json` i slično vraćaju
  403. Sve što znamo o API-ju izmjereno je ili pročitano iz njihovog JS-a.
- **Nije utvrđeno** iz kojeg točno gradskog sustava portal povlači isplate.
  Najvjerojatnije iz Libusoftovog financijskog sloja, ali to nije dokazano.
