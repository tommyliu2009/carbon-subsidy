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

def roc_to_iso(s):
    m = re.search(r'(\d{2,3})-(\d{1,2})-(\d{1,2})', s)
    if not m: return ''
    y = int(m.group(1)) + 1911
    try: return datetime.date(y, int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError: return ''

def parse_list(src, page):
    items = []
    for m in re.finditer(r'<a\b[^>]*href="([^"#][^"]*)"[^>]*>(.*?)</a>', page, re.S):
        href, inner = m.group(1), m.group(2)
        tx = clean(inner)
        if not tx or href.startswith(('javascript', 'mailto', 'tel')): continue
        url = urljoin(src['url'], html.unescape(href))
        if src['dated']:
            dm = re.match(r'^(\d{3}-\d{2}-\d{2})\s+(.+)$', tx)
            if not dm: continue
            date, title = roc_to_iso(dm.group(1)), dm.group(2).strip()
        else:
            if 'enews.moenv.gov.tw/moenv-news' not in url: continue
            date, title = '', tx
        if len(title) < 6: continue
        items.append({'title': title, 'url': url, 'date': date, 'source': src['name']})
    return items

def fetch_date_from_article(url):
    try:
        t = clean(get(url, retries=1))
        m = re.search(r'(\d{3}-\d{2}-\d{2})', t)
        return roc_to_iso(m.group(1)) if m else ''
    except Exception:
        return ''

def relevant(title):
    if any(k in title for k in EXCLUDE): return False
    return any(k in title for k in INCLUDE)

def tags_for(title):
    t = [name for name, keys in TAGS if any(k in title for k in keys)]
    return t or ['氣候／減碳']

def main():
    old = {}
    if os.path.exists(OUT):
        try: old = json.load(open(OUT, encoding='utf-8'))
        except Exception: old = {}
    old_items = {x['url']: x for x in old.get('items', [])}
    old_status = old.get('per_source', {})
    now = datetime.datetime.now().astimezone()
    status, fresh = {}, {}
    for src in SOURCES:
        try:
            page = get(src['url'])
            got = [x for x in parse_list(src, page) if relevant(x['title'])]
            raw_count = len(parse_list(src, page))
            if raw_count == 0:
                raise RuntimeError('解析不到任何項目（網站可能改版）')
            for x in got:
                if not x['date']:
                    x['date'] = (old_items.get(x['url']) or {}).get('date') or fetch_date_from_article(x['url'])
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
    items = [x for x in merged.values() if relevant(x['title'])]
    items.sort(key=lambda x: (x.get('date') or '0000', x['url']), reverse=True)
    items = items[:KEEP]
    ok_any = any(s['ok'] for s in status.values())
    out = {'updated_at': now.isoformat(timespec='seconds') if ok_any else old.get('updated_at', ''),
           'last_run_at': now.isoformat(timespec='seconds'), 'per_source': status, 'items': items,
           '_說明': '以規則（HTML 解析＋關鍵字）從官方網站抓取，未使用 AI。標題與連結皆為原文；來源失敗時保留上次資料。'}
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'完成：{len(items)} 則；來源狀態 ' + '、'.join(f"{v['name']}={'OK' if v['ok'] else '失敗'}" for v in status.values()))

if __name__ == '__main__':
    main()
