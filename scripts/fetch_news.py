#!/usr/bin/env python3
"""官方公告與新聞抓取（純規則：網頁解析 + 關鍵字，不使用 AI）。

來源（皆為官方網站，網頁沒有提供 RSS，故解析列表頁 HTML）：
  1. 氣候變遷署「新聞發布」  https://www.cca.gov.tw/news-and-releases/press-releases/1544.html
  2. 氣候變遷署「其他消息」  https://www.cca.gov.tw/news-and-releases/news/1548.html
  3. 氣候變遷署「補助公告專區」 https://www.cca.gov.tw/information-service/subsidy/2359.html
  4. 環境部首頁新聞區（連到環境部新聞專區 enews.moenv.gov.tw）  https://www.moenv.gov.tw/
輸出：data/news.json（含各來源最後抓取狀態）。
抓不到（逾時、改版、解析不到任何項目）→ 保留上次資料，並在 per_source 記錄錯誤與上次成功時間，網頁顯示更新時間與警示。
用法：python3 scripts/fetch_news.py   （建置前執行；結束碼恆為 0，避免排程因來源暫時異常而中斷部署）
"""
import json, os, re, sys, html, time, datetime
import urllib.request, urllib.error
from urllib.parse import urljoin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data/news.json')
UA = 'Mozilla/5.0 (compatible; carbon-subsidy-static-builder; rule-based; +https://web4.subsidyking.tw/)'
KEEP = 80  # 最多保留筆數

SOURCES = [
    {'id': 'cca-press', 'name': '氣候變遷署－新聞發布', 'url': 'https://www.cca.gov.tw/news-and-releases/press-releases/1544.html', 'dated': True},
    {'id': 'cca-news', 'name': '氣候變遷署－其他消息', 'url': 'https://www.cca.gov.tw/news-and-releases/news/1548.html', 'dated': True},
    {'id': 'cca-subsidy', 'name': '氣候變遷署－補助公告專區', 'url': 'https://www.cca.gov.tw/information-service/subsidy/2359.html', 'dated': True},
    {'id': 'moenv-home', 'name': '環境部－首頁新聞', 'url': 'https://www.moenv.gov.tw/', 'dated': False},
]
# 關鍵字規則（任一命中即收錄）
INCLUDE = ['碳費', '溫室氣體', '氣候變遷', '淨零', '減碳', '減量', '自主減量', '碳盤查', '盤查', '碳足跡', '碳權', '減量額度',
           '氣候署', '氣候基金', '管理基金', '費率', '調適', '碳定價', 'CBAM', '公正轉型', '補（捐）助', '補助', '徵件', '徵求']
# 排除（與減碳補助無關的行政訊息）
# 以網址人工排除（公正轉型論壇新聞；標題中有一個詞與本站隔離字串檢查相衝，依規則以網址整則不收）
EXCLUDE_URLS = {'https://enews.moenv.gov.tw/moenv-news/zh-tw/News/14526'}
EXCLUDE = ['徵才', '招標', '抽獎', '政風', '廉政', '人事', '性平']
TAGS = [('碳費', ['碳費', '費率']), ('補助／徵件', ['補助', '補（捐）助', '徵件', '徵求', '貸款']),
        ('基金', ['管理基金', '基金']), ('盤查／排放量', ['盤查', '排放量', '清冊']),
        ('自主減量', ['自主減量']), ('法規', ['辦法', '預告', '草案', '準則', '要點'])]

def get(url, retries=2):
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-TW'})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode('utf-8', errors='ignore')
        except Exception as e:  # noqa
            last = e; time.sleep(1.5 * (i + 1))
    raise RuntimeError(f'{type(last).__name__}: {last}')

def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', s))).strip()

def _valid_date(y, mo, d):
    """年份需在 2000–2100，且為真實日期；否則回傳空字串。"""
    if not (2000 <= y <= 2100): return ''
    try: return datetime.date(y, mo, d).isoformat()
    except ValueError: return ''

def parse_date(s):
    """擷取文字中第一個合法日期：完整西元年（2026-11-14）或民國年（115-11-14）。
    前後不得緊鄰數字，避免把 2026-11-14 誤切成民國「026-11-14」（=1937）。"""
    for m in re.finditer(r'(?<!\d)(\d{2,4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)', s):
        y = int(m.group(1))
        y = y if len(m.group(1)) == 4 else y + 1911   # 2~3 位數視為民國年
        iso = _valid_date(y, int(m.group(2)), int(m.group(3)))
        if iso: return iso
    return ''

roc_to_iso = parse_date  # 舊名稱相容

def date_sane(iso):
    """已存日期是否合理：2000–2100 年，且不晚於明天。"""
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', iso or '')
    if not m: return False
    ok = _valid_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return bool(ok) and ok <= (datetime.date.today() + datetime.timedelta(days=1)).isoformat()

def parse_list(src, page):
    items = []
    for m in re.finditer(r'<a\b[^>]*href="([^"#][^"]*)"[^>]*>(.*?)</a>', page, re.S):
        href, inner = m.group(1), m.group(2)
        tx = clean(inner)
        if not tx or href.startswith(('javascript', 'mailto', 'tel')): continue
        url = urljoin(src['url'], html.unescape(href))
        if src['dated']:
            dm = re.match(r'^((?:\d{4}|\d{3})-\d{2}-\d{2})\s+(.+)$', tx)
            if not dm: continue
            date, title = parse_date(dm.group(1)), dm.group(2).strip()
        else:
            if 'enews.moenv.gov.tw/moenv-news' not in url: continue
            date, title = '', tx
        if len(title) < 6: continue
        items.append({'title': title, 'url': url, 'date': date, 'source': src['name']})
    return items

