import json
import os
import re
import time
from collections import defaultdict
from urllib.parse import quote, unquote

import requests

from autrecord import AutRecord
import nkcrlib
from wikitable import WikiTable
from nkcr_record import nkcr_record

import pywikibot

WEEK_NUM_CONST = None

OLDER_UPDATER_PAGE_COUNT = 10

class create_table:

    def __init__(self):
        self.table: list = []
        self.quick_lines: list = []
        self.year: str = ''
        self.update_main_page: bool = True
        self.existing_auts = None
        self.output_file = None

    def table_line(self, record, count, mydata):
        assert isinstance(record, AutRecord)
        record_in_nkcr = nkcr_record(record)
        if (count % 10 == 0):
            print('nkcr record counter: ' + str(count))

        if self.already_filled_in_wikidata(record_in_nkcr.aut):
            return False

        if (record_in_nkcr.wikiproject_from_nkcr != ''):
            qid_from_wiki = self.get_qid_by_wiki(record_in_nkcr.wikilang_from_nkcr, record_in_nkcr.wikiarticle_from_nkcr)
            if (record_in_nkcr.wikidata_from_nkcr is None and qid_from_wiki is not None):
                record_in_nkcr.wikidata_from_nkcr = qid_from_wiki

        birth_to_table = record_in_nkcr.birth_to_quickstatements if record_in_nkcr.birth_to_quickstatements is not None else ""
        death_to_table = record_in_nkcr.death_to_quickstatements if record_in_nkcr.death_to_quickstatements is not None else ""

        table_columns = {
            'nkcr_aut': record_in_nkcr.aut,
            'name': str(record_in_nkcr.name) + nkcrlib.create_nkcr_link(record_in_nkcr.aut),
            'birth_qs': birth_to_table,
            'death_qs': death_to_table,
            'popis': record_in_nkcr.description or (record_in_nkcr.work or {}).get('note') or '',
            'akce': nkcrlib.create_search_link(nkcrlib.resolve_record_label(record_in_nkcr) or record_in_nkcr.name) + "&nbsp;/&nbsp;" + nkcrlib.create_quickstatements_link(
                record_in_nkcr)
        }

        self.table.append(table_columns)
        if record_in_nkcr.human:
            self.quick_lines.append(nkcrlib.create_quickstatements_link(record_in_nkcr, None, True))
        return False

    def load_to_table(self, file_name):
        self.existing_auts = self.fetch_existing_auts(file_name)
        nkcrlib.map_xml(self.table_line, file_name)

    def fetch_existing_auts(self, file_name):
        """Vrati mnozinu NKCR ID ze souboru, ktera uz maji P691 na Wikidatech, nebo None pri chybe."""
        auts = []
        nkcrlib.map_xml(lambda record, count, mydata: auts.append(record.aut()), file_name)
        auts = [aut for aut in auts if aut]
        existing = set()
        for start in range(0, len(auts), 200):
            values = ' '.join(json.dumps(aut) for aut in auts[start:start + 200])
            bindings = self._sparql('SELECT ?aut WHERE { VALUES ?aut { ' + values + ' } ?item wdt:P691 ?aut . }')
            if bindings is None:
                return None
            existing.update(binding['aut']['value'] for binding in bindings)
        return existing

    def _sparql(self, query):
        headers = {
            'Accept': 'application/sparql-results+json',
            'User-Agent': nkcrlib.WIKIMEDIA_USER_AGENT
        }
        for i in range(5):
            try:
                response = requests.post("https://query-main.wikidata.org/sparql", data={'query': query}, headers=headers, timeout=60)
                if response.status_code == 200:
                    return response.json()['results']['bindings']
                if response.status_code == 429:
                    time.sleep(int(response.headers.get('Retry-After', 60)))
                    continue
            except (KeyError, TypeError, ValueError, requests.exceptions.RequestException):
                pass
            if i < 4:
                time.sleep(5)
        return None

    def _resolve_file_path(self, week_num_force, year_num_force, from_exist_file):
        """
        Determines the XML file path based on parameters.

        Returns:
            File path string, or False if download failed.
        """
        if from_exist_file is not None:
            week_num_force_to_file_name = str(week_num_force).zfill(2)
            file = "/home/frettie/" + str(year_num_force) + '-wnew_m_' + week_num_force_to_file_name + '.xml'
            if (os.getcwd() == '/Users/jirisedlacek/htdocs/vkol'):
                file = "/Users/jirisedlacek/htdocs/vkol/" + str(year_num_force) + '-wnew_m_' + week_num_force_to_file_name + '.xml'
            return file
        else:
            return nkcrlib.download_actual_file_from_nkcr(week_num_force)

    def _build_wiki_table(self, week_num):
        """
        Creates a WikiTable from self.table data, filters out 'aun'/'kon' records,
        and returns the rendered wikitext.

        Args:
            week_num: The week number for the table caption.

        Returns:
            Rendered wiki table string.
        """
        wt = WikiTable()
        wt.set_caption(str(week_num) + '. týden')
        wt.set_week_num(int(week_num))
        wt.set_year(int(self.year))
        wt.add_header_column('NKČR')
        wt.add_header_column('Jméno')
        wt.add_header_column('Narození')
        wt.add_header_column('Úmrtí')
        wt.add_header_column('Popis')
        wt.add_header_column('Akce')

        pattern = re.compile(r'aun|kon')
        for l in self.table:
            if not pattern.findall(str(l['nkcr_aut'])):
                wt.add_line(l.values())

        for lin in self.quick_lines:
            print(lin)

        return wt.render()

    def _build_main_page_text(self, week_num, exist_weeks):
        """
        Generates the main page wikitext with links to all existing week pages.

        Args:
            week_num: The current week number.
            exist_weeks: List of dicts with 'year' and 'week' keys.

        Returns:
            Main page wikitext string.
        """
        weeks_by_year = defaultdict(list)
        for week in exist_weeks:
            weeks_by_year[week['year']].append(week)

        older_weeks_list = ''
        for year, weeks in sorted(weeks_by_year.items(), reverse=True):
            older_weeks_list += f"\n'''{year}'''\n"
            older_weeks_list += "{{Div col|colwidth=10em}}\n"
            for exist_week in sorted(weeks, key=lambda x: int(x['week'])):
                older_weeks_list += f"* [[/{year}/{exist_week['week']}|{exist_week['week']}. týden]]\n"
            older_weeks_list += "{{Div col end}}\n"

        actual_link = "{{/" + str(self.year) + '/' + str(week_num) + "}}"
        text_main_page = """Nové záznamy v databázi autorit NKČR

== Nejnovější týden (""" + str(week_num) + """) ==
""" + actual_link + """

== Starší ==
""" + older_weeks_list

        return text_main_page

    def save_page(self, week_num, table, quiet = False):
        site = pywikibot.Site('wikidata', 'wikidata')
        original_maxlag = pywikibot.config.write_maxlag
        original_read_maxlag = pywikibot.config.read_maxlag
        original_retries = pywikibot.config.max_retries
        original_retry_max = pywikibot.config.retry_max
        original_socket_timeout = pywikibot.config.socket_timeout

        for attempt in range(5):
            pywikibot.config.max_retries = 5
            pywikibot.config.retry_max = 30
            # urllib3 posílá tělo POSTu s connect timeoutem, ~1 MB stránka se při zátěži nestihne
            pywikibot.config.socket_timeout = (60, 120)
            if attempt >= 1:
                # po prvním neúspěšném pokusu zapisujeme i přes hlášený maxlag
                pywikibot.config.write_maxlag = None
                pywikibot.config.read_maxlag = None
            try:
                page = pywikibot.Page(site, 'Wikidata:WikiProject Czech Republic/New authorities/' + self.year + '/' + str(week_num))
                page.text = table
                page.save(quiet=quiet)
                if self.update_main_page:
                    exist_weeks = self.get_exist_pages(site)
                    text_main_page = self._build_main_page_text(week_num, exist_weeks)

                    page = pywikibot.Page(pywikibot.Site('wikidata', fam='wikidata'), 'Wikidata:WikiProject Czech Republic/New authorities')
                    page.text = text_main_page
                    page.save(quiet=quiet)
                return
            except pywikibot.exceptions.NoPageError:
                print('No page:' + 'Wikidata:WikiProject Czech Republic/New authorities')
                return
            except (pywikibot.exceptions.MaxlagTimeoutError, pywikibot.exceptions.OtherPageSaveError) as e:
                # page.save() obaluje MaxlagTimeoutError do OtherPageSaveError
                if isinstance(e, pywikibot.exceptions.OtherPageSaveError) \
                        and not isinstance(e.reason, pywikibot.exceptions.MaxlagTimeoutError):
                    raise
                if attempt < 4:
                    print(f'MaxlagTimeoutError při ukládání (pokus {attempt + 1}/5), zkouším znovu bez maxlag')
                else:
                    print('MaxlagTimeoutError: všechny pokusy selhaly, stránka nebyla uložena')
            finally:
                pywikibot.config.write_maxlag = original_maxlag
                pywikibot.config.read_maxlag = original_read_maxlag
                pywikibot.config.max_retries = original_retries
                pywikibot.config.retry_max = original_retry_max
                pywikibot.config.socket_timeout = original_socket_timeout

    def get_exist_pages(self, site):
        prefix = 'WikiProject Czech Republic/New authorities/'
        exist_weeks = []
        for page in site.allpages(prefix=prefix, namespace=4, filterredir=False):
            match = re.fullmatch(r'(\d{4})/(0|[1-9]\d?)', page.title(with_ns=False)[len(prefix):])
            if match:
                exist_weeks.append({'week': match.group(2), 'year': match.group(1)})
        exist_weeks.sort(key=lambda wk: (int(wk['year']), int(wk['week'])))
        return exist_weeks

    def prepare_pages_for_older_updater(self, exist_pages, actual_year, actual_week_num):
        prepared = []
        exist_pages.reverse()
        for wk in exist_pages:
            if (int(wk['year']) == actual_year and actual_week_num == int(wk['week'])):
                continue
            if (int(wk['year']) == actual_year):
                if (len(prepared) < OLDER_UPDATER_PAGE_COUNT):
                    prepared.append(wk)

        if (len(prepared) < OLDER_UPDATER_PAGE_COUNT):
            for wk in exist_pages:
                if (len(prepared) < OLDER_UPDATER_PAGE_COUNT):
                    if (int(wk['year']) == actual_year - 1):
                        prepared.append(wk)
        return prepared

    def already_filled_in_wikidata(self, nkcr_aut=''):
        if self.existing_auts is not None:
            return nkcr_aut in self.existing_auts
        # Fallback po jednom zaznamu pres Action API; SPARQL po jednom narazel na limity WDQS.
        api = "https://www.wikidata.org/w/api.php"
        params = {
            'action': 'query', 'list': 'search', 'srsearch': 'haswbstatement:P691=' + str(nkcr_aut),
            'srnamespace': 0, 'srlimit': 1, 'srinfo': '', 'srprop': '', 'format': 'json'
        }
        headers = nkcrlib.wikimedia_headers('application/json')
        for i in range(5):
            try:
                response = nkcrlib.wikimedia_session.get(api, params=params, headers=headers, timeout=30)
                if response.status_code == 200:
                    data = response.json()
                    return len(data['query']['search']) > 0
                if response.status_code == 429:
                    retry_after = int(response.headers.get('Retry-After', 60))
                    time.sleep(retry_after)
                    continue
                if i < 4:
                    time.sleep(5)
            except (KeyError, TypeError, requests.exceptions.RequestException, json.decoder.JSONDecodeError):
                if i < 4:
                    time.sleep(5)
                else:
                    return False
        return False


    def get_qid_by_wiki(self, project, article):
        # `project` je jazykovy kod wiki (napr. "ca"), `article` muze prijit
        # percent-enkodovany z pole 856 $u (napr. "Antoni_Gaud%C3%AD").
        title = unquote(str(article)).replace('_', ' ')
        qid = self._qid_from_mediawiki(project, title)
        if qid is not None:
            return qid
        return self._qid_from_hub(project, title)

    def _qid_from_mediawiki(self, lang, title):
        """Primarni reseni QID clanku pres first-party MediaWiki API (pageprops -> wikibase_item)."""
        api = "https://" + str(lang) + ".wikipedia.org/w/api.php"
        params = {
            'action': 'query', 'prop': 'pageprops', 'ppprop': 'wikibase_item',
            'titles': title, 'redirects': 1, 'format': 'json'
        }
        headers = nkcrlib.wikimedia_headers('application/json')
        for i in range(5):
            try:
                response = nkcrlib.wikimedia_session.get(api, params=params, headers=headers, timeout=30)
                if response.status_code == 200:
                    pages = response.json().get('query', {}).get('pages', {})
                    for page in pages.values():
                        wikibase_item = page.get('pageprops', {}).get('wikibase_item')
                        if wikibase_item:
                            return wikibase_item
                    return None
                if response.status_code == 429:
                    retry_after = int(response.headers.get('Retry-After', 60))
                    time.sleep(retry_after)
                    continue
                if i < 4:
                    time.sleep(5)
            except (KeyError, TypeError, requests.exceptions.RequestException, json.decoder.JSONDecodeError):
                if i < 4:
                    time.sleep(5)
                else:
                    return None
        return None

    def _qid_from_hub(self, lang, title):
        """Fallback: reseni QID pres hub.toolforge.org."""
        identifier = str(lang) + "wiki:" + title.replace(' ', '_')
        url = "https://hub.toolforge.org/" + quote(identifier, safe=":")
        params = {'site': 'wikidata', 'format': 'json'}
        headers = {
            'Accept': 'application/json',
            'User-Agent': 'VKOLbot/1.0 (jirisedlacek@gmail.com)'
        }
        for i in range(5):
            try:
                response = requests.get(url, params=params, headers=headers, timeout=30)
                if response.status_code == 200:
                    try:
                        return response.json()['destination']['preferedSitelink']['title']
                    except (KeyError, TypeError, json.decoder.JSONDecodeError):
                        return None
                # 404 = clanek na hubu neni, opakovani by jen 4x cekalo 5 s
                if 400 <= response.status_code < 500 and response.status_code != 429:
                    return None
                if response.status_code == 429:
                    retry_after = int(response.headers.get('Retry-After', 60))
                    time.sleep(retry_after)
                    continue
                if i < 4:
                    time.sleep(5)
            except (KeyError, TypeError, requests.exceptions.RequestException, json.decoder.JSONDecodeError):
                if i < 4:
                    time.sleep(5)
                else:
                    return None
        return None


    def run(self, week_num_force = None, year_num_force = None, quiet = False, from_exist_file = None):
        file = self._resolve_file_path(week_num_force, year_num_force, from_exist_file)

        if file is False:
            print('Soubor z NKCR se nepodařilo stáhnout (týden ' + str(week_num_force) + '), stránka nebude aktualizována.')
            return

        file_year = os.path.basename(file).split('-')[0]
        if year_num_force is None:
            self.year = file_year
        else:
            self.year = str(year_num_force)
            if from_exist_file is None and file_year != self.year:
                print('Soubor na FTP je z roku ' + file_year + ', očekáván rok ' + self.year + ' — stránka nebude aktualizována.')
                return

        self.load_to_table(file_name=file)

        week_num = nkcrlib.get_week_num_to_download(week_num_force)
        printed_table = self._build_wiki_table(week_num)
        output_file = self.output_file or 'nkcr_' + self.year + '_' + str(week_num) + '.wiki'
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(printed_table)
        print('Wikitext uložen do ' + os.path.abspath(output_file))
        self.save_page(week_num, printed_table, quiet)
