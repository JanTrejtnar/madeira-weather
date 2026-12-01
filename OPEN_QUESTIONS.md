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

## Stav dat (k 2026-12-01)

- Zlatá sada: 15 dní, 21 srovnatelných hodnocení. Model 15× přesně, 5× podhodnotil, 1× nadhodnotil (viz Q15).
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

---

## Log rozhodnutí

| Datum | Položka | Výsledek | Důvod / odkaz |
|---|---|---|---|
| 2026-11-13 | Bica wet-column (stejná hladina dvakrát) | `FIXED` | commit `0cb6b58`, test `test_bica_single_moist_level_at_summit_does_not_cap_clear_sunrise` |
| 2026-11-15 | Web „Načítám předpověď…" (chybějící čárka v `docs/index.html`) | `FIXED` | commit `9a763de`, test `tests/test_frontend.py` (`node --check` inline skriptů) |
| 2026-11-13 | Telegram bot, `data/madeira.db` jako zdroj pravdy | `FIXED` | skutečnost je v `ground_truth/ratings.json` (`madeira rate`), commit `b5152a2` |
