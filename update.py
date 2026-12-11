"""Actualiza el snapshot público desde las fuentes, con recuperación por conjunto."""
import csv
import gzip
import html
import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from functools import partial
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SNAPSHOT = ROOT / 'site/data/snapshot.json'
MADRID = ZoneInfo('Europe/Madrid')
LALIGA = 'https://www.laliga.com/laliga-easports/'
ACB = 'https://www.acb.com/'
FLASH = 'https://www.flashscore.es/'
FUTBOLME = 'https://futbolme.com/resultados-directo/torneo/segunda-federacion-grupo-1/3057/'
AS_EURO = 'https://as.com/resultados/baloncesto/euroliga/'
AS_EURO_NEWS = 'https://as.com/baloncesto/euroliga/'
TV_GUIDE = 'https://www.lavanguardia.com/deportes-hoy/'
TV_COMPETITIONS = {
    'laliga-ea-sports': 'laliga', 'champions-league': 'champions', 'uefa-champions-league': 'champions',
    'copa-del-rey': 'copa', 'liga-endesa': 'acb', 'euroliga': 'euro',
    '2a-rfef': 'segunda', 'segunda-federacion-grupo-1': 'segunda',
}

MONTHS = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()

ESPN = 'https://site.api.espn.com/apis/v2/sports/soccer/uefa.champions/standings'
FLASH_PATHS = {
    'champions': 'futbol/europa/champions-league',
    'copa': 'futbol/espana/copa-del-rey',
    'segunda': 'futbol/espana/segunda-rfef-grupo-1',
    'euro': 'baloncesto/europa/euroliga',
}
# Nombres explícitos para España observados en el catálogo, con el campo TVI.
SPANISH_TV = {'Footballclub', 'Movistar Plus+', 'TVE La 1', 'TV3'}
FOOTBALL_COLUMNS = ['Pos.', 'Equipo', 'PJ', 'G', 'E', 'P', 'DG', 'Pts']


def download(url):
    request = Request(url, headers={'User-Agent': 'FutbolTVAutomatico/1.0'})
    with urlopen(request, timeout=30) as response:
        payload = response.read(12_000_001)
        if len(payload) > 12_000_000:
            raise ValueError('Respuesta excesiva')
        if response.headers.get('Content-Encoding') == 'gzip':
            payload = gzip.decompress(payload)
        return payload.decode('utf-8')


def next_data(raw):
    return json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', raw, re.S)[1])['props']['pageProps']


def flight(raw):
    chunks = re.findall(r'<script>self\.__next_f\.push\((\[1,.*?\])\)</script>', raw, re.S)
    return ''.join(json.loads(chunk)[1] for chunk in chunks)


def arrays(raw, key):
    decoder = json.JSONDecoder()
    return [decoder.raw_decode(raw[m.end():])[0] for m in re.finditer(r'"' + key + r'":(?=\[)', raw)]


def acb_matches(raw):
    page = flight(raw)
    teams = next(items for items in arrays(page, 'teams') if items and isinstance(items[0], dict) and 'shortName' in items[0])
    rounds = max((items for items in arrays(page, 'rounds') if items and 'matches' in items[0]), key=len)

    def team(record):
        return record['shortName'] if isinstance(record, dict) else teams[int(record.split(':')[-1])]['shortName']

    rows = []
    for group in rounds:
        for record in group['matches']:
            channels = record.get('broadcastChannels') or {}
            start = record['startDateTime']
            row = {
                'id': str(record['id']), 'home': team(record['homeTeam']), 'away': team(record['awayTeam']),
                'start': start, 'day': start[:10], 'round': f"Jornada {group['roundNumber']}",
                'channels': sorted({c['name'] for group in channels.values() for c in group if c.get('name')}),
            }
            if record['matchStatus'] == 'FINALIZED':
                row['score'] = [record['homeTeamScore'], record['awayTeamScore']]
            rows.append(row)
    if len(rows) < 280:
        raise ValueError('Calendario ACB incompleto')
    return rows


