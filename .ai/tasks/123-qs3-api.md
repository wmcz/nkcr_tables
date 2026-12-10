# QuickStatements 3 – odkazy a API pro strojové zakládání

## Hotovo (20. 11. 2026)
- `quickstatements.py`: `QUICKSTATEMENTS_LINK` → `https://qs-dev.toolforge.org/batch/new/?v1=`
  - ověřeno ve zdrojáku QS 3: `new_batch` bere `request.GET["v1"]`, parser `||` → nový řádek, prázdné řádky přeskakuje,
    `S…|S…` = jeden referenční blok (nový až `!S`), `Lmul` i data `-00` projdou.
  - pozor: typ dávky (V1/CSV) si QS 3 pamatuje v session – když měl uživatel naposledy CSV, je třeba přepnout.

## Proč QS 2 laguje (rozbor)
- „Doplnit do Q“: QS 2 rozseká řádek na samostatné editace (label, statement, qualifier, sources, …),
  před každou dělá `loadItems` celé položky, běží z prohlížeče sekvenčně, posílá `maxlag=5` a při lagu spí.
- „Vytvořit“: `compressCommands` → jediný `wbeditentity`; server odpovídal rychle (~0,4 s).
  Příčinu lagu u nových položek se nepodařilo bez přihlášení dohledat; uživatel to dál neřeší, chce API.
- QS 3: REST API, bez maxlag, `combine_commands` slučuje příkazy na jednu položku, běží na serveru.

## API QS 3 (repo wikimediabrasil/quickstatements3, commit a7c749d)
- Swagger: https://qs-dev.toolforge.org/api/docs, schéma `/api/docs/schema`
- Auth: `Authorization: Token <klíč>`, klíč se generuje na https://qs-dev.toolforge.org/auth/profile/ („API Token“).
  Edituje se pod OAuth tokenem uloženým při přihlášení na webu (refresh přes refresh_token).
- `POST /api/v1/batches/` – pole: `name`, `v1` (příkazy, `||` nebo `\n`), `wikibase`, `combine_commands`, `block_on_errors`
  - batch vznikne rovnou se stavem INITIAL → démon `send_batches` ho spustí bez náhledu a bez potvrzení.
  - `combine_commands` má v modelu default **False** (web posílá True) → v API posílat `true`.
  - **nepouštět pole `wikibase`**: `validate_wikibase` má `assert client.get_is_blocked()` (obrácená podmínka),
    takže pro neblokovaného uživatele vrátí „Failed to authenticate“. Bez pole se validátor nespustí
    (tím se ovšem přeskočí i kontrola autoconfirmed) – takhle to dělá i jejich test `test_create_batch_endpoint`.
- `GET /api/v1/batches/<id>/` – stav + souhrn, `GET /api/v1/batches/<id>/commands/` – příkazy (stránkované).

## Proč ne API QS 3 z tabulky
- qs-dev nemá CORS (preflight z wikidata.org → 401 bez Access-Control-*), token nesmí být na veřejné stránce.

## User script `userscript/nkcr-parovani.js` (zvolená varianta „kandidáti v řádku“)
- Bere příkazy z existujících QS odkazů (`#v1=` QS 2 i `?v1=` QS 3), whitelist příkazů, jinak řádek odmítne.
- Kandidáti: label + všechny aliasy (azbuka!) přes `wbsearchentities` i CirrusSearch, `wbgetentities`,
  řazení podle shody roku narození; vyřazeny šablony/kategorie/rozcestníky; u lidí jen P31=Q5
  (u „Doplnit“ se člověk pozná podle cílové položky). Kandidát s jiným P691 je označen.
- Uložení: jedna editace `wbeditentity`; CREATE jen s labelem a po kontrole `haswbstatement:P691`;
  doplnění podle pravidel z Pythonu (cs label/popis jen když chybí, žádné mul, aliasy `add`,
  P569/P570 jen když chybí, P691 jiné → stop), `baserevid`. Výsledek ✓ Qxxx · diff, pamatuje se v localStorage.
- Výchozí režim nanečisto (čitelný souhrn + JSON). Běží na stránkách týdnů i na hlavní „New authorities“.
- Whitelist hlídá i hodnoty (P31 = Q5, P21 = muž/žena, S248 = Q13550863, formát NKČR ID).
- Fulltext bez uvozovek: NKČR míchá písma („Ольга Кіc“ má latinkové c), frázové hledání pak nenajde nic.
- Selhané hledání (429) se hlásí jako neúplný výsledek, ne „nic nenalezeno“.
- Ověřeno i na živé stránce 2026/44 (Vector 2022, skutečné mw, POSTy zahozené na síti); zarovnání do ±0,7 px.
- Ověřeno: Node nad 930 odkazy (týdny 22, 37, 40, 42, 43, 44) – 926 OK, 4 = rozbité `fd` řádky `P1810||`;
  headless Chrome nad uloženou stránkou 44 se stubem mw (čtení živě, zápis zablokovaný): AV MEDIA → Q67811863,
  Ol'ha Kis jen lidé, CREATE nanečisto, dvojklik = 1 POST, zarovnání ikon/textu do 1 px.
- Neověřeno: skutečný zápis (`claims` bez id se přidávají, aliasy s `add`, čas `-00` s přesností 10) –
  první ostrou editaci udělá uživatel a zkontrolujeme diff.

## Úpravy skriptu (20. 11. večer)
- Obsazený cs label → náš label do cs aliasů (bez ohledu na velikost písmen se neduplikuje).
- Kandidáti, nanečisto i chyby v plovoucím okénku; řádek tabulky nemění výšku ani šířku (změřeno headless).
- Stejné P31/P21 → doplní se reference NKČR (jen když tam není P248=Q13550863 ani P691).
- P569/P570: porovnání na společnou přesnost (rok uložený jako -00-00 i -01-01 sedí). Stejné → zdroj;
  přesnější na položce → nic; méně přesné sedící → vložit naše jako preferred, staré zůstává (preferred → normal); jiné → vynechat;
  stejné, ale deprecated → vynechat. Juliánský den ≠ gregoriánský.
- Generátor: wikitext se vždy uloží i do `nkcr_<rok>_<týden>.wiki` (pak teprve save na Wikidata).
- CREATE: aliasy posílat seskupené podle jazyka (`{cs:[…]}`); plochý seznam bez `add` nechal jen poslední alias (Q142229340, opraveno).
- Skript na wiki je `User:Frettie/nkcr parovani.js` (mezera) – common.js musí načítat `nkcr_parovani.js`.

## Další změny
- `quickstatements.py` `set_nkcr`: prázdné P1810 se vynechá (dřív `P1810||` rozbilo dávku). Řádky `fd` bez jména
  dál generují CREATE bez labelu – skript je zakládat odmítne.
- Necommitnuto; stránka týdne 44 (12:22Z) má ještě staré QS 2 odkazy → generátor běží jinde (server?).

## Otevřené
- 🔎 WD odkaz hledá s dovětkem „(firma)“ → nic nenajde; navrženo opravit v Pythonu.
- Sloupec Popis ukazuje „None“, když popis chybí.
