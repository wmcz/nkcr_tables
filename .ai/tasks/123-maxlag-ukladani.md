# Ukládání stránek přes maxlag (8. 12. 2026)

Při nočních lazích Wikidat se stránka týdne neukládala – pywikibot čekal desítky minut a nakonec to vzdal.

## Úpravy (`create_nkcr_table.save_page`, `nkcr_oldest_not_update.save_with_maxlag_fallback`)
Po dobu ukládání, po každém pokusu se vrací původní hodnoty:
- `max_retries = 5` (výchozí 15), `retry_max = 30` (výchozí 120 s)
- `socket_timeout = (60, 120)` (výchozí 6,05/45) – urllib3 posílá tělo POSTu s connect timeoutem,
  ~1 MB stránka padala na „The write operation timed out“
- 1. pokus s maxlagem; po `MaxlagTimeoutError` další pokus hned bez `write_maxlag` **i bez `read_maxlag`**
  (save posílá i čtecí dotazy, ty s `read_maxlag = 30` jinak padaly dál)

Commity f06632b, 47bba9c, 276bf03, 848f6ad, c2fa48d (pushnuto na wmcz/nkcr_tables).

## Ověření
- Ruční běh 02:30: 1. pokus 5× maxlag, 2. pokus bez maxlagu → `…/2026/48` uložena 02:33:43.
  Hlavní stránka bez nové revize – obsah byl už aktuální (týden 48).
- Nový `socket_timeout` naostro zatím neověřen.

## Nasazení na havel (8. 12.)
- Nahrány `create_nkcr_table.py`, `nkcr_oldest_not_update.py` (git blob = HEAD c2fa48d), nahrával Jirka přes `!`
  (privacy plugin blokuje práci se souborem, který má e-mail v UA).
- Před tím na serveru: `create_nkcr_table.py` = 2fc9143, `nkcr_oldest_not_update.py` = 95977eb.
  Nasazením se dostal na server i 167db3b (hledání podle labelu, lokální `nkcr_<rok>_<týden>.wiki` v cwd cronu).
- `nkcrlib`, `quickstatements`, `nkcr_record`, `wikitable` = HEAD; `autrecord`, `autxmlhandler` se liší (nedotčeno).
- Zálohy: `~/new-authorities/{create_nkcr_table,nkcr_oldest_not_update}.py.bak-20261208`.
- Po nasazení (~9:05) cron uložil `…/2026/48` v 9:46 (−65 560 B), tedy už s novým kódem.

## Díla (pole 130) a „None“ v popisu (8d146a2, nasazeno na havel 10. 12.)
- U českého vydání (130 `$l Česky`) je první 430 český label (Lcs), sloupec Jméno „český název (originál, česky)“,
  originál bez tečky jde do Lmul a P1810. U jiných jazyků je 430 jen jiný pravopis, nepoužívá se.
- Popis: 678, u děl fallback na 667; bez popisu prázdná buňka místo „None“.
- Userscript hledá i jméno bez prostředních iniciál („Hanna P. Bagger“ → „Hanna Bagger“).
- Na havel nahrány `autrecord.py` (byl tam ještě před refaktorem 954c7b0), `nkcr_record.py`, `nkcrlib.py`,
  `create_nkcr_table.py`; všechny = HEAD 8d146a2. Zálohy `*.py.bak-20261210`.
- Kontrola 11. 12.: `…/2026/48` uložena s novým formátem (u `unn20261316999` „Biblické příběhy pro děti
  (Children's Bible stories, česky)“); další běhy cronu bez revize, obsah se neměnil.

## Žánr/forma (pole 155) – „None“ v názvu (58853e3, nasazeno na havel 12. 12.)
- `fd` záznamy mají název v 155 (`fd1317508` „pamětní knihy“), `AutRecord.name()` ho nečetl → „None“ ve sloupci Jméno.
- 155 přidáno do seznamu polí v `name()`; na exportu týdne 48 má všech 795 záznamů název.
- Na havel nahrán `autrecord.py` (= HEAD 58853e3), záloha `autrecord.py.bak-20261212`.
- Cron uložil `…/2026/48` 12. 12. v 11:32 s „pamětní knihy“, na stránce už žádné „None“.
