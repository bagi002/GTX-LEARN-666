#!/usr/bin/env bash
# Spaja granu agenta u main, ali samo ako mijenja isključivo podatke i sadržaj.
# Pokreće se verzija iz main-a, tako da grana ne može sama sebi promijeniti pravila.
set -euo pipefail
branch="$1"

git fetch --quiet origin "$branch"
tip=$(git rev-parse FETCH_HEAD)
changes=$(git diff --name-status --no-renames "origin/main...$tip")
if [ -z "$changes" ]; then
  echo "Grana nema ništa novo."
  exit 0
fi

while IFS=$'\t' read -r kind path; do
  case "$path" in
    data/events/*)
      if [ "$kind" != "A" ]; then
        echo "::error::$path je istorija i ne smije se mijenjati ni brisati."
        exit 1
      fi ;;
    data/profile.json)
      echo "::notice::Grana mijenja profil (cilj, tempo), pa čeka da je vlasnik sam spoji."
      exit 0 ;;
    data/*|content/*) ;;
    *)
      echo "::notice::Grana mijenja i $path, pa čeka da je vlasnik sam spoji."
      exit 0 ;;
  esac
done <<< "$changes"

git config user.name "gtx-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git merge --quiet --no-ff --no-edit -X theirs -m "Spoji $branch" "$tip"
python3 tools/gtx.py check
python3 tools/gtx.py plan
bash .github/scripts/save.sh "Osvježi stanje poslije $branch" --always
