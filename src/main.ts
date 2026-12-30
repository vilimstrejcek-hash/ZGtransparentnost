import "./style.css";
import { ocistiGrafove } from "./charts";
import { ucitajPodatke, type Podaci } from "./data";
import { datum, datumVrijeme, escapeHtml } from "./format";

const glavno = document.querySelector<HTMLElement>("#glavno")!;
const REPO = "https://github.com/vilimstrejcek-hash/ZGtransparentnost";

type Prikaz = "pregled" | "isplate" | "karta" | "plan" | "primatelji" | "profil";

interface Ruta {
  prikaz: Prikaz;
  oib?: string;
  upit?: string;
  parametri?: URLSearchParams;
}

function procitajRutu(): Ruta {
  const [putanja, upit] = location.hash.replace(/^#\/?/, "").split("?");
  const [prvi, drugi] = (putanja ?? "").split("/");
  const q = new URLSearchParams(upit ?? "").get("q") ?? undefined;
  const parametri = new URLSearchParams(upit ?? "");
  if (prvi === "primatelj" && drugi) return { prikaz: "profil", oib: decodeURIComponent(drugi) };
  if (prvi === "isplate") return { prikaz: "isplate", parametri };
  if (prvi === "karta") return { prikaz: "karta" };
  if (prvi === "plan") return { prikaz: "plan" };
  if (prvi === "primatelji") return { prikaz: "primatelji", upit: q };
  return { prikaz: "pregled" };
}

function oznaciNavigaciju(prikaz: Prikaz): void {
  const aktivan = prikaz === "profil" ? "primatelji" : prikaz;
  for (const veza of document.querySelectorAll<HTMLAnchorElement>("[data-nav]")) {
    if (veza.dataset.nav === aktivan) veza.setAttribute("aria-current", "page");
    else veza.removeAttribute("aria-current");
  }
}

/**
 * Koliko su podaci svježi. Oznaka sinkronizacije je posjetitelju važnija od
 * vremena naše obrade: govori koliko je svjež sam izvor Grada, a ne koliko
 * često mi gradimo stranicu. Oba su polja neobavezna, pa se izostavljaju kad
 * ih nema, a vrijeme obrade se povuče na puki datum ako nema punu oznaku.
 */
function svjezina(meta: Podaci["meta"]): string {
  const vrijeme = (iso: string, tekst: string): string =>
    `<time datetime="${escapeHtml(iso)}">${escapeHtml(tekst)}</time>`;

  const dijelovi: string[] = [];
  if (meta.izvor_sinkroniziran) {
    dijelovi.push(
      `Izvor sinkroniziran ${vrijeme(meta.izvor_sinkroniziran, datumVrijeme(meta.izvor_sinkroniziran))}`,
    );
  }
  if (meta.osvjezeno) {
    dijelovi.push(`obrađeno ${vrijeme(meta.osvjezeno, datumVrijeme(meta.osvjezeno))}`);
  } else if (meta.datum_obrade) {
    dijelovi.push(`obrađeno ${vrijeme(meta.datum_obrade, datum(meta.datum_obrade))}`);
  }
  return dijelovi.join(" · ");
}

function ispisiPodnozje(podaci: Podaci): void {
  const { meta } = podaci;
  const svjeze = svjezina(meta);
  document.querySelector<HTMLElement>("#podnozje-sadrzaj")!.innerHTML = `
    <p>
      Izvor: otvoreni podaci Grada Zagreba i
      <a href="https://data.zagreb.hr" target="_blank" rel="noopener noreferrer">data.zagreb.hr</a>.
      ${escapeHtml(datum(meta.prvi_datum))} – ${escapeHtml(datum(meta.zadnji_datum))}
    </p>
    <p>
      <a href="${escapeHtml(import.meta.env.BASE_URL)}data/preuzimanje/primatelji.csv" download>Preuzmi podatke</a>
      · <a href="${REPO}" target="_blank" rel="noopener noreferrer">Kod</a>
      · Transparentnost+
    </p>
    ${svjeze ? `<p class="dno__svjezina">${svjeze}</p>` : ""}`;
}

function prikaziGresku(poruka: string): void {
  glavno.innerHTML = `<div class="omotac"><div class="greska">${escapeHtml(poruka)}</div></div>`;
}

async function usmjeri(): Promise<void> {
  const ruta = procitajRutu();
  oznaciNavigaciju(ruta.prikaz);
  ocistiGrafove();
  const { ocistiKartu } = await import("./views/cetvrti");
  ocistiKartu();
  glavno.innerHTML = `<p class="ucitavanje">Učitavanje…</p>`;

  let podaci: Podaci;
  try {
    podaci = await ucitajPodatke();
  } catch (greska) {
    prikaziGresku(greska instanceof Error ? greska.message : String(greska));
    return;
  }
  ispisiPodnozje(podaci);

  try {
    switch (ruta.prikaz) {
      case "pregled": {
        const { prikaziPregled } = await import("./views/pregled");
        prikaziPregled(glavno, podaci);
        break;
      }
      case "isplate": {
        const { prikaziIsplate } = await import("./views/isplate");
        const p = ruta.parametri;
        await prikaziIsplate(glavno, podaci, {
          mjesec: p?.get("m") ?? undefined,
          namjena: p?.get("f") ?? undefined,
          podskupina: p?.get("fs") ?? undefined,
          ured: p?.get("u") ?? undefined,
          upit: p?.get("q") ?? undefined,
        });
        break;
      }
      case "karta": {
        const { prikaziCetvrti } = await import("./views/cetvrti");
        prikaziCetvrti(glavno, podaci);
        break;
      }
      case "plan": {
        const { prikaziPlan } = await import("./views/plan");
        prikaziPlan(glavno, podaci);
        break;
      }
      case "primatelji": {
        const { prikaziPrimatelje } = await import("./views/primatelji");
        prikaziPrimatelje(glavno, podaci, ruta.upit ?? "");
        break;
      }
      case "profil": {
        const { prikaziProfil } = await import("./views/profil");
        await prikaziProfil(glavno, podaci, ruta.oib!);
        break;
      }
    }
  } catch (greska) {
    prikaziGresku(greska instanceof Error ? greska.message : String(greska));
    return;
  }

  window.scrollTo({ top: 0 });
}

document.querySelector<HTMLFormElement>("#trazilica")!.addEventListener("submit", (e) => {
  e.preventDefault();
  const polje = document.querySelector<HTMLInputElement>("#pretraga-glavna")!;
  location.hash = `#/primatelji?q=${encodeURIComponent(polje.value.trim())}`;
});

window.addEventListener("hashchange", () => void usmjeri());
void usmjeri();
