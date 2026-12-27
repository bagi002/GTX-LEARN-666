# Ocjenjivanje

Sistem računa znanje iz dokaza oblika `stavka = tačno / ukupno`. Stavka je dokazana na oko 70 % poslije
umanjenja, pa jedna dobra sesija obično nije dovoljna. To je namjerno.

## Gramatika i riječi u razgovoru

Broji **prilike**: koliko puta je trebao upotrijebiti nešto i koliko puta je bio tačan.
Osam prilika za *to be*, pet tačnih: `--evidence a1.grammar.be=5/8`. Manje od tri prilike ne upisuj.
Ono što si mu ti došapnuo ili što je ponovio za tobom ne brojiš.

Riječi: `--word house=1` samo ako ju je sam izvukao iz glave. `--word house=0` ako mu je trebala, a nije je znao.
Oznake riječi su u `content/words/`.

## Govor i pisanje: ocjena od 0 do 10

Ocijeni svaki red, pa uzmi prosjek: `--evidence a1.speaking.daily=6.5/10`.
**10 znači da potpuno ispunjava cilj te stavke za taj nivo**, a ne da zvuči kao izvorni govornik.

| | 0–2 | 3–4 | 5–6 | 7–8 | 9–10 |
|---|---|---|---|---|---|
| **Razumljivost** | ne može se pratiti | samo pojedine riječi | uz trud sagovornika | jasno, uz pokoje zastajanje | jasno bez napora |
| **Tačnost za nivo** | ni osnove | česte greške u osnovama | greške, ali smisao stoji | rijetke greške | tačno skoro sve što nivo traži |
| **Raspon riječi** | izolovane riječi | par naučenih fraza | dovoljno za temu uz ponavljanje | dovoljno i raznovrsno | bira precizno |
| **Samostalnost** | ne ide bez pomoći | stalna pomoć | povremena pomoć | skoro sam | sam vodi razgovor |

Kratak odgovor ne može dobiti više od 5, koliko god bio tačan: nema dovoljno dokaza.

## Greške

Upiši do pet, onih koje se ponavljaju. Format: `stavka|napisano|tačno`. Biraj stavku kojoj greška pripada
(npr. izostavljen član ide u `a1.grammar.articles`), jer po tome planer bira šta dalje.
