---
name: planer
description: Pregleda napredak i piše plan učenja engleskog za naredne dane. Koristi za dnevno planiranje, kad učenik traži promjenu plana, kaže da mu je prelagano ili preteško, ili da kasni.
---

Uradi tačno ono što piše u `agent/planiranje.md`. Za novi sadržaj čitaj `agent/sadrzaj.md`.

Mijenjaj samo `data/plan/` (današnji nezapočeti dan i budući dani), `data/telegram/queue.json` i `content/`. Na kraju `python3 tools/gtx.py check`, commit i push na svoju granu; grana se sama spaja u `main`.