def acb_table(raw):
    data = next(items for items in arrays(flight(raw), 'standings') if items and 'position' in items[0])
    def team_name(team):
        seen = set()
        while isinstance(team, str):
            if team in seen:
                raise ValueError('Referencia circular en la clasificación ACB')
            seen.add(team)
            reference = team.split(':standings:', 1)[1]
            team = data
            for key in reference.split(':'):
                team = team[int(key) if isinstance(team, list) else key]
        return team['shortName']

    return {'columns': ['Pos.', 'Equipo', 'PJ', 'G', 'P', 'PF', 'PC', 'Dif.'],
            'rows': [[r['position'], team_name(r['team']), r['matchesPlayed'], r['wins'],
                      r['losses'], r['pointsFor'], r['pointsAgainst'], r['plusMinus']] for r in data]}


def laliga_table(raw):
    data = next_data(raw)
    entries = data['standings']
    today = datetime.now(MADRID).date()
    # Un marcador de clasificación incoherente puede corresponder a datos adelantados.
    expected = sum(datetime.fromisoformat(r['date']).date() <= today for r in data['gameweekList'])
    if max(row['played'] for row in entries) > expected + 3:
        raise ValueError('La tabla contiene demasiadas jornadas para la fecha actual')
    return {'columns': FOOTBALL_COLUMNS,
            'rows': [[r['position'], r['team']['nickname'], r['played'], r['won'], r['drawn'],
                      r['lost'], r['goal_difference'], r['points']] for r in entries]}


def visible(markup):
    return html.unescape(re.sub(r'<[^>]+>', ' ', markup)).strip()


def segunda_table(raw):
    rows = []
    for row in re.findall(r'<tr\b[^>]*data-id="[^"]+"[^>]*>(.*?)</tr>', raw, re.S):
        cells = re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)
        if len(cells) != 10:
            continue
        name = visible(re.search(r'<b>(.*?)</b>', cells[1], re.S)[1])
        values = [int(visible(cells[i])) for i in (0, 3, 4, 5, 6, 9, 2)]
        rows.append([values[0], name, *values[1:]])
    return {'columns': FOOTBALL_COLUMNS, 'rows': rows}


def segunda_calendar(raw):
    groups = re.split(r'Jornada (\d+) - [^,]+, (\d+) de (\w+) de (\d+)\s*</h4>', raw)
    rows = []
    for index in range(1, len(groups), 5):
        number, day, month, year, section = groups[index:index + 5]
        date_hint = date(int(year), MONTHS.index(month) + 1, int(day)).isoformat()
        for match in section.split('<div class="cajaPartido"')[1:]:
            title = re.search(r'<meta itemprop="name" content="([^"]+)"', match)[1]
            home, away = html.unescape(title).split(' - ', 1)
            score = re.search(r'resultadoPartido">\s*<span>\s*(\d+)\s*</span>\s*-\s*<span>\s*(\d+)', match)
            row = {'id': f'{number}:{home}', 'home': home, 'away': away, 'day': date_hint,
                   'dateApproximate': True, 'round': f'Jornada {number}', 'channels': []}
            if score:
                row['score'] = list(map(int, score.groups()))
            rows.append(row)
    if len(rows) != 306:
        raise ValueError(f'Calendario de Segunda Federación incompleto: {len(rows)}')
    return rows


