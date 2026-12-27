# Pravljenje sadržaja

Dodaj sadržaj kada planirana stavka ima manje od deset pitanja, kada su svi tekstovi na nivou potrošeni ili
kada učenika nešto posebno zanima. Poslije svake izmjene: `python3 tools/gtx.py check`.

Opšta pravila: tačno jedan ispravan odgovor, prirodne rečenice, britanski pravopis, bez stvarnih osoba.
Objašnjenje (`why`) je na bosanskom i kaže zašto, u najviše 200 znakova. ID-jevi se ne mijenjaju i ne koriste ponovo.

**Pitanja**, `content/questions/<nivo>-grammar.json`, sljedeći slobodan broj:

```json
{"id": "a2.grammar.future.08", "type": "mc", "q": "I ___ you tomorrow.", "answer": "'ll call", "wrong": ["call to", "calling", "am call"], "why": "Obećanje: will."}
{"id": "a2.grammar.future.09", "type": "type", "q": "She ___ (not / go) there again.", "accept": ["won't go", "will not go"], "why": "Odluka o budućnosti."}
{"id": "a2.grammar.future.10", "type": "order", "q": "Sutra ću raditi od kuće.", "answer": "I will work from home tomorrow."}
```

Kod `type` u zagradi daj osnovni glagol. Skraćenice kao *won't / will not* se izjednačavaju same, ali *'s* i *'d* navedi u oba oblika.

**Riječi**, `content/words/<nivo>.json`. Primjer mora sadržati riječ tačno u obliku `en` i biti jasan bez prevoda:

```json
{"id": "umbrella", "comp": "a1.vocabulary.nature", "en": "umbrella", "bs": "kišobran", "ex": "It's raining. Take an umbrella."}
```

**Tekstovi**, `content/reading/<stavka>.<broj>.json` ili `content/listening/…`. Čitanje ima `text`, a slušanje `script`
(`who` je A ili B, pišu se brojevi riječima gdje bi glas pogriješio). Pet pitanja; na A1 su na bosanskom.
Pogledaj postojeći fajl kao uzor. Odgovor ne smije biti pogodiv bez teksta.

**Lekcije**, `content/lessons/<stavka>.md`. Do 250 riječi: pravilo poređenjem sa bosanskim, tabela, primjeri, jedna
česta greška u bloku `>`, i na kraju „Izgovori naglas“ sa tri rečenice. Podržano: `##`, liste, tabele, `**`, `*`, `` ` ``, `>`.
Stavka mora već imati pitanja. Isti fajl je odmah i na sajtu.

**Mapa znanja**, `content/curriculum.json`, mijenja se rijetko i samo dogovorom sa učenikom, jer pomjera sve rezultate.
