#!/usr/bin/env python3
"""減碳補助王-溫室氣體管理基金：靜態網站建置腳本。

用法：
    python3 scripts/fetch_news.py     # （可選）更新官方公告 data/news.json
    python3 scripts/fetch_press.py    # （可選）更新新聞區 data/press.json
    python3 scripts/build_data.py     # 更新 data/subsidies.json
    CARBON_CONTACT_EMAIL=<對外聯絡信箱> python3 build.py     # 產生全部 HTML 與 robots.txt 等
    python3 /workspace/shared-data/ga_inject.py /workspace/carbon-subsidy   # 補 GA（模板已內建，此為保險）

對外聯絡信箱不寫死在程式裡，建置時由環境變數 CARBON_CONTACT_EMAIL 提供（仁禾小廣告第二行、mailto、JSON-LD 都用它）。
開發測試可另設 CARBON_OUT_DIR=<資料夾> 把成品輸出到別處（不動 repo）。

預覽 → 上線：只要把下面 PREVIEW 改為 False 再重新建置：
    PREVIEW=True : 每頁 <meta name="robots" content="noindex,nofollow">；robots.txt 為 Disallow: /；不產生 sitemap.xml 與 llms.txt（並刪除舊檔）。
    PREVIEW=False: 移除 noindex；robots.txt 允許抓取並指向 sitemap；產生 sitemap.xml 與 llms.txt。
"""
import json, os, re, sys, html, shutil, datetime
from urllib.parse import urlsplit

PREVIEW = False         # 2026-12-07 使用者 t610u 同意上線

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('CARBON_OUT_DIR') or ROOT
HOST = 'web4.subsidyking.tw'
BASE = f'https://{HOST}/'
SITE = '減碳補助王-溫室氣體管理基金'
GA = 'G-7374EDFKBH'
EMAIL = (os.environ.get('CARBON_CONTACT_EMAIL') or '').strip()
if not EMAIL:
    sys.exit('請先設定環境變數 CARBON_CONTACT_EMAIL（對外聯絡信箱）再建置。')
LINE_URL = 'https://line.me/ti/p/~tommyliu2009'
LINE_ID = 'tommyliu2009'
TODAY = datetime.date.today()
BUILD = datetime.datetime.now().astimezone()
VER = BUILD.strftime('%Y%m%d%H%M')
E = html.escape

def U(u):
    """連結網址：只允許 https/http（或站內相對路徑），並做屬性轉義；其他一律改成 '#' 並警告。"""
    u = (u or '').strip()
    try:
        sp = urlsplit(u)
        ok = (sp.scheme in ('http', 'https') and bool(sp.netloc)) or (not sp.scheme and not sp.netloc and u != '' and not u.startswith(('/', '\\')))
    except ValueError:
        ok = False
    if not ok:
        print(f'[警告] 不安全或無效的網址已改為 #：{u[:80]!r}', file=sys.stderr)
        return '#'
    return html.escape(u, quote=True)

def safe_json(obj):
    """嵌入 <script> 的 JSON：轉義 < > & 與 U+2028/2029，避免提早結束 script 或注入。"""
    return (json.dumps(obj, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
            .replace('\u2028', '\\u2028').replace('\u2029', '\\u2029'))

def load(p):
    return json.load(open(os.path.join(ROOT, p), encoding='utf-8'))

SUBS = load('data/subsidies.json')
NEWS = load('data/news.json') if os.path.exists(os.path.join(ROOT, 'data/news.json')) else {'items': [], 'per_source': {}, 'updated_at': ''}
PRESS = load('data/press.json') if os.path.exists(os.path.join(ROOT, 'data/press.json')) else {'items': [], 'per_source': {}, 'updated_at': ''}
FEE = load('data/carbon_fee.json')
SRC = load('data/sources.json')
EXCL = load('data/excluded.json')
ITEMS = SUBS['items']
CHECKED = FEE['checked_on']

# ───────────── 共用片段 ─────────────
HEADAD = f'<div class="headad"><b>仁禾資訊管理</b><a href="mailto:{EMAIL}">{EMAIL}</a><span>Line 帳號: {LINE_ID}</span></div>'
MAD = f'<div class="mad"><b>仁禾資訊管理</b><a href="mailto:{EMAIL}">{EMAIL}</a><span>Line 帳號: {LINE_ID}</span></div>'
AD = f'<div class="ad"><div class="ad-name">仁禾資訊管理</div><div class="ad-contact"><a href="mailto:{EMAIL}">{EMAIL}</a><br>Line 帳號: {LINE_ID}</div></div>'
CONSULT_URL = 'https://web18.subsidyking.tw/'
CTA = (f'<div class="cta"><a class="btn primary" href="{CONSULT_URL}" target="_blank" rel="noopener">找顧問協助申請 ↗</a>'
       f'<a class="btn" href="mailto:{EMAIL}">寄信諮詢</a></div>')
NAV = [('index.html', '首頁'), ('subsidies.html', '補助總表'), ('carbon-fee.html', '碳費說明與試算'), ('news.html', '官方公告'), ('press.html', '新聞區'),
       ('guide.html', '申請攻略與FAQ'), ('about.html', '關於本站與資料來源')]
GA_SNIPPET = ('<!-- Google tag (gtag.js) -->\n'
              f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA}"></script>\n'
              "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
              f"gtag('js',new Date());gtag('config','{GA}');</script>\n")
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='20' fill='%238a3f06'/%3E"
           "%3Ctext x='50' y='72' font-size='64' text-anchor='middle' fill='white'%3E碳%3C/text%3E%3C/svg%3E")

def org_ld():
    return {"@type": "Organization", "@id": BASE + "#org", "name": "仁禾資訊管理", "url": BASE, "email": EMAIL,
            "contactPoint": {"@type": "ContactPoint", "contactType": "customer service", "email": EMAIL, "availableLanguage": ["zh-TW"]},
            "sameAs": [LINE_URL]}

def page(fname, subtitle, desc, body, jsonld_extra=None, heading=None, lead=None, extra_body=''):
    title = f'減碳補助王｜{subtitle}'
    url = BASE if fname == 'index.html' else BASE + fname
    robots = '<meta name="robots" content="noindex,nofollow">\n' if (PREVIEW or fname == '404.html') else '<meta name="robots" content="index, follow, max-image-preview:large">\n'
    graph = [org_ld(),
             {"@type": "WebSite", "@id": BASE + "#website", "url": BASE, "name": SITE, "inLanguage": "zh-Hant-TW", "publisher": {"@id": BASE + "#org"},
              "description": "彙整溫室氣體管理基金（碳費收入）支用的補助與計畫、碳費說明與簡易試算、官方公告。非政府機關，內容以官方公告為準。"},
             {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": title, "isPartOf": {"@id": BASE + "#website"}, "publisher": {"@id": BASE + "#org"},
              "dateModified": BUILD.date().isoformat(), "inLanguage": "zh-Hant-TW"}]
    crumbs = [{"@type": "ListItem", "position": 1, "name": "減碳補助王", "item": BASE}]
    if fname != 'index.html':
        crumbs.append({"@type": "ListItem", "position": 2, "name": subtitle, "item": url})
    graph.append({"@type": "BreadcrumbList", "itemListElement": crumbs})
    graph += (jsonld_extra or [])
    ld = safe_json({"@context": "https://schema.org", "@graph": graph})
    nav = ''.join(f'<a href="{h}"' + (' aria-current="page"' if h == fname else '') + f'>{t}</a>' for h, t in NAV)
    pv = ('<div class="preview-bar">預覽版：網站尚未公開上線（不被搜尋引擎收錄），內容仍在核對中。</div>' if PREVIEW else '')
    h1 = heading or SITE
    return f'''<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
{GA_SNIPPET}<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
{robots}<link rel="icon" href="{FAVICON}">
<meta name="theme-color" content="#8a3f06">
<link rel="stylesheet" href="assets/style.css?v={VER}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SITE}">
<meta property="og:locale" content="zh_TW">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{E(title)}">
<meta name="twitter:description" content="{E(desc)}">
<meta name="twitter:image" content="{BASE}og.png">
<script type="application/ld+json">{ld}</script>
</head>
<body>
<a class="skip" href="#main">跳到主要內容</a>
{pv}<header class="hero">
  <div class="wrap">
    <div class="topbar">
      <a class="brand" href="index.html"><span class="logo" aria-hidden="true">碳</span><span>減碳補助王-溫室氣體管理基金</span></a>
      {HEADAD}
    </div>
    <nav class="nav" aria-label="主選單">{nav}</nav>
    <h1>{h1}</h1>
    {MAD}
    {('<p class="sub">' + lead + '</p>') if lead else ''}
  </div>
</header>
<main id="main"><div class="wrap">
{body}
</div></main>
<footer>
  <div class="wrap">
    <div class="rel"><b>相關網站：</b><a href="https://web7.subsidyking.tw/" target="_blank" rel="noopener">節能補助王（節能、ESCO、能源署補助）</a>｜<a href="https://web18.subsidyking.tw/" target="_blank" rel="noopener">仁禾資訊管理</a>｜<a href="https://www.subsidyking.tw/" target="_blank" rel="noopener">補助王</a>｜<a href="https://www.bidking.tw/" target="_blank" rel="noopener">標案王</a></div>
    <div class="rel">聯絡：<a href="mailto:{EMAIL}">{EMAIL}</a>｜<a href="{CONSULT_URL}" target="_blank" rel="noopener">找顧問協助申請</a></div>
    <div class="disc">本站由仁禾資訊管理整理，<b>非政府機關</b>。內容摘自環境部、氣候變遷署與全國法規資料庫等官方來源，每筆附原文連結與資料日期；碳費試算僅供估算，一切以環境部公告為準。標「未經核實」者表示無法由官方文件確認。網站建置：{BUILD.strftime('%Y-%m-%d')}。</div>
  </div>
</footer>
{extra_body}</body>
</html>
'''

