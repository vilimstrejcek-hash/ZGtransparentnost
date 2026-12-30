import type { Podaci } from "../data";
import { broj, escapeHtml, eur, eurKratko } from "../format";
import {
  csvIznos, poveziSortiranje, preuzmiCsv, pretraziRedke, sortirajRedke,
  zaglavljeTabliceHtml, type Poredak, type Stupac,
} from "../ui";
import type { Prekoracenje } from "../types";

const KORAK = 50;

/**
 * Prikazuje se samo ono što je usporedivo.
 *
 * Plan je konsolidiran i obuhvaća ustanove, a isplate su samo s gradskog
 * računa, pa omjer ukupnog plana i ukupnih isplata ne znači ništa — kao ni
 * omjer po vrsti rashoda. Zato ih ovdje nema.
 *
 * Prekoračenje je usporedivo: ako isplate s gradskog računa same premaše
 * planiranu stavku, premašile su je. To što ne vidimo i potrošnju ustanova
 * čini brojku manjom nego što jest, nikad većom.
 */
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
        <p class="datum-podataka">Stavke na kojima su isplate premašile planirano</p>
      </div>

      <div class="prekidaci" id="izbor-godine" role="group" aria-label="Odabir godine"
           style="margin-bottom:16px">
        ${godine.map((g) => `<button type="button" data-godina="${escapeHtml(g)}"
          aria-pressed="${g === odabrana}">${escapeHtml(g)}.</button>`).join("")}
      </div>

      <div class="brojke" id="brojke"></div>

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
    </div>`;

  const brojke = cilj.querySelector<HTMLElement>("#brojke")!;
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
      return;
    }

    brojke.innerHTML = `
      <div class="brojka">
        <p class="brojka__oznaka">Stavki iznad plana</p>
        <div class="brojka__vrijednost">${escapeHtml(broj(g.prekoracenja_broj))}</div>
        <p class="brojka__dodatak">${escapeHtml(odabrana)}.</p>
      </div>
      <div class="brojka">
        <p class="brojka__oznaka">Iznad planiranog</p>
        <div class="brojka__vrijednost">${escapeHtml(eurKratko(g.prekoracenja_iznos))}</div>
        <p class="brojka__dodatak">zbroj razlika</p>
      </div>
      <div class="brojka">
        <p class="brojka__oznaka">Bez stavke u planu</p>
        <div class="brojka__vrijednost">${escapeHtml(eurKratko(g.bez_plana_iznos))}</div>
        <p class="brojka__dodatak">${escapeHtml(broj(g.bez_plana_broj))} stavki</p>
      </div>`;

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
           <span class="sitno">${escapeHtml(broj(g.bez_plana_broj))} stavki · ${escapeHtml(eurKratko(g.bez_plana_iznos))}</span>
         </div>
         <div class="tablica-okvir">
           <table>
             <thead><tr><th>Program</th><th>Vrsta rashoda</th><th class="broj">Isplaćeno</th></tr></thead>
             <tbody>${g.bez_plana.map((b) => `<tr>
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