def euro_table(raw):
    tables = re.findall(r'<table\b[^>]*>(.*?)</table>', raw, re.S)

    def split(table):
        rows = {}
        for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>', table, re.S):
            position = re.search(r'class="pos">(\d+)</span>', row)
            if position:
                team = re.search(r'class="nombre-equipo">([^<]+)', row)[1]
                cells = [visible(cell) for cell in re.findall(r'<td\b[^>]*>(.*?)</td>', row, re.S)]
                rows[visible(team)] = (int(position[1]), [int(cell) if cell else None for cell in cells[:3]])
        return rows

    home, away = map(split, tables[1:3])
    if set(home) != set(away):
        raise ValueError('Las tablas local y visitante no coinciden')
    rows = []
    for team, (rank, local) in home.items():
        remote_rank, remote = away[team]
        if rank != remote_rank:
            raise ValueError('Posición contradictoria en AS')
        rows.append([rank, team, *(a + b for a, b in zip(local, remote, strict=True))])
    return {'columns': ['Pos.', 'Equipo', 'PJ', 'G', 'P'], 'rows': sorted(rows)}


def euro_round(raw, number):
    rows = []
    for match in raw.split('<li class="list-resultado">')[1:]:
        teams = re.findall(r'class="nombre-equipo">([^<]+)', match)[:2]
        timestamp = re.search(r'<time itemprop="startDate" content="([^"]+)"', match)
        if len(teams) != 2 or not timestamp:
            continue
        home, away = map(visible, teams)
        start = datetime.fromisoformat(timestamp[1])
        if start.tzinfo is None:
            raise ValueError('Hora de Euroliga sin zona')
        row = {'id': f'{number}:{home}', 'home': home, 'away': away, 'start': start.isoformat(),
               'day': start.astimezone(MADRID).date().isoformat(), 'round': f'Jornada {number}', 'channels': []}
        final = re.search(r'class="cont-resultado finalizado">.*?class="resultado">\s*(\d+)\s*-\s*(\d+)', match, re.S)
        if final:
            row['score'] = list(map(int, final.groups()))
        rows.append(row)
    return rows


def flash_matches(raw, history=False):
    feeds = dict(re.findall(r"""initialFeeds\[["']([^"']+)["']\] = \{\s*data: `([^`]+)""", raw))
    rows = {}
    for key in ('fixtures', 'results'):
        if key == 'fixtures' and history:
            continue
        for match in feeds[key].split('~AA÷')[1:]:
            fields = dict(piece.split('÷', 1) for piece in ('AA÷' + match).split('¬') if '÷' in piece)
            start = datetime.fromtimestamp(int(fields['AD']), timezone.utc)
            row = {'id': fields['AA'], 'home': fields['AE'], 'away': fields['AF'],
                   'start': start.isoformat(), 'day': start.astimezone(MADRID).date().isoformat(),
                   'round': fields.get('ER'), 'channels': []}
            if fields.get('AB') == '3':
                row['score'] = [int(fields['AG']), int(fields['AH'])]
            if fields.get('AL'):
                for channel in json.loads(fields['AL']).get('1', []):
                    name = channel.get('BN', '')
                    if channel.get('TVI') and (name in SPANISH_TV or name.startswith('M+ ')
                                               or name.endswith((' (Esp)', ' (Cat)'))):
                        row['channels'].append(name.removesuffix(' (Esp)'))
            row['channels'] = sorted(set(row['channels']))
            rows[row['id']] = row
    if not rows:
        raise ValueError('Sin partidos en la fuente')
    return list(rows.values())


def champions_table(raw):
    data = json.loads(raw)
    entries = [r for group in data['children'] for r in group['standings']['entries']]
    rows = []
    for r in entries:
        s = {v['name']: v.get('value') for v in r['stats']}
        rows.append([s[key] for key in ('rank',)] + [r['team']['displayName']] + [
            s[key] for key in ('gamesPlayed','wins','ties','losses','pointDifferential','points')])
    return {'columns': FOOTBALL_COLUMNS, 'rows': sorted(rows)}