# ───────────── 補助資料處理 ─────────────
def skey(it):
    s = it['status']
    if s == '開放中': k = 'open'
    elif s == '額滿為止': k = 'full'
    elif s == '已截止': k = 'closed'
    else: k = 'rolling'
    dl = it.get('deadline') or ''
    if dl and dl < TODAY.isoformat(): k = 'closed'
    return k
SLAB = {'open': '開放中', 'rolling': '常態／依公告', 'full': '額滿為止', 'closed': '已截止'}
SCLS = {'open': 'st-open', 'rolling': 'st-rolling', 'full': 'st-rolling', 'closed': 'st-closed'}
FLAB = {'confirmed': '基金支應（官方文件載明）', 'basis': '依第33條（未載經費科目）', 'unverified': '未經核實', 'other': '其他單位／其他經費'}
FCLS = {'confirmed': 'f-confirmed', 'basis': 'f-basis', 'unverified': 'f-unverified', 'other': 'f-other'}
ORIGIN = {'curated': '官網逐筆核對', 'shared': '補助王共用資料'}

def deadline_txt(it):
    if it.get('deadline'):
        extra = it.get('deadline_text') or ''
        return it['deadline'] + ((' ／ ' + extra) if extra and extra != it['deadline'] else '')
    return it.get('deadline_text') or '依公告'

def evidence_html(it):
    ev = it.get('evidence') or []
    if not ev: return ''
    return '<div class="sm">佐證連結：' + '｜'.join(f'<a href="{U(x["url"])}" target="_blank" rel="noopener">{E(x["label"])} ↗</a>' for x in ev) + '</div>'

def row(it):
    k = skey(it)
    aud = ' '.join(it['audience'])
    text = ' '.join([it['name'], it['org'], it.get('summary', ''), it.get('audience_text', ''), it.get('kind', ''), aud])
    src = f'<a href="{U(it["source_url"])}" target="_blank" rel="noopener">原文連結 ↗</a>'
    if it.get('legal_url'): src += f'<br><a href="{U(it["legal_url"])}" target="_blank" rel="noopener">法規原文 ↗</a>'
    pub = f'<div class="sm">公告日：{E(it["published"])}</div>' if it.get('published') else ''
    tags = ''.join(f'<span class="tag">{E(a)}</span>' for a in it['audience'])
    return (f'<tr data-sec="{it["section"]}" data-status="{k}" data-eff="{k}" data-deadline="{E(it.get("deadline") or "")}" '
            f'data-aud="{E(aud)}" data-org="{E(it["org"])}" data-text="{E(text)}">'
            f'<td data-l="補助名稱"><span class="nm">{E(it["name"])}</span><span class="tag">{E(it.get("kind", ""))}</span>'
            f'<div class="sum">{E(it.get("summary", ""))}</div></td>'
            f'<td data-l="主辦單位">{E(it["org"])}</td>'
            f'<td data-l="對象">{tags}<div class="sm">{E(it.get("audience_text", ""))}</div></td>'
            f'<td data-l="狀態／截止"><span class="badge stbadge {SCLS[k]}">{SLAB[k]}</span><div class="sm">{E(deadline_txt(it))}</div>{pub}</td>'
            f'<td data-l="與溫室氣體管理基金的關係"><span class="badge {FCLS[it["fund"]]}">{FLAB[it["fund"]]}</span>'
            f'<details class="fn"><summary>依據說明</summary>{E(it.get("fund_note", ""))}{evidence_html(it)}</details></td>'
            f'<td data-l="資料日期">{E(it.get("data_date", "") or "—")}<div class="sm">{ORIGIN[it["origin"]]}</div></td>'
            f'<td data-l="來源">{src}</td></tr>')

def card(it):
    k = skey(it)
    sm = it.get("summary", "")
    return (f'<article class="card sc"><div><span class="badge {SCLS[k]}">{SLAB[k]}</span> <span class="badge {FCLS[it["fund"]]}">{FLAB[it["fund"]]}</span></div>'
            f'<h3>{E(it["name"])}</h3><div class="meta">{E(it["org"])}｜{E(deadline_txt(it))}</div>'
            f'<p>{E(sm[:110])}{"…" if len(sm) > 110 else ""}</p>'
            f'<div class="src">資料日期：{E(it.get("data_date", "") or "—")}｜<a href="{U(it["source_url"])}" target="_blank" rel="noopener">原文連結 ↗</a></div></article>')

def news_li(x):
    return (f'<li><span class="d">{E(x.get("date", "") or "—")}</span><span><a href="{U(x["url"])}" target="_blank" rel="noopener">{E(x["title"])}</a>'
            f'<div class="s">{E(x["source"])}｜{"、".join(E(t) for t in x.get("tags", []))}</div></span></li>')

def press_li(x):
    return (f'<li><span class="d">{E(x["date"])}</span><span><a href="{U(x["url"])}" target="_blank" rel="noopener nofollow">{E(x["title"])}</a>'
            f'<div class="s">{E(x["media"])}</div></span></li>')

def fmt_dt(s):
    if not s: return '尚無'
    try: return datetime.datetime.fromisoformat(s).strftime('%Y-%m-%d %H:%M')
    except Exception: return s

MAIN = [i for i in ITEMS if i['section'] == 'main']
OTHER = [i for i in ITEMS if i['section'] == 'other']

def L(t, u):
    return f'<a href="{U(u)}" target="_blank" rel="noopener">{t} ↗</a>'

# ───────────── 首頁 ─────────────
def build_index():
    feat = [i for i in MAIN if skey(i) != 'closed'][:6]
    r = FEE['rates']
    body = f'''
<section class="blk">
  <div class="stats" aria-label="資料概況">
    <span class="stat"><b>{len(MAIN)}</b>主表項目（基金相關）</span>
    <span class="stat"><b>{len([i for i in MAIN if skey(i) == "open"])}</b>主表開放中</span>
    <span class="stat"><b>{len(OTHER)}</b>其他減碳相關補助</span>
    <span class="stat">官方資料核對日：<b style="font-size:1rem">{CHECKED}</b></span>
  </div>
  <form class="searchbar" action="subsidies.html" method="get" role="search">
    <input type="search" name="q" placeholder="搜尋補助名稱、主辦單位或關鍵字（例：自主減量、貸款、學校）" aria-label="搜尋補助">
    <button class="btn primary" type="submit">搜尋</button>
  </form>
</section>

<section class="blk" id="summary">
  <h2>重點摘要</h2>
  <p class="lead">《氣候變遷因應法》第32、33條設有<b>溫室氣體管理基金</b>：碳費收入等為基金來源，專供溫室氣體減量與氣候變遷調適之用，包括補助與獎勵事業投資減量技術、專案貸款利息補貼、研究補助與公正轉型等。本站整理<b>這筆基金支用的補助與計畫</b>，以及要繳碳費、想減碳的企業需要知道的申請與繳費資訊。</p>
  <div class="keyfacts">
    <div class="kf"><div class="n">NT$ {r["general"]["twd_per_t"]}</div><div class="l">一般費率／公噸CO2e（優惠費率A {r["A"]["twd_per_t"]} 元、B {r["B"]["twd_per_t"]} 元）</div></div>
    <div class="kf"><div class="n">2.5 萬噸</div><div class="l">年排放量達此門檻的電力、燃氣供應業及製造業為碳費徵收對象</div></div>
    <div class="kf"><div class="n">50%</div><div class="l">減量技術及調適補助，受補助金額不得超過全案總經費（政策性考量經核准者除外）</div></div>
  </div>
  <p class="src">來源：{L("環境部公告碳費徵收費率", "https://enews.moenv.gov.tw/moenv-news/zh-tw/News/2756")}、{L("碳費收費辦法", "https://oaout.moenv.gov.tw/law/LawContent.aspx?id=GL007914")}、{L("溫室氣體減量技術及氣候變遷調適補助辦法", "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=O0020144")}；核對日 {CHECKED}。</p>
  <div class="callout warn"><b class="t">費率檢討中：</b>{E(FEE["review_status"]["text"])} {L("官方新聞稿", FEE["review_status"]["url"])}</div>
</section>

<section class="blk">
  <h2>補助總表精選</h2>
  <p>以下為主表中尚未截止的項目；標示「未經核實」者無法由官方文件確認是否由基金支應。完整清單、篩選與搜尋請見<a href="subsidies.html">補助總表</a>。</p>
  <div class="grid">{"".join(card(i) for i in feat)}</div>
  <p><a class="btn primary" href="subsidies.html">看完整補助總表 →</a></p>
</section>

<section class="blk">
  <h2>碳費試算入口</h2>
  <div class="card">
    <p>輸入年排放量、費率級別與減量額度，估算應繳碳費。公式依《碳費收費辦法》第5條：碳費＝收費排放量×徵收費率；收費排放量＝（年排放量－K值）×排放量調整係數。</p>
    <p><a class="btn primary" href="carbon-fee.html#calc">前往碳費說明與試算 →</a></p>
  </div>
</section>

<section class="blk">
  <h2>最新新聞</h2>
  <div class="card"><ul class="news">{"".join(press_li(x) for x in PRESS["items"][:6]) or "<li>目前沒有資料</li>"}</ul>
  <p class="src">媒體新聞標題與連結，著作權屬原媒體；更新時間：{fmt_dt(PRESS.get("updated_at", ""))}｜<a href="press.html">更多新聞</a></p></div>
</section>

<section class="blk">
  <h2>最新官方公告</h2>
  <div class="card"><ul class="news">{"".join(news_li(x) for x in NEWS["items"][:6]) or "<li>目前沒有資料</li>"}</ul>
  <p class="src">資料更新時間：{fmt_dt(NEWS.get("updated_at", ""))}（規則自動抓取，非 AI 改寫）｜<a href="news.html">更多公告</a></p></div>
</section>

<section class="blk">
  <h2>節能、ESCO、能源署補助請看節能補助王</h2>
  <p>本站專注「溫室氣體管理基金」（環境部／氣候變遷署）。節能設備汰換、ESCO 節能服務業廠商與能源署補助，請至姊妹站 <a href="https://web7.subsidyking.tw/" target="_blank" rel="noopener">節能補助王 ↗</a>；跨部會補助總覽請見<a href="https://www.subsidyking.tw/" target="_blank" rel="noopener">補助王 ↗</a>。</p>
</section>

<section class="blk">
  <h2>需要協助申請？</h2>
  <div class="adrow">{AD}
    <div><p>補助申請文件準備、碳費與自主減量計畫的評估，可洽仁禾資訊管理。</p>{CTA}</div></div>
</section>
'''
    ld = [{"@type": "ItemList", "@id": BASE + "#latest", "name": SITE + " 補助精選",
           "itemListElement": [{"@type": "ListItem", "position": n + 1, "name": i["name"], "url": i["source_url"]} for n, i in enumerate(feat)]}]
    desc = '減碳補助王（仁禾資訊管理整理）：整理溫室氣體管理基金（碳費收入）支用的補助、專案貸款與計畫，附碳費說明與簡易試算、官方公告與申請攻略。'
    return page('index.html', '溫室氣體管理基金補助與碳費試算', desc, body, ld,
                lead='溫室氣體管理基金（碳費收入）支用哪些補助與計畫、誰能申請、何時公告與截止，一站查詢。')

