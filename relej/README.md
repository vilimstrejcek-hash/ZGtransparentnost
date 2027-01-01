# Relej

Cloudflare Worker koji prosljeđuje zahtjeve na API platforme Otvoreno
(`api.otvorenigrad.hr`) iz Europe.

## Zašto

API odbija sjevernoameričke adrese s HTTP 403. Provjereno 1. 1. 2027.
s Cloudflareovih čvorova:

| čvor | odgovor |
|---|---|
| Zagreb, Bukurešt, Amsterdam, Singapur | 200 |
| Chicago, San Jose | 403 `ForbiddenException` |

Odbija API Gateway prije aplikacije — nije ograničenje brzine ni
User-Agent. GitHubovi poslužitelji su u Americi, pa osvježavanje odande
bez releja ne radi.

## Kako radi

Worker se vrti blizu pozivatelja, dakle u Americi kad ga zove GitHub.
Zato zahtjev predaje Durable Objectu zakucanom na regiju `eeur`, koji
se izvršava u Europi i odande zove izvor.

Relej ne obrađuje podatke. Sva obrada ostaje u GitHub Actionsu.

Zaštita: traži zaglavlje `X-Relej-Kljuc` i pušta samo staze pod
`/itransparentnost/`. Sve ostalo dobiva 404.

## Postavljanje

```
npx wrangler login
cd relej
npx wrangler deploy
npx wrangler secret put RELEJ_KLJUC
```

Isti ključ treba dodati i u tajne repozitorija na GitHubu, zajedno s
domaćinom releja:

- `RELEJ` — npr. `transparentnost-relej.<poddomena>.workers.dev`
- `RELEJ_KLJUC` — isti niz kao gore

## Provjera

```
curl -H "X-Relej-Kljuc: $KLJUC" https://$RELEJ/itransparentnost/sync-info
```

Očekivano: vrijeme zadnje sinkronizacije izvora. Bez ključa: 404.