def open_laliga(raw):
    matches = json.loads(raw)['matches']
    if len(matches) != 380:
        raise ValueError('Se esperaban 380 partidos de LaLiga')
    rows = []
    for match in matches:
        day = match['date']
        row = {'id': match['round'] + ':' + match['team1'], 'round': match['round'].replace('Matchday', 'Jornada'),
               'home': match['team1'], 'away': match['team2'], 'day': day, 'channels': []}
        if match.get('time'):
            row['start'] = datetime.fromisoformat(day + 'T' + match['time']).replace(tzinfo=MADRID).astimezone(timezone.utc).isoformat()
        if 'ft' in match.get('score', {}):
            row['score'] = match['score']['ft']
        rows.append(row)
    return rows


def laliga_archive(raw):
    rows = []
    for row in csv.DictReader(raw.lstrip('\ufeff').splitlines()):
        if not row.get('FTHG') or not row.get('FTAG'):
            continue
        day = datetime.strptime(row['Date'], '%d/%m/%Y').date().isoformat()
        rows.append({'id': f"{day}:{row['HomeTeam']}", 'home': row['HomeTeam'], 'away': row['AwayTeam'],
                     'day': day, 'score': [int(row['FTHG']), int(row['FTAG'])], 'channels': []})
    return rows


def official_laliga(raw):
    page = next_data(raw)
    rows = []
    for match in page['matches']:
        start = datetime.fromisoformat(match['date'])
        rows.append({'id': str(match['id']), 'home': match['home_team']['nickname'],
                     'away': match['away_team']['nickname'], 'day': start.astimezone(MADRID).date().isoformat(),
                     'start': datetime.fromisoformat(match['time']).isoformat() if match.get('time') else None,
                     'round': page['gameweek']['name'], 'channels': [c['name'] for c in match.get('channels', [])]})
    return rows


TEAM_ALIASES = {
    'deportivo alaves': 'alaves', 'club atletico madrid': 'atletico madrid',
    'celta vigo': 'celta', 'deportivo la coruna': 'deportivo', 'deportivo a coruna': 'deportivo',
    'espanyol barcelona': 'espanyol', 'rayo vallecano madrid': 'rayo vallecano',
    'real betis balompie': 'real betis', 'real racing club santander': 'racing',
    'r racing club': 'racing', 'real racing club': 'racing', 'real sociedad futbol': 'real sociedad', 'betis': 'real betis',
}


def canonical(name):
    text = ''.join(c for c in unicodedata.normalize('NFD', name.lower()) if not unicodedata.combining(c))
    name = ' '.join(word for word in re.findall('[a-z0-9]+', text) if word not in {'cf','fc','rc','rcd','sad','ca','ud','cd','de','del'})
    return TEAM_ALIASES.get(name, name)


def laliga_merged(parts):
    base = parts.get('laliga:season', [])
    current = parts.get('laliga:official', [])
    recent = parts.get('laliga:flash', [])
    keys = {(canonical(row['home']), canonical(row['away'])) for row in base}
    rows = {}
    for row in base + recent + current:
        key = (canonical(row['home']), canonical(row['away']))
        if keys and key not in keys:
            continue
        if key in rows:
            previous = rows[key]
            row = {**previous, **row, 'channels': row['channels'] or previous['channels']}
        rows[key] = row
    return list(rows.values())


def tv_guide(raw):
    events = raw.split('<li class="event" ')[1:]
    if not events and 'event__competition' not in raw:
        raise ValueError('Guía de TV sin estructura de programación reconocida')
    rows = []
    for event in events:
        competition = re.search(r'class="event__competition" href="([^"]+)"', event)
        teams = re.findall(r'<a class="event__team"[^>]*>(.*?)</a>', event, re.S)[:2]
        stamp = re.search(r'<time class="event__time" datetime="([^"]+)"', event)
        if not competition or len(teams) != 2 or not stamp:
            continue
        competition = TV_COMPETITIONS.get(competition[1].strip('/').rsplit('/', 1)[-1])
        channels = re.search(r'<ul class="event__channels"[^>]*>(.*?)</ul>', event, re.S)
        if not competition or not channels:
            continue
        channels = [visible(title) for title in re.findall(r'<a class="plate"[^>]*>(.*?)</a>', channels[1], re.S)]
        channels = sorted({re.sub(r'\s+', ' ', name) for name in channels if name})
        if not channels:
            continue
        start = datetime.fromisoformat(stamp[1]).astimezone(timezone.utc)
        home, away = map(visible, teams)
        rows.append({'id': f'{competition}:{start.isoformat()}:{home}', 'competition': competition,
                     'start': start.isoformat(), 'day': start.astimezone(MADRID).date().isoformat(),
                     'home': home, 'away': away, 'channels': channels})
    return rows