# ───────────── 補助總表 ─────────────
def build_subsidies():
    orgs = sorted({i['org'] for i in ITEMS})
    auds = ['企業', '學校', '民間團體', '地方政府', '農漁畜', '未載明']
    rows_html = ''.join(row(i) for i in ITEMS)
    body = f'''
<section class="blk">
  <div class="callout"><b class="t">怎麼讀這張表：</b>「<b>主表</b>」是直接由環境部／氣候變遷署辦理、或依《氣候變遷因應法》由溫室氣體管理基金支用的項目；「<b>其他減碳相關補助</b>」是其他單位辦理的減碳補助，<u>不是</u>本基金項目。每筆都附原文連結與資料日期；「未經核實」＝無法由官方文件確認經費來源。狀態會依今天日期自動換算（截止日已過即顯示已截止）。</div>
  <div class="tabs" role="group" aria-label="分區">
    <button type="button" data-sec="main" aria-pressed="true">主表：基金相關（{len(MAIN)}）</button>
    <button type="button" data-sec="other" aria-pressed="false">其他減碳相關補助（{len(OTHER)}）</button>
    <button type="button" data-sec="all" aria-pressed="false">全部（{len(ITEMS)}）</button>
  </div>
  <div class="filters">
    <div class="fq"><label for="q">關鍵字搜尋</label><input id="q" type="search" placeholder="名稱、主辦單位、摘要…" autocomplete="off"></div>
    <div><label for="f-aud">對象</label><select id="f-aud"><option value="">全部</option>{"".join(f"<option>{a}</option>" for a in auds)}</select></div>
    <div><label for="f-org">主辦單位</label><select id="f-org"><option value="">全部</option>{"".join(f"<option>{E(o)}</option>" for o in orgs)}</select></div>
    <div><label for="f-st">狀態</label><select id="f-st"><option value="">全部</option><option value="open">開放中</option><option value="rolling">常態／依公告</option><option value="full">額滿為止</option><option value="closed">已截止</option></select></div>
    <div class="rb"><button type="button" class="btn" id="reset">清除</button></div>
  </div>
  <p class="count" id="count" aria-live="polite"></p>
  <div class="tbl-wrap cards"><table class="sub">
    <thead><tr><th>補助名稱</th><th>主辦單位</th><th>對象</th><th>狀態／截止</th><th>與基金的關係</th><th>資料日期</th><th>來源</th></tr></thead>
    <tbody>{rows_html}</tbody></table></div>
  <p class="empty" id="empty" hidden>沒有符合條件的項目，請調整篩選條件。</p>
  <p class="src">主表資料取自氣候變遷署官網與全國法規資料庫（官網逐筆核對日 {CHECKED}）及補助王共用資料（各筆標示其最後核實日）。補助王共用資料產生時間：{E(SUBS["meta"]["shared_generated_at"][:10])}。項目的收錄與分類規則見<a href="about.html#rules">關於本站</a>。</p>
</section>
<section class="blk"><h2>需要協助？</h2><div class="adrow">{AD}<div><p>不確定自己適用哪一項、怎麼準備文件？</p>{CTA}</div></div></section>
'''
    desc = '溫室氣體管理基金補助總表：可依對象、主辦單位、狀態篩選與關鍵字搜尋，每筆附官方來源連結與資料日期，未能核實的一律標示。'
    return page('subsidies.html', '補助總表', desc, body, heading='補助總表',
                lead='依對象、主辦單位、狀態篩選與搜尋；每筆附來源連結與資料日期。',
                extra_body=f'<script src="assets/app.js?v={VER}"></script>\n')

