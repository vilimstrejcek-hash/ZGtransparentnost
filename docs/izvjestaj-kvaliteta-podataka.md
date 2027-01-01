# Izvještaj o kvaliteti podataka

Rezultat Faze 1 projekta Transparentnost+. Ocjenjuje upotrebljivost isplata
Grada Zagreba objavljenih kroz platformu Otvoreno, na skupu kakav je preuzet
1. siječnja 2027.

Izvještaj ne ponavlja detaljne analize — one stoje u
[analiza-izvora.md](analiza-izvora.md),
[nedosljednosti-klasifikacija.md](nedosljednosti-klasifikacija.md) i
[usporedba-s-izvrsenjem.md](usporedba-s-izvrsenjem.md). Ovdje su mjerenja nad
cijelim skupom i ocjena što se iz njega smije zaključivati.

## 1. Što je ispitano

| | |
|---|---|
| Izvor | `api.otvorenigrad.hr/itransparentnost`, tenant `grad-zagreb` |
| Razdoblje | 2. 1. 2024. – 30. 12. 2026. |
| Redaka (stavki) | 604.252 |
| Isplata | 325.779 |
| Ukupan iznos | 5.531.416.367,20 € |
| Različitih primatelja | 4.844 |

Jedna isplata može imati više stavki, jer se isti račun knjiži na više
proračunskih pozicija. Sve brojke niže odnose se na stavke.

## 2. Obuhvat i potpunost

U razdoblju je 782 radna dana. Isplata ima na 755 njih.

Od 27 radnih dana bez ijedne isplate, **25 su državni blagdani**. Preostala su
dva: 29. 3. 2024. (Veliki petak, nije državni blagdan ali se uglavnom ne radi)
i 30. 4. 2026. (četvrtak uoči Praznika rada, bez očitog razloga).

**Pokrivenost radnih dana koji nisu blagdan: 99,73 %.**

Obuhvat je dakle praktički potpun. Nema razdoblja koje nedostaje, nema mjeseci
s rupama, nema znakova da je objava u nekom trenutku stala pa se nastavila.

Svaki dan u našem zapisu dodatno je provjeren prema iznosu koji API sam
prijavljuje za taj dan, pa se dan upisuje tek kad se zbroj poklopi. To je
zaštita od krnjeg dohvata, ne od pogrešaka u izvoru.

## 3. Ispravnost klasifikacija

### Ekonomska klasifikacija

| udio | stavki | opis |
|---:|---:|---|
| 95,3 % | 575.806 | četveroznamenkasta, razred 3 (rashodi poslovanja) |
| 3,0 % | 18.405 | četveroznamenkasta, razred 4 (rashodi za nabavu imovine) |
| 0,3 % | 1.996 | četveroznamenkasta, razred 5 (izdaci za financijsku imovinu) |
| **1,2 %** | **7.060** | **petoznamenkasta — šifra koja po pravilniku ne postoji** |
| 0,2 % | 985 | razredi 1 i 9, koji nisu rashodi nego bilančne stavke |

Po iznosu: 95,27 % otpada na ispravne rashodovne razrede, **1,70 %
(93.863.530,57 €) na petoznamenkaste šifre**, a 3,03 % (167.681.667,89 €) na
bilančne razrede koji u popisu isplata ne bi trebali stajati.

Petoznamenkaste šifre nisu slučajne pogreške u unosu — četiri se ponavljaju
tisućama puta: `27311` (2.657×), `23111` (2.167×), `23955` (1.716×),
`23221` (508×). To je sustavna greška u izvoru, vjerojatno zaostatak starije
sheme knjiženja.

### Organizacijska klasifikacija

Popunjena je u **100,0 %** stavki; samo 36 redaka (0,006 %) ima šifru od samih
nula.

To je, međutim, samo formalna popunjenost. Za grupiranje po gradskim uredima
klasifikacija ostaje neupotrebljiva iz razloga opisanih u
[nedosljednosti-klasifikacija.md](nedosljednosti-klasifikacija.md): isti ured
pojavljuje se pod više šifara kroz godine, a nazivi se mijenjaju bez traga o
tome da je riječ o istom tijelu.

### Šifra namjene

Popunjena u **100,0 %** stavki.

### Stupac „Proračunski korisnik"

Prazan u **svih 604.252 stavki**. Korisničke upute platforme kažu da se
popunjava kad Grad ima ustrojenu lokalnu riznicu s objedinjenom glavnom
knjigom. Grad je dakle nema, ili je ne koristi na način koji bi taj stupac
punio.

## 4. Sljedivost

| | udio |
|---|---:|
| Opis isplate prisutan | **100,0 %** |
| Broj ugovora prisutan | **15,6 %** (94.418 stavki) |

Opis je uvijek tu, ali je slobodan tekst bez rječnika, s čestim kraticama i
pogreškama u pisanju (`ORŽAVANJE`, `ODRAŽAVANJE`, `KAONS.UPRAVLJ.`). Za
strojno grupiranje nije pouzdan; za čitanje jest.