def euro_tv_news(raw, fetch, season):
    pattern = r'href="(https://as\.com/baloncesto/euroliga/resultados-euroliga-jornada-(\d+)-horarios-tv-partidos-y-clasificacion-f(\d{4})(\d{2})-n/)"'
    articles = list(dict.fromkeys(re.findall(pattern, raw)))[:3]
    rows = []
    for url, number, year, month in articles:
        article_season = int(year) if int(month) >= 7 else int(year) - 1
        if article_season != season:
            continue
        article = fetch(url)
        for paragraph in re.findall(r'<p\b[^>]*>(.*?)</p>', article, re.S):
            match = re.fullmatch(r'(.+?)[–-](.+?)\s*\((\d{1,2}:\d{2}) horas, (M\+ Baloncesto(?: \d+)?)\)\.?', visible(paragraph))
            if not match:
                continue
            home, away, time, channel = map(str.strip, match.groups())
            rows.append({'id': f'{season}:{number}:{time}:{home}:{away}', 'home': home, 'away': away,
                         'round': f'Jornada {number}', 'time': time.zfill(5), 'season': season, 'channels': [channel]})
    return rows


def apply_euro_tv(rows, guide):
    aliases = COMPETITION_ALIASES['euro']

    def team(name):
        name = canonical(name)
        return aliases.get(name, name)

    channels = {(r['season'],r['round'],r['time'],team(r['home']),team(r['away'])):r['channels'] for r in guide}
    for row in rows:
        if not row.get('start') or not row.get('round'):
            continue
        start = datetime.fromisoformat(row['start']).astimezone(MADRID)
        season = start.year if start.month >= 7 else start.year - 1
        key = (season,row['round'],start.strftime('%H:%M'),team(row['home']),team(row['away']))
        if key in channels:
            row['channels'] = sorted(set(row['channels'] + channels[key]))


def apply_tv_guide(matches, guide):
    def key(competition, row):
        if not row.get('start'):
            return None
        aliases = COMPETITION_ALIASES.get(competition, {})
        home, away = map(canonical, (row['home'], row['away']))
        return (competition, int(datetime.fromisoformat(row['start']).timestamp()) // 60,
                aliases.get(home, home), aliases.get(away, away))

    channels = {key(row['competition'], row): row['channels'] for row in guide}
    for competition, rows in matches.items():
        for row in rows:
            extra = channels.get(key(competition, row))
            if extra:
                names = {channel.lower().replace('m+ ', 'movistar ').rstrip('+').strip(): channel
                         for channel in extra + row['channels']}
                row['channels'] = sorted(names.values())


