# OAuth 2 přihlášení k Wikimedia API (rate limity)

## Problém
Běhy byly pomalé a běžně padala 429. Přímé `requests` dotazy šly anonymně (třída „unauthenticated bot“, 200 req/min)
a kontrola duplicit `already_filled_in_wikidata` posílala jeden SPARQL dotaz na WDQS za každý záznam.

## Zjištění
- Frettiebot má na Wikidatech bot flag → podle https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits je exempt.
  Pywikibot (bot password + cookies) proto zůstává na bot password.
- Pywikibot 11.8 umí jen OAuth 1.0a, OAuth 2 ne.
- WDQS má vlastní limity, OAuth je neobejde.

## Řešení (commity, pushnuto do wmcz/nkcr_tables master 18. 10.; `d8ba817` – `oauth.txt` v `.gitignore`)
- `82e18aa` – `nkcrlib.wikimedia_headers()` přidá `Authorization: Bearer $WD_OAUTH2_TOKEN` (bez tokenu anonymně).
  `nkcrlib.wikimedia_session` je sdílená `requests.Session` kvůli cookies, hook na 401 zastaví běh, aby prošlý token
  tiše nevypnul kontrolu duplicit. `already_filled_in_wikidata`: SPARQL → `list=search&srsearch=haswbstatement:P691=<aut>`.
  Token používají `already_filled_in_wikidata`, `_qid_from_mediawiki` a `get_missing_cs_terms`; `hub.toolforge.org` ne.
- `5f41739` – oprava přihlášení pywikibota: commit 50e8f9e (`user-password.py` s `__import__('os').environ...`)
  nemohl fungovat, pywikibot čte password soubor přes `literal_eval`. Projevilo se to až po vypršení cookie.
  `user-config.py` teď z `WD_BOT_PASSWORD` generuje `.pywikibot-password.py` (0600, v `.gitignore`).
- `86451c5` – `get_exist_pages`: jeden `allpages` dotaz místo ~580× `page.get()`. 3:50 → 1,8 s, výstup shodný
  i s pořadím (306 týdnů).
- `1192fe8` – odstraněn nepoužívaný `user-password.py`.

## Token
Owner-only OAuth 2 consumer na Meta pod účtem Frettiebot, projekt `*`, granty `basic, highvolume, editpage,
createeditmovepage`. Na Wikidatech přes token `bot: True`, `apihighlimits: True`.
Lokálně v `~/.zshrc` jako `WD_OAUTH2_TOKEN`.

## Ověřeno lokálně
- Existující P691 → True, neexistující → False, QID z cs wiki, chybějící cs termy.
- Neplatný token → RuntimeError s odpovědí API.
- Login pywikibota: Frettiebot, bot flag.
- `nkcr_actual_updater.py` s plným tokenem: 740 záznamů, žádná 429, exit 0, 4:15 (dřív 7:37).
  Týden 40 se nezměnil, takže se nic neukládalo – uložení změněné stránky zatím neověřeno.

## Nasazení na havel.wikimedia.cz (user frettie, 18. 10.)
- Kód v `~/new-authorities` (není git, kopie): nahrány `create_nkcr_table.py`, `nkcrlib.py`, `user-config.py`
  (md5 shodné s lokálními). Před přepisem ověřeno, že serverové soubory byly shodné s 50e8f9e.
- `~/.wd_env` (0600): `WD_BOT_PASSWORD` (převzato ze serverového `.bashrc`) + `WD_OAUTH2_TOKEN`.
- Crontab: joby `nkcr_actual_updater.py`, `nkcr_older_updater.py`, `nkcr_oldest_not_update.py` (a zakomentovaný
  `nkcr_run_more_pages.py`) začínají `. /home/frettie/.wd_env &&`. Cron `.bashrc` nenačítá a `.bashrc` má navíc
  guard pro neinteraktivní shell, proto samostatný soubor.
- `.bashrc`: na konci `[ -f ~/.wd_env ] && . ~/.wd_env` pro ruční běhy.
- Zálohy: `~/new-authorities/{create_nkcr_table,nkcrlib,user-config}.py.bak-20261018`, `~/crontab.bak-20261018`.
  Rollback = vrátit `.bak` soubory a `crontab ~/crontab.bak-20261018`.
- Ruční test `nkcr_actual_updater.py` se stejným prostředím jako cron: exit 0, 740 záznamů, login přes
  vygenerovaný `.pywikibot-password.py`, uloženy `…/2026/40` i hlavní stránka. Trvalo 12:21.
- Token na serveru ověřen: Frettiebot, `bot: True`. 10× `already_filled_in_wikidata` 2,4 s, `_qid_from_mediawiki` 0,4 s,
  ale `_qid_from_hub` (hub.toolforge.org) 22,8 s – pravděpodobný zdroj pomalého běhu, neřešeno.
- Serverový `user-password.py` smazán po úspěšném testu.

## Zrychlení běhu (commity 7a6fafd, 2fc9143, nasazeno na havel 18. 10.)
- Hub nebyl příčina: v týdnu 40 se nevolal ani jednou. Přesto oprava `7a6fafd` – na 4xx (404 = článek neznámý)
  se už neopakuje 5× po 5 s (~22 s na volání).