# ───────────── 碳費說明與試算 ─────────────
def build_fee():
    r = FEE['rates']
    cfg = {'threshold_t': FEE['threshold_t'], 'offset_cap_domestic': FEE['offset_cap_domestic'], 'offset_cap_foreign': FEE['offset_cap_foreign'],
           'leak_coefficients': FEE['leak_coefficients'], 'rates': {k: {'label': v['label'], 'twd_per_t': v['twd_per_t']} for k, v in r.items()}}
    law_fee = 'https://oaout.moenv.gov.tw/law/LawContent.aspx?id=GL007914'
    law_vol = 'https://oaout.moenv.gov.tw/law/LawContent.aspx?id=GL007915'
    law_cc = 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=O0020098'
    cca_fee = 'https://www.cca.gov.tw/affairs/carbon-fee-fund/2301.html'
    body = f'''
<section class="blk">
  <div class="callout"><b class="t">核對說明：</b>本頁所有費率、門檻、公式與日期，均已於 <b>{CHECKED}</b> 對照官方來源核對，來源連結附在各段末。查不到或無法確認者寫「待官方公告」並標「未經核實」。費率正在檢討中，請以環境部最新公告為準。</div>
</section>

<section class="blk" id="what">
  <h2>1. 碳費是什麼？</h2>
  <p>碳費是對事業經盤查登錄與查驗後的<b>溫室氣體直接排放量</b>與<b>使用電力的間接排放量</b>（換算為二氧化碳當量）所徵收的費用（《碳費收費辦法》第2條）。法律依據是《氣候變遷因應法》第28條。</p>
  <p class="src">來源：{L("碳費收費辦法", law_fee)}、{L("氣候變遷因應法", law_cc)}（核對 {CHECKED}）</p>
</section>

<section class="blk" id="who">
  <h2>2. 誰要繳？</h2>
  <ul class="list">
    <li>具有公告應盤查登錄及查驗溫室氣體排放量的排放源，且<b>全廠（場）直接排放加使用電力間接排放，年排放量合計達 25,000 公噸CO2e 以上</b>的<b>電力、燃氣供應業及製造業</b>（《碳費收費辦法》第3條）。</li>
    <li>環境部 115-11-02 新聞稿指出，首年（繳費年度 115 年）應繳納碳費的工廠共 461 廠，其中 402 廠的自主減量計畫審查通過。</li>
    <li>環境部 115-12-01 新聞稿提到，今年新上路的「擴大盤查事業」（服務業、運輸業、醫療院所、大專校院及中小型製造業）原則為「沒有要收碳費」，僅需盤查登錄。</li>
    <li><b>首次符合資格者，申報繳納會延後</b>，詳見下方「首次納管」說明。</li>
  </ul>
  <p class="src">來源：{L("碳費收費辦法第3條", law_fee)}、{L("環境部 115-11-02 新聞稿", "https://enews.moenv.gov.tw/moenv-news/zh-tw/News/14412")}、{L("環境部 115-12-01 新聞稿", "https://enews.moenv.gov.tw/moenv-news/zh-tw/News/14622")}（核對 {CHECKED}）</p>
</section>

<section class="blk" id="first">
  <h2>首次納管：什麼時候開始繳？怎麼申請優惠費率？</h2>
  <p>如果貴公司<b>今年才首次達到徵收門檻</b>（或才首次被公告納入盤查登錄與查驗），碳費不是當年就開始繳，自主減量計畫的申請期限也和一般事業不同。以下為兩條官方條文的<b>原文</b>（{FEE["first_time"]["checked_on"]} 自環境部主管法規查詢系統核對）：</p>
  <div class="card">
    <h3>《碳費收費辦法》第 3-1 條（首次符合者延後申報繳納）</h3>
    <blockquote class="law">{E(FEE["first_time"]["fee_rule_3_1"])}</blockquote>
    <p><b>白話：</b>首次符合資格的事業，申報繳納義務<b>延後</b>到「應辦理前一年度排放量盤查、登錄及查驗作業的那一年」的<b>次年</b>起，才依第 4 條每年 5 月底前申報繳納。哪一年度算首次符合、是否屬於「首次」（例如是否曾申報過排放量），須依環境部公告與個案認定，本站不替代判斷。</p>
    <h3>《自主減量計畫管理辦法》第 11-1 條（首次納管事業的申請期限）</h3>
    <blockquote class="law">{E(FEE["first_time"]["vol_rule_11_1"])}</blockquote>
    <p><b>白話：</b>首次納管事業，只要在<b>完成盤查、登錄及查驗作業的當年度 10 月 31 日前</b>提出自主減量計畫，並經環境部核定，就和「6 月 30 日前申請」者一樣，適用<b>當年度</b>起的優惠費率（第 11 條第 1 項第 1 款）。一般事業 7 月 1 日以後申請，則是次一年度起適用。</p>
  </div>
  <p class="src">出處：{L("碳費收費辦法第3-1條", FEE["first_time"]["fee_url"])}、{L("自主減量計畫管理辦法第11-1條", FEE["first_time"]["vol_url"])}（官方條文頁；兩辦法頁面均顯示修正日期民國115年9月1日；核對 {FEE["first_time"]["checked_on"]}）。首次納管事業的名單、各事業實際首次繳費年度：<b>待官方公告（未經核實）</b>，本站未查到官方公布的名單。</p>
</section>

<section class="blk" id="how">
  <h2>3. 怎麼算？</h2>
  <div class="card">
    <p><b>碳費 ＝ 收費排放量 × 徵收費率</b></p>
    <p><b>收費排放量 ＝（年排放量 － K 值）× 排放量調整係數</b></p>
    <ul class="list">
      <li>K 值為 25,000 公噸CO2e；屬<b>高碳洩漏風險</b>之事業，K 值為零（第5條）。</li>
      <li>排放量調整係數：非屬經審查認定之高碳洩漏風險者為 1；取得自主減量計畫核定並經認定屬高碳洩漏風險者，第一期 0.2、第二期 0.4、第三期 0.6（第6條）。事業須於繳費當年度 1 月 31 日前申請認定。</li>
      <li>收費排放量取到小數點後第三位（四捨五入）；碳費金額取整數，小數無條件捨去（第5條）。</li>
      <li>可用<b>減量額度</b>扣除收費排放量：國內減量額度上限為收費排放量的 10%（第9條）；國外減量額度須經環境部認可、限非高碳洩漏風險事業使用，上限 5%（第10條）。</li>
    </ul>
    <p class="src">來源：{L("碳費收費辦法第5、6、9、10條", law_fee)}；氣候署{L("碳費專區", cca_fee)}（核對 {CHECKED}）。第二、三期適用的起始時點：待官方公告（未經核實）。</p>
  </div>
</section>

<section class="blk" id="rates">
  <h2>4. 費率</h2>
  <table class="plain">
    <thead><tr><th>級別</th><th>適用條件</th><th>費率（元／公噸CO2e）</th></tr></thead>
    <tbody>
      <tr><td>一般費率</td><td>未取得自主減量計畫優惠，或查核未達指定目標之年度</td><td><b>{r["general"]["twd_per_t"]}</b></td></tr>
      <tr><td>優惠費率A</td><td>自主減量計畫符合「行業別指定削減率」</td><td><b>{r["A"]["twd_per_t"]}</b></td></tr>
      <tr><td>優惠費率B</td><td>自主減量計畫符合「技術標竿指定削減率」</td><td><b>{r["B"]["twd_per_t"]}</b></td></tr>
    </tbody>
  </table>
  <p class="src">來源：{L("環境部公告「碳費徵收費率」（113-10-21 公告，114-01-01 生效）", FEE["rate_source"]["url"])}（核對 {CHECKED}）</p>
  <div class="callout warn"><b class="t">費率可能調整（待官方公告，未經核實）：</b>{E(FEE["review_status"]["text"])}
    {L("115年第2次審議會會議紀錄（PDF）", FEE["review_status"]["minutes_url"])}｜{L("審議情形發布頁（發布日115-11-24）", FEE["review_status"]["status_url"])}｜{L("環境部 115-11-02 新聞稿", FEE["review_status"]["url"])}。本站試算使用現行公告費率。</div>
</section>

<section class="blk" id="discount">
  <h2>5. 優惠費率怎麼申請？條件是什麼？</h2>
  <p>碳費徵收對象因<b>轉換低碳燃料、採行負排放技術、提升能源效率、使用再生能源或製程改善</b>等措施，能有效減少排放並達到環境部指定目標者，可提出<b>自主減量計畫</b>申請核定優惠費率（《氣候變遷因應法》第29條）。</p>
  <ul class="list">
    <li><b>指定目標</b>（以 2030 年＝民國 119 年為目標年）：行業別指定削減率（基準年民國 110 年，適用優惠費率A）—鋼鐵業 25.2%、水泥業 22.3%、其他行業 42%；技術標竿指定削減率（基準年為民國 107–111 年平均，適用優惠費率B）—依排放型式與燃料標竿計算，詳見官方公告附表二（本站不重述細節：待查官方公告）。</li>
    <li><b>適用時點</b>：6 月 30 日前申請自主減量計畫者，申請當年度起適用優惠費率；7 月 1 日以後申請者，申請次年起適用（《自主減量計畫管理辦法》第11條）。</li>
    <li><b>審查</b>：環境部於受理後 3 個月內作成准駁（必要時得延長）；補正日數不計入、總補正日數不得超過 60 日（第6條）。</li>
    <li><b>每年 4 月 30 日前</b>提交前一年度執行進度報告；經查核未達指定目標之年度改以一般費率；計畫廢止者自廢止當年度起改一般費率（第9、14條）。</li>
  </ul>
  <p class="src">來源：{L("自主減量計畫管理辦法", law_vol)}、{L("氣候署碳費專區（指定削減率）", cca_fee)}（核對 {CHECKED}）</p>
</section>

<section class="blk" id="timeline">
  <h2>6. 時程</h2>
  <table class="plain"><tbody>
    <tr><th>113-08-29</th><td>環境部發布《碳費收費辦法》《自主減量計畫管理辦法》並公告「碳費徵收對象溫室氣體減量指定目標」</td></tr>
    <tr><th>113-10-21</th><td>公告碳費徵收費率，114-01-01 生效</td></tr>
    <tr><th>114 年</th><td>試申報、不繳費</td></tr>
    <tr><th>115 年 5 月底前</th><td>依 114 年排放量與適用費率繳費（環境部 115-11-02 新聞稿：首年碳費申報繳納已於 115 年 5 月底完成）</td></tr>
    <tr><th>每年 5 月底前</th><td>依辦法第4條，自費率公告生效次年起，每年 5 月底前繳納前一年度碳費（下次依此推算為 116 年 5 月底前：推算，非官方另行公告）</td></tr>
  </tbody></table>
  <p class="src">來源：{L("氣候署碳費專區", cca_fee)}、{L("碳費收費辦法第4條", law_fee)}、{L("環境部 115-11-02 新聞稿", "https://enews.moenv.gov.tw/moenv-news/zh-tw/News/14412")}（核對 {CHECKED}）</p>
</section>

<section class="blk" id="calc">
  <h2>7. 簡易試算</h2>
  <div class="callout"><b class="t">試算前請先確認：</b>① 是否為徵收對象（電力、燃氣供應業或製造業，且年排放量合計達 25,000 公噸CO2e）；② 行業別（是否屬高碳洩漏風險、適用哪一種優惠費率）；③ 繳費年度（首次納管者申報繳納年度會延後，見<a href="#first">首次納管說明</a>）。</div>
  <div class="callout warn"><b class="t">僅供估算，以環境部公告為準。</b>本工具在你的瀏覽器內計算，不會上傳任何資料；未納入追補繳、增量抵換、電力業扣除、分期等情形。範例數字僅供示範，不代表任何事業的實際資料。</div>
  <form id="c-form" class="calc" novalidate>
    <div>
      <label for="c-e">年排放量（公噸CO2e，直接排放＋使用電力間接排放）</label>
      <input id="c-e" type="number" inputmode="decimal" min="0" step="any" placeholder="例：60000">
      <div class="hint">須經盤查登錄與查驗；未達 25,000 公噸不屬徵收對象。</div>
      <label for="c-leak">高碳洩漏風險認定</label>
      <select id="c-leak"><option value="0">非高碳洩漏風險（係數1，K值25,000）</option><option value="1">高碳洩漏風險・第一期（係數0.2，K值0）</option><option value="2">高碳洩漏風險・第二期（係數0.4，K值0）</option><option value="3">高碳洩漏風險・第三期（係數0.6，K值0）</option></select>
      <label for="c-rate">適用費率</label>
      <select id="c-rate"><option value="general">一般費率 {r["general"]["twd_per_t"]} 元</option><option value="A">優惠費率A {r["A"]["twd_per_t"]} 元</option><option value="B">優惠費率B {r["B"]["twd_per_t"]} 元</option></select>
      <label for="c-off">擬以減量額度扣除的收費排放量（公噸，選填）</label>
      <input id="c-off" type="number" inputmode="decimal" min="0" step="any" placeholder="0">
      <select id="c-offtype" aria-label="減量額度類型" style="margin-top:6px"><option value="domestic">國內減量額度（上限10%）</option><option value="foreign">國外減量額度（上限5%，限非高碳洩漏）</option></select>
      <div class="hint">額度種類與扣除比率依辦法第9、10條；此欄請填「換算後可扣除的排放量」。</div>
      <p><button type="button" class="btn" id="c-demo">代入示範數字</button> <button type="submit" class="btn primary">試算</button></p>
      <p id="c-msg" class="src" role="alert"></p>
    </div>
    <div class="result" id="c-out" aria-live="polite" hidden>
      <div>估算應繳碳費</div><div class="big" id="r-fee">—</div>
      <dl>
        <dt>年排放量</dt><dd id="r-e"></dd>
        <dt>K 值</dt><dd id="r-k"></dd>
        <dt>排放量調整係數</dt><dd id="r-coef"></dd>
        <dt>收費排放量</dt><dd id="r-ce"></dd>
        <dt>減量額度扣除</dt><dd id="r-ded"></dd>
        <dt>扣除後</dt><dd id="r-ce2"></dd>
        <dt>費率</dt><dd id="r-rate"></dd>
      </dl>
      <div class="note" id="r-notes"></div>
      <div class="note">僅供估算，以環境部公告為準。參數核對日：{CHECKED}。</div>
    </div>
  </form>
  <script type="application/json" id="fee-cfg">{safe_json(cfg)}</script>
  <p class="src">計算依據：{L("碳費收費辦法第3、5、6、9、10條", law_fee)}；費率：{L("環境部公告", FEE["rate_source"]["url"])}。</p>
</section>

<section class="blk" id="fund">
  <h2>8. 碳費收入去哪裡？溫室氣體管理基金</h2>
  <p>《氣候變遷因應法》第32條規定，基金來源包括碳費與增量抵換等代金、減量額度帳戶等手續費、排放額度拍賣或配售所得、政府預算撥款、捐贈及其他收入。第33條規定基金<b>專供溫室氣體減量及氣候變遷調適</b>之用，用途共 13 項，其中與企業與學校較有關的包括：</p>
  <ul class="list">
    <li>補助及獎勵事業投資溫室氣體減量技術（第4款）；輔導、補助、獎勵減量工作與研發（第5款）。</li>
    <li>補助地方與中央目的事業主管機關執行減量工作（第2、3款）。</li>
    <li>氣候變遷調適、碳足跡管理、教育宣導、國際事務、協助公正轉型（第8–12款）等。</li>
  </ul>
  <p>氣候署「溫室氣體管理基金支用專區」目前分為<b>補助</b>（溫室氣體減量技術、氣候變遷調適）、<b>專案貸款</b>（信用保證、利息補貼）與<b>公正轉型</b>；基金實際支用情形，中央主管機關每二年提出執行成果檢討報告並公開（第33條）。</p>
  <p class="src">來源：{L("氣候變遷因應法第32、33條", law_cc)}、{L("氣候署溫室氣體管理基金支用專區", "https://www.cca.gov.tw/information-service/govinfo/budgets-and-expenses/ghg-fund/26116.html")}、{L("基金執行成果檢討報告", "https://www.cca.gov.tw/information-service/govinfo/budgets-and-expenses/ggmfipar-review-report/25346.html")}（核對 {CHECKED}）</p>
  <p><a class="btn primary" href="subsidies.html">查看補助總表 →</a></p>
</section>

<section class="blk" id="unverified">
  <h2>待官方公告／未經核實的項目</h2>
  <ul class="list">
    <li>費率是否調整、調整後的日期與金額：<b>待官方公告</b>（未經核實）。</li>
    <li>首次納管事業的名單與各事業實際首次申報繳納年度：<b>待官方公告</b>（未經核實）。</li>
    <li>高碳洩漏風險第二期、第三期排放量調整係數開始適用的時點：<b>待官方公告</b>（未經核實）。</li>
    <li>技術標竿指定削減率（附表二）的計算細節：本站未重述，請見官方公告。</li>
    <li>減量額度的扣除比率換算（辦法第9條）：試算工具請自行填入換算後的可扣除量，以免誤算。</li>
  </ul>
</section>
<section class="blk"><h2>需要協助評估？</h2><div class="adrow">{AD}<div><p>自主減量計畫、碳費試算與補助申請，可洽仁禾資訊管理。</p>{CTA}</div></div></section>
'''
    desc = '碳費白話說明與簡易試算：誰要繳、怎麼算、一般費率300元與優惠費率A 50元、B 100元、自主減量計畫條件；費率與公式皆附環境部、全國法規資料庫出處與核對日期。'
    return page('carbon-fee.html', '碳費說明與簡易試算', desc, body, heading='碳費說明與簡易試算',
                lead='誰要繳、怎麼算、優惠費率的條件，全部附官方出處與核對日期。',
                extra_body=f'<script src="assets/calc.js?v={VER}"></script>\n')