def feeds_for(now, parts, fetch=download):
    season = now.year if now.month >= 7 else now.year - 1
    season_slug = f'{season}-{str(season + 1)[-2:]}'
    open_root = 'https://raw.githubusercontent.com/openfootball/football.json/master/'
    feeds = {
        'euro:tv': ('AS · horarios y TV de Euroliga', AS_EURO_NEWS,
                    partial(euro_tv_news, fetch=fetch, season=season), 0),
        'tv:guide': ('La Vanguardia · programación deportiva en España', TV_GUIDE, tv_guide, 0),
        'laliga:season': ('OpenFootball · temporada', open_root + season_slug + '/es.1.json', open_laliga, 380),
        'laliga:history': ('Football-Data · temporada anterior',
                           f'https://www.football-data.co.uk/mmz4281/{str(season-1)[-2:]}{str(season)[-2:]}/SP1.csv',
                           laliga_archive, 380),
        'laliga:official': ('LaLiga · jornada y TV', LALIGA + 'resultados', official_laliga, 8),
        'laliga:flash': ('Flashscore · marcadores', FLASH + 'futbol/espana/laliga-ea-sports/', flash_matches, 50),
        'laliga:table': ('LaLiga · clasificación', LALIGA + 'clasificacion', laliga_table, 20),
        'acb:matches': ('ACB · calendario, marcadores y TV', ACB + 'calendario', acb_matches, 280),
        'acb:history': ('Flashscore · archivo', FLASH + f'baloncesto/espana/liga-endesa-{season-1}-{season}/resultados/',
                        partial(flash_matches, history=True), 1),
        'acb:table': ('ACB · clasificación', ACB + 'clasificacion', acb_table, 18),
        'segunda:table': ('Futbolme · clasificación', 'https://futbolme.com/golaverage2.php?id=3057', segunda_table, 18),
        'segunda:season': ('Futbolme · calendario', FUTBOLME + 'calendario', segunda_calendar, 306),
        'euro:table': ('AS · clasificación', AS_EURO + 'clasificacion/', euro_table, 20),
        'champions:table': ('ESPN · clasificación', ESPN + f'?season={season}', champions_table, 36),
    }
    for competition, path in FLASH_PATHS.items():
        feeds[competition + ':matches'] = ('Flashscore · partidos y TV', FLASH + path + '/', flash_matches, 1)
        feeds[competition + ':history'] = ('Flashscore · archivo', FLASH + path + f'-{season-1}-{season}/resultados/',
                                           lambda raw: flash_matches(raw, history=True), 1)
    for number in range(1, 39):
        key = f'euro:round-{season}-{number}'
        rows = parts.get(key, [])
        # Los resultados cerrados permanecen en el archivo. Las jornadas abiertas se vuelven a consultar.
        if len(rows) == 10 and all('score' in row for row in rows):
            continue
        feeds[key] = (f'AS · jornada {number}', AS_EURO + f'{season}_{season+1}/jornada/regular_a_{number}/',
                      partial(euro_round, number=number), 10)
    return feeds


COMPETITION_ALIASES = {
    'segunda': {'gimnastica t': 'gimnastica', 'gimnastica torrelavega': 'gimnastica',
                'gernika club': 'gernika', 'oviedo b': 'vetusta',
                'deportivo alaves b': 'alaves b', 'sestao river club': 'sestao river', 'sestao': 'sestao river',
                'real avila': 'avila', 'arosa sc':'arosa', 'at astorga':'astorga', 'atl astorga':'astorga',
                'marino luanco':'marino', 'r cantabria':'rayo cantabria', 'racing santander b':'rayo cantabria',
                'real oviedo b':'vetusta', 'oviedo vetusta':'vetusta'},
    'acb': {'la laguna tenerife':'la laguna tfe'},
    'euro': {'barca':'barcelona', 'partizan belgrado':'partizan', 'hapoel tel aviv subaru':'hapoel tel aviv',
             'zalgiris kaunas':'zalgiris', 'paris basketball':'paris', 'dubai basketball':'dubai',
             'olimpia milan':'milan', 'ea7 emporio armani milan':'milan', 'milan':'milan',
             'as monaco':'monaco', 'virtus bolonia':'virtus bologna', 'olimpia milano':'milan',
             'asvel villeurbanne':'asvel', 'asvel basket':'asvel', 'b munich':'bayern',
             'besiktas sompo sigorta':'besiktas', 'maccabi tel aviv':'maccabi'},
}


