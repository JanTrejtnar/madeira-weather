# OPEN_QUESTIONS.md – otevřené pochybnosti o modelu a pipeline

Pracovní seznam věcí, které je vhodné zvážit nebo opravit. **Čte ho především Claude** při navazující práci:
neopravuje se tu nic „z hlavy", každá položka má důkazy, postup ověření a kritérium rozhodnutí.
Pravidla změn modelu jsou v `CLAUDE.md` (sekce 3) a mají přednost.

## Jak s dokumentem pracovat

1. Před úpravou skórování projdi položky `OPEN` a `WATCH`. Neřeš víc než jednu najednou.
2. Ověřovací data: `python3 scripts/backtest.py` (zlatá sada, `tests/fixtures/golden/`), hodnocení
   `ground_truth/ratings.json` (admin je zapisuje přes `madeira rate`), co model skutečně hlásil den předem
   `ground_truth/forecast_log.jsonl` (plní pipeline), historie a vstupy v `docs/data.json`.
3. Rozhodnutí: položka se **uzavře** (`FIXED` / `DROPPED`) jen s odkazem na commit, test nebo data. Do části
   „Log rozhodnutí" na konci připiš datum, výsledek a důvod, položku nemaž.
4. Stavy: `OPEN` (podezření, čeká na data), `WATCH` (sbírá se důkaz), `FIXED`, `DROPPED` (vyvráceno nebo
   nerelevantní), `PRODUCT` (rozhodnutí o produktu, ne o fyzice).
5. Změna skórování se přijme jen když (a) má fyzikální/logické odůvodnění, (b) backtest nezhorší žádný hodnocený
   den, (c) zlepšení potvrdí aspoň dva nezávislé dny. Oprava logické chyby (hladina čtená dvakrát apod.) je výjimka,
   ale musí mít test. Nikdy neladit podle jednoho dne.

## Stav dat (k 2026-12-14)

- Zlatá sada: 29 dní, 45 srovnatelných hodnocení. Model 27× přesně, 9× podhodnotil, 9× nadhodnotil (viz Q15, Q16, Q18).
- (Starší stav k 2026-11-15: 4 dny, 6 hodnocení.)
- Hodnocení jsou **zkreslená výběrem** (admin jezdí tam, kde předpověď vypadá dobře). Falešná NO_GO se odhalí jen
  náhodou.
