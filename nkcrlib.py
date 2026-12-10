from autxmlhandler import AutXmlHandler
from pymarc.marcxml import parse_xml
import datetime
import json
import os
import requests
from quickstatements import quickstatements

write_allowed = False

def get_nkcr_aut_in_db(new_only = False, column_to_return = [], withoutEmptyNames = True, typeOfReturn = 'set', limit = None, index_column = None):
    import MySQLdb

    db = MySQLdb.connect(host="localhost",
                         user="root",
                         passwd="root",
                         db="wikidata_lidi")

    cursor = db.cursor(MySQLdb.cursors.DictCursor)
    if (len(column_to_return) > 0):
        columns = ''
        for column in column_to_return:
            if (columns == ''):
                columns = columns + ' ' + column
            else:
                columns = columns + ', ' + column
    if (index_column is not None):
        index_column_to_sql = ',' + index_column
    else:
        index_column_to_sql = ''
    sql = "SELECT " + columns + index_column_to_sql + " from nkcr2_new WHERE 1=1"
    if (new_only == True):
        sql = sql + ' AND new = 1'
    if (withoutEmptyNames == True):
        sql = sql + ' AND first_name != ""'
    if (limit is not None):
        sql = sql + ' LIMIT ' + limit
    cursor.execute(sql)
    record = cursor.fetchall()
    dataFinal = set()
    if (typeOfReturn == 'list'):
        data = []
        dataFinal = []
        indexes = []
    for line in record:
        retline = ''
        for column in column_to_return:
            if (retline == ''):
                retline = line[column]
            else:
                retline = retline + ' ' + line[column]
        if (index_column is not None):
            index_data = line[index_column]
        if (typeOfReturn == 'list'):
            data.append(retline)
            indexes.append(index_data)
        else:
            dataFinal.add(retline)

    if (typeOfReturn == 'list'):
        ret = {'data': data, 'index': indexes}
        dataFinal = ret

    return dataFinal

import io

def map_xml(function, *files):
    """
    map a function onto the file, so that for each record that is
    parsed the function will get called with the extracted record

    def do_it(r):
      print(r)

    map_xml(do_it, 'marc.xml')
    """
    handler = AutXmlHandler()
    handler.process_record = function
    for xml_file in files:
        with open(xml_file, 'r', encoding='utf-8') as f:
            content = f.read()
        content = content.replace('\002', '-')
        parse_xml(io.StringIO(content), handler)

def get_week_num_to_download(force_week = None):
    if (force_week is not None):
        return force_week
    actual_week_num_obj = datetime.datetime.now()
    actual_week_num = actual_week_num_obj.isocalendar()[1]
    year = actual_week_num_obj.year
    # NKCR exporty jsou od roku 2025 cislovane s posunem o 2 tydny
    offset = 2 if year in (2025, 2026) else 1
    week_num_to_download = actual_week_num - offset
    if (week_num_to_download <= 0):
        week_num_to_download += 52
    return week_num_to_download

def download_actual_file_from_nkcr(force = None):
    import ftputil
    week_num_to_download = get_week_num_to_download(force)

    with ftputil.FTPHost("ftp.nkp.cz", "wikimedia", "wikid4t4369") as ftp_host:
        names = ftp_host.listdir(ftp_host.curdir)
        for name in names:
            week_num_to_download = str(week_num_to_download).zfill(2)
            file_name_to_download = 'wnew_m_' + week_num_to_download + '.xml'
            if (name == file_name_to_download):
                if ftp_host.path.isfile(name):
                    info = ftp_host.stat(name)
                    mtime = info.st_mtime
                    dt_object = datetime.datetime.fromtimestamp(int(mtime))
                    new_name = str(dt_object.year) + '-' + name
                    ftp_host.download(name, new_name)  # remote, local
                    return new_name

        return False

def resolve_death_from_note(record):
    try:
        death_from_note = record.death_date()
    except AttributeError:
        death_from_note = None
    return death_from_note

def resolve_birth_from_note(record):
    try:
        birth_from_note = record.birth_date()
    except AttributeError:
        birth_from_note = None
    return birth_from_note

def create_search_link(name):
    link = "<span style='border: 1px solid black; padding: 5px; border-radius: 2px; background-color: #b9f5b3; background-image: none;'>[https://www.wikidata.org/w/index.php?search=" + str(name).replace(' ', '+').replace('"','+').replace('+,Czechia', '') + " 🔎&nbsp;WD]</span>"
    return link

def create_wd_link(qid):
    link = ' ([https://www.wikidata.org/wiki/' + qid + ' ' + qid + '])'
    return link

def create_nkcr_link(nkcr_aut):
    link = ' ([https://aleph.nkp.cz/F/?func=find-c&local_base=aut&ccl_term=ica=' + nkcr_aut + ' ' + nkcr_aut + '])'
    return link

WIKIMEDIA_USER_AGENT = 'VKOLbot/1.0 (jirisedlacek@gmail.com)'

# Owner-only OAuth 2 klient ma posilat i cookies, jinak se neuplatni spravna trida rate limitu.
wikimedia_session = requests.Session()

