#!/usr/bin/env python3
"""新聞區抓取（純規則：RSS／網頁解析＋關鍵字白名單，不使用 AI）。

只存：標題、來源媒體名稱、發布日期、原文連結、命中關鍵字。不抓全文、不存內文或摘要。
來源（依優先順序，每個來源失敗就跳過並在 per_source 記錄狀態）：
  (c) 環境部新聞專區（由環境部首頁新聞區連結解析；沿用 fetch_news.py 的解析與日期修正）
  (a) 各媒體公開 RSS：中央社（政治／財經／地方／生活／科技）、自由時報、聯合新聞網／經濟日報、公視、Newtalk
  (b) Google News RSS 關鍵字搜尋（碳費、溫室氣體管理基金、自主減量計畫、減碳補助、淨零 補助…），轉址連結直接使用
過濾：標題關鍵字白名單 → 排除無關主題 → 標題相似度＋網址去重 → 日期新到舊 → 只留近 90 天、最多 150 則。
失敗：舊資料讀不出來時中止（結束碼 2，不當成空資料）；寫檔先 .tmp、讀回驗證、再 os.replace。
用法：python3 scripts/fetch_press.py   （建置前執行；來源暫時失敗不會使指令失敗）
輸出：data/press.json
"""
import json, os, re, sys, html, time, datetime, difflib
import urllib.request, urllib.error
from urllib.parse import quote, urlsplit
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch_news as FN   # 重用：parse_list、fetch_date_from_article、parse_date、date_sane、atomic_write_json

ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'data/press.json')
UA = 'Mozilla/5.0 (compatible; carbon-subsidy-static-builder; rule-based-feed-reader; +https://web4.subsidyking.tw/)'
TZ = datetime.timezone(datetime.timedelta(hours=8))
KEEP_DAYS = 90
KEEP_MAX = 150
MAX_BYTES = 6_000_000

# ───────────── 關鍵字規則 ─────────────
# 單詞白名單：標題含任一即收（官方名稱：溫室氣體管理基金，依《氣候變遷因應法》第32條；沒有「氣候變遷基金」這個名稱）
SINGLE = ['碳費', '溫室氣體管理基金', '自主減量', '減碳補助', '淨零補助', '盤查補助', '碳定價', '減量額度',
          '氣候變遷因應法', '低碳補助', '低碳轉型補助', '碳費費率']
WEAK = ['碳盤查', '氣候署', '氣候變遷署']
# 組合規則：(減碳類詞) 與 (補助類詞) 同時出現
COMBO_A = ['淨零', '減碳', '節能減碳', '溫室氣體', '碳排']   # 「低碳」太泛（低碳飲食、低碳製劑…），只收 SINGLE 內的「低碳補助」「低碳轉型補助」
COMBO_B = ['補助', '補（捐）助', '補(捐)助', '獎勵', '貸款', '徵件', '經費', '利息補貼', '信用保證']
# 篩選用的主題分組（頁面用）
GROUPS = [
    ('碳費', ['碳費', '碳費費率', '碳定價', '減量額度']),
    ('溫室氣體管理基金', ['溫室氣體管理基金', '氣候署', '氣候變遷署', '氣候變遷因應法']),
    ('自主減量', ['自主減量']),
    ('減碳／淨零補助', ['減碳補助', '淨零補助', '低碳補助', '低碳轉型補助', '盤查補助'] + COMBO_A),
    ('碳盤查', ['碳盤查', '盤查補助']),
]
# 明顯無關：運動、娛樂、選舉等
EXCLUDE = ['運動', '體育', '球賽', '棒球', '籃球', '足球', '羽球', '奧運', '演唱會', '偶像', '藝人', '八卦', '影視', '電影', '綜藝',
           '星座', '運勢', '彩券', '樂透', '選舉', '投開票', '開票', '候選人', '當選', '政見', '罷免', '民調', '開箱', '食譜', '美食',
           '減肥', '低碳飲食', '生酮', '減脂', '徵才', '招考',
           '樂園', '知識競賽', '親子', '股價', '個股', '投資網誌', '研習', '外訓', '訓練補助', '訓練費', '課程']   # 末行：與碳費／基金無關的職訓、教師研習、個股訊息
# 本站規則：不得出現的字串（姓名與隔離規則）
FORBIDDEN = ['\u5289\u975c\u6e21', '\u5289\u9867\u554f', '\u806f\u667a', '\u7b2c\u4e8c\u5927\u8166', '2ndbrain', 'renhe74123', '891tcxhu']  # 以跳脫碼書寫，避免公開 repo 內文出現姓名
URL_IN_TITLE = re.compile(r'https?://|www\.', re.I)
FILEISH = re.compile(r'\.(?:pdf|docx?|xlsx?|pptx?|zip|csv)\b|pdf', re.I)
GARBLE = re.compile(r'�|Ã.|â€|ï¼|ã€')