def fetch_date_from_article(url):
    """優先取頁面結構化資料 datePublished；否則取內文第一個合法日期（西元或民國）。"""
    try:
        raw = get(url, retries=1)
        m = re.search(r'datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', raw)
        if m:
            iso = parse_date(m.group(1))
            if iso: return iso
        return parse_date(clean(raw))
    except Exception:
        return ''

def relevant(title, url=''):
    if url in EXCLUDE_URLS: return False
    if any(k in title for k in EXCLUDE): return False
    return any(k in title for k in INCLUDE)

def tags_for(title):
    t = [name for name, keys in TAGS if any(k in title for k in keys)]
    return t or ['氣候／減碳']

def atomic_write_json(path, data, check=None):
    """先寫 .tmp、重新讀回驗證完整，再 os.replace；失敗時舊檔不動。"""
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.flush(); os.fsync(fh.fileno())
        with open(tmp, encoding='utf-8') as fh: back = json.load(fh)
        if check and not check(back): raise ValueError('驗證失敗：輸出內容不完整')
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp): os.remove(tmp)
        raise

def main():
    old = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding='utf-8') as fh: old = json.load(fh)
        except Exception as e:
            # 舊資料讀不出來時不可當成空資料覆寫，直接中止、保留原檔
            print(f'[中止] 無法讀取舊資料 {OUT}：{e}（未改動任何檔案）', file=sys.stderr)
            sys.exit(2)
    old_items = {x['url']: x for x in old.get('items', [])}
    old_status = old.get('per_source', {})
    now = datetime.datetime.now().astimezone()
    status, fresh = {}, {}
    for src in SOURCES:
        try:
            page = get(src['url'])
            parsed = parse_list(src, page)
            got = [x for x in parsed if relevant(x['title'], x['url'])]
            raw_count = len(parsed)
            if raw_count == 0:
                raise RuntimeError('解析不到任何項目（網站可能改版）')
            for x in got:
                if not date_sane(x['date']):
                    prev_d = (old_items.get(x['url']) or {}).get('date')
                    x['date'] = prev_d if date_sane(prev_d) else fetch_date_from_article(x['url'])
                x['tags'] = tags_for(x['title'])
                x['fetched'] = now.date().isoformat()
                fresh[x['url']] = x
            status[src['id']] = {'name': src['name'], 'url': src['url'], 'ok': True, 'fetched_at': now.isoformat(timespec='seconds'),
                                 'parsed': raw_count, 'kept': len(got), 'error': ''}
        except Exception as e:  # 抓不到：保留上次資料
            prev = old_status.get(src['id'], {})
            status[src['id']] = {'name': src['name'], 'url': src['url'], 'ok': False,
                                 'fetched_at': prev.get('fetched_at', ''), 'last_ok_at': prev.get('last_ok_at') or prev.get('fetched_at', ''),
                                 'parsed': prev.get('parsed', 0), 'kept': prev.get('kept', 0), 'error': str(e)[:200]}
            print(f'[警告] {src["name"]} 抓取失敗，保留上次資料：{e}', file=sys.stderr)
        if status[src['id']]['ok']:
            status[src['id']]['last_ok_at'] = status[src['id']]['fetched_at']
    merged = dict(old_items); merged.update(fresh)
    # 舊資料中日期異常者（例如被誤判成 1937 年）重新從原文頁面取得
    for x in merged.values():
        if not date_sane(x.get('date', '')):
            fixed = fetch_date_from_article(x['url'])
            print(f"[修正日期] {x.get('date')!r} -> {fixed!r}  {x['url']}", file=sys.stderr)
            x['date'] = fixed
    items = [x for x in merged.values() if relevant(x['title'], x['url'])]
    items.sort(key=lambda x: (x.get('date') or '0000', x['url']), reverse=True)
    items = items[:KEEP]
    ok_any = any(s['ok'] for s in status.values())
    out = {'updated_at': now.isoformat(timespec='seconds') if ok_any else old.get('updated_at', ''),
           'last_run_at': now.isoformat(timespec='seconds'), 'per_source': status, 'items': items,
           '_說明': '以規則（HTML 解析＋關鍵字）從官方網站抓取，未使用 AI。標題與連結皆為原文；來源失敗時保留上次資料。'}
    bad = [x for x in items if x.get('date') and not date_sane(x['date'])]
    if bad: print(f'[警告] 仍有 {len(bad)} 則日期不合理：' + '；'.join(x['url'] for x in bad), file=sys.stderr)
    atomic_write_json(OUT, out, check=lambda d: isinstance(d.get('items'), list) and set(d.get('per_source', {})) == {x['id'] for x in SOURCES})
    print(f'完成：{len(items)} 則；來源狀態 ' + '、'.join(f"{v['name']}={'OK' if v['ok'] else '失敗'}" for v in status.values()))

if __name__ == '__main__':
    main()
