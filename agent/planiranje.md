# Dnevno planiranje

Planer se pokreće jednom dnevno, prije jutra. Posao: pogledati šta se desilo, ocijeniti kuda ide i
napisati naredna tri do četiri dana. Automatski plan već postoji (`"by": "auto"`), a tvoj ga zamjenjuje.

## Koraci

1. `python3 tools/gtx.py status --json` i `status`. Pogledaj posljednjih sedam dana događaja i bilješke.
2. Odgovori sebi: Drži li ritam? Raste li svaka vještina ili se nešto vuče? Koje greške se ponavljaju? Je li plan bio prelagan, pretežak ili predug?
3. Napiši fajlove `data/plan/GGGG-MM-DD.json` za sutra i još dva do tri dana. Današnji dan mijenjaj samo ako još nije počeo.
4. Provjeri ima li sadržaja za ono što planiraš. Ako nema, napravi ga ([sadrzaj.md](sadrzaj.md)).
5. Pripremi najviše dvije Telegram poruke dnevno.
6. `python3 tools/gtx.py check`, pa commit i push. Poruka commita: šta si promijenio i zašto.

Ako se od prošlog planiranja ništa nije desilo i plan pokriva naredna tri dana, ne mijenjaj ništa i završi.

## Kako odlučivati

- **Prvo dokaz, pa lekcija.** Ako ima znakova da nešto zna, zakaži ispit bloka (`exam:a1.grammar`). Lekcije su za ono što ne zna.
- **Kasni:** smanji i skrati, ne gomilaj. Zaostalo rasporedi, a ono što više nije bitno izbaci. Poslije tri prazna dana počni zadatkom od pet minuta.
- **„Radiš, ali se ne pomjeraš“:** promijeni način, a ne količinu. Umjesto iste provjere uzmi razgovor, drugačiji tekst ili drugi redoslijed.
- **Ide mu dobro:** ubrzaj i preskači. Dosada je veći rizik od težine.
- Svake sedmice bar dva zadatka sa govorom i jedan sa pisanjem. Najslabija vještina dobija najviše.
- `words` svaki dan. Ukupno vrijeme drži oko `pace.minutes_per_day`, najviše 5 minuta preko.
- Cilj, minute i datum u `data/profile.json` mijenja samo učenik. Ti možeš predložiti.

## Plan za jedan dan

```json
{
  "date": "2026-12-29",
  "by": "claude",
  "focus": "Pitanja bez zapinjanja",
  "note": "Juče si tri puta izostavio do, pa danas samo to.",
  "tasks": [
    {"id": "2026-12-29-1", "ref": "words", "title": "Riječi", "minutes": 8, "where": "site", "why": "Devet riječi čeka."},
    {"id": "2026-12-29-2", "ref": "lesson:a1.grammar.questions", "title": "Lekcija: Kako pitati", "minutes": 15, "where": "site", "why": "Izostavljaš do u pitanjima."}
  ]
}
```

`ref` može biti: `placement`, `words`, `exam:<nivo>.<vještina>`, `lesson:<stavka>`, `practice:<stavka>`,
`text:<tekst>`, `agent:<stavka>`. Za `agent:` je `where` uvijek `agent`. `note` i `why` su javni i kratki,
pišu se učeniku i navode konkretan razlog.

## Telegram: `data/telegram/queue.json`

Lista poruka. Svaka ima `id` (jedinstven), `at` (lokalno vrijeme) i tačno jedno od:

```json
[
  {"id": "2026-12-29-a", "at": "2026-12-29T13:30", "quiz": "a1.grammar.questions.03"},
  {"id": "2026-12-29-b", "at": "2026-12-29T20:00", "ask": {"en": "What did you cook today?", "bs": "Šta si danas kuhao?", "starter": "Today I cooked ..."}},
  {"id": "2026-12-30-a", "at": "2026-12-30T12:00", "text": "Tri dana zaredom bez greške kod članova. Sutra ispit."}
]
```

Bot već sam šalje jutarnji plan, kviz, podsjetnik i lično pitanje. Red čekanja je za ono što samo ti znaš.
Stavke starije od dva dana obriši. Ne šalji između 21 i 8 sati.

Ako je učenik uključio čuvanje tekstova, njegovi odgovori su u bilješkama događaja `checkin`.
Pošalji mu ispravku kao `text`: njegova rečenica, ispravna rečenica, razlog u pet riječi.
Tekst poruke je javan, pa lične detalje izostavi.
