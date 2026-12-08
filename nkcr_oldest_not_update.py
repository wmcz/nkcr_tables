import create_nkcr_table
import pywikibot
import datetime
import nkcrlib


def save_with_maxlag_fallback(page):
    original_maxlag = pywikibot.config.write_maxlag
    original_read_maxlag = pywikibot.config.read_maxlag
    original_retries = pywikibot.config.max_retries
    original_retry_max = pywikibot.config.retry_max
    original_socket_timeout = pywikibot.config.socket_timeout
    for attempt in range(5):
        pywikibot.config.max_retries = 5
        pywikibot.config.retry_max = 30
        # urllib3 posílá tělo POSTu s connect timeoutem, velká stránka se při zátěži nestihne
        pywikibot.config.socket_timeout = (60, 120)
        if attempt >= 1:
            # po prvním neúspěšném pokusu zapisujeme i přes hlášený maxlag
            pywikibot.config.write_maxlag = None
            pywikibot.config.read_maxlag = None
        try:
            page.save()
            return
        except (pywikibot.exceptions.MaxlagTimeoutError, pywikibot.exceptions.OtherPageSaveError) as e:
            # page.save() obaluje MaxlagTimeoutError do OtherPageSaveError
            if isinstance(e, pywikibot.exceptions.OtherPageSaveError) \
                    and not isinstance(e.reason, pywikibot.exceptions.MaxlagTimeoutError):
                raise
            if attempt < 4:
                print(f'MaxlagTimeoutError při ukládání {page.title()} (pokus {attempt + 1}/5), zkouším znovu bez maxlag')
            else:
                print(f'MaxlagTimeoutError: všechny pokusy selhaly, {page.title()} nebyla uložena')
        finally:
            pywikibot.config.write_maxlag = original_maxlag
            pywikibot.config.read_maxlag = original_read_maxlag
            pywikibot.config.max_retries = original_retries
            pywikibot.config.retry_max = original_retry_max
            pywikibot.config.socket_timeout = original_socket_timeout


actual_week_num_obj = datetime.datetime.now()
actual_year = actual_week_num_obj.year
actual_week_num = nkcrlib.get_week_num_to_download()

site = pywikibot.Site('wikidata', 'wikidata')
c = create_nkcr_table.create_table()

exist_pages = c.get_exist_pages(site)
prepared = c.prepare_pages_for_older_updater(exist_pages, actual_year, actual_week_num)

prepend_text = """
<div id="not-actualized" style="background-color: #ebf3f8; width: 100%; display:block; padding: 10px; font-weight: bolder; border: 1px solid black">
Tato stránka již není pravidelně automaticky aktualizována, prosíme dokončené položky z tabulky odstraňte ručně.
</div>
"""

for page in exist_pages:
    if page not in prepared:
        if not (actual_year == int(page['year']) and actual_week_num == int(page['week'])):
            page = pywikibot.Page(site, 'Wikidata:WikiProject Czech Republic/New authorities/' + str(page['year']) + '/' + str(page['week']))
            text = page.get()
            if 'not-actualized' not in text:
                new_text = prepend_text + '''

                ''' + text
                page.text = new_text
                save_with_maxlag_fallback(page)
