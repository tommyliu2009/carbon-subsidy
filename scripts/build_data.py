#!/usr/bin/env python3
"""由補助王共用資料 + 人工核對的官方項目，產出 data/subsidies.json（全站補助總表的唯一資料來源）。

資料流程：
  /workspace/shared-data/subsidies_latest.json  --(關鍵字篩選 + 人工分類規則)-->  候選項目
  data/curated_official.json                    --(逐筆對照官網核對，優先)-->     官方項目
  兩者合併、去重 -> data/subsidies.json、data/excluded.json（被排除的項目與原因）

規則（簡述，細節見下方常數）：
  * 主表（section=main）：直接由環境部／氣候變遷署辦理，或依氣候變遷因應法由溫室氣體管理基金支用的項目。
  * 其他減碳相關補助（section=other）：其他單位辦理的減碳／淨零補助，明確標示非本基金項目。
  * fund 欄位：confirmed＝官方文件明載由溫室氣體管理基金支應；basis＝公告引用第33條但未寫經費科目；
    unverified＝無法從官方文件確認（標「未經核實」）；other＝其他單位或其他基金。
  * 不得捏造：任何欄位只取自來源資料；缺的就留空。
"""
import json, os, re, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.environ.get('SUBSIDY_SHARED', '/workspace/shared-data/subsidies_latest.json')
KW = ['溫室氣體', '碳費', '減碳', '氣候變遷', '淨零', '自主減量', '碳盤查', '碳健檢', '碳足跡', '碳匯', '低碳', '碳封存', '冷卻行動']

# 主表候選：環境部／氣候署 + 這些名稱關鍵字
MAIN_ORGS = ('環境部氣候變遷署', '環境部')
MAIN_NAME_RE = re.compile(r'溫室氣體|氣候變遷|冷卻行動|低碳產品|氣候署')
# 環境部但不屬溫室氣體／氣候的項目，直接排除
NOT_CLIMATE_RE = re.compile(r'資源循環|廢污水|廢棄物|回收|土壤|空氣污染|鍋爐|柴油車|機車|電動大客車|環境教育|毒性|噪音|循環杯|環保集點|低碳永續家園')
# 已被官方逐筆核對項目取代的共用資料列
SUPERSEDED = {'溫室氣體減量技術及氣候變遷調適補助辦法'}
# 共用資料：基金來源已由官方法規原文核對的項目 → (fund, 說明, 核對來源)
FUND_CONFIRMED_BY_LAW = {
    '補助溫室氣體減量管理及氣候變遷調適研究發展計畫作業辦法':
        ('confirmed', '該辦法載明「本辦法所需經費，由溫室氣體管理基金支應」（民國107年發布，依舊法《溫室氣體減量及管理法》訂定；現行是否仍適用、改以哪項辦法受理，請以氣候署公告為準）。'),
    '低碳產品獎勵辦法':
        ('confirmed', '該辦法載明「本辦法所需經費，由溫室氣體管理基金支應」（民國106年發布，依舊法《溫室氣體減量及管理法》訂定；現行是否仍適用，請以環境部公告為準）。'),
}
# 其他減碳相關補助：只收這些（名稱完全比對），並寫明納入理由；其餘一律排除
OTHER_INCLUDE = {
    '中小微企業財務碳健檢服務': '經濟部中小及新創企業署的碳健檢服務，屬企業減碳輔導。',
    '中小型製造業低碳輔導計畫（115年度）': '經濟部產業發展署的中小型製造業低碳輔導。',
    '彰化縣政府輔導工廠低碳及智慧化轉型改善補助': '縣府的工廠低碳轉型補助。',
    '經濟部協助中小企業低碳化智慧化轉型發展與納管工廠及特定工廠基礎設施優化專案貸款要點': '經濟部的低碳轉型專案貸款。',
    '農業機械設備汰舊換新溫室氣體減量獎勵辦法': '農業部辦理，名稱含溫室氣體減量，但屬農業部辦法。',
    '農業節能減碳貸款要點': '農業部的節能減碳貸款。',
    '原住民族經濟永續發展計畫－116-117年度低碳或碳匯示範場域建置計畫': '原民會的低碳／碳匯示範場域計畫。',
    '116年度以人文社會為核心建構淨零社會力計畫': '國科會人社處的淨零相關研究計畫。',
    '臺北市產業發展獎勵補助計畫（SITI）－主題式研發（115年第1次：淨零科技）': '臺北市的淨零科技主題研發補助。',
    '臺南市低碳旅宿補助作業辦法': '臺南市的低碳旅宿補助。',
    '臺北市觀光遊樂業與觀光旅館業及旅館業推動低碳旅遊獎勵辦法': '臺北市的低碳旅遊獎勵。',
    '新北市政府辦理低碳社區改造補助要點': '新北市的低碳社區改造補助（對象以社區為主）。',
}
OTHER_FUND_NOTE = {
    '環境部低碳永續家園專案貸款信用保證實施要點': '要點載明相對保證基金所需資金與「空氣污染防制基金」預算相關，非溫室氣體管理基金。',
}
LOWCARBON_HOME = '環境部低碳永續家園專案貸款信用保證實施要點'
# 這幾筆節能／設備汰換為主、已在節能補助王，不收