def _fail_on_invalid_token(response, *args, **kwargs):
    # Neplatny/prosly token nesmi skoncit tichym False (zaznam by vypadal jako nevyplneny).
    if response.status_code == 401:
        raise RuntimeError('Wikimedia API odmitlo OAuth 2 token (WD_OAUTH2_TOKEN): ' + response.text[:200])

wikimedia_session.hooks['response'].append(_fail_on_invalid_token)

def wikimedia_headers(accept = None):
    """Hlavicky pro Wikimedia API; token jen na hosty WMF, ne na toolforge ani SPARQL."""
    headers = {'User-Agent': WIKIMEDIA_USER_AGENT}
    if accept is not None:
        headers['Accept'] = accept
    token = os.environ.get('WD_OAUTH2_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    return headers

_missing_cs_terms_cache = {}

def get_missing_cs_terms(qid):
    """
    Zjisti pres Wikidata API, zda polozce chybi cesky label a cesky popis.
    Pri chybe API vraci False/False, aby se existujici udaje neprepisovaly.
    """
    if qid in _missing_cs_terms_cache:
        return _missing_cs_terms_cache[qid]
    missing = {'label': False, 'description': False}
    params = {
        'action': 'wbgetentities', 'ids': qid,
        'props': 'labels|descriptions', 'languages': 'cs', 'format': 'json'
    }
    try:
        response = wikimedia_session.get('https://www.wikidata.org/w/api.php', params=params, headers=wikimedia_headers(), timeout=30)
        if response.status_code == 200:
            entity = response.json()['entities'][qid]
            missing['label'] = 'cs' not in entity.get('labels', {})
            missing['description'] = 'cs' not in entity.get('descriptions', {})
            _missing_cs_terms_cache[qid] = missing
    except (KeyError, TypeError, requests.exceptions.RequestException, json.decoder.JSONDecodeError):
        pass
    return missing

def resolve_record_label(record_in_nkcr):
    try:
        return record_in_nkcr.first_name + " " + record_in_nkcr.last_name
    except TypeError:
        pass
    if record_in_nkcr.work is not None:
        return record_in_nkcr.work['czech'] or record_in_nkcr.work['title']
    if record_in_nkcr.human or record_in_nkcr.aut.startswith("ph"):
        return record_in_nkcr.name
    return record_in_nkcr.geographicNameWithoutBrackets

def create_quickstatements_link(record_in_nkcr, force_qid = None, quickstatement_line_only = False):
    link = quickstatements()
    link.reset()
    create_new = False
    if (record_in_nkcr.wikidata_from_nkcr is not None):
        which_wd_item = record_in_nkcr.wikidata_from_nkcr
    elif (force_qid is not None):
        which_wd_item = force_qid
    else:
        create_new = True
        which_wd_item = link.LAST_DEFINE
        link.create()

    link.set_item_to_add(which_wd_item)
    if create_new:
        label = resolve_record_label(record_in_nkcr)
        link.set_label(label)
        link.set_label(record_in_nkcr.work['title'] if record_in_nkcr.work is not None else label, 'mul')
        if (record_in_nkcr.human):
            link.set_gender(record_in_nkcr.aut, record_in_nkcr.name, record_in_nkcr.gender)
            link.set_human(record_in_nkcr.aut, record_in_nkcr.name, record_in_nkcr.human)
            link.set_description(record_in_nkcr.description)
        elif record_in_nkcr.aut.startswith("ph"):
            link.set_description(record_in_nkcr.description)
    else:
        missing_cs = get_missing_cs_terms(which_wd_item)
        if missing_cs['label']:
            label_cs = resolve_record_label(record_in_nkcr)
            if label_cs:
                link.set_label(label_cs)
        if missing_cs['description'] and record_in_nkcr.description:
            link.set_description(record_in_nkcr.description)

    link.set_nkcr(record_in_nkcr.aut, record_in_nkcr.work['title'] if record_in_nkcr.work is not None else record_in_nkcr.name)
    link.set_aliases(record_in_nkcr.aliases)
    link.set_date(record_in_nkcr.aut, link.BIRTH, record_in_nkcr.birth_to_quickstatements)
    link.set_date(record_in_nkcr.aut, link.DEATH, record_in_nkcr.death_to_quickstatements)

    if (quickstatement_line_only):
        return link.get_line()
    if (record_in_nkcr.wikidata_from_nkcr is not None):
        quickstatement_link = "<span style='border: 1px solid black; padding: 5px; border-radius: 2px; background-color: #b9f5b3; background-image: none;'>[" + link.get_link() + " ➕&nbsp;Doplnit&nbsp;do&nbsp;" + record_in_nkcr.wikidata_from_nkcr + "]</span>"
    elif (force_qid is not None):
        quickstatement_link = "<span style='border: 1px solid black; padding: 5px; border-radius: 2px; background-color: #b9f5b3; background-image: none;'>[" + link.get_link() + " ➕&nbsp;Doplnit&nbsp;do&nbsp;" + force_qid + "]</span>"
    else:
        quickstatement_link = "<span style='border: 1px solid black; padding: 5px; border-radius: 2px; background-color: #b9f5b3; background-image: none;'>[" + link.get_link() + " ➕&nbsp;Vytvořit]</span>"
    return quickstatement_link