# ───────────── 來源 ─────────────
def gnews(q):
    return 'https://news.google.com/rss/search?q=' + quote(q + ' when:90d') + '&hl=zh-TW&gl=TW&ceid=TW:zh-Hant'

SOURCES = [
    {'id': 'moenv-enews', 'kind': 'official', 'name': '環境部新聞專區', 'media': '環境部', 'url': 'https://www.moenv.gov.tw/'},
    {'id': 'cna-politics', 'kind': 'rss', 'name': '中央社－政治', 'media': '中央社', 'url': 'https://feeds.feedburner.com/rsscna/politics'},
    {'id': 'cna-finance', 'kind': 'rss', 'name': '中央社－財經', 'media': '中央社', 'url': 'https://feeds.feedburner.com/rsscna/finance'},
    {'id': 'cna-local', 'kind': 'rss', 'name': '中央社－地方', 'media': '中央社', 'url': 'https://feeds.feedburner.com/rsscna/local'},
    {'id': 'cna-life', 'kind': 'rss', 'name': '中央社－生活', 'media': '中央社', 'url': 'https://feeds.feedburner.com/rsscna/lifehealth'},
    {'id': 'cna-tech', 'kind': 'rss', 'name': '中央社－科技', 'media': '中央社', 'url': 'https://feeds.feedburner.com/rsscna/technology'},
    # 自由時報 all.xml 實測回 403（疑似防爬），不繞過、不列入；business.xml 正常。
    {'id': 'ltn-biz', 'kind': 'rss', 'name': '自由時報－財經', 'media': '自由時報', 'url': 'https://news.ltn.com.tw/rss/business.xml'},
    {'id': 'udn-news', 'kind': 'rss', 'name': '聯合新聞網－要聞', 'media': '聯合新聞網', 'url': 'https://udn.com/rssfeed/news/2/0?ch=news'},
    {'id': 'udn-biz', 'kind': 'rss', 'name': '聯合新聞網－產經', 'media': '聯合新聞網', 'url': 'https://udn.com/rssfeed/news/2/6644?ch=news'},
    {'id': 'money-udn', 'kind': 'rss', 'name': '經濟日報', 'media': '經濟日報', 'url': 'https://money.udn.com/rssfeed/news/1001/5591?ch=money'},
    {'id': 'pts', 'kind': 'rss', 'name': '公視新聞網', 'media': '公視新聞網', 'url': 'https://news.pts.org.tw/xml/newsfeed.xml'},
    {'id': 'newtalk', 'kind': 'rss', 'name': '新頭殼 Newtalk', 'media': '新頭殼', 'url': 'https://newtalk.tw/rss/all'},
] + [
    {'id': 'gn-' + str(i), 'kind': 'google', 'name': 'Google News 搜尋「' + q + '」', 'media': '', 'url': gnews(q)}
    for i, q in enumerate(['碳費', '溫室氣體管理基金', '自主減量計畫', '減碳補助', '淨零 補助', '碳盤查 補助', '氣候變遷署 補助'])
]