# ───────────── 官方公告 ─────────────
def build_news():
    ps = NEWS.get('per_source', {})
    stat = ''.join(f'<li>{E(v["name"])}：{"正常" if v["ok"] else "<b>抓取失敗，顯示上次資料</b>"}｜最後成功 {fmt_dt(v.get("last_ok_at") or v.get("fetched_at", ""))}'
                   f'｜{L("來源頁", v["url"])}{("｜" + E(v["error"])) if v.get("error") else ""}</li>' for v in ps.values())
    warn = ''
    if ps and not all(v['ok'] for v in ps.values()):
        warn = '<div class="callout warn"><b class="t">提醒：</b>部分來源最近一次抓取失敗，以下保留上次資料，請以官方網站為準。</div>'
    body = f'''
<section class="blk">
  {warn}
  <p>本頁只收<b>官方網站</b>的公告；媒體報導請見<a href="press.html">新聞區</a>。以下公告由程式依<b>規則</b>（解析官方網站列表頁＋關鍵字比對）自動收集，未使用 AI 改寫；標題與連結皆為原文。最後成功更新：<b>{fmt_dt(NEWS.get("updated_at", ""))}</b>。</p>
  <div class="card"><ul class="news">{"".join(news_li(x) for x in NEWS["items"]) or "<li>目前沒有資料</li>"}</ul></div>
</section>
<section class="blk">
  <h2>來源與抓取狀態</h2>
  <ul class="list">{stat}</ul>
  <p class="src">關鍵字：碳費、溫室氣體、氣候變遷、淨零、減碳／減量、盤查、碳足跡、費率、調適、補助／徵件等；排除徵才、招標、抽獎等行政訊息。官網未提供 RSS，故採解析列表頁；官網改版時可能暫時抓不到，屆時保留上次資料。</p>
</section>
'''
    desc = '環境部與氣候變遷署官網公告的碳費、溫室氣體管理基金與補助訊息，由規則自動收集，每則附原文連結。'
    return page('news.html', '官方公告', desc, body, heading='官方公告',
                lead='環境部、氣候變遷署官網公告的碳費、基金與補助相關訊息（媒體報導請見新聞區）。')

