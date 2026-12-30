import type { Podaci } from "../data";
import { broj, escapeHtml, eur, eurKratko, postotak } from "../format";
import {
  csvIznos, poveziSortiranje, preuzmiCsv, pretraziRedke, sortirajRedke,
  zaglavljeTabliceHtml, type Poredak, type Stupac,
} from "../ui";
import type { Prekoracenje } from "../types";

const KORAK = 50;
/** Popis bez plana služi kao ilustracija, cijeli je u plan.json. */
const BEZ_PLANA_PRIKAZ = 25;

/**
 * Omjer se crta trakom do 100 %, a preko toga posebnom bojom. Bez gornje
 * granice bi stavka na 1400 % razvukla sve ostale u ništa.
 */
function trakaHtml(omjer: number): string {
  const sirina = Math.min(omjer, 100);
  const preko = omjer > 100;
  return `<span class="omjer" role="presentation">
    <span class="omjer__ispuna${preko ? " omjer__ispuna--preko" : ""}" style="width:${sirina.toFixed(1)}%"></span>
  </span>`;
}

export function prikaziPlan(cilj: HTMLElement, podaci: Podaci): void {
  const { plan } = podaci;
  const godine = Object.keys(plan.godine).sort();
  let odabrana = godine[godine.length - 1] ?? "";
  let upit = "";
  let prikazano = KORAK;
  const poredak: Poredak = { kljuc: "razlika", silazno: true };

  const stupci: Stupac<Prekoracenje>[] = [
    { kljuc: "program_naziv", naziv: "Program", vrijednost: (r) => r.program_naziv },
    { kljuc: "ekonomska_naziv", naziv: "Vrsta rashoda", vrijednost: (r) => r.ekonomska_naziv },
    { kljuc: "razdjel", naziv: "Ured", vrijednost: (r) => r.razdjel },
    { kljuc: "plan", naziv: "Plan", broj: true, vrijednost: (r) => r.plan },
    { kljuc: "isplaceno", naziv: "Isplaćeno", broj: true, vrijednost: (r) => r.isplaceno },
    { kljuc: "razlika", naziv: "Razlika", broj: true, vrijednost: (r) => r.razlika },
  ];

  cilj.innerHTML = `
    <div class="omotac">
      <div class="zaglavlje-stranice">
        <h1 class="naslov-stranice">Plan i izvršenje</h1>
        <p class="datum-podataka">Koliko je od planiranog stvarno plaćeno s gradskog računa</p>
      </div>

      <div class="prekidaci" id="izbor-godine" role="group" aria-label="Odabir godine"
           style="margin-bottom:16px">
        ${godine.map((g) => `<button type="button" data-godina="${escapeHtml(g)}"
          aria-pressed="${g === odabrana}">${escapeHtml(g)}.</button>`).join("")}
      </div>

      <div class="brojke" id="brojke"></div>

      <p class="upozorenje" id="opseg"></p>

      <section class="odjeljak">
        <div class="odjeljak__zaglavlje">
          <h2>Po vrsti rashoda</h2>
          <span class="sitno">Trideset najvećih stavki plana</span>
        </div>
        <div class="tablica-okvir">
          <table>
            <thead><tr>
              <th>Vrsta rashoda</th>
              <th class="broj">Plan</th>
              <th class="broj">Isplaćeno</th>
              <th class="broj">Omjer</th>
              <th style="width:22%"></th>
            </tr></thead>
            <tbody id="ekonomska"></tbody>
          </table>
        </div>
      </section>

      <section class="odjeljak">
        <div class="odjeljak__zaglavlje">
          <h2>Plaćeno više nego planirano</h2>
          <span class="sitno" id="sazetak-preko"></span>
        </div>
        <div class="filtri">
          <input type="search" class="polje" id="pretraga"
            placeholder="Pretraži po programu, vrsti rashoda ili uredu"
            aria-label="Pretraga prekoračenja" autocomplete="off" />
          <span class="sitno" id="sazetak"></span>
          <button type="button" class="gumb gumb--malo" id="preuzmi" style="margin-left:auto">Preuzmi CSV</button>
        </div>
        <div class="tablica-okvir">
          <table>
            <thead id="zaglavlje"></thead>
            <tbody id="tablica"></tbody>
          </table>
        </div>
        <p style="text-align:center;margin-top:14px" id="jos-okvir"></p>
      </section>

      <section class="odjeljak" id="bez-plana"></section>

      <section class="odjeljak">
        <h2>Kako čitati ove brojke</h2>
        <ul class="napomene">
          ${plan.napomene.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}
        </ul>
      </section>
    </div>`;

  const brojke = cilj.querySelector<HTMLElement>("#brojke")!;
  const opseg = cilj.querySelector<HTMLElement>("#opseg")!;
  const ekonomska = cilj.querySelector<HTMLElement>("#ekonomska")!;
  const tijelo = cilj.querySelector<HTMLElement>("#tablica")!;
  const zaglavlje = cilj.querySelector<HTMLElement>("#zaglavlje")!;
  const sazetak = cilj.querySelector<HTMLElement>("#sazetak")!;
  const sazetakPreko = cilj.querySelector<HTMLElement>("#sazetak-preko")!;
  const pretraga = cilj.querySelector<HTMLInputElement>("#pretraga")!;
  const josOkvir = cilj.querySelector<HTMLElement>("#jos-okvir")!;
  const bezPlana = cilj.querySelector<HTMLElement>("#bez-plana")!;

  const zaGodinu = () => plan.godine[odabrana];
  const filtrirani = (): Prekoracenje[] =>
    pretraziRedke(zaGodinu()?.prekoracenja ?? [], stupci, upit);

  cilj.querySelector("#izbor-godine")!.addEventListener("click", (e) => {
    const gumb = (e.target as HTMLElement).closest<HTMLButtonElement>("button[data-godina]");
    if (!gumb?.dataset.godina) return;
    for (const b of cilj.querySelectorAll<HTMLButtonElement>("button[data-godina]")) {
      b.setAttribute("aria-pressed", String(b === gumb));
    }
    odabrana = gumb.dataset.godina;
    prikazano = KORAK;
    crtaj();
  });

  cilj.querySelector("#preuzmi")!.addEventListener("click", () => {
    const stavke = sortirajRedke(filtrirani(), stupci, poredak);
    preuzmiCsv(
      ["prekoracenja", odabrana, upit.trim().replace(/\s+/g, "-")].filter(Boolean).join("-"),
      ["program", "vrsta_rashoda", "ured", "plan_eur", "isplaceno_eur", "razlika_eur", "omjer_posto"],
      stavke.map((p) => [p.program_naziv, p.ekonomska_naziv, p.razdjel,
        csvIznos(p.plan), csvIznos(p.isplaceno), csvIznos(p.razlika), csvIznos(p.omjer)])
    );
  });

  poveziSortiranje(zaglavlje, stupci, poredak, () => {
    prikazano = KORAK;
    crtaj();
  });

  pretraga.addEventListener("input", () => {
    upit = pretraga.value;
    prikazano = KORAK;
    crtaj();
  });

  function crtaj(): void {
    const g = zaGodinu();
    if (!g) {
      brojke.innerHTML = "";
      opseg.textContent = "Za odabranu godinu nema plana.";
      return;
    }

    brojke.innerHTML = `
      <div class="brojka">
        <p class="brojka__oznaka">Plan rashoda</p>
        <div class="brojka__vrijednost">${escapeHtml(eurKratko(g.plan_ukupno))}</div>
        <p class="brojka__dodatak">uključuje škole, vrtiće i ustanove</p>
      </div>
      <div class="brojka">
        <p class="brojka__oznaka">Isplaćeno s gradskog računa</p>
        <div class="brojka__vrijednost">${escapeHtml(eurKratko(g.isplaceno_ukupno))}</div>
        <p class="brojka__dodatak">${escapeHtml(odabrana)}.</p>
      </div>
      <div class="brojka">
        <p class="brojka__oznaka">Omjer</p>
        <div class="brojka__vrijednost">${escapeHtml(g.udio_isplacenog === null ? "—" : postotak(g.udio_isplacenog))}</div>
        <p class="brojka__dodatak">nije mjera potrošenosti proračuna</p>
      </div>`;

    opseg.textContent =
      "Plan obuhvaća i ustanove, a isplate samo gradski račun, pa omjer ispod 100 % " +
      "ne znači da sredstva nisu potrošena. Usporedive su stavke međusobno, ne ukupni iznos.";

    ekonomska.innerHTML = g.po_ekonomskoj.map((e) => `<tr>
      <td><span class="oznaka-sifra">${escapeHtml(e.sifra)}</span>${escapeHtml(e.naziv)}</td>
      <td class="broj">${escapeHtml(eur(e.plan))}</td>
      <td class="broj">${escapeHtml(eur(e.isplaceno))}</td>
      <td class="broj${e.omjer !== null && e.omjer > 100 ? " iznad-plana" : ""}">${
        escapeHtml(e.omjer === null ? "—" : postotak(e.omjer))}</td>
      <td>${e.omjer === null ? "" : trakaHtml(e.omjer)}</td>
    </tr>`).join("");

    sazetakPreko.textContent =
      `${broj(g.prekoracenja_broj)} stavki · ${eurKratko(g.prekoracenja_iznos)} iznad plana`;

    const svi = g.prekoracenja;
    const stavke = sortirajRedke(filtrirani(), stupci, poredak);
    const vidljive = stavke.slice(0, prikazano);
    zaglavlje.innerHTML = zaglavljeTabliceHtml(stupci, poredak);
    sazetak.textContent = upit.trim()
      ? `${broj(stavke.length)} od ${broj(svi.length)} stavki`
      : `${broj(svi.length)} stavki`;

    tijelo.innerHTML = vidljive.length
      ? vidljive.map((p) => `<tr>
          <td><span class="oznaka-sifra">${escapeHtml(p.program_sifra)}</span>${escapeHtml(p.program_naziv)}</td>
          <td class="sitno">${escapeHtml(p.ekonomska_naziv)}</td>
          <td class="sitno">${escapeHtml(p.razdjel)}</td>
          <td class="broj">${escapeHtml(eur(p.plan))}</td>
          <td class="broj">${escapeHtml(eur(p.isplaceno))}</td>
          <td class="broj iznad-plana">${escapeHtml(eur(p.razlika))}</td>
        </tr>`).join("")
      : `<tr><td colspan="6" class="prazno">Nema rezultata.</td></tr>`;

    josOkvir.innerHTML = stavke.length > prikazano
      ? `<button type="button" class="gumb" id="jos">Prikaži još ${
          escapeHtml(broj(Math.min(KORAK, stavke.length - prikazano)))}</button>`
      : "";
    josOkvir.querySelector("#jos")?.addEventListener("click", () => {
      prikazano += KORAK;
      crtaj();
    });

    bezPlana.innerHTML = g.bez_plana_broj
      ? `<div class="odjeljak__zaglavlje">
           <h2>Isplate bez stavke u planu</h2>
           <span class="sitno">${escapeHtml(broj(g.bez_plana_broj))} stavki · ${escapeHtml(eurKratko(g.bez_plana_iznos))}${
             g.bez_plana.length > BEZ_PLANA_PRIKAZ ? ` · prikazano najvećih ${BEZ_PLANA_PRIKAZ}` : ""}</span>
         </div>
         <p class="uvod">Kombinacije programa i vrste rashoda kojih u objavljenom planu nema.
           Najčešći razlog su izmjene proračuna tijekom godine.</p>
         <div class="tablica-okvir">
           <table>
             <thead><tr><th>Program</th><th>Vrsta rashoda</th><th class="broj">Isplaćeno</th></tr></thead>
             <tbody>${g.bez_plana.slice(0, BEZ_PLANA_PRIKAZ).map((b) => `<tr>
               <td class="sitno">${escapeHtml(b.program_sifra)}</td>
               <td class="sitno">${escapeHtml(b.ekonomska_sifra)}</td>
               <td class="broj">${escapeHtml(eur(b.isplaceno))}</td>
             </tr>`).join("")}</tbody>
           </table>
         </div>`
      : "";
  }

  crtaj();
}