- Profil serveru: `load_to_table` 206 s, z toho 182 s = 748× `already_filled_in_wikidata` (0,24 s/záznam).
- `2fc9143` – `fetch_existing_auts` načte ID ze souboru předem a ověří je SPARQL `VALUES` po 200 (4 requesty/týden).
  Týden 40: shodných 266 nálezů, 6,4 s lokálně / 3,0 s na serveru místo ~204 s. Při selhání fallback po jednom
  přes Action API. Záloha na serveru: `create_nkcr_table.py.bak-20261018b`.
- Ruční test celého běhu na serveru trval 12:21, ale samotné zpracování jen ~3,5 min, FTP 6 s. Kde se ztratilo
  zbylých ~9 min: vyjasněno profilem celého `run()` (18:34–18:58, 1424 s, ještě se starou kontrolou duplicit):
  `save_page` 1213 s, z toho 1176 s v `time.sleep` (65×) – pywikibot throttle při ukládání (`throttle.wait` 936 s,
  z toho `lag` 409 s = čekání na maxlag) a naše 120s pauzy po `MaxlagTimeoutError`. Maxlag na Wikidatech zahrnuje
  i lag WDQS („Waiting for wdqs1016…“), takže při zpožděném query service se bot editace odkládají.
  Souběžně běžel cron `actual` z 18:30 (2× MaxlagTimeoutError, dojel 18:56) a pywikibot sdílí `throttle.ctrl`
  mezi procesy, takže si čekání navzájem prodlužují. První ruční test (18:05) se zase potkal s cronem
  `nkcr_older_updater.py` (`5 */3`). Není to chyba našeho kódu, neřešeno.

## Provoz po nasazení (kontrola 19. 10. dopoledne)
- `…/2026/41` vytvořil cron 18. 10. 22:42 UTC (965 kB). Po QuickStatements dávce Frettiebota (19. 10. 2:31 UTC,
  doplnění P691 k desítkám položek) se při dalších bězích zmenšila na 727 kB / 590 řádků (2:31 a 3:38 UTC) –
  hromadná kontrola duplicit vyplněné záznamy správně vyřadila.
- `…/2026/30` aktualizoval `nkcr_oldest_not_update.py` v 6:00 UTC.
- Cron `actual` 9:30–9:45 bez chyby, 2× `MaxlagTimeoutError` (čekání 120 s), obsah beze změny → bez editace.
  Maxlag na Wikidatech v tu dobu 7,2 s kvůli lagu WDQS – běh prodlužuje ukládání, ne zpracování.
- Souběh cron jobů Jirka neřeší, „moc se nepotkají“.

## Otevřené
- Hromadná kontrola duplicit jde přes WDQS, čerstvě přidané P691 se tam objeví až po lagu query service
  (obvykle minuty). Fallback `haswbstatement` má obdobné zpoždění indexu CirrusSearch.
- `label_deduplicator.py` dál používá `wbi_login.Login` s bot password. Je to bot s flagem, takže exempt.
- `nkcr.py` (starší skripty) volá anonymně `tools.wmflabs.org/hub`, ten se neměnil.

## Kontrola editací 21. 10.
- Stránky týdnů 30–41 ukládá cron každou noc (~22:05–22:31 UTC), změna je jen datum P813 v QS odkazech
  (`now_time()`), proto `sizediff 0`. Staré chování, ne regrese. Ukládání 11 stránek teď trvá ~3 min (dřív 22:25–23:51).
- Týdny 41, 40, 37: 589 / 447 / 110 řádků, SPARQL `VALUES` – ani jedno ID už nemá P691 na WD. Kontrolní dotaz
  na Q113846490 (`jo20261312712`, doplněno 19. 10., z tabulky 41 vyřazeno) P691 vrací.
- Týden 42 zatím není – 41 vznikl v neděli 18. 10., 42 se čeká kolem 25. 10.
- Frettiebot dělá i editace popisů „Update Czech description from NKČR OAI-PMH data (field 678a)“ (~3 500 od 19. 10.),
  ty z tohoto repa nejsou.

## Ruční běh updaterů 29. 10. a kontrola editací 3. 11.
- `nkcr_actual_updater` (~16:38 UTC) a `nkcr_older_updater` (týdny 41–32) proběhly bez chyby, data jen z FTP.
  Na WD nevznikla ani jedna revize – obsah byl stejný jako z noci, pywikibot hlásí „saved“ i u null editu.
- Editace stránek 29. 10. – 2. 11. jsou z plánovaného běhu (ne z tohoto stroje, lokální crontab nic nemá).
  Vyřazené řádky (týdny 40–43, 7 revizí, 411 ID) mají všechny P691 na WD. Týden 43 založen 1. 11., týden 32
  dostal banner „není aktualizována“, hlavní stránka ukazuje 43.
- 29. 10. 20:06 UTC chyběly v týdnech 41/40 u existujících položek `Lcs`/`Dcs` (Q29829221, Q5412353, Q1504878…),
  noční běh 23:06 je vrátil. `get_missing_cs_terms` při chybě API vrací False/False a neuloží cache – přechodná chyba
  (nejspíš 429), ne bug. Jen se o ni nedozvíme, chyba se nikde nevypíše.
- Editace položek „Update NK ČR – P101, P106…“ (~560 od 29. 10.) jsou z `nkcr_catmandu`, ne z tohoto repa.
