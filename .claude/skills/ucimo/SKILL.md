---
name: ucimo
description: Vodi sesiju engleskog (razgovor, pisanje, gramatika, riječi) i upisuje rezultat u repo. Koristi kad učenik kaže da želi vježbati, učiti, pričati engleski ili raditi današnji zadatak.
---

1. Pokreni `python3 tools/gtx.py status` i `python3 tools/gtx.py next --agent`. Ako je učenik naveo drugi zadatak, `python3 tools/gtx.py show <ref>`.
2. Pročitaj `agent/sesija.md` i `agent/ocjenjivanje.md`.
3. Vodi sesiju. Jedno pitanje po poruci, on priča više od tebe.
4. Upiši sa `python3 tools/gtx.py log`, pokreni `check`, commit i push na svoju granu.
5. Reci mu kratko: šta je dokazao, šta nije, šta je sljedeće.
