# GTX engleski

Centralna baza za učenje engleskog: šta je dokazano, da li kasnim, šta je sljedeće. Čitaju je i dopunjavaju
sajt, Telegram bot i svaki agent s kojim vježbam.

**Sajt:** https://bagi002.github.io/GTX-LEARN-666/ · **Trenutno stanje:** [STATUS.md](STATUS.md)

## Kako radi

- **Krećem od nule.** Mapa znanja ima 121 stavku od A1 do B2. Svaka je nedokazana dok je ne potvrdim tačnim odgovorima. Pogađanje se oduzima, a dokazi vremenom blijede.
- **Šest odvojenih vještina:** vokabular, gramatika, čitanje, slušanje, govor, pisanje.
- **Kasnim li?** Poredi se dogovoreno i odrađeno vrijeme u posljednje dvije sedmice, i posebno da li znanje stvarno raste.
- **Plan** stoji nekoliko dana unaprijed. Automatski se popunjava, a Claude ga jednom dnevno pregleda i ispravlja.

## Podešavanje

1. **Spoji sistem u `main`.** Automatika radi samo odatle.
2. **Uključi sajt:** Settings → Pages → Source: **GitHub Actions**. Zatim Actions → *Sajt* → *Run workflow*.
3. **Telegram:**
   1. U Telegramu piši `@BotFather`, pošalji `/newbot` i sačuvaj token koji dobiješ.
   2. Settings → Secrets and variables → Actions → *New repository secret*, ime `TELEGRAM_BOT_TOKEN`, vrijednost je token. Token nikad ne piši u repo, Issue ni razgovor.
   3. Svom botu pošalji `/start`, pa odmah Actions → *Telegram bot* → *Run workflow*. Bot se veže za prvu osobu koja mu pošalje `/start` i poslije ignoriše sve druge.
4. **Dnevni planer:** na claude.ai/code otvori zakazani zadatak *Engleski: dnevni planer* i dodaj mu ovaj repo.
5. **Prilagodi** `data/profile.json`: cilj, minuta dnevno, dan odmora (0 je ponedjeljak, 6 nedjelja), vremena poruka.

## Svaki dan

- **Sajt:** otvori *Danas* i klikni *Počni*. Na kraju *Sačuvaj rezultat* otvori GitHub sa popunjenom porukom, samo je potvrdi. Stanje se osvježi za par minuta.
- **Agent:** otvori repo u Claude Codeu i napiši „učimo“, „gdje sam“ ili „promijeni plan“. Za glasovni razgovor kopiraj uputu sa stranice zadatka.
- **Telegram:** `/danas`, `/status`, `/plan`, `/kviz`, `/upisi 20 serija`, `/pauza 3`, `/cuvaj da|ne`. Bot se budi svakih pola sata, pa odgovor zna kasniti.

## Privatnost

Repo je javan, pa su javni i rezultati, plan i greške iz vježbi. Bot zato ne snima ono što mu pišem dok ne pošaljem
`/cuvaj da`, a agenti imaju zabranu da upisuju lične podatke. Telegram ID se čuva šifrovan, a token samo u GitHub Secrets.

## Za radoznale

```bash
python3 tools/gtx.py status      # stanje i plan
python3 tools/gtx.py build       # sajt u dist/
python3 -m unittest discover -s tests && node --test tests/*.test.mjs
```

Bez zavisnosti: Python 3.11+ i običan JavaScript. Pravila procjene su u `tools/gtxlib/model.py`, ritam u `pace.py`, plan u
`planner.py`. Upute za agente su u [AGENTS.md](AGENTS.md). Font je [Overpass](site/fonts/OFL.txt) (OFL).