Broj ugovora postoji na manje od šestine stavki, i to samo u JSON popisu, ne i
u CSV izvozu. Veza prema javnoj nabavi zato se ne može uspostaviti za većinu
isplata — to je glavno ograničenje za Fazu 2.

## 5. Osobni podaci u izvoru

Izvor sam anonimizira jednu kategoriju primatelja, pod oznakom „Fizičke osobe
(anonimizirano)". Na nju otpada **365.323.462,61 €, odnosno 6,6 % ukupnog
iznosa**.

To je u skladu s člankom 4. Naputka (NN 59/2023), koji za ostale fizičke osobe
zabranjuje objavu imena i OIB-a. Posljedica za analizu: šestina svake desete
kune ne može se pripisati konkretnom primatelju, pa svaka rang-lista
primatelja nužno izostavlja taj dio.

Fizičke osobe koje posluju kao obrtnici ili slobodna zanimanja izvor objavljuje
imenom, jer tada ne nastupaju kao „ostale fizičke osobe".

## 6. Usporedba s planom

Detaljno u [usporedba-s-izvrsenjem.md](usporedba-s-izvrsenjem.md). Sažeto:

| | plan (nakon rebalansa) | isplaćeno | prekoračenja |
|---|---:|---:|---:|
| 2025. | 3.084.748.050 € | 1.835.815.705 € | 51 stavka, 16.465.837 € |
| 2026. | 3.332.839.250 € | 2.058.175.285 € | 32 stavke, 2.534.628 € |

Ključno ograničenje: portal otvorenih podataka objavljuje samo **izvorni**
plan, ne i izmjene. Rebalans se morao izvući iz PDF-a odluke Gradske
skupštine. Bez toga bi broj prekoračenja bio šesterostruko veći (316 odnosno
304) i potpuno pogrešan.

Godina 2024. izostavljena je iz usporedbe jer za nju nije objavljena
programska klasifikacija.

## 7. Ograničenja izvora

Utvrđeno mjerenjem 1. 1. 2027.:

- **Podaci ne nastaju na portalu.** Dolaze iz SPI sustava, internog poslovnog
  sustava Grada, koji isporučuje i održava LIBUSOFT CICOM. Sinkronizacija je
  automatska, svake noći u 00:00 UTC.
- **Postoji samo jedan javni izlaz.** Na `data.zagreb.hr` ima 204 skupa
  podataka, od financijskih samo proračuni i izvještaji o izvršenju iz
  2014.–2017. **Isplata tamo nema.** Javne dokumentacije SPI API-ja nema.
- **API odbija sjevernoameričke adrese.** Zahtjev iz Chicaga i San Josea vraća
  HTTP 403 `ForbiddenException`, dok Zagreb, Bukurešt, Amsterdam i Singapur
  prolaze. Odbija API Gateway prije aplikacije — nije ograničenje brzine ni
  User-Agent.
- **Postoji ograničenje po IP-u.** Zahtjevi gušći od jednog na 0,8 s vraćaju
  403, pa je dohvat nužno spor: cijeli prozor od 45 dana traži oko 657
  zahtjeva i 13 minuta.
- **Filtrirani upit staje na pomaku 1000**, pa se prometniji dan ne može
  prelistati nego se mora dijeliti po rasponu iznosa.

## 8. Ocjena

Podaci su **upotrebljivi za javni prikaz i za analizu na razini iznosa**, uz
tri ograde koje treba nositi kroz cijeli projekt:

1. **Iznosi su pouzdani.** Obuhvat je 99,73 % radnih dana, svaki dan je
   provjeren prema kontrolnom zbroju izvora, opis je uvijek prisutan.
2. **Klasifikacije nisu pouzdane za grupiranje.** 1,2 % stavki nosi šifru koja
   ne postoji, 0,2 % su bilančne stavke koje nisu rashodi, a organizacijska
   klasifikacija ne podnosi usporedbu kroz godine. Svaki prikaz po uredu ili
   vrsti rashoda mora to uzeti u obzir.
3. **Veza prema ugovorima postoji za manje od šestine stavki.** To unaprijed
   ograničava doseg Faze 2.

Ništa od nađenog ne dovodi u pitanje svrhu projekta. Najveći pojedinačni
doprinos kvaliteti dosad nije bio ispravak podataka nego **dohvat rebalansa iz
PDF-a**, bez kojeg bi usporedba s planom davala šesterostruko napuhan broj
prekoračenja.

## 9. Izvori

- `api.otvorenigrad.hr/itransparentnost`, tenant `grad-zagreb`
- Naputak o okvirnom sadržaju i obliku objave informacija o trošenju sredstava,
  NN 59/2023
- Odluke o izmjenama i dopunama proračuna Grada Zagreba za 2025. i 2026.
- data.zagreb.hr — proračunski planovi, ustanove, mjesna samouprava

Mjerenja u ovom dokumentu izvedena su nad objavljenim skupom u
`public/data/isplate/` stanja 1. 1. 2027. i ponovljiva su iz njega.
