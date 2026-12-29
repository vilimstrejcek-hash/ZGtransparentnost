#!/bin/bash
# Osvježi podatke: dohvati zadnje dane, provjeri ih i izgradi stranicu.
#
# Pokreće ga launchd jednom dnevno (hr.transparentnost.osvjezi). API platforme
# Otvoreno odbija adrese podatkovnih centara, pa ovo ne može raditi na GitHubu
# nego samo s obične veze — vidi .github/workflows/osvjezi-podatke.yml.
#
# Objavljuje se tek ako je svaki dan u prozoru potvrđen prema iznosu koji API
# sam prijavljuje. Raniji je radni tok umjesto toga tražio da broj isplata ne
# padne, što je sada pogrešno: kad Grad povuče isplatu, brojka padne s razlogom.
#
#   PROZOR=45   koliko se zadnjih dana ponovno provjerava
#   PUSH=1      pošalji na GitHub (time se objavljuje i na Cloudflareu)

set -uo pipefail

KORIJEN="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$KORIJEN" || exit 1

PYTHON="$KORIJEN/.venv/bin/python"
PROZOR="${PROZOR:-45}"
PUSH="${PUSH:-0}"

echo "=== $(date '+%Y-%m-%d %H:%M:%S') — osvježavanje, prozor $PROZOR dana ==="

if [ ! -x "$PYTHON" ]; then
    echo "GREŠKA: nema $PYTHON"
    exit 1
fi

# 1. Dohvat. --iznova je nužan: bez njega bi se već potvrđeni dani preskočili,
#    pa se povučene isplate nikad ne bi primijetile.
if ! "$PYTHON" scripts/dohvat.py --zadnjih "$PROZOR" --iznova; then
    echo "GREŠKA: dohvat nije uspio. Ne gradim — ostaje zadnje ispravno stanje."
    exit 1
fi

# 2. Granica objave: zadnji potvrđen dan koji ima isplata. Prazni dani na kraju
#    (blagdan, vikend, ili dan koji Grad još nije objavio) se ne objavljuju, da
#    stranica ne prikaže nulu kao činjenicu.
ZADNJI_DAN="$("$PYTHON" - <<'PY'
import json
from pathlib import Path
d = json.loads(Path("Data za prototip/api/dani/potvrda.json").read_text(encoding="utf-8"))["dani"]
imaju = [k for k, z in sorted(d.items()) if z.get("potvrdjen") and z.get("redaka")]
print(imaju[-1] if imaju else "")
PY
)"

if [ -z "$ZADNJI_DAN" ]; then
    echo "GREŠKA: ne mogu utvrditi zadnji potvrđen dan."
    exit 1
fi

# 3. Zaštita: nijedan dan do granice ne smije biti nepotvrđen.
if ! "$PYTHON" - "$ZADNJI_DAN" <<'PY'; then
import json, sys
from pathlib import Path
granica = sys.argv[1]
d = json.loads(Path("Data za prototip/api/dani/potvrda.json").read_text(encoding="utf-8"))["dani"]
loši = [k for k, z in sorted(d.items()) if k <= granica and not z.get("potvrdjen")]
if loši:
    print(f"  {len(loši)} dana nije potvrđeno, prvi {loši[0]}", file=sys.stderr)
    sys.exit(1)
print(f"  svi dani do {granica} su potvrđeni")
PY
    echo "GREŠKA: podaci nisu potvrđeni. Ne objavljujem."
    echo "Popravi s: .venv/bin/python scripts/dohvat.py --popravi"
    exit 1
fi

# 4. Gradnja.
export ZADNJI_DAN
echo "Gradim do $ZADNJI_DAN"
for korak in build_data build_isplate build_ustanove build_plan build_preuzimanje; do
    if ! "$PYTHON" "scripts/$korak.py"; then
        echo "GREŠKA: $korak nije uspio. public/data je možda nedovršen —"
        echo "vrati ga s: git checkout -- public/data"
        exit 1
    fi
done

# 5. Commit. Samo podaci; promjene u kodu ostaju tebi.
git add public/data
if git diff --cached --quiet; then
    echo "Nema novih podataka."
    exit 0
fi

DAN_HR="$(date -j -f "%Y-%m-%d" "$ZADNJI_DAN" "+%-d. %-m. %Y." 2>/dev/null || echo "$ZADNJI_DAN")"
git commit -q -m "Osvježi podatke do ${DAN_HR}

Dohvaćeno i provjereno dan po dan prema iznosu koji API prijavljuje."
echo "Commitano: $(git log --oneline -1)"

if [ "$PUSH" = "1" ]; then
    if git push; then
        echo "Poslano na GitHub."
    else
        echo "GREŠKA: push nije uspio. Commit stoji lokalno."
        exit 1
    fi
else
    echo "Nije poslano (PUSH=0). Pošalji s: git push"
fi