# ───────────── 新聞區 ─────────────
def build_press():
    items = PRESS['items']
    ps = PRESS.get('per_source', {})
    topics = [g for g in ['碳費', '溫室氣體管理基金', '自主減量', '減碳／淨零補助', '碳盤查'] if any(g in x['topics'] for x in items)]
    months = sorted({x['date'][:7] for x in items}, reverse=True)
    medias = sorted({x['media'] for x in items})
    lis = ''.join(
        f'<li data-topics="{E(" ".join(x["topics"]))}" data-month="{E(x["date"][:7])}" data-media="{E(x["media"])}" data-text="{E((x["title"] + " " + x["media"] + " " + " ".join(x["keywords"])).lower())}">'
        f'<span class="d">{E(x["date"])}</span><span><a href="{U(x["url"])}" target="_blank" rel="noopener nofollow">{E(x["title"])}</a>'
        f'<div class="s">{E(x["media"])}｜命中：{E("、".join(x["keywords"]))}</div></span></li>' for x in items)
    ok = [v for v in ps.values() if v['ok']]
    warn = ''
    if ps and len(ok) < len(ps):
        warn = f'<div class="callout warn"><b class="t">提醒：</b>{len(ps) - len(ok)} 個來源最近一次抓取失敗，已跳過並保留上次資料；詳見頁底來源狀態。</div>'
    stat = ''.join(f'<tr><td>{E(v["name"])}</td><td>{"正常" if v["ok"] else "<b>失敗</b>"}</td><td>{v.get("kept", 0)}</td><td>{fmt_dt(v.get("last_ok_at", ""))}</td>'
                   f'<td>{E(v["error"]) if v.get("error") else ""}</td></tr>' for v in ps.values())
    body = f'''
<section class="blk">
  {warn}
  <p>彙整<b>媒體報導</b>中與碳費、溫室氣體管理基金、自主減量、減碳／淨零補助相關的新聞標題與連結。官方網站發布的公告請見<a href="news.html">官方公告</a>。</p>
  <p class="src">以規則（各媒體 RSS、Google News RSS 關鍵字搜尋、環境部新聞專區＋標題關鍵字白名單）自動收集，<b>未使用 AI</b>；只顯示標題、來源媒體、日期與連結，點擊後開啟原媒體頁面。保留近 {PRESS.get("keep_days", 90)} 天、最多 150 則。最後成功更新：<b>{fmt_dt(PRESS.get("updated_at", ""))}</b>。</p>
  <div class="filters pf">
    <div class="fq"><label for="pq">關鍵字搜尋</label><input id="pq" type="search" placeholder="標題、媒體…" autocomplete="off"></div>
    <div><label for="p-topic">主題</label><select id="p-topic"><option value="">全部</option>{"".join(f"<option>{E(t)}</option>" for t in topics)}</select></div>
    <div><label for="p-month">月份</label><select id="p-month"><option value="">全部</option>{"".join(f"<option>{m}</option>" for m in months)}</select></div>
    <div><label for="p-media">媒體</label><select id="p-media"><option value="">全部</option>{"".join(f"<option>{E(m)}</option>" for m in medias)}</select></div>
    <div class="rb"><button type="button" class="btn" id="p-reset">清除</button></div>
  </div>
  <p class="count" id="p-count" aria-live="polite"></p>
  <div class="card"><ul class="news" id="p-list">{lis or "<li>目前沒有資料</li>"}</ul></div>
  <p class="empty" id="p-empty" hidden>沒有符合條件的新聞，請調整篩選條件。</p>
  <div class="callout"><b class="t">著作權與立場：</b>新聞標題與連結來自各媒體，著作權屬原媒體；本站僅提供連結，不代表本站立場。</div>
</section>
<section class="blk">
  <h2>來源與抓取狀態</h2>
  <div class="tbl-wrap"><table class="plain"><thead><tr><th>來源</th><th>狀態</th><th>收錄數</th><th>最後成功</th><th>錯誤</th></tr></thead><tbody>{stat}</tbody></table></div>
  <p class="src">過濾規則：標題需含關鍵字白名單（碳費、溫室氣體管理基金、自主減量、減碳補助、淨零補助、碳盤查、碳定價、氣候署等，或「淨零／減碳／溫室氣體」與「補助／貸款／獎勵」同時出現），並排除運動、娛樂、選舉、職訓課程、個股訊息等無關主題；依網址與標題相似度去重。來源失敗時跳過並保留上次資料。</p>
</section>
'''
    desc = '碳費、溫室氣體管理基金、自主減量與減碳補助的媒體新聞標題與連結，由規則自動收集，著作權屬原媒體。'
    return page('press.html', '新聞區', desc, body, heading='新聞區',
                lead='碳費、基金與減碳補助的媒體報導連結（標題＋來源＋日期），點擊開啟原媒體頁面。',
                extra_body=f'<script src="assets/press.js?v={VER}"></script>\n')

# ───────────── 申請攻略與 FAQ ─────────────
LAW_CC = 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=O0020098'
LAW_FEE = 'https://oaout.moenv.gov.tw/law/LawContent.aspx?id=GL007914'
LAW_VOL = 'https://oaout.moenv.gov.tw/law/LawContent.aspx?id=GL007915'
LAW_SUB = 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=O0020144'
CCA_SUB = 'https://www.cca.gov.tw/information-service/govinfo/budgets-and-expenses/ghg-fund/ghg-reduction-subsidy/26118.html'
CCA_LOAN = 'https://www.cca.gov.tw/information-service/govinfo/budgets-and-expenses/ghg-fund/ghg-reduction-loan/26120.html'
FAQ = [
 ('溫室氣體管理基金是什麼？錢從哪裡來？',
  '依《氣候變遷因應法》第32條，中央主管機關（環境部）成立溫室氣體管理基金，來源包括增量抵換與碳洩漏等代金、碳費、減量額度帳戶與排放額度相關手續費、排放額度拍賣或配售所得、政府預算撥款、捐贈及其他收入。',
  [('氣候變遷因應法', LAW_CC)]),
 ('基金可以用在哪些地方？',
  '第33條規定基金專供溫室氣體減量及氣候變遷調適之用，共13項，包括排放源檢查、補助地方與中央目的事業主管機關、補助及獎勵事業投資減量技術、輔導與研發、帳戶與交易行政工作、氣候變遷調適、碳足跡管理、教育宣導、國際事務、協助公正轉型等。',
  [('氣候變遷因應法第33條', LAW_CC)]),
 ('誰要繳碳費？',
  '具有公告應盤查登錄及查驗之排放源，且全廠（場）直接排放加使用電力間接排放的年排放量合計達2.5萬公噸CO2e以上的電力、燃氣供應業及製造業。環境部說明，今年新上路的擴大盤查事業（服務業、運輸業、醫療院所、大專校院及中小型製造業）沒有要收碳費。',
  [('碳費收費辦法第3條', LAW_FEE), ('環境部115-12-01新聞稿', 'https://enews.moenv.gov.tw/moenv-news/zh-tw/News/14622')]),
 ('第一次被納入碳費徵收對象，什麼時候開始繳？優惠費率怎麼申請？',
  '依《碳費收費辦法》第3-1條，事業首次符合徵收對象條件者，碳費申報繳納義務自其應辦理前一年度排放量盤查、登錄及查驗作業年度的次年起，依第4條辦理。依《自主減量計畫管理辦法》第11-1條，首次納管事業於完成盤查、登錄及查驗作業的當年度10月31日前提出自主減量計畫並經核定者，適用申請當年度起的優惠費率。個案是否屬「首次」，請以環境部公告與認定為準。',
  [('碳費收費辦法第3-1條', LAW_FEE), ('自主減量計畫管理辦法第11-1條', LAW_VOL)]),
 ('碳費怎麼算？',
  '碳費＝收費排放量×徵收費率；收費排放量＝（年排放量－K值）×排放量調整係數。K值為2.5萬公噸CO2e，高碳洩漏風險事業為零；非高碳洩漏者係數為1，取得核定並經認定屬高碳洩漏風險者第一期0.2、第二期0.4、第三期0.6。本站碳費說明頁提供簡易試算（僅供估算，以環境部公告為準）。',
  [('碳費收費辦法第5、6條', LAW_FEE)]),
 ('現在的碳費費率是多少？',
  '環境部113年10月21日公告、114年1月1日生效的費率為：一般費率300元、優惠費率A 50元、優惠費率B 100元（每公噸CO2e）。環境部115年11月2日召開費率審議會討論是否調整，尚無共識；費率是否調整：待官方公告。',
  [('環境部公告碳費徵收費率', 'https://enews.moenv.gov.tw/moenv-news/zh-tw/News/2756'), ('環境部115-11-02新聞稿', 'https://enews.moenv.gov.tw/moenv-news/zh-tw/News/14412')]),
 ('怎麼適用優惠費率？',
  '需提出自主減量計畫並經環境部核定，且經查核達年度指定目標。6月30日前申請者，申請當年度起適用；7月1日以後申請者，申請次年起適用。經查核未達指定目標之年度，改以一般費率計算。',
  [('自主減量計畫管理辦法第11、14條', LAW_VOL)]),
 ('碳費什麼時候要繳？',
  '依《碳費收費辦法》第4條，自費率公告生效次年起，每年5月底前，依前一年度1月1日至12月31日的排放量，按公告費率自行計算並繳納，同時向環境部申報。',
  [('碳費收費辦法第4條', LAW_FEE)]),
 ('減量額度可以扣多少碳費？',
  '國內減量額度可扣除的收費排放量上限為10%；國外減量額度須經環境部認可，限非高碳洩漏風險事業使用，上限5%。',
  [('碳費收費辦法第9、10條', LAW_FEE)]),
 ('溫室氣體減量技術及氣候變遷調適補助最多補多少？誰能申請？',
  '受補助金額比率不得超過申請案全案總經費的50%（有政策性考量經核准者除外）。補助對象為事業，以及公私立大專校院、公立研究機構及財團法人學術研究機構；補助項目的計畫及期程由環境部另行公告。補助經費來源為溫室氣體管理基金。',
  [('補助辦法', LAW_SUB), ('氣候署支用專區－補助', CCA_SUB)]),
 ('已經提出自主減量計畫的減量措施，還能再申請補助嗎？',
  '補助辦法第4條列明，碳費徵收對象依第29條辦理自主減量計畫、事業依規定辦理盤查登錄查驗與增量抵換等事項，不予補助；另依《自主減量計畫管理辦法》第17條，由政府補助之減量措施所產生的效益，原則上不得列入「超過指定目標」的減量效益核定。實際情形請洽環境部或顧問確認。',
  [('補助辦法第4條', LAW_SUB), ('自主減量計畫管理辦法第17條', LAW_VOL)]),
 ('專案貸款的條件是什麼？',
  '依氣候署支用專區：貸款額度上限為計畫經費80%、最高5,000萬元；期限5年、本金寬限最長2年；信用保證最高9成；利息補貼年利率1%、最長5年。用途為購置轉換低碳燃料、負排放技術、提升能源效率、使用再生能源、製程改善等設備。金融及保險業、特殊娛樂業不適用。',
  [('氣候署支用專區－專案貸款', CCA_LOAN)]),
 ('這個網站是政府網站嗎？可以代辦嗎？',
  '本站由仁禾資訊管理整理，不是政府機關，內容以官方公告為準。需要申請文件準備或評估協助，可透過頁面下方的聯絡方式洽詢。',
  [('關於本站', 'about.html')]),
]