- Dosud nemáme žádné pozorování v pásmu RH800 60–75 % (viz Q1).
- Open-Meteo: 2026-11-15 vyčerpán denní limit (HTTP 429, „Daily API request limit exceeded"), viz Q12.

---

## Q1 · Strop přelévání u Arieira bez důkazu mraků (wet-column pravidlo) – `OPEN`

**Pozorování.** Arieiro 16. a 17. 11. 2026 mají 25 % NO_GO (`inside_cap`), `inversion_case: none`, žádnou horní
hranici mraků, ale alert `spillover`. Souhrn zároveň říká „moře mraků nepravděpodobné".

**Mechanismus** (`src/madeira/analyzers/sunrise.py`, blok „vlhký sloupec"): `RH(850) ≥ spill_hard_rh` (60) a
`RH(800) ≥ 60` ⇒ `spill_deck = z(aloft)`; pak `spillover_hard` ⇒ `spillover_cap` ⇒ pro `z(800) ≥ summit` platí
`inside_cap` 25. Pravidlo tedy z RH 60 % vyvodí „mrak sahá do 800 hPa" bez jakéhokoli důkazu mraku.

**Proč je to podezřelé.** RH 60–75 % není mrak. Mlhové prahy jinde: `aloft_rh_fog` 80 (70 při nárazech),
`summit_rh_fog` 90, `lc_rh_moist` 65, `spill_rh_moist` 55. Práh 60 je nekonzistentní a s nimi nesouvisí.

**Důkazy.** Ve 24 dnech z cache (říjen + listopad) zasáhlo pravidlo bez nalezené vrstvy **jen 17. 10.** (RH850 67,
RH800 61, nízká oblačnost 0 %, 25 % NO_GO); skutečnost Arieira ráno 17. 10. neznáme. Dny s oběma hladinami ≥ 60 %
byly jinak skutečné mlhy (RH800 73–100 %). Živé RH/z pro 16.–17. 11. se nepodařilo stáhnout (limit API).

**Jak ověřit.**
- `madeira rate arieiro 2026-11-16 GO|MAYBE|NO_GO` a totéž 17. 11. (admin / webkamera Arieiro). Pěkné ráno = pravidlo mine.
- Z `forecast_log.jsonl` vyhledat záznamy s `alerts: ["spillover"]` a porovnat se `ratings.json`.
- Stáhnout RH850/RH800/z a mraky pro 16.–17. 11. (archiv po obnovení limitu) a ověřit, co přesně pravidlo spustilo.

**Kandidáti oprav (nezvolit bez dat).** (a) vyžadovat spolu s RH ≥ 60 i nezávislý důkaz mraku (nízká/střední
oblačnost, RH ve výšce vrcholu ≥ mlhový práh); (b) sjednotit `spill_hard_rh` s ostatními mlhovými prahy; (c) cap jen
„spill" (39), ne `inside_cap` 25, když chybí důkaz mraku.

**Kritérium rozhodnutí.** Opravit, když aspoň dva hodnocené dny s `spillover` v pásmu RH800 60–75 % dopadly GO/MAYBE
a backtest nic nezhorší (mlhy 5.–11. 11. a 18. 10. musí zůstat NO_GO). Jinak `DROPPED` jako vyvrácené.

**Související:** souhrn a skóre si odporují („moře mraků nepravděpodobné" vs. strop přelévání) – viz Q13.

## Q2 · Bica da Cana 12. 11.: zbývající mlhová brána – `WATCH`

Po opravě wet-column (commit `0cb6b58`) vychází Bica 12. 11. **68 % MAYBE**, skutečnost GO. Zbývá `fog` 0,76
(RH ve výšce vrcholu 61 % vs. laděné `peak_rh_max` 70; nárazy 32 km/h nad laděným 30). Možná příčina: laděná
mlhová brána Bica je přísná při RH pod prahem, nebo nárazy 32 vs. 30 km/h. **Nezasahovat**, dokud nebude víc hodnocených
dnů Bica. Zlatá sada: `test_golden.py` povoluje chybu 1.

## Q3 · Dohlednost jako brána u pobřežních západů (Ponta do Pargo 12. 11.) – `WATCH`

Archiv dává Pargo 12. 11. 31 % (skutečnost GO, částečně štěstí: o pár set metrů dál pršelo). Dominuje brána
dohlednosti 0,59 (přízemní vrstva, ~9 km), obzor jen 0,94. Model bere dohlednost z přízemní vrstvy; při základně mraků
nad spotem to nemusí vypovídat o výhledu k obzoru. **Nápad:** nepenalizovat dohlednost, když je základna mraků dost nad
spotem (analogie Q6). Jeden den nestačí; potřeba dalších případů pobřežních západů.

## Q4 · Dvojí postih za nízké mraky na obzoru (komponenta + brána) – `DROPPED` (zatím)

Navrženo mírnit postih při 30–60 % pokrytí (rozbitá oblačnost = možná mezera). Backtest ukázal, že u Pargo 12. 11. je
obzor v archivu čistý (brána 0,94), takže by nic nezměnil. Nemáme žádný jiný případ. Navíc paprsek zapadajícího slunce
prochází desítky km nízké vrstvy; pokrytí podél paprsku může být vyšší než v bodě obzoru (55 km). **Znovu otevřít**,
až bude ≥ 3 hodnocených pobřežních západů s nízkými mraky 30–60 %.

## Q5 · Audit `aloft_hpa` / `rh_aloft` – `OPEN`

`aloft_hpa` znamená „suchá vrstva nad vrcholem", ale u Bica da Cana (1560 m ≈ 850 hPa) je to hladina vrcholu samotného.
Wet-column byl jeden výskyt (opraveno). Zkontrolovat další: `spillover_hard`, `surface_trust`, `wind_driven_fog`,
`fog_upper`, `fog_likelihood`, `rh_aloft` v `inversion.py`, laděné `dry_layer_hpa`. Výstup: seznam míst s popisem a
doporučení; opravy až po jednotlivých testech. Žádná změna chování bez zlaté sady.

## Q6 · Pobřežní „strop mraků" – práh 150 m je libovolný – `WATCH`

`LOCAL_BASE_CLEARANCE_M = 150` (`sunset.py`): základna mraků ≥ 150 m nad vyhlídkou ⇒ nízká oblačnost se nepočítá jako
mlha na vyhlídce. Fyzikálně rozumné, číselně zvolené bez dat; dopad ~2 body. Při přehodnocování zlaté sady zvážit vrácení
(`7bce708`), pokud se nepotvrdí.

## Q7 · Cristo Rei 6. 11.: krátké hezké okno – `DROPPED` (nerelevantní pro model)

Skutečnost MAYBE (~2 minuty hezky, pak mraky), model 28 % NO_GO. Model s hodinovým rozlišením a buňkou ~9 km
krátké okno znát nemůže. Neřešit; sledovat jen jako příklad nejistoty.

## Q8 · Co skóre znamená (produktová sémantika) – `PRODUCT`

Skóre míchá „vyplatí se jet" a „bude výjimečné". Admin: „i obyčejné východy/západy jsou super". Přitom `COLOR` dává při
0 % cirrů jen 0,40 a `canvas_clouds` 50 %, tj. jasná obloha bez cirrů drží skóre pod GO. Rozhodnout, co 0–100 znamená
a zda GO/MAYBE/NO_GO odpovídají „stojí to za cestu". **Před laděním křivek.**

## Q9 · Zkreslení hodnocení a chybějící štítky – `WATCH`

Hodnocení vznikají jen při výletech. Možnosti: pravidelné hodnocení dnů i bez výletu; denní hodnocení webkamer
(Fanal to už dělá, viz `scripts/fanal_labels.json`; subjektivní, kamery nepokrývají všechna místa). Cíl: ≥ 10–15
hodnocených dnů na typ spotu (`MIN_SAMPLES` = 10 v `evaluation.py`).

## Q10 · Nejistota skóre: jeden model – `OPEN` (vylepšení)

`score_range` je pevné ±5/10/18 podle dne předem. Více modelů (`models=` v Open-Meteo, dávkově: ECMWF, ICON, GFS) by dalo
poctivý rozptyl. Pozor na limity API (Q12).

## Q11 · Spoty bez modelu – `PRODUCT`

Admin hodnotí západy na Bica da Cana (17. 10., 11. 11.) a Ponta da Ladeira (9. 11.), které model neskóruje (uloženo jako
`bica_da_cana_sunset`, `ponta_da_ladeira_sunset` s `event`). 3 z 9 hodnocení. Přidat spoty jen pokud je admin skutečně
využívá.

## Q12 · Denní limit Open-Meteo (HTTP 429) – `OPEN` (provozní riziko)

2026-11-15 vrátilo API „Daily API request limit exceeded". Pipeline běží 8× denně a při každém běhu stahuje dávku
18 bodů × mnoho proměnných plus historii/backfill. Část vyčerpání mohly způsobit i lokální testy z vývojových relací.
Zkontrolovat: počet dotazů na běh (backfill ve `collect_spot_history`/`fetch_history`), využití `.cache`/TTL, zda
při 429 export nepadá (fetcher má retry a `RuntimeError`; `fetch_*_bundle` výpadek polykají). Pokud se opakuje,
snížit frekvenci cronu, nebo cachovat historii v repu.

## Q13 · Souhrn neodpovídá skóre při stropu – `OPEN` (malé)

`_summary_cs` při stropu přelévání doplňuje „Největší problém jsou mraky u hřebene", ale `inversion.description_cs`
současně píše „žádná výrazná vlhká vrstva – moře mraků nepravděpodobné". Texty se v jednom souhrnu odporují
(viz Q1). Opravit až společně s Q1 (stejná příčina).

## Q14 · „Mlha na vrcholu" a zároveň „vrchol je nad vrstvou mraků" – `OPEN` (text opraven 2026-11-16, logika otevřená)

**Pozorování.** Arieiro 16. 11. 2026 (export z 15. 11. 22:07 UTC): 7 % NO_GO, `problem: fog`, `inversion_case: above`,
horní hranice mraků 1482 m, vrchol 336 m nad ní. Souhrn říká zároveň „Největší problém je mlha/mrak na vrcholu" a
„vrchol (1818 m) je nad ní o ~336 m". Uživateli to dává smysl jen jako rozpor.

**Mechanismus (z kódu, přesné vstupy té předpovědi se nepodařilo rekonstruovat).** Dvě nezávislé výpočty ze stejného
profilu RH:
1. `estimate_deck_top`: vrstva mraků = RH ≥ 85 %; horní hranice 1482 m (pod vrcholem) ⇒ „nad vrstvou".
2. `fog_likelihood` (brána `fog`): max z (a) RH ve výšce vrcholu (interpolace 850/800 hPa, rampa 70→90 %), (b) mlha
   hnaná větrem z RH800 (≥ 80 %) při oblačnosti, (c) přízemní T − rosný bod × `surface_trust` (důvěra roste s RH800
   65 %+). Žádná z těchto částí nezohledňuje, že inverze je „potvrzená" (vrchol ≥ rezerva nad vrstvou); `high_deck_gate`
   to dělá (`confirmed`), `fog` ne.
Souhrn (`_summary_cs`) jmenuje jen první problém z bran a vrstvu mraků doplní z (1), takže se věty odporují.

**Co chybí v kalibraci.** Všech 8 dní potvrzené inverze v archivu (7.–17. 10.) mělo suchý vzduch nad vrstvou
(RH800 ≤ 45 %), `surface_trust` = 0. Případ „nízká vrstva + vlhko (RH800 ≥ 65–80 %) nad ní" (vícevrstvé mraky) nemá
žádné hodnocení. Skóre navíc u téže předpovědi skáče: 15. 11. večer 7 %, 16. 11. ráno (nový běh modelu) 51 % MAYBE
bez mlhy (RH800 78 %, mid 82 %), takže strmé rampy bran reagují na malé změny RH.

**Jak ověřit.** `madeira rate arieiro 2026-11-16 …`; z `forecast_log.jsonl` porovnat běhy téhož dne (rozptyl skóre
mezi běhy); `scripts/backtest.py`. Až bude hodnocených dnů s vlhkem nad nízkou vrstvou ≥ 2, rozhodnout, zda `fog`
při potvrzené inverzi nemá odečíst přízemní část (jako `high_deck_gate`).

**Hotovo (text, bez změny skóre).** `SunriseAnalysis.fog_source` (`summit_rh` | `wind` | `surface`), pole
`fog_source`, `summit_rh_pct`, `aloft_rh_pct` v exportu a nový souhrn v `sunrise.py` i `docs/index.html` (CZ/EN):
„Největší problém je vlhko kolem vrcholu. Pod vrcholem je vrstva mraků (do ~X m), ale …“. Testy v `test_analyzers.py`.
**Zjištěno při testu:** wet-column strop z Q1 zasáhne i když je horní hranice mraků jasně pod vrcholem (deck 1323 m,
RH850 80 %, RH800 84 % ⇒ cap 25 přes `z(800)` místo vrstvy), takže Q1 se netýká jen případů bez vrstvy.

**Původní návrh textu (pro přehled).** Sjednotit text: při `problem = fog` a `inversion_case = above/edge`
nepsat „vrchol je nad vrstvou" bez vysvětlení, např. „Pod vrcholem je vrstva mraků, ale vzduch nad ní je vlhký
(RH 800 hPa X %), vrchol může být ve vlhku/mlze." Nutné předat do souhrnu zdroj `fog` (vrchol vs. vítr vs. přízemí).

## Q15 · Arieiro 24. 11.–1. 12. 2026: kde model chybuje a kde ne – `WATCH`

Zlatá sada nově obsahuje 15 hodnocení Arieira (8 východů, 7 západů; viz `ground_truth/ratings.json`). Model na nich:
12× přesně, 1× nadhodnotil (26. 11. východ), 2× podhodnotil (30. 11. východ o dva stupně, 1. 12. východ o jeden; 30. 11. západ je ve zpětném výpočtu trefený, jen živá předpověď den předem se mýlila, viz D). Všech 7 mlhových dnů 27.–29. 11. (východ i západ) je
trefených. Hodnocení „24. 11. východ NO_GO" je odhad z popisu „oblačno dost".

**A. 26. 11. východ: model GO 88 %, skutečnost mlha.** Horní hranice mraků 1664 m, vrchol jen 154 m nad ní,
`inversion_case: above` (práh > 100 m), brána mlhy 1,0 (žádné vlhko ve výšce vrcholu v datech). Živá předpověď den
předem dala také 88 %. Podezření: rezerva 150 m nad vrstvou je v praxi příliš malá (mlha ve vrcholových vlnách,
chyba modelu v hladině RH ≈ 100–200 m). Hrana `above` vs. `edge` (100 m) je neověřený práh. Důkaz: 1 den;
srovnání: 15. 11. (rezerva 336 m) a 25. 11. (838 m), které vyšly dobře. **Nevyladit podle jednoho dne**, sbírat dny
s rezervou 100–300 m.

**B. 30. 11. východ: model NO_GO 24 %, skutečně pěkný.** Vrstva mraků do 1318 m (500 m pod vrcholem), ale brána
mlhy 0,50 z `summit_rh` (vlhko ve výšce vrcholu). Alert „fog" stejně v živé předpovědi den předem i v den (18–20 %).
Stejný vzorec jako 12. 11. Bica (brána `fog` 0,76) a Q14: `summit_rh` strmá rampa 70→90 % trestá vlhko, které
se v realitě nepromění v mlhu. 2 dny (12. 11. Bica, 30. 11. Arieiro) naznačují příliš ostrou bránu `summit_rh`,
ale 26. 11. (A) ukazuje opačný směr, takže zpřísnění/uvolnění zároveň nelze. Dokud nejsou ≥ 2 další dny, nechat.

**C. 1. 12. východ: model NO_GO 25 % (strop přelévání bez vrstvy), skutečně „maybe, celkem mračno".** Žádná vrstva
mraků, `inversion_case: none`, alert `spillover`. Je to 3. den (po 12. 11. Bica a 16.–17. 11.) kdy wet-column strop z Q1
zasáhl bez důkazu mraků a realita byla lepší než NO_GO. Naopak 27.–28. 11. strop zasáhl s vrstvou/mlhou a trefil.
⇒ Q1 má teď jasnější návrh: omezit strop na případy, kdy je k RH vrstva potvrzena (RH ≥ 80 % nebo nalezená vrstva).
Podmínky (a) fyzika ano, (b) žádné zhoršení musí ověřit backtest, (c) nezávislé dny: 12. 11. Bica, 1. 12. Arieiro.
Zbývá spustit backtest s navrženou změnou, ale až po rozhodnutí (uživatel nechce měnit model z jediného zjištění).

**D. 30. 11. západ: živá předpověď den předem 35 % NO_GO, zpětný výpočet z archivu 82,5 % GO, skutečnost „nádhera".**
Živý model viděl `canvas_cloud 0 %` (čisté nebe → malé plátno, `weakest: cloud_canvas`), archiv dal jiná oblaka.
Dvě možnosti: (i) předpověď na 24 h byla jiná než realita (model NWP), (ii) čisté nebe má pro západ na hoře
příliš nízký strop 35 %. Stejný strop 35 % měl i 25. 11. (tam mlha, trefa náhodou) a 29. 11. Nelze rozhodnout.
**Důležité:** backtest na archivních datech (analýza) a živá předpověď den předem se rozcházejí; srovnávat vždy
oba sloupce (skript je ukazuje).

**E. Technická poznámka.** V `forecast_log.jsonl` jsou záznamy `lead 0` zapsané po východu (např. 29. 11. 07:44 UTC
GO 73 %); pro hodnocení předpovědi se hodí jen `lead 1`.

**Návrh dalších kroků (nevyžaduje rozhodnutí):** (1) ptát se na další hodnocené dny, hlavně rezerva 100–300 m
nad vrstvou a vlhko ve výšce vrcholu; (2) po ≥ 2 dalších dnech Q1/C rozhodnout; (3) nezavádět nové výjimky pro Arieiro.

## Q16 · Arieiro 2.–7. 12. 2026: podhodnocení při vlhkém sloupci a při vrstvě hluboko pod vrcholem – `WATCH`

**Data.** Východ: 2/12 GO, 3/12 GO, 4/12 NO_GO (odhad: „hodně mračno"), 5/12 GO, 6/12 GO, 7/12 MAYBE (odhad). Západ:
1/12 NO_GO (v mraku), 2/12 GO, 5/12 GO, 6/12 NO_GO (v mraku). Západy 3., 4. a 7. 12. nehodnoceny. Model (archivní
zpětný výpočet) vs. předpověď den předem (`forecast_log`, lead 1); u východů se obě čísla shodují, u západů se liší
(1/12 11 vs. 21 %, 6/12 35 vs. 5 %), verdikt je ale vždy stejný.

| Den | Událost | Realita | Model (hindcast) | Předpověď den předem |
|---|---|---|---|---|
| 2/12 | východ | GO | 20 % NO_GO ✗ | 25 % NO_GO |
| 3/12 | východ | GO | 92 % GO ✓ | 91 % GO |
| 4/12 | východ | NO_GO | 25 % NO_GO ✓ | 25 % NO_GO |
| 5/12 | východ | GO | 87 % GO ✓ | 78 % GO |
| 6/12 | východ | GO | 25 % NO_GO ✗ | 25 % NO_GO |
| 7/12 | východ | MAYBE | 22 % NO_GO ✗ (o 1) | 20 % NO_GO |
| 1/12 | západ | NO_GO | 11 % NO_GO ✓ | 21 % NO_GO |
| 2/12 | západ | GO | 93 % GO ✓ | 87 % GO |
| 5/12 | západ | GO | 83 % GO ✓ | 81 % GO |
| 6/12 | západ | NO_GO | 35 % NO_GO ✓ | 5 % NO_GO |

Západy 4/4 správně, východy 3 z 6 přesně, 3× podhodnoceno (2/12 a 6/12 o dva stupně, 7/12 o jeden). Žádné nadhodnocení.

**A. „Vrchol v mlze" vs. „vrchol mimo mlhu, ale hodně mraků".** Model nemá pro druhý případ vlastní kategorii: „mračno"
vidí jako nízkou/střední oblačnost a vlhkost. 4/12 (NO_GO) a 7/12 (MAYBE) skončily oba NO_GO, tj. 4/12 sedí, 7/12 je
o stupeň níž. Rozdíl od mlhy: u 7/12 je vrstva 739 m pod vrcholem, `fog_source` = `surface`, vítr slabý (nárazy 14
km/h). 4/12 vrstva nenalezena, RH 850/800 hPa 79/78 %, nárazy 14 km/h, nízká oblačnost 29 %.

**B. Strop přelévání bez vrstvy (Q1): tři dny.** 1/12 (MAYBE), 4/12 (NO_GO), 6/12 (GO) mají `inversion_case: none`, RH
850/800 hPa 78–83 % / 68–82 % a strop 25 % (`inside_cap`) z pravidla vlhkého sloupce; „mraky sahají k ~2 070–2 084 m"
je odvozeno z z(800 hPa), ne z mraků. 4/12 strop trefil (správně NO_GO), 1/12 a 6/12 ne. Kritérium Q1 („≥ 2 hodnocené dny
se `spillover` v pásmu RH800 60–75 % dopadly GO/MAYBE") splňuje 6/12 (RH800 68 %); 1/12 má RH800 82 % (mimo pásmo).
RH ani nízká oblačnost je nerozliší: 29. 11. (mlha, RH800 64 %, nízká 29 %) vs. 6. 12. (GO, RH800 68 %, nízká 17 %).
Kandidát „strop jen když nízká oblačnost ≥ 25 %" by opravil jen 6/12 – jeden den, ne dva. **Beze změny.**

**C. Mlhová brána při vrstvě 500–740 m pod vrcholem.** 30/11 (GO, brána 0,50 `summit_rh`), 2/12 (GO, 0,36 `surface`),
7/12 (MAYBE, 0,46 `surface`) a dříve 12/11 Bica jsou podhodnoceny. Ale 29/11 (vrstva 658 m pod vrcholem, brána 0,39 `surface`)
a 27/11 (389 m, 0,40) byly skutečné mlhy. Podle hloubky vrstvy je nerozlišíme. Jediný pozorovaný rozdíl je vítr: GO/MAYBE
dny mají nárazy 9–14 km/h, mlhy 23–27 km/h (28/11 s 11 km/h je uvnitř vrstvy, tedy jiný případ), ale to je 5 dní, ne model.
Hypotéza H1: u `surface` zdroje a slabých nárazů (< ~15 km/h) je přízemní vlhkost pod vrstvou méně relevantní. **Nezavádět**,
dokud nepřibudou aspoň dva nezávislé dny každého směru a backtest 27./29. 11. zůstane NO_GO.

**D. Řešení bez zásahu do modelu: zobrazení nejistoty.** Podhodnocení jsou systematicky o 1 stupeň a vždy v případě
„vlhko, ale bez nálezu mraku nad vrcholem". Produktově (Q8) by šlo tyto dny označit jako „nejisté – zkontroluj webkameru"
místo „NO_GO". Nemění skóre ani backtest.

**Nová pozorování na sběr:** ráno na vrcholu zapisovat (a) mlha ano/ne, (b) zda byl vidět obzor na východě, (c) vítr.
Tři kategorie místo jednoho slova rozliší „mlha" od „mraky bez mlhy".

## Q17 · Sezónnost: má roční období vliv na GO / MAYBE / NO_GO? – `WATCH` (bez změny)

**Otázka.** Mělo by se zimní období (nebo léto) počítat jinak než ostatní?

**Co model dělá teď.** Kód ani `weights.yaml` neobsahují žádnou závislost na měsíci. Sezónu přenáší tři věci, které se
počítají z dat dne: (1) azimut a čas východu/západu (`domain/solar.py`, dynamický obzor `dynamic_horizon`), (2) profil
atmosféry z Open-Meteo (T, RH, z na 925/850/800/700 hPa, nárazy), (3) horní hranice mraků a vrstva odvozené z RH ≥ 85 %.
Prahy jsou fyzikální (RH, rezerva vůči hřebeni 1 818 m, nárazy), ne kalendářní. Takže *vstupy* sezónu obsahují.

**Co se v zimě fyzikálně mění (Madeira, ~1 800 m).**
- Pasát a inverze: nejčastější a nejníže (typ. deck 1 000–1 700 m) v létě; v zimě ji častěji ruší fronty a řezy studeného
  vzduchu, vrstva bývá hlubší, výš a rozpadlá. Dolní hranice vrstvy sedí na 800 hPa → víc dnů „vlhký sloupec" bez čisté
  inverze (naše Q1 dny 1., 4., 6. 12.).
- Frontální/cirrová oblačnost (high/mid cloud) přibývá; cirry barvy často *zlepšují* (model tak počítá `color`), hustá
  střední vrstva (11/24, 12/4) ale slunce zakryje (brána `overcast`).
- Nižší sluneční úhel a pozdější východ (~07:45 WET) → světlo je delší, barvy jsou jiné, ale to řeší azimut a čas.
- Teplotní rozdíl T–Td a přízemní vlhkost: zimní vzduch je blíž nasycení, `surface` fog gate trestá víc dnů.

**Co ukazují naše data.** Zlatá sada je celá z října–prosince (22 dní); **léto ani jaro neznáme**. Bilance 22 přesně / 8×
podhodnoceno / 1× nadhodnoceno: model je v zimě konzervativní (systematicky podhodnocuje, nenadhodnocuje). To je
bezpečná chyba, ale ne zadarmo (propadlé pěkné ráno, 30/11, 2/12, 6/12). Podhodnocení mají společný rys – vlhko bez
potvrzeného mraku (Q1, Q15 B, Q16 B–C), ne sezónu jako takovou.

**Můj názor.** (1) Nezavádět sezónní přepínač ani váhy pro zimu: máme jednu sezónu dat, přepínač by byl overfitting
na ni a letní chování bychom nemohli ověřit. (2) Vlhkostní prahy (`summit_rh` 70–90 %, `spill_hard_rh` 60 %) jsou kandidáti
na úpravu *obecně*, ne sezónně; rozhodnout podle Q1/Q16 dat. (3) Cenné je sbírat data z jara/léta: stejná hodnocení,
stejný backtest – pokud tam model nepodhodnocuje, je odchylka sezónní a teprve pak se hodí sezónní kalibrace. (4) Do
doby než budou data: přidat do výstupu nejistotu (Q16 D) a v zimě upozorňovat „podhodnocení je možné".
**Kontrola, která by sezónní rozdíl ukázala:** stejný graf chyba(model) – rok-den po prvním létě; do té doby nelze říct.

## Q18 · Arieiro 8.–14. 12. 2026: mlha při vrstvě 120–150 m pod vrcholem a nevysvětlené dny bez vrstvy – `OPEN`

**Data.** Východ: 8.–12. 12. mlha (NO_GO), 13/12 a 14/12 hodně mraků, vrchol mimo mlhu, hezky vidět nebylo (NO_GO,
odhad z popisu). Západ: 7.–12. 12. mlha (NO_GO), 13/12 MAYBE (odhad: hodně mraků, občas v mraku, občas hezký pohled).
14/12 západ zatím nehodnocen. Hindcast z archivu Open-Meteo (fixtury 8.–14. 12.); předpověď den předem existuje jen pro 8/12.

| Den | Událost | Realita | Model (hindcast) | Vrchol nad vrstvou | RH 850 / 800 hPa |
|---|---|---|---|---|---|
| 8/12 | východ | NO_GO | 5 % NO_GO ✓ (předpověď den předem 80 % GO ✗) | −86 m | – |
| 9/12 | východ | NO_GO | 66 % MAYBE ✗ | +117 m | 98 / 38 % |
| 10/12 | východ | NO_GO | 89 % GO ✗ | +149 m | 98 / 18 % |
| 11/12 | východ | NO_GO | 91 % GO ✗ | +143 m | 99 / 28 % |
| 12/12 | východ | NO_GO | 95 % GO ✗ | vrstva nenalezena | 66 / 27 % |
| 13/12 | východ | NO_GO | 25 % NO_GO ✓ (strop přelévání, Q1) | – | 64 / 75 % |
| 14/12 | východ | NO_GO | 90 % GO ✗ | vrstva nenalezena | 52 / 57 % |
| 7/12–8/12, 12/12 | západ | NO_GO | NO_GO ✓ | – | – |
| 9/12, 10/12, 11/12 | západ | NO_GO | 78 % GO, 83 % GO, 84 % GO ✗ | – | – |
| 13/12 | západ | MAYBE | 2 % NO_GO ✗ (o 1) | – | – |

Celkem 45 srovnatelných hodnocení: 27× přesně, 9× podhodnoceno, 9× nadhodnoceno (dříve nadhodnocení jen 1×). Všech osm
nových nadhodnocení je „model GO/MAYBE, skutečně mlha"; stojí za nimi dva různé mechanismy.

**A. Vrchol těsně nad odhadnutou vrstvou (26/11, 9/12, 10/12, 11/12; západy 9–11/12).** Model najde horní hranici
vrstvy (RH ≥ 85 %) lineární interpolací mezi 850 a 800 hPa. Ve všech čtyřech dnech je RH850 ≈ 98 % a RH800 jen 18–38 %:
inverze leží někde v 500 m širokém intervalu 1 580–2 080 m a vrchol (1 818 m) je uprostřed. Interpolace dá horní hranici
1 664–1 701 m, tedy vrchol 117–154 m nad ní, což je vzhledem k `DEFAULT_DECK_MARGIN_M` = 100 m plné skóre. Skutečně byla
ve všech čtyřech dnech mlha. Ve zlaté sadě (od 12/11) žádný den s rezervou do ~390 m nebyl GO (nejmenší rezerva u dne hodnoceného GO je 500 m, 30/11).
**Pozor: kalibrační sada z října (`tests/fixtures/calibration_2026-10.json`) to vyvrací.** 10/10 (rezerva 145 m, RH 850/800 hPa
95/45 %) a 11/10 (179 m, 95/36 %) byly skutečné GO („moře mraků"), tj. stejný podpis jako 26/11 a 9.–11/12 (98–99/18–38 %),
které byly mlha. Teplotní profil, vítr, nárazy, oblačnost ani viditelnost je v datech modelu nerozliší. Šest dnů s tenkou
rezervou: 2× GO (říjen), 4× mlha (listopad–prosinec).

**A2. Zkoušené opravy (zatím nezavedeno, kód nezměněn).** (1) Rezerva 250 m / rampa 150 m: golden 27 → 29 přesných,
nadhodnocení 9 → 7, žádný golden den se nezhorší, ALE 10/10 klesne z 70 na 44,6 % (GO → NO_GO) a 4 testy v
`tests/test_analyzers.py` selžou (kalibrace 10.–12. 10., Bica, „clean inversion"). (2) Intervalový odhad: horní hranice leží
kdekoli mezi saturovanou a suchou hladinou (850 → 800 hPa, ~500 m), skóre podle podílu intervalu pod vrcholem (~0,5).
Fyzikálně poctivější (6 dnů ≈ 2 GO / 4 mlha, tedy ~50 %), ale zhorší 10/10 (70 → 44 %), 11/10 (91 → 62 %) a dva správné GO
západy (30/11, 5/12: 82–83 → 51–56 %); opraví 26/11 a 9.–11/12 jen na MAYBE. **Závěr:** pro tyto dny není z dat modelu
žádná rozlišující veličina; jakákoli oprava je „posun na MAYBE" a podle pravidla (b) z CLAUDE.md (žádný hodnocený den se
nesmí zhoršit) ji nelze přijmout bez výjimky. Rozhodnutí je na uživateli. Levná alternativa: zobrazení nejistoty
(Q16 D) – u tenké rezervy hlásit „nejisté, zkontroluj webkameru" bez změny skóre.

**B. Dny bez nalezené vrstvy a bez stropu (12/12, 14/12).** Model hlásí GO 95 % a 90 %: RH800 27 % a 57 %, žádná vlhká
vrstva, nízká oblačnost u vrcholu 0 %. Skutečnost: mlha (12/12) a hodně mraků (14/12). Vstupy v hindcastu tyto jevy
nenesou, 14/12 má navíc dohlednost 1 km (komponenta visibility 0,67) a 13/12 dohlednost 0 km. **Nevysvětleno**, žádný
kandidát na úpravu. Možná souvislost s dohledností < 2 km při jinak suchém sloupci: dva dny (12/12 ne, dohlednost 26 km),
tj. nedostatek dat.

**C. 13/12 západ (MAYBE, model 2 %).** Model: nízká oblačnost na vyhlídce 84 %, T − Td 1,5 °C, zataženo na západě.
Popis „občas v mraku, občas moc hezký pohled" je hraniční a odhad verdiktu je nejistý; jeden den, beze změny.

**Další kroky.** (1) Rozhodnout, zda pro tenkou rezervu přijmout výjimku z pravidla (b) (posun na MAYBE), nebo zvolit jen zobrazení nejistoty (A2). (2) Dál sbírat pozorování ve formátu mlha
ano/ne, obzor na východě, vítr. (3) U B hlídat dny s dohledností < 2 km při suchém sloupci.

## Q19 · Optimalizace predikce: vertikální rozlišení, více modelů, rozdíl hindcast × provoz – `OPEN`

Analýza z 2026-12-14 nad 27–30 hodnocenými východy Arieira (zlatá sada + říjnová kalibrace) a kódem
(`inversion.py`, `sunrise.py`, `fetchers/open_meteo.py`). Skripty byly jednorázové (mimo repozitář), v kódu nic nezměněno.

**1. Hindcast není to, co vidí uživatel.** `historical_forecast` vrací pro Arieiro hodnoty GFS (RH 825 hPa je shodná s
`gfs_seamless`), živá předpověď je `best_match` a liší se: 14/12 živě 17 % NO_GO ✓ (hindcast 90 % GO ✗), 9/12 živě 10 % ✓
(hindcast 66 %), 30/11 západ živě 35 % ✗ (hindcast 82 % ✓). Přesnost dne předem 25/39, hindcast 24/39 – souhrnně stejná,
po dnech ne. **Důsledek:** backtest ověřuje model nad jinými daty než provoz. Návrh (bez dopadu na skóre): do `forecast_log`
ukládat vstupní profil (RH/z/T 925–700 hPa, oblačnost) při každém běhu, ať jde příště zpětně přehrát přesně to, co model viděl.

**2. Hladina 825 hPa leží na vrcholu a model ji nepoužívá.** Open-Meteo ji nabízí (z825 1 740–1 848 m, vrchol 1 818 m).
Model čte jen 925/850/800/700 hPa (900 hPa stahuje a nepoužívá) a RH ve výšce vrcholu (`summit_rh`) interpoluje mezi 850 a
800 hPa. Profil přitom není monotónní: 12/12 RH 850/825/800 = 66/76/27 %, 14/12 = 52/79/57 % – interpolace dá 47 a 54 %,
skutečně vlhká vrstva leží přesně u vrcholu. Experiment (jen východy): `summit_rh = max(interpolace, RH825)` zvedne 12/12 z 95 na
64 % a 14/12 z 90 na 53 % (obě stále o stupeň vedle: GO → MAYBE), **žádné ze 30 hodnocení se nezhorší**, Σ|chyba| 20 → 18.
Čisté nahrazení RH825 a třístupňová interpolace dávají totéž. Kandidát **H2** (fyzikální: měřená hladina u vrcholu místo
dopočtu). Čeká na schválení; vyžaduje přidat `*_825hPa` do `LEVEL_VARS`, znovu stáhnout fixtury a test. Potvrzení jen dvěma
dny (12/12, 14/12, souvislé období), proto opatrně.

**3. RH825 sama nestačí.** AUC pro NO_GO × GO: skóre modelu 0,74; RH825 0,81. V pásmu 58–67 % se ale GO (58, 62, 65, 67) a NO_GO
(61–67) překrývají. Prahy fog gate podle toho nepřelaďovat.

**4. Více modelů (Q10) dává největší signál, ale i největší riziko přeučení.** AUC samotné RH 850 hPa: GFS 0,71, ICON 0,73,
Météo-France 0,84, ECMWF 0,88, průměr čtyř modelů 0,87 (výběr „ECMWF + MF" 0,93 je post hoc, nezobecňovat). Model znovu
spočtený z profilu každého modelu zvlášť a skóre sloučené minimem: 14/22 přesných východů místo 11/22, nadhodnocení 6 → 3,
podhodnocení beze změny (5). Průměr profilů před skórováním nepomohl (AUC 0,66). Pozor: ECMWF nemá 800 hPa (fallback 700 hPa
v `rh_aloft`/`summit_rh`), jeho skóre je proto méně věrohodné a rozptyl skóre mezi modely (až 70–80 bodů, např. 27/11, 6/12,
14/12) je zčásti artefakt. n = 22, žádný práh nebyl laděn, ale agregátorů jsem zkoušel čtyři.

**5. Nálezy v kódu.** (a) `_confidence(days_ahead)` dává pevné ±5 podle předstihu; skutečná nejistota (rozptyl modelů,
tenká rezerva nad vrstvou, Q18) se do `score_range` nepromítá. (b) Horní hranice vrstvy je jeden bod z interpolace, ačkoli
leží kdekoli mezi saturovanou a suchou hladinou (Q18). (c) Rozlišení dnů s tenkou rezervou z dat modelu nejde (Q18 A2).
(d) Prahy verdiktu 70/45 jsou pevné; skóre není kalibrované na pravděpodobnost.

**Zjištění z prvního živého dotazu (2026-12-14, `log-inputs`).** (1) Živý `best_match` pro Madeiru je v hodnotách shodný s
`icon_seamless`; u proměnných, které ICON nemá (hladina 825 hPa), se doplňuje z GFS. Hindcast `historical_forecast` je naopak GFS.
Backtest tedy neověřuje to, co vidí uživatel. (2) Hladinu 825 hPa vrací jen GFS a `best_match`; ECMWF, ICON ani Météo-France ji
nemají (ECMWF nemá ani 800 hPa), proto kroky (b) a (c) musí modely převést na společnou výškovou mřížku z hladin, které mají.
(3) `visibility` chybí v ECMWF, ICON i Météo-France, `precipitation_probability` v Météo-France. (4) Modely se silně rozcházejí:
nárazy GFS 6 vs. ICON 27–37 km/h, nízká oblačnost 1 % (MF) až 100 % (GFS) pro stejnou hodinu. (5) Cena dotazu: 136,5 jednotky
minutového limitu 600 (hlavní dotaz pipeline 61,2); 5 běhů denně ≈ 680 jednotek, řádově 7 % denního limitu 10 000.

**Logování vstupů (zavedeno 2026-12-14, bez vlivu na skóre).** `madeira log-inputs` (workflow `log-inputs.yml`) zapisuje
`ground_truth/forecast_inputs/YYYY-MM-DD.jsonl` (den události): `best_match`, ECMWF, ICON, GFS, Météo-France × 7 lokalit
(Arieiro, východní a západní obzor, Funchal, São Vicente, Bica da Cana, Ponta do Pargo) × východ/západ, okno ±2 h, na hladinách
925/850/825/800/700 hPa teplota, RH, výška, rychlost a směr větru, přízemní veličiny. Fáze `eve` (poslední běh před 23:00 UTC
dne předtím) a `morn` (poslední běh 1–4 h před událostí, cílově 2–3 h) se nepřepisují. Spotřeba každého běhu se zapisuje do
`api_cost.jsonl`. Velikost ~80 kB na fázi, odhad 4–5 MB za měsíc.

**Pravidla vyhodnocení stínového multi-model skóre (zafixováno předem, 2026-12-14).** Cílem je, aby se agregace, váhy a práh
nemohly dolaďovat zpětně.
1. **Data:** jen dny po 2026-12-15 se zalogovanými vstupy (`forecast_inputs`), hodnocené pozorováním; starý GFS hindcast se
   k rozhodnutí o vahách nepoužije. Hodnotí se oba okamžiky zvlášť: `eve` (rozhodnutí, zda vstávat) a `morn` (potvrzení).
2. **Metrika (primární):** vážená ztráta = Σ cena chyby, kde chyba o stupeň = 1, o dva stupně = 2 a **falešné GO se násobí 2,5**
   (zbytečná cesta za mlhou je horší než zmeškané pěkné ráno). Sekundárně: počet falešných GO, počet přesných, AUC NO_GO × GO.
3. **Přijetí:** nejméně 20 nových hodnocených událostí (východ i západ dohromady, z toho aspoň 8 s NO_GO nebo MAYBE). Stínové
   skóre musí mít nižší váženou ztrátu **a** ne víc falešných GO než nasazené skóre na `eve` i `morn`. Jinak se nenasazuje.
4. **Zafixováno před startem (nesmí se měnit podle výsledků):** skóre se počítá stejným vzorcem z profilu každého modelu zvlášť
   (společná výšková mřížka, bez doplňování chybějících hladin z jiného modelu); agregace = nižší ze skóre dostupných modelů
   (`min`), alternativně průměr jako referenční varianta; váhy modelů jsou stejné. Přidat jiný agregátor nebo model lze jen
   jako novou, výslovně označenou variantu a vyhodnotí se na dalších 20 událostech.
5. **Hodnocení bez pozorování** (jako 3/12, 4/12 západy) se do vyhodnocení nezapočítají; verdikty odhadnuté z popisu se
   označí a počítají se zvlášť.

**Stínový režim (b + c) zaveden 2026-12-14, bez vlivu na nasazené skóre.** `madeira shadow-score YYYY-MM-DD` složí ze zalogovaných
řádků `ForecastBundle` každého modelu zvlášť a skóruje ho stejnými extraktory a vzorci jako produkce, **jen z hladin, které
model skutečně vrací** (žádné doplňování z GFS). Hladina 825 hPa se použije jen tam, kde existuje (GFS): `summit_rh` se pak
interpoluje po výšce přes 850/825/800 hPa a horní hranice vrstvy se hledá i mezi 850 a 825 hPa (`inversion.py`; produkční
dotaz 825 hPa nestahuje, nasazené skóre se tím nemění, backtest 27/9/9 beze změny). Referenční `best_match` se přepočítá bez
825 hPa a odpovídá nasazenému skóre (15/12 východ 9 %, západ 35 % = `forecast_log`). Agregace `min` a `mean` z ECMWF, ICON,
GFS a Météo-France, vážená ztráta (falešné GO ×2,5) je v `shadow_score.evaluate`. První výsledek (15/12, `eve`): východ
best_match 9, ECMWF 3, ICON 10, GFS 3, MF 16, min 3; západ best_match 35, ECMWF 39, ICON 35, **GFS 91**, MF 35, min 35.
ECMWF nemá 800 hPa, jeho skóre se počítá z 850/700 hPa (fallback v `rh_aloft`/`summit_rh`) a je méně věrohodné.

**Ověření provozu 2026-12-14:** ruční běh `log-inputs.yml` prošel (run 49358262687), commit bota `871aab2`, fáze `eve` se
přepsala (ne zdvojila), cena 136,5 jednotky na běh. Po 2–3 automatických dnech porovnat `api_cost.jsonl` s reálnou spotřebou
hlavní pipeline (jeden hlavní dotaz = 61,2; počet dotazů na běh je třeba doměřit).

**Doporučené pořadí.** (1) Logovat vstupní profily do `forecast_log` (nulové riziko, umožní férový backtest). (2) H2: RH825 jako
`summit_rh` (malá, splňuje (a)–(b), potvrzení 2 dny). (3) Rozptyl více modelů použít jako *nejistotu* (rozsah skóre a hláška
„zkontroluj webkameru", Q16 D), ne jako změnu skóre, dokud nebude víc hodnocených dnů. (4) Dál sbírat pozorování (mlha ano/ne,
obzor, vítr).

## Q20 · Veto „vrchol v mlze": dohlednost a vlhkost jako limit, ne jako jedna z komponent – `OPEN` (hypotéza)

**Pozorování.** 14/12 východ: model GO 90 % (po opravě 825 hPa MAYBE 53–55 %) při `visibility` 1 km a RH 825 hPa 79 %, skutečnost
hodně mraků, hezky vidět nebylo. 13/12 mělo dohlednost 0 km, ale to už chytil strop přelévání. Komponenta `visibility` (váha 0,25)
se u 14/12 snížila na 0,67 a zbylé komponenty (nízká oblačnost 0 %, vítr, barvy) ji převážily.

**Hypotéza H3.** Pokud je vrchol v mlze nebo ve vlhku, ostatní komponenty (obloha, barvy, vítr) nemají smysl a skóre nemá
převyšovat strop daný nejhorší z „limitujících" podmínek (dohlednost, RH ve výšce vrcholu, rozdíl T − rosný bod). Dnes jsou tyto
podmínky jen vážená komponenta (+ brána `fog`, která nezasáhla, protože RH ve výšce vrcholu vyšla z interpolace 54 %).
Fyzikálně jde o veto, ne o průměr.

**Stav.** Pouze hypotéza, nic se nemění. Nemíchat s dalšími úpravami (825 hPa, multi-model). Ověřit až na zalogovaných datech:
kolik dnů s dohledností < 2 km při jinak „čistém" profilu bylo skutečně mlha a kolik GO s dohledností < 2 km existuje
(říjnová kalibrace: 10/10 měl dohlednost 0,7 km a byl GO, takže veto nemůže být jen podle `visibility` modelu).

**Dodatek 2026-12-14 (dostupnost veličin).** `visibility` mají v Open-Meteo jen GFS (a tedy i `best_match`); ECMWF, ICON ani
Météo-France ji nevracejí. Pravidlo pro mlhu na vrcholu proto nesmí stát jen na ní, ale na veličinách, které mají i jemnější
modely: RH, teplota a rosný bod a vítr na výšce vrcholu (hladiny 850/825/800 hPa přes geopotenciální výšku). Data ale říkají,
že GFS dohlednost **není šum**: AUC NO_GO × GO = 0,76 (27 východů; celé skóre 0,74), při dohlednosti < 2 km (9 dnů) bylo 7×
NO_GO a 2× GO (10/10: 0,6 km, 6/12: 1,0 km). Je to tedy užitečný, ale nespolehlivý ukazatel jednoho modelu; veto by mělo
kombinovat vlhkost u vrcholu s dohledností a ověřit se na zalogovaných produkčních datech. (Hodnota 0,61 z Q19 patří celému
skóre přepočtenému z GFS profilu, ne dohlednosti.)

---

## Log rozhodnutí

| Datum | Položka | Výsledek | Důvod / odkaz |
|---|---|---|---|
| 2026-11-13 | Bica wet-column (stejná hladina dvakrát) | `FIXED` | commit `0cb6b58`, test `test_bica_single_moist_level_at_summit_does_not_cap_clear_sunrise` |
| 2026-11-15 | Web „Načítám předpověď…" (chybějící čárka v `docs/index.html`) | `FIXED` | commit `9a763de`, test `tests/test_frontend.py` (`node --check` inline skriptů) |
| 2026-11-13 | Telegram bot, `data/madeira.db` jako zdroj pravdy | `FIXED` | skutečnost je v `ground_truth/ratings.json` (`madeira rate`), commit `b5152a2` |
| 2026-12-07 | Q16/Q17 sezónnost, pozorování 2.–7. 12. | `WATCH`, bez změny modelu | Uživatel schválil: žádný sezónní přepínač, prahy zůstávají univerzální; verdikty 24/11, 1/12, 4/12, 7/12 potvrzeny; západy 3., 4., 7. 12. zůstávají nehodnoceny. |
| 2026-12-07 | Q16 D – zobrazení nejistoty („vlhko bez potvrzeného mraku → zkontroluj webkameru") | `TODO` (schváleno, neimplementováno) | Jen výstup, skóre ani backtest se nemění. Spouštěč: cap přelévání bez nalezené vrstvy (`spill_deck` bez mraku) nebo mlhová brána s vrstvou ≥ 500 m pod vrcholem. Provést jako samostatnou změnu s testem. |
| 2026-12-07 | Formát ranních pozorování | `DOHODNUTO` | Odteď: mlha ano/ne, obzor na východě viditelný ano/ne, vítr (pocitově). Podklad pro hypotézu H1 (vítr) v Q16. |
| 2026-12-14 | Q18 – pozorování 8.–14. 12. (osm nadhodnocení, mlha při vrstvě 120–150 m pod vrcholem) | `OPEN`, bez změny modelu | Zkoušeno: rezerva 250 m / rampa 150 m i intervalový odhad horní hranice; obě zhorší říjnové GO dny 10/10 a 11/10 (kalibrační sada), proto **nezavedeno**. Q18 A2. 12/12 a 14/12 nevysvětleno. |
| 2026-12-14 | Q19 – analýza optimalizace predikce (hladina 825 hPa, více modelů, hindcast × provoz) | `OPEN`, bez změny modelu | Kandidát H2 (RH825 jako `summit_rh`) opraví 12/12 a 14/12 bez zhoršení; více modelů a logování vstupů navrženo. Čeká na rozhodnutí. |
| 2026-12-14 | Q19 – logování vstupů (a) a pravidla vyhodnocení stínového multi-model skóre (d) | `DOHODNUTO`, zavedeno | `madeira log-inputs`, workflow `log-inputs.yml`; fáze `eve`/`morn` se nepřepisují; spotřeba 136,5 jednotky na běh. Kroky (b) 825 hPa jako výšková interpolace a (c) stínové skóre následují po ověření spotřeby. |
| 2026-12-14 | Q20 – veto vrcholu v mlze (dohlednost/vlhkost jako limit) | `OPEN` (hypotéza) | Zapsáno, do skórování se nezasahuje. Pozor na 10/10: GO při dohlednosti modelu 0,7 km. |
| 2026-12-14 | Q19 – stínový režim (b) 825 hPa po výšce a (c) multi-model `min`/`mean`, `madeira shadow-score` | `ZAVEDENO` (jen stín) | Nasazené skóre beze změny (backtest 27/9/9). Pravidla vyhodnocení zamčená výše; rozhodnutí o nasazení až po ≥ 20 nových hodnocených událostech. |
| 2026-12-14 | Q20 – GFS `visibility` jako ukazatel mlhy | `WATCH` | AUC 0,76, ale jen GFS; veto musí stát i na RH/T/Td/větru ve výšce vrcholu. |
