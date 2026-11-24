"""Собирает bot/feed.json: свежие видео YouTube-канала и видео-посты Telegram-канала Каэммы.
Запускается каждый день из .github/workflows/daily.yml, можно и руками: python3 bot/tools/update-feed.py
YouTube: два списка канала, которые YouTube ведёт сам: UULF - обычные видео, UULV - эфиры (live: true).
Shorts (список UUSH) не берём совсем. Telegram: публичная лента t.me/s, видео от 10 минут (клипы не берём).
Обложки сохраняются в v/yt/<id>.jpg и v/tg/<номер>.jpg. Если площадка не ответила, старые записи остаются.
Видео, которое YouTube перенёс в Shorts или которое скрыли, уходит из ленты само; название берём то, что сейчас на канале."""
import datetime, html, json, pathlib, re, urllib.request

D = pathlib.Path(__file__).resolve().parent.parent
FEED = D / 'feed.json'
YT_CHANNEL = 'UC13b2gT33MFeIK6W4nM1cbQ'
TG_CHANNEL = 'Kaemma144'
TG_MIN_SEC = 10 * 60
KEEP = 40
FRESH_DAYS = 30
# в приложении можно всё, что открыто на канале, руны и закрытые термины тоже (Саша, 25.10); анх и меркаба нет никогда
CLOSED = re.compile(r'меркаб|\bанх|\bангх', re.I)
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/126 Safari/537.36',
      'Accept-Language': 'ru'}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()


def save_img(url, name):
    f = D / 'v' / name
    if f.exists():
        return True
    try:
        f.write_bytes(get(url))
        return True
    except Exception:
        return False


def youtube(known):
    out = []
    for kind, live in (('UULF', False), ('UULV', True)):
        out += youtube_list(known, kind + YT_CHANNEL[2:], live)
    return out


def youtube_list(known, playlist, live):
    xml = get('https://www.youtube.com/feeds/videos.xml?playlist_id=' + playlist).decode()
    out, here, first = [], set(), '9999'
    for e in xml.split('<entry>')[1:]:
        vid = re.search(r'<yt:videoId>([^<]+)', e).group(1)
        here.add(vid)
        first = min(first, re.search(r'<published>([^<]+)', e).group(1)[:10])
        title = html.unescape(re.search(r'<title>([^<]*)', e).group(1)).strip()
        if 'y:' + vid in known:
            if not CLOSED.search(title):
                known['y:' + vid]['t'] = title  # на канале переименовали - переименуем и здесь
            out.append(known['y:' + vid])
            continue
        day = re.search(r'<published>([^<]+)', e).group(1)[:10]
        if day < SINCE or CLOSED.search(title):
            continue
        if not (save_img(f'https://i.ytimg.com/vi/{vid}/sddefault.jpg', f'yt/{vid}.jpg')
                or save_img(f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg', f'yt/{vid}.jpg')):
            continue
        out.append({'k': 'y', 'id': vid, 't': title, 'd': day, 'live': live})
    # было в списке, а теперь нет: YouTube перенёс видео в Shorts или его скрыли (25.11: так в ленту попали 4 шортса)
    for k, v in list(known.items()):
        if here and v['k'] == 'y' and v.get('live') == live and v['id'] not in here and v['d'] > first:
            GONE.add(k)
            print('убираю из ленты:', v['t'])
    return out


def tg_title(raw):
    txt = re.sub(r'<br\s*/?>', '\n', raw)
    txt = html.unescape(re.sub(r'<[^>]+>', '', txt))
    for line in txt.split('\n'):
        line = re.sub(r'[^\w\s«».,!?:;()\'"-]', '', line).strip(' -')
        if len(line) >= 8:
            return line if len(line) <= 90 else line[:88].rsplit(' ', 1)[0] + '…'
    return ''


def telegram(known):
    page = get('https://t.me/s/' + TG_CHANNEL).decode()
    out = []
    for p in page.split('<div class="tgme_widget_message_wrap')[1:]:
        m = re.search(r'data-post="' + TG_CHANNEL + r'/(\d+)"', p)
        dur = re.search(r'message_video_duration[^>]*>(\d+(?::\d+)+)<', p)
        if not m or not dur:
            continue
        num = m.group(1)
        if 't:' + num in known:
            out.append(known['t:' + num])
            continue
        sec = 0
        for x in dur.group(1).split(':'):
            sec = sec * 60 + int(x)
        thumb = re.search(r"message_video_thumb\"[^>]*background-image:url\('([^']+)'", p)
        text = re.search(r'tgme_widget_message_text[^>]*>(.*?)</div>', p, re.S)
        title = tg_title(text.group(1)) if text else ''
        if sec < TG_MIN_SEC or not thumb or not title or not save_img(thumb.group(1), f'tg/{num}.jpg'):
            continue
        day = re.search(r'datetime="([^"]+)"', p).group(1)[:10]
        if day < SINCE or CLOSED.search(title):
            continue
        out.append({'k': 't', 'id': num, 't': title, 'd': day, 'min': round(sec / 60)})
    return out


GONE = set()
SINCE = (datetime.date.today() - datetime.timedelta(days=FRESH_DAYS)).isoformat()
old = json.loads(FEED.read_text(encoding='utf-8')) if FEED.exists() else {'items': []}
known = {i['k'] + ':' + str(i['id']): dict(i) for i in old['items'] if i['k'] == 't' or 'live' in i}
items = dict(known)
for name, fn in (('YouTube', youtube), ('Telegram', telegram)):
    try:
        got = fn(known)
        items.update({i['k'] + ':' + str(i['id']): i for i in got})
        print(name, 'видео в ленте:', len(got))
    except Exception as e:
        print(name, 'не ответил, оставляю старое:', e)
new = sorted((v for k, v in items.items() if k not in GONE), key=lambda i: (i['d'], str(i['id'])), reverse=True)[:KEEP]
if new != old['items']:
    FEED.write_text(json.dumps({'updated': datetime.date.today().isoformat(), 'items': new},
                               ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('feed.json обновлён:', len(new), 'видео')
else:
    print('Новых видео нет')