def audience_tags(text):
    t = text or ''
    tags = []
    if re.search(r'事業|企業|公司|工廠|製造|中小|廠商|業者|旅宿|旅館|行號', t): tags.append('企業')
    if re.search(r'大專|學校|研究機構|學術|校院|教師', t): tags.append('學校')
    if re.search(r'民間團體|非營利|社區|協會|財團法人|社團|團體', t): tags.append('民間團體')
    if re.search(r'縣市政府|地方政府|直轄市|縣（市）|公所|機關', t): tags.append('地方政府')
    if re.search(r'農民|農|漁|畜', t): tags.append('農漁畜')
    return tags or ['未載明']

def level(org):
    return '中央' if re.search(r'^(環境部|經濟部|農業部|原住民族委員會|國家科學|教育部)', org) else '地方'

SUMMARY_OVERRIDE = {
    '補助溫室氣體減量管理及氣候變遷調適研究發展計畫作業辦法': '法規資料庫收錄之補助辦法（共用資料之摘要僅為條文定義，未整理）。補助對象、金額與受理期間請見法規條文及氣候署補助公告。',
}

def norm_shared(r, section, fund, fund_note, why=''):
    dl = r.get('截止日期', '') or ''
    iso = dl if re.fullmatch(r'\d{4}-\d{2}-\d{2}', dl) else ''
    return {
        'id': 'sk-' + str(abs(hash_str(r['補助名稱']))),
        'name': r['補助名稱'], 'org': r['主辦單位'],
        'audience': audience_tags(r.get('對象', '')), 'audience_text': r.get('對象', ''),
        'status': r.get('狀態', ''), 'deadline': iso, 'deadline_text': ('' if iso else dl),
        'summary': SUMMARY_OVERRIDE.get(r['補助名稱'], r.get('摘要', '')),
        'source_url': r.get('原始連結', ''), 'source_label': '原始公告／法規（經補助王資料核對）',
        'published': r.get('受理開始日', ''),
        'data_date': r.get('最後核實日期') or r.get('最後更新日') or '',
        'section': section, 'fund': fund, 'fund_note': fund_note,
        'kind': '法規' if r.get('來源類型') == '法規資料庫' else '公告', 'origin': 'shared',
        'link_status': r.get('連結狀態', ''), 'why': why,
        'level': level(r['主辦單位']),
    }

def hash_str(s):  # 穩定的簡單雜湊（避免 PYTHONHASHSEED 造成每次 id 不同）
    h = 0
    for ch in s: h = (h * 131 + ord(ch)) % 1000003
    return h

def atomic_write_pair(jobs):
    """先把所有檔案寫成 .tmp 並讀回驗證，全部通過才逐一 os.replace；任何一步失敗都不動舊檔。"""
    tmps = []
    try:
        for path, data, check in jobs:
            tmp = path + '.tmp'; tmps.append(tmp)
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1); fh.flush(); os.fsync(fh.fileno())
            with open(tmp, encoding='utf-8') as fh: back = json.load(fh)
            if not check(back): raise ValueError(f'{path} 驗證失敗：內容不完整')
        for (path, _, _), tmp in zip(jobs, tmps): os.replace(tmp, path)
    except Exception:
        for t in tmps:
            if os.path.exists(t): os.remove(t)
        raise