def build_guide():
    def srcs(s):
        out = []
        for t, u in s:
            ext = '' if u.startswith('about') else ' target="_blank" rel="noopener"'
            out.append(f'<a href="{U(u)}"{ext}>{E(t)}</a>')
        return '、'.join(out)
    faq_html = ''.join(f'<details class="q"><summary>{E(q)}</summary><div class="a"><p>{E(a)}</p><p class="src">出處：{srcs(s)}（核對 {CHECKED}）</p></div></details>' for q, a, s in FAQ)
    ld = [{"@type": "FAQPage", "@id": BASE + "guide.html#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a, s in FAQ]}]
    body = f'''
<section class="blk">
  <div class="callout"><b class="t">說明：</b>本頁流程與文件清單全部整理自氣候署公告與法規原文，各段附出處（核對日 {CHECKED}）；未載明處不補充推測。實際申請以當次公告為準。</div>
  <h2>先判斷你要走哪一條</h2>
  <table class="plain"><tbody>
    <tr><th>我是碳費徵收對象，想降低費率</th><td>→ <a href="#vol">自主減量計畫</a>（申請優惠費率）</td></tr>
    <tr><th>我想申請減量或調適補助（事業、學校、研究機構）</th><td>→ <a href="#sub">減量技術及調適補助</a></td></tr>
    <tr><th>民間團體或學校要辦氣候推廣活動</th><td>→ <a href="#ngo">116年度公開徵求計畫</a></td></tr>
    <tr><th>想貸款購置減碳設備</th><td>→ <a href="#loan">專案貸款</a></td></tr>
  </tbody></table>
</section>

<section class="blk" id="sub">
  <h2>A. 溫室氣體減量技術及氣候變遷調適補助</h2>
  <ol class="steps">
    <li><b>確認公告</b>：補助項目的計畫及期程由環境部公告（補助辦法第3條第2項）。</li>
    <li><b>備妥申請文件</b>：目標、執行方法、執行時程及進度、預期效益、整體經費規劃及補助項目支用範圍，及其他規定應載明事項（第5條）。</li>
    <li><b>聲明事項</b>：五年內無執行政府計畫之重大違約紀錄、無受停權處分、補助項目支用範圍未依其他法令享有租稅優惠獎勵或補助、三年內無欠稅、非銀行拒絕往來戶，公司者淨值須為正（第6條）。</li>
    <li><b>審查</b>：得召開審查會，必要時請說明或實地評核；受理後2個月內審查完竣（必要時得延長）；需補正者總補正日數不得超過1個月（第7、8條）。</li>
    <li><b>核定後</b>：依核定內容執行，變更須報准；提供不實文件、未依用途支用、重複申請等得撤銷並追繳（第10、11條）；補助案件資訊按季公開（第13條）。</li>
  </ol>
  <p>補助比率不得超過全案總經費50%（第9條）。可補助項目包括轉換低碳／無碳燃料或製程、節能或抑低尖峰用電、碳捕捉利用封存、負排放、CBAM因應措施、創新技術研發等（第3條）。</p>
  <p class="src">出處：{L("補助辦法全文", LAW_SUB)}、{L("氣候署支用專區－補助", CCA_SUB)}</p>
</section>

<section class="blk" id="ngo">
  <h2>B. 116年度「補（捐）助民間團體或學校推廣氣候變遷減緩與調適」公開徵求計畫</h2>
  <ol class="steps">
    <li>先至環境部 BAF 系統（補（捐）助民間團體、機關、學校經費管理系統）鍵入基本資料與帳號，認證後登入，年度別填116，選擇計畫類別與主計畫並鍵入擬申請計畫名稱、期間與經費。</li>
    <li>網路申請完成後，於<b>116年2月26日（2027-02-26，以郵戳為準）</b>前以公文函送氣候署。</li>
    <li>附件：申請補助公文、計畫申請表、立案證書或法人登記證書影本（民間團體）、計畫書、公職人員利益衝突迴避法身分關係揭露表。</li>
    <li>每案原則最高50萬元，每個補助對象限申請乙案；未於BAF系統申報、未檢具公文或逾期者視為資格不完整。</li>
  </ol>
  <p class="src">出處：{L("氣候署補助公告 36052", "https://www.cca.gov.tw/information-service/subsidy/36052.html")}</p>
</section>

<section class="blk" id="loan">
  <h2>C. 溫室氣體管理基金專案貸款（信用保證及利息補貼）</h2>
  <ol class="steps">
    <li><b>技術可行性審查</b>（未取得自主減量計畫核定者）；已取得環境部核定之自主減量計畫者，得以既有核定文件替代。</li>
    <li><b>備妥申請文件</b>，向氣候署或其委託之專業機關（構）提出；欠缺者書面通知30日內補正，逾期駁回。</li>
    <li><b>審查小組審核</b>企業資格、申請內容與財務信用徵信結果。</li>
    <li><b>結果通知</b>：通過者由氣候署通知承貸金融機構、申貸企業及信保基金。</li>
    <li><b>辦理貸款</b>：申貸企業應於核定通知次日起6個月內辦理，逾期失效。</li>
  </ol>
  <p>不得申辦的情形包括拒絕往來或退票未清償、本金逾期或利息未繳逾期、負責人或配偶信用卡遭強制停卡等。資金不得移作他用，違反者承貸機構得按貸款利率2倍計息追回。聯繫窗口與完整條件請見官方頁面。</p>
  <p class="src">出處：{L("氣候署支用專區－專案貸款", CCA_LOAN)}、{L("實施要點", "https://oaout.moenv.gov.tw/law/LawContent.aspx?id=GL007974")}</p>
</section>

<section class="blk" id="vol">
  <h2>D. 自主減量計畫（碳費優惠費率）</h2>
  <ol class="steps">
    <li><b>備文件上傳指定資訊平台</b>：核准設立／登記／營運之證明文件影本；基準年及目標年全廠（場）溫室氣體年排放量；自主減量計畫書（事業基本資料、執行期間、計畫邊界、廠區配置與製程流程、排放源與原燃料與外購電力、預估各年排放量與達標評估、減量措施與執行規劃、逐年進度預算與查核點）；其他經指定文件（《自主減量計畫管理辦法》第3條）。</li>
    <li><b>減量措施類型</b>：轉換低碳燃料、提升能源效率、使用再生能源、製程改善、負排放技術（第4條）。</li>
    <li><b>審查</b>：3個月內作成准駁；補正總日數不得超過60日（第6條）。</li>
    <li><b>執行與查核</b>：每年4月30日前提交前一年度執行進度報告；環境部於每年12月底前完成前一年度查核（第9、10條）。</li>
    <li><b>保存文件</b>：申請資料、核定內容、執行成效相關文件須保存6年（第15條）。</li>
  </ol>
  <p class="src">出處：{L("自主減量計畫管理辦法", LAW_VOL)}</p>
</section>

<section class="blk" id="docs">
  <h2>文件清單速查</h2>
  <div class="tbl-wrap"><table class="plain">
    <thead><tr><th>項目</th><th>主要文件</th><th>出處</th></tr></thead>
    <tbody>
      <tr><td>減量技術及調適補助</td><td>申請文件（目標、執行方法、時程進度、預期效益、經費規劃與支用範圍）、第6條聲明</td><td>補助辦法第5、6條</td></tr>
      <tr><td>116年度民間團體／學校公開徵求</td><td>公文、計畫申請表、立案或登記證書影本、計畫書、利益衝突迴避法揭露表</td><td>氣候署公告36052</td></tr>
      <tr><td>116年度研究發展計畫（學校、研究機構）</td><td>依徵求書與附件（構想書、公職人員及關係人身分關係揭露表、審查意見回覆對照表等）；備文須以校印或研究機構印信為憑；受理至2026-12-31</td><td>氣候署公告36018</td></tr>
      <tr><td>專案貸款</td><td>貸款申請文件、技術可行性文件（或自主減量計畫核定文件替代）</td><td>氣候署支用專區－專案貸款</td></tr>
      <tr><td>自主減量計畫</td><td>證明文件影本、基準／目標年排放量、計畫書、其他指定文件</td><td>自主減量計畫管理辦法第3條</td></tr>
    </tbody></table></div>
</section>

<section class="blk" id="faq">
  <h2>常見問題</h2>
  {faq_html}
</section>
<section class="blk"><h2>需要協助準備？</h2><div class="adrow">{AD}<div><p>計畫書撰寫、文件準備與申請評估，可洽仁禾資訊管理。</p>{CTA}</div></div></section>
'''
    desc = '溫室氣體管理基金補助、專案貸款與自主減量計畫的申請流程、文件清單與常見問題，內容皆出自環境部／氣候署公告與法規並附出處。'
    return page('guide.html', '申請攻略與常見問題', desc, body, ld, heading='申請攻略與常見問題',
                lead='流程、文件清單與常見問題，全部出自官方文件並附出處。')

# ───────────── 關於本站 ─────────────
def build_about():
    srcs = ''.join(f'<tr><td><a href="{U(s["url"])}" target="_blank" rel="noopener">{E(s["name"])}</a></td><td>{E(s["org"])}</td><td>{E(s["used_for"])}</td><td>{E(s["checked"])}</td></tr>' for s in SRC['sources'])
    ex = ''.join(f'<li>{E(x["name"])}（{E(x["org"])}）：{E(x["reason"])}</li>' for x in EXCL['excluded'])
    body = f'''
<section class="blk">
  <h2>本站是什麼</h2>
  <p>「{SITE}」由<b>仁禾資訊管理</b>建置與維護，整理環境部、氣候變遷署與全國法規資料庫公開的資訊，聚焦在<b>溫室氣體管理基金</b>（碳費收入）支用的補助與計畫、碳費制度說明與簡易試算。<b>本站不是政府機關</b>，內容以官方公告為準；若與官方不一致，以官方為準。</p>
  <p>節能設備、ESCO 與能源署補助請見<a href="https://web7.subsidyking.tw/" target="_blank" rel="noopener">節能補助王</a>。</p>
</section>
<section class="blk" id="sources">
  <h2>資料來源與核對日期</h2>
  <div class="tbl-wrap"><table class="plain"><thead><tr><th>來源</th><th>單位</th><th>本站用途</th><th>核對日</th></tr></thead><tbody>{srcs}</tbody></table></div>
</section>
<section class="blk" id="freq">
  <h2>更新頻率</h2>
  <ul class="list">
    <li><b>新聞區</b>：由 <code>scripts/fetch_press.py</code> 以規則（各媒體 RSS、Google News RSS 關鍵字搜尋、環境部新聞專區＋標題關鍵字白名單）收集標題與連結，不抓全文；最後成功更新 {fmt_dt(PRESS.get("updated_at", ""))}。來源失敗時跳過並保留上次資料。</li>
    <li><b>官方公告</b>：由 <code>scripts/fetch_news.py</code> 以規則（解析官方網頁列表＋關鍵字）抓取；最後成功更新 {fmt_dt(NEWS.get("updated_at", ""))}。抓不到時保留上次資料並在公告頁標示。</li>
    <li><b>補助總表</b>：由 <code>scripts/build_data.py</code> 合併「氣候署官網逐筆核對」與「補助王共用資料」產生；補助王共用資料產生時間 {E(SUBS["meta"]["shared_generated_at"][:10])}，每筆標示資料日期。</li>
    <li><b>碳費參數</b>：{CHECKED} 對照官方來源核對；費率檢討中，若官方公告調整，將另行更新。</li>
    <li>狀態欄位會依瀏覽當日自動換算（截止日已過顯示「已截止」）。目前為預覽版，尚未設定自動排程。</li>
  </ul>
</section>
<section class="blk" id="rules">
  <h2>收錄與分類規則</h2>
  <ul class="list">
    <li><b>主表</b>：直接由環境部／氣候變遷署辦理，或依《氣候變遷因應法》由溫室氣體管理基金支用的項目。</li>
    <li><b>其他減碳相關補助</b>：其他單位（經濟部、農業部、縣市政府、國科會、原民會等）辦理的減碳補助，與本基金無關或經費來源未核實，單獨分區並標明。</li>
    <li><b>與基金的關係</b>：「基金支應（官方文件載明）」＝辦法、要點或官方頁面明文寫由溫室氣體管理基金支應；「依第33條」＝公告引用第33條但未寫經費科目；「未經核實」＝無法由官方文件確認；「其他單位／其他經費」＝非本基金。</li>
    <li>本站不捏造資料；每筆都有來源連結；查不到的欄位留空或標「待官方公告」。</li>
  </ul>
  <details class="fn"><summary>未收錄的共用資料項目與原因（{len(EXCL["excluded"])} 筆）</summary><ul class="list">{ex}</ul></details>
</section>
<section class="blk" id="disclaimer">
  <h2>免責聲明</h2>
  <p>本站由仁禾資訊管理整理，非政府機關。補助資格、金額、期限與碳費費率以主辦單位及環境部最新公告為準；碳費試算僅供估算，不構成法律、會計或申請結果的保證。使用本站資訊所生之決策，請先向官方核實。</p>
</section>
<section class="blk"><h2>聯絡</h2><div class="adrow">{AD}<div><p>資料有誤或想詢問申請協助，歡迎來信。</p>{CTA}</div></div></section>
'''
    desc = '減碳補助王的資料來源、更新頻率、收錄規則與免責聲明：本站由仁禾資訊管理整理，非政府機關。'
    return page('about.html', '關於本站與資料來源', desc, body, heading='關於本站與資料來源',
                lead='資料從哪裡來、多久更新、怎麼分類，以及免責聲明。')

def build_404():
    body = '<section class="blk"><h2>找不到頁面</h2><p>你要找的頁面不存在或已移動。請回到<a href="/index.html">首頁</a>或使用上方選單。</p></section>'
    s = page('404.html', '找不到頁面', '找不到頁面。', body, heading='找不到頁面')
    # 404 可能從任意路徑載入：資源與連結改絕對路徑
    s = s.replace('href="assets/style.css', 'href="/assets/style.css')
    s = re.sub(r'href="(index|subsidies|carbon-fee|news|press|guide|about)\.html"', r'href="/\1.html"', s)
    return s

# ───────────── 輸出 ─────────────
def write(name, s):
    """先寫 .tmp、驗證完整，再 os.replace；失敗時舊檔保持不動。"""
    path = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(s); fh.flush(); os.fsync(fh.fileno())
        with open(tmp, encoding='utf-8') as fh: back = fh.read()
        if back != s or not back.strip():
            raise IOError(f'{name} 寫入驗證失敗')
        if name.endswith('.html') and not back.rstrip().endswith('</html>'):
            raise IOError(f'{name} 不完整（缺 </html>）')
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp): os.remove(tmp)
        raise

def main():
    # 先把全部頁面在記憶體中產生完（任一頁出錯就不動任何舊檔），再逐檔原子寫入
    built = {name: fn() for name, fn in [('index.html', build_index), ('subsidies.html', build_subsidies), ('carbon-fee.html', build_fee),
                                         ('news.html', build_news), ('press.html', build_press), ('guide.html', build_guide), ('about.html', build_about), ('404.html', build_404)]}
    for name, html_s in built.items():
        write(name, html_s)
    write('CNAME', HOST + '\n')
    if os.path.abspath(OUT) != os.path.abspath(ROOT):
        shutil.copytree(os.path.join(ROOT, 'assets'), os.path.join(OUT, 'assets'), dirs_exist_ok=True)
    pages = ['index.html', 'subsidies.html', 'carbon-fee.html', 'news.html', 'press.html', 'guide.html', 'about.html']
    if PREVIEW:
        write('robots.txt', 'User-agent: *\nDisallow: /\n')
        for f in ('sitemap.xml', 'llms.txt'):
            p = os.path.join(OUT, f)
            if os.path.exists(p): os.remove(p)
    else:
        write('robots.txt', f'User-agent: *\nAllow: /\n\nSitemap: {BASE}sitemap.xml\n')
        urls = ''.join(f'<url><loc>{BASE if p == "index.html" else BASE + p}</loc><lastmod>{BUILD.date().isoformat()}</lastmod></url>' for p in pages)
        write('sitemap.xml', f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
        write('llms.txt', f'# {SITE}\n\n> 整理溫室氣體管理基金（碳費收入）支用的補助與計畫、碳費說明與簡易試算、官方公告與申請攻略。由仁禾資訊管理整理，非政府機關，內容以環境部公告為準。\n\n'
              + ''.join(f'- {t}: {BASE + (h if h != "index.html" else "")}\n' for h, t in NAV)
              + '\n## 資料來源\n'
              + '- 全國法規資料庫：氣候變遷因應法、溫室氣體減量技術及氣候變遷調適補助辦法\n'
              + '- 環境部主管法規：碳費收費辦法、自主減量計畫管理辦法、溫室氣體管理基金專案貸款信用保證及利息補貼實施要點\n'
              + '- 環境部氣候變遷署：碳費專區、溫室氣體管理基金支用專區、補助公告專區\n'
              + '- 環境部新聞專區：碳費徵收費率與費率檢討相關公告\n'
              + '- 新聞區：各媒體公開 RSS 與 Google News RSS 關鍵字搜尋（僅標題與連結）\n'
              + f'- 各來源核對日期詳見 {BASE}about.html\n'
              + '\n## 姊妹站\n'
              + '- [節能補助王](https://web7.subsidyking.tw/)：節能設備、ESCO 與能源署補助\n'
              + '- [補助王](https://www.subsidyking.tw/)\n'
              + f'\n## 維護與聯絡\n- 維護單位：仁禾資訊管理\n- Email：{EMAIL}\n- Line 帳號：tommyliu2009\n- 資料核對日：{CHECKED}\n')
    print(f"建置完成（PREVIEW={PREVIEW}，輸出到 {OUT}）：{len(pages)+1} 頁；補助 {len(ITEMS)} 筆；公告 {len(NEWS['items'])} 則；新聞 {len(PRESS['items'])} 則")

if __name__ == '__main__':
    main()
