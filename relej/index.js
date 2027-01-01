// Relej prema API-ju platforme Otvoreno. Vidi wrangler.jsonc za razlog.

const IZVOR = "api.otvorenigrad.hr";
const DOPUSTEN_PREFIKS = "/itransparentnost/";
const TENANT = "grad-zagreb";
const REGIJA = "eeur";

/** Usporedba koja ne odaje duljinu podudaranja kroz vrijeme izvršavanja. */
function kljucOdgovara(dani, ocekivani) {
  if (typeof dani !== "string" || typeof ocekivani !== "string") return false;
  if (dani.length !== ocekivani.length) return false;
  let razlika = 0;
  for (let i = 0; i < dani.length; i++) {
    razlika |= dani.charCodeAt(i) ^ ocekivani.charCodeAt(i);
  }
  return razlika === 0;
}

/** Jedini dio koji stvarno zove izvor. Vrti se unutar Durable Objecta. */
async function prema_izvoru(putanja, upit, prihvat) {
  const odg = await fetch(`https://${IZVOR}${putanja}${upit}`, {
    headers: {
      "LC-Tenant": TENANT,
      "Accept": prihvat || "application/json",
      "User-Agent": "Transparentnost+/1.0 (otvoreni podaci Grada Zagreba)",
    },
  });
  const tijelo = await odg.arrayBuffer();
  return new Response(tijelo, {
    status: odg.status,
    headers: {
      "content-type": odg.headers.get("content-type") || "application/octet-stream",
      "x-relej-colo": (odg.cf && odg.cf.colo) || "",
    },
  });
}

export class Sidro {
  async fetch(zahtjev) {
    const u = new URL(zahtjev.url);
    return prema_izvoru(
      u.searchParams.get("p"),
      u.searchParams.get("q") || "",
      zahtjev.headers.get("x-prihvat"),
    );
  }
}

export default {
  async fetch(zahtjev, okolina) {
    const u = new URL(zahtjev.url);

    // Bez ispravnog ključa relej se ponaša kao da ga nema. 404, ne 403 — da ne
    // potvrđuje postojanje onome tko nagađa.
    if (!okolina.RELEJ_KLJUC ||
        !kljucOdgovara(zahtjev.headers.get("x-relej-kljuc"), okolina.RELEJ_KLJUC)) {
      return new Response("Not found", { status: 404 });
    }
    // Pohrana dnevnog zapisa. Dijelovi idu pojedinačno, da Worker nikad ne drži
    // cijeli zapis u memoriji: "popis" nosi broj dijelova, "dio/<n>" sadržaj.
    if (u.pathname === "/zapis/popis" || u.pathname.startsWith("/zapis/dio/")) {
      const kljuc = u.pathname.slice("/zapis/".length);
      if (zahtjev.method === "PUT") {
        await okolina.ZAPIS.put(kljuc, zahtjev.body);
        return new Response("ok\n");
      }
      if (zahtjev.method === "GET") {
        const v = await okolina.ZAPIS.get(kljuc, { type: "stream" });
        if (!v) return new Response("Nema zapisa", { status: 404 });
        return new Response(v, {
          headers: { "content-type": "application/octet-stream" },
        });
      }
      return new Response("Method not allowed", { status: 405 });
    }

    // Relej smije samo prema gradskom API-ju, da ne posluži kao otvoreni proxy.
    if (!u.pathname.startsWith(DOPUSTEN_PREFIKS)) {
      return new Response("Not found", { status: 404 });
    }

    // Worker se vrti blizu pozivatelja, a pozivatelj je GitHub u Americi, koju
    // izvor odbija. Durable Object s oznakom regije premješta izvršavanje u
    // Europu — provjereno: bez toga Chicago i 403, s time Bukurešt i 200.
    const sidro = okolina.SIDRO.get(
      okolina.SIDRO.idFromName("izvor"),
      { locationHint: REGIJA },
    );
    const unutarnji = new URL("https://sidro/");
    unutarnji.searchParams.set("p", u.pathname);
    unutarnji.searchParams.set("q", u.search);
    return sidro.fetch(unutarnji.toString(), {
      headers: { "x-prihvat": zahtjev.headers.get("accept") || "" },
    });
  },
};
