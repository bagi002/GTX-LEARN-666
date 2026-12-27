#!/usr/bin/env bash
# Upiše promjene iz data/ u main, obnovi STATUS.md i osvježi sajt.
# Upotreba: save.sh "poruka" [--always]   (--always: obnovi stanje i kad nema novih podataka)
set -euo pipefail
message="$1"

git config user.name "gtx-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

git add data
if git diff --cached --quiet && [ "${2:-}" != "--always" ]; then
  echo "Nema promjena."
  exit 0
fi

python3 tools/gtx.py check
python3 tools/gtx.py status-file
git add STATUS.md
if ! git diff --cached --quiet; then
  git commit --quiet -m "$message"
fi

for try in 1 2 3 4 5; do
  if git push --quiet origin HEAD:main; then
    gh workflow run pages.yml --ref main
    exit 0
  fi
  # neko je u međuvremenu upisao nešto drugo; događaji su zasebni fajlovi, pa se lako spajaju
  sleep $((try * 3))
  git fetch --quiet origin main
  git merge --quiet --no-edit -X ours FETCH_HEAD
done
echo "::error::Ne mogu upisati u main poslije pet pokušaja."
exit 1