# ───────────── 工具 ─────────────
def fetch_bytes(url, retries=2):
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-TW', 'Accept': 'application/rss+xml, application/xml, text/xml, */*'})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES: raise RuntimeError('回應過大')
            return data
        except Exception as e:  # noqa
            last = e; time.sleep(1.5 * (i + 1))
    raise RuntimeError(f'{type(last).__name__}: {last}')

def parse_xml(data):
    head = data[:4096].lower()
    if b'<!doctype' in head and b'<rss' not in head and b'<feed' not in head:
        raise RuntimeError('回應不是 RSS（可能是網頁或錯誤頁）')
    if b'<!entity' in data[:20000].lower():
        raise RuntimeError('XML 含自訂實體，拒絕解析')
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        raise RuntimeError(f'RSS 解析失敗：{e}')

def clean_text(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', s or ''))).strip()

def safe_url(u):
    u = (u or '').strip()
    sp = urlsplit(u)
    return u if sp.scheme in ('http', 'https') and sp.netloc and len(u) <= 600 else ''

def to_local_date(dt):
    if dt.tzinfo is None: dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(TZ).date().isoformat()

def feed_date(item):
    """RSS pubDate（RFC 822）或 Atom updated/published（ISO 8601）→ 台北時間日期；年份須在 2000–2100。"""
    for tag in ('pubDate', '{http://purl.org/dc/elements/1.1/}date', '{http://www.w3.org/2005/Atom}published', '{http://www.w3.org/2005/Atom}updated', 'updated', 'published'):
        el = item.find(tag)
        if el is None or not (el.text or '').strip(): continue
        t = el.text.strip()
        try:
            dt = parsedate_to_datetime(t)
        except Exception:
            try: dt = datetime.datetime.fromisoformat(t.replace('Z', '+00:00'))
            except Exception: continue
        iso = to_local_date(dt)
        if FN.date_sane(iso): return iso
    return ''

def iter_items(root):
    atom = '{http://www.w3.org/2005/Atom}'
    for it in root.iter('item'): yield it
    for it in root.iter(atom + 'entry'): yield it

def item_title_link(it):
    atom = '{http://www.w3.org/2005/Atom}'
    t = it.find('title'); t = t if t is not None else it.find(atom + 'title')
    title = clean_text(t.text if t is not None else '')
    link = ''
    l = it.find('link')
    if l is not None and (l.text or '').strip(): link = l.text.strip()
    if not link:
        for al in it.findall(atom + 'link'):
            if al.get('rel', 'alternate') == 'alternate' and al.get('href'): link = al.get('href'); break
    return title, safe_url(link)

TAIL_SEG = re.compile(r'\s*(?:[|｜]|[-–]\s)\s*([^|｜]{1,10})$')
def strip_tails(title):
    """去掉標題尾端的欄目／媒體殘渣（例：「…| 生活」「… | 政經焦點 | 要聞」「…- 政府消息新聞」），最多三層，且剩餘標題需 ≥10 字。"""
    for _ in range(3):
        m = TAIL_SEG.search(title)
        if not m or len(re.sub(r'[\W_]', '', title[:m.start()])) < 10: break
        title = title[:m.start()].strip()
    return title

def match_keywords(title):
    hits = [k for k in SINGLE if k in title]
    if any(a in title for a in COMBO_A) and any(b in title for b in COMBO_B):
        hits += [a for a in COMBO_A if a in title] + [b for b in COMBO_B if b in title and '補助' in b]
    # 泛詞（碳盤查、氣候署）須與補助類詞同時出現才收，避免活動、競賽、產品宣傳
    if any(w in title for w in WEAK) and any(b in title for b in COMBO_B):
        hits += [w for w in WEAK if w in title]
    seen, out = set(), []
    for k in hits:
        if k not in seen: seen.add(k); out.append(k)
    return out

def topics_for(kws):
    return [g for g, terms in GROUPS if any(k in terms for k in kws)] or ['其他']

def reject_reason(title, media):
    if len(re.sub(r'[\W_]', '', title)) < 8: return '標題太短'
    if GARBLE.search(title): return '亂碼'
    if URL_IN_TITLE.search(title) or FILEISH.search(title): return '標題含網址／檔名'
    if any(f in title or f in media for f in FORBIDDEN): return '含本站禁用字串'
    if any(x in title for x in EXCLUDE): return '無關主題'
    return ''

def norm_title(t):
    return re.sub(r'[\W_]', '', t)[:60]

# ───────────── 各來源解析 ─────────────
def collect(src):
    """回傳 (候選清單, 原始項目數)。候選：{title, media, date, url}（尚未過濾關鍵字）"""
    if src['kind'] == 'official':
        page = FN.get(src['url'])
        s = {'url': src['url'], 'dated': False, 'name': src['media']}
        items = FN.parse_list(s, page)
        cands = [{'title': x['title'], 'media': src['media'], 'date': '', 'url': x['url']} for x in items]
        return cands, len(items)
    root = parse_xml(fetch_bytes(src['url']))
    cands, n = [], 0
    for it in iter_items(root):
        n += 1
        title, link = item_title_link(it)
        if not title or not link: continue
        media = src['media']
        if src['kind'] == 'google':
            se = it.find('source'); media = clean_text(se.text) if se is not None and se.text else ''
            if media and title.endswith(' - ' + media): title = title[:-(len(media) + 3)].strip()
            elif ' - ' in title and not media:
                title, media = title.rsplit(' - ', 1); title, media = title.strip(), media.strip()
        title = strip_tails(title)
        cands.append({'title': title[:200], 'media': media or '未標示媒體', 'date': feed_date(it), 'url': link})
    return cands, n

def main():
    old = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding='utf-8') as fh: old = json.load(fh)
            if not isinstance(old.get('items', []), list): raise ValueError('items 不是清單')
        except Exception as e:
            print(f'[中止] 無法讀取舊資料 {OUT}：{e}（未改動任何檔案）', file=sys.stderr)
            sys.exit(2)
    old_status = old.get('per_source', {})
    now = datetime.datetime.now(TZ)
    today = now.date()
    cutoff = (today - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    status, fresh = {}, []
    rejected = {}
    for src in SOURCES:
        sid = src['id']
        try:
            cands, raw = collect(src)
            if raw == 0: raise RuntimeError('解析不到任何項目（來源可能改版或暫時異常）')
            kept = 0
            for c in cands:
                kws = match_keywords(c['title'])
                if not kws: continue
                why = reject_reason(c['title'], c['media'])
                if why: rejected[why] = rejected.get(why, 0) + 1; continue
                if not c['date']:
                    if src['kind'] == 'official': c['date'] = FN.fetch_date_from_article(c['url'])
                    if not c['date']: continue          # 沒有可信日期就不收，不猜
                if c['date'] < cutoff: continue
                c.update(keywords=kws, topics=topics_for(kws), source_id=sid, fetched=today.isoformat())
                fresh.append(c); kept += 1
            status[sid] = {'name': src['name'], 'url': src['url'], 'kind': src['kind'], 'ok': True, 'fetched_at': now.isoformat(timespec='seconds'),
                           'last_ok_at': now.isoformat(timespec='seconds'), 'parsed': raw, 'kept': kept, 'error': ''}
        except Exception as e:  # 失敗：跳過，保留該來源的舊資料
            prev = old_status.get(sid, {})
            status[sid] = {'name': src['name'], 'url': src['url'], 'kind': src['kind'], 'ok': False, 'fetched_at': prev.get('fetched_at', ''),
                           'last_ok_at': prev.get('last_ok_at', ''), 'parsed': prev.get('parsed', 0), 'kept': prev.get('kept', 0), 'error': str(e)[:200]}
            print(f'[警告] {src["name"]} 失敗，保留舊資料：{e}', file=sys.stderr)

    # 合併：舊資料（未過期、日期合理、仍通過目前規則）＋新資料；新資料優先
    pool = []
    for x in fresh: pool.append(x)
    for x in old.get('items', []):
        url = safe_url(x.get('url', ''))
        if not url or not FN.date_sane(x.get('date', '')) or x['date'] < cutoff: continue
        kws = match_keywords(x.get('title', ''))
        if not kws or reject_reason(x.get('title', ''), x.get('media', '')): continue
        pool.append(dict(x, url=url, keywords=kws, topics=topics_for(kws)))
    # 去重：網址相同、正規化標題相同、或標題相似度高（先依優先順序保留第一筆）
    order = {s['id']: i for i, s in enumerate(SOURCES)}
    pool.sort(key=lambda x: order.get(x.get('source_id'), 99))
    uniq, urls, keys = [], set(), []
    for x in pool:
        nt = norm_title(x['title'])
        if x['url'] in urls or any(nt == k or (abs(len(nt) - len(k)) <= 12 and difflib.SequenceMatcher(None, nt, k).ratio() >= 0.85) for k in keys): continue
        urls.add(x['url']); keys.append(nt); uniq.append(x)
    uniq.sort(key=lambda x: (x['date'], x['url']), reverse=True)
    items = [{'title': x['title'], 'media': x['media'], 'date': x['date'], 'url': x['url'], 'keywords': x['keywords'], 'topics': x['topics'],
              'source_id': x.get('source_id', '')} for x in uniq[:KEEP_MAX]]
    ok_any = any(s['ok'] for s in status.values())
    if not ok_any:   # 全部來源失敗：保留上次資料不動（含新聞清單），只印警告
        print('[警告] 所有來源都失敗，保留上次資料、不改檔', file=sys.stderr); return
    out = {'updated_at': now.isoformat(timespec='seconds') if ok_any else old.get('updated_at', ''),
           'last_run_at': now.isoformat(timespec='seconds'), 'keep_days': KEEP_DAYS, 'rejected_by_rule': rejected, 'per_source': status, 'items': items,
           '_說明': '以規則（RSS／網頁解析＋標題關鍵字白名單）收集，未使用 AI。只存標題、媒體、日期、連結與命中關鍵字，不抓全文。'}
    FN.atomic_write_json(OUT, out, check=lambda d: isinstance(d.get('items'), list) and set(d.get('per_source', {})) == {s['id'] for s in SOURCES})
    print(f'完成：{len(items)} 則；來源 ' + '、'.join(f"{s['name']}={'OK' if s['ok'] else '失敗'}({s['kept']})" for s in status.values()))

if __name__ == '__main__':
    main()