def main():
    shared = json.load(open(SHARED, encoding='utf-8'))
    rows = shared['data']['rows']
    gen = shared.get('generated_at', '')
    cur = json.load(open(os.path.join(ROOT, 'data/curated_official.json'), encoding='utf-8'))
    out, excluded = [], []
    seen_names = set()
    for it in cur['items']:
        it = dict(it); it['origin'] = 'curated'; it['level'] = '中央'
        out.append(it); seen_names.add(it['name'])
    hits = [r for r in rows if any(k in ' '.join(str(r.get(x, '')) for x in ('補助名稱', '摘要', '對象', '所屬計畫')) for k in KW)]
    for r in hits:
        name, org = r['補助名稱'], r['主辦單位']
        if name in SUPERSEDED:
            excluded.append((name, org, '已由官方網頁逐筆核對的項目取代（見「溫室氣體減量技術及氣候變遷調適補助」）')); continue
        if name == LOWCARBON_HOME:
            out.append(norm_shared(r, 'other', 'other', OTHER_FUND_NOTE[name], '環境部辦理，但經費非溫室氣體管理基金')); continue
        if org in MAIN_ORGS and MAIN_NAME_RE.search(name) and not NOT_CLIMATE_RE.search(name):
            if name in FUND_CONFIRMED_BY_LAW:
                f, n = FUND_CONFIRMED_BY_LAW[name]
            else:
                f, n = 'unverified', '直接由環境部／氣候署辦理，但官方公告未載明經費是否由溫室氣體管理基金支應：未經核實。'
            out.append(norm_shared(r, 'main', f, n)); continue
        if name in OTHER_INCLUDE:
            out.append(norm_shared(r, 'other', 'other', '其他單位辦理，非溫室氣體管理基金項目（經費來源未經核實）。', OTHER_INCLUDE[name])); continue
        if org.startswith('環境部') and NOT_CLIMATE_RE.search(name):
            excluded.append((name, org, '環境部辦理，但屬資源循環／廢棄物／空污等其他基金，與溫室氣體管理基金無關')); continue
        excluded.append((name, org, '非直接與溫室氣體管理基金或企業減碳補助相關（節能設備、電動車、研究計畫、其他領域等），或為重複項目'))
    # 去重（同名）
    uniq, names = [], set()
    for x in out:
        if x['name'] in names: continue
        names.add(x['name']); uniq.append(x)
    order = {'開放中': 0, '依公告': 1, '常態性/依公告': 1, '即將開放': 2, '額滿為止': 3, '已截止': 4}
    uniq.sort(key=lambda x: (0 if x['section'] == 'main' else 1, 0 if x.get('fund') == 'confirmed' else 1, order.get(x['status'], 5), x['deadline'] or '9999', x['name']))
    meta = {'built_from': os.path.basename(SHARED), 'shared_generated_at': gen,
            'curated_verified_on': cur['verified_on'],
            'built_at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
            'count_main': sum(1 for x in uniq if x['section'] == 'main'),
            'count_other': sum(1 for x in uniq if x['section'] == 'other')}
    if not uniq or meta['count_main'] == 0:
        sys.exit('[中止] 產出為空或主表為 0 筆，保留舊資料不覆寫。')
    atomic_write_pair([
        (os.path.join(ROOT, 'data/subsidies.json'), {'meta': meta, 'items': uniq}, lambda d: len(d.get('items', [])) == len(uniq)),
        (os.path.join(ROOT, 'data/excluded.json'), {'meta': meta, 'excluded': [{'name': a, 'org': b, 'reason': c} for a, b, c in excluded]},
         lambda d: len(d.get('excluded', [])) == len(excluded)),
    ])
    print(f"共用資料關鍵字命中 {len(hits)} 筆；收錄 {len(uniq)} 筆（主表 {meta['count_main']}、其他 {meta['count_other']}）；排除 {len(excluded)} 筆")

if __name__ == '__main__':
    main()