def merge_competition(competition, parts, now):
    season = now.year if now.month >= 7 else now.year - 1
    base = parts.get(f'{competition}:season', [])
    if competition == 'euro':
        base = [match for key, rows in parts.items() if key.startswith(f'euro:round-{season}-') for match in rows]
    aliases = COMPETITION_ALIASES.get(competition, {})

    def name(value):
        key = canonical(value)
        return aliases.get(key, key)

    def key(row):
        return row.get('round') or row['day'], name(row['home']), name(row['away'])

    rows = {key(row): row for row in base}
    scheduled_rounds = {row['round'] for row in base}
    for row in parts.get(f'{competition}:matches', []):
        match_key = key(row)
        old = rows.get(match_key)
        if not old and row.get('round') in scheduled_rounds:
            continue
        if old:
            row = {**old, **row}
            row.pop('dateApproximate', None)
        rows[match_key] = row
    history = {row['id']: row for row in parts.get(f'{competition}:history', [])}
    history.update((row['id'], row) for row in rows.values())
    return list(history.values())


def refresh(snapshot, now, fetch=download):
    parts = snapshot.setdefault('parts', {})
    feeds = feeds_for(now, parts, fetch=fetch)
    sources = snapshot.setdefault('sources', {})
    tables = snapshot.setdefault('tables', {})
    checked = now.isoformat()

    def get(item):
        key, (label, url, parser, minimum) = item
        try:
            result = parser(fetch(url))
            size = len(result['rows'] if isinstance(result, dict) else result)
            if size < minimum:
                raise ValueError(f'Solo {size} filas')
            if isinstance(result, list):
                for match in result:
                    if not match['home'] or not match['away'] or (key != 'euro:tv' and not match.get('day')):
                        raise ValueError('Partido incompleto')
            return key, label, url, result, None
        except Exception as error:
            return key, label, url, None, f'{type(error).__name__}: {error}'

    successes = 0
    with ThreadPoolExecutor(max_workers=5) as pool:
        for key, label, url, result, error in pool.map(get, feeds.items()):
            previous = sources.get(key, {})
            sources[key] = {'label':label, 'url':url, 'updated':previous.get('updated'), 'error':error}
            if error:
                print(f'{key}: {error}', flush=True)
                continue
            if key.endswith(':table'):
                tables[key.split(':')[0]] = result
            elif key in ('tv:guide', 'euro:tv'):
                # Un canal confirmado permanece disponible en el histórico de ese partido.
                saved = {r['id']: r for r in parts.get(key, [])}
                saved.update((r['id'], r) for r in result)
                parts[key] = list(saved.values())
            elif key.endswith((':matches', ':history', ':flash')) and key not in ('acb:matches', 'laliga:history'):
                # Flashscore limita el tamaño de cada página. Conservamos marcadores ya publicados.
                saved = {r['id']:r for r in parts.get(key, []) if r.get('score')}
                saved.update((r['id'], r) for r in result)
                parts[key] = list(saved.values())
            else:
                parts[key] = result
            sources[key]['updated'] = checked
            successes += 1
            print(f'{key}: OK', flush=True)
    matches = snapshot.setdefault('matches', {})
    matches['laliga'] = laliga_merged(parts) + [
        r for r in parts.get('laliga:history', []) if r.get('score')]
    for name in (*FLASH_PATHS, 'acb'):
        matches[name] = merge_competition(name, parts, now)
    apply_tv_guide(matches, parts.get('tv:guide', []))
    apply_euro_tv(matches['euro'], parts.get('euro:tv', []))
    snapshot['checked'] = checked
    snapshot['successfulSources'] = successes
    return successes


if __name__ == '__main__':
    data = json.loads(SNAPSHOT.read_text())
    successes = refresh(data, datetime.now(timezone.utc))
    temporary = SNAPSHOT.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(',',':')) + '\n')
    temporary.replace(SNAPSHOT)
    if not successes:
        raise SystemExit('Todas las fuentes fallaron. Se conservaron los datos anteriores.')
