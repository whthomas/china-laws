#!/usr/bin/env python3
"""部门规章数据源适配：国家发展改革委“发展改革委令”与商务部“规章”。

列表页、详情页均只访问公开页面；请求间隔 ≥1.5s，带普通浏览器 UA，失败重试。
详情页正文可能是 HTML，也可能是页面内嵌的 OFD/PDF/DOCX 附件；统一交给
rule_text 提取为 Markdown 段落。
"""
import datetime
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

import rule_text

UA = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
}

NDRC_LIST = "https://www.ndrc.gov.cn/xxgk/zcfb/fzggwl/"
MOFCOM_API = "https://www.mofcom.gov.cn/api-gateway/jpaas-publish-server/front/page/build/unit"
MOFCOM_PARAMS = {
    "parseType": "bulidstatic",
    "webId": "8f43c7ad3afc411fb56f281724b73708",
    "tplSetId": "52551ea0e2c14bca8c84792f7aa37ead",
    "pageType": "column",
    "tagId": "规章库列表",
    "editType": "null",
    "pageId": "8f9725e7377f44e3bf04b68cd18d21e5",
}

GAP = 1.5          # 站点限速：相邻请求最小间隔（秒）
RETRIES = 3


class NoTextLayer(RuntimeError):
    """附件存在但无可提取文本层（扫描件/图片版），重试无法解决。"""


_last_request = 0.0


def _throttle():
    global _last_request
    wait = GAP - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)


def get(url, timeout=40):
    """带限速与重试的 GET，返回 (bytes, content_type, final_url)。"""
    global _last_request
    last = None
    for attempt in range(RETRIES):
        _throttle()
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                _last_request = time.monotonic()
                return data, resp.headers.get_content_type(), resp.geturl()
        except Exception as exc:  # noqa: BLE001 - 网络错误统一重试
            _last_request = time.monotonic()
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"请求失败: {url}: {last}")


def get_text(url, timeout=40):
    data, _, _ = get(url, timeout)
    return data.decode("utf-8", "replace")


def get_binary(url, referer=None, timeout=90):
    """下载附件；部分站点会校验 Referer。"""
    headers = dict(UA)
    if referer:
        headers["Referer"] = referer
    last = None
    for attempt in range(RETRIES):
        _throttle()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                _last_request = time.monotonic()
                return data, resp.headers.get_content_type(), resp.geturl()
        except Exception as exc:  # noqa: BLE001
            _last_request = time.monotonic()
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"附件下载失败: {url}: {last}")


# ---------- 元数据清洗 ----------

def _collapse(text):
    return re.sub(r'\s+', ' ', text or '').strip()


GENERIC_NDRC_TITLE = re.compile(
    r'^(?:中华人民共和国)?(?:国家发展计划委员会|国家发展和改革委员会|国家发展改革委)'
    r'(?:\s*(?:和|、)?\s*商务部)?\s*令?$')


def clean_ndrc_title(raw):
    original = _collapse(raw)
    text = re.sub(r'\s*(?:20\d{2}年?\s*)?第?\s*[一二三四五六七八九十百零〇\d]+\s*号令?\s*$', '', original)
    text = re.sub(r'\s*[（(][^（）()]*令[^（）()]*号[^（）()]*[）)]\s*$', '', text)
    text = text.strip()
    # 机关名 + 令号后跟括号标题：取括号里的书名号内容
    m = re.search(r'[（(]\s*《([^》]+)》\s*[）)]\s*$', text)
    if m:
        text = m.group(1)
    # “机关名+令号（法规名）”形式：取括号里的法规名
    m = re.search(r'令[^（）()]*第\s*[一二三四五六七八九十百零〇\d]+\s*号\s*[（(]([^（）()]+)[）)]\s*$', text)
    if m:
        text = m.group(1).strip().strip('《》')
    # 标题以书名号开头、后面只跟机关名/令号时，取书名号内容
    m = re.match(r'^《([^》]+)》(.*)$', text)
    if m and '《' not in m.group(2):
        text = m.group(1)
    text = text.strip()
    # 列表标题只有机关名 + 令号时，保留完整标题（含令号）以便区分不同决定
    if not text or GENERIC_NDRC_TITLE.match(text):
        return original
    return text


def clean_mofcom_title(raw):
    text = _collapse(raw)
    m = re.search(
        r'令\s*(?:[一二三四五六七八九〇○零]{4}年)?\s*(?:20\d{2}年)?\s*'
        r'第?\s*[一二三四五六七八九十百零〇\d]+\s*号\s+(.+)', text)
    if m:
        text = m.group(1).strip()
    if text.startswith('《') and text.endswith('》'):
        text = text[1:-1]
    return text.strip()


_CN_DIGIT = {'〇': 0, '○': 0, '零': 0, '一': 1, '二': 2, '三': 3, '四': 4,
             '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}


def _cn_number(text):
    if not text:
        return None
    if text.isdigit():
        return int(text)
    if all(ch in _CN_DIGIT for ch in text):
        return int(''.join(str(_CN_DIGIT[ch]) for ch in text))
    if '十' in text:
        left, _, right = text.partition('十')
        tens = _CN_DIGIT.get(left, 1) if left else 1
        ones = _CN_DIGIT.get(right, 0) if right else 0
        return tens * 10 + ones
    return _CN_DIGIT.get(text)


_STD_DATE = re.compile(r'(20\d{2}|19\d{2})年(\d{1,2})月(\d{1,2})日')
_CN_DATE = re.compile(r'([一二三四五六七八九〇○零]{4})年([一二三四五六七八九十]{1,3})月([一二三四五六七八九十]{1,3})日')


def dates_in(text):
    """按出现顺序返回文本中的日期（YYYY-MM-DD），支持汉字数字日期。"""
    found = []
    for m in _STD_DATE.finditer(text or ''):
        found.append((m.start(), f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"))
    for m in _CN_DATE.finditer(text or ''):
        year = _cn_number(m.group(1))
        month = _cn_number(m.group(2))
        day = _cn_number(m.group(3))
        if year and month and day:
            found.append((m.start(), f"{year:04d}-{month:02d}-{day:02d}"))
    return [value for _, value in sorted(found)]


def effective_date(text, publish):
    text = text or ''
    for pattern in (r'自\s*(\d{4})年(\d{1,2})月(\d{1,2})日起施行',
                    r'自\s*([一二三四五六七八九〇○零]{4})年([一二三四五六七八九十]{1,3})月([一二三四五六七八九十]{1,3})日起施行'):
        m = re.search(pattern, text)
        if m:
            if m.group(1).isdigit():
                return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
            year, month, day = _cn_number(m.group(1)), _cn_number(m.group(2)), _cn_number(m.group(3))
            if year and month and day:
                return f"{year:04d}-{month:02d}-{day:02d}"
    if re.search(r'(?:并于|自)(?:发布|公布)之日起施行', text):
        return publish
    return ""


def item_date(item):
    raw = item.get('date') or ''
    m = re.match(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})', raw)
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def rule_id(source, url):
    token = urllib.parse.urlparse(url).path.rsplit('/', 1)[-1]
    token = re.sub(r'\.(?:html?|shtml)$', '', token, flags=re.I)
    token = re.sub(r'[^A-Za-z0-9_]', '_', token)
    return f"{source}-{token}"


# ---------- NDRC 发展改革委令 ----------

def ndrc_list_items():
    """抓取“发展改革委令”全部列表页，返回原始条目。"""
    first = get_text(NDRC_LIST)
    m = re.search(r'createPageHTML\((\d+)\s*,', first)
    total_pages = int(m.group(1)) if m else 1
    pages = [first]
    for page in range(1, total_pages):
        pages.append(get_text(urllib.parse.urljoin(NDRC_LIST, f"index_{page}.html")))

    items = []
    for page_html in pages:
        for li in re.findall(r'<li>(.*?)</li>', page_html, re.S):
            m = re.search(r'<a href="(\./\d{6}/[^"]+\.html)"[^>]*title="([^"]+)"', li)
            if not m:
                continue
            title = html.unescape(m.group(2)).strip()
            # 栏目中混有少量新闻稿（“将施行”“近日公布清理结果”“重新修订”），不是委令
            if re.search(r'将施行|近日|重新修订|清理结果（中华人民共和国', title):
                continue
            date = re.search(r'<span>(\d{4}/\d{2}/\d{2})</span>', li)
            url = urllib.parse.urljoin(NDRC_LIST, m.group(1))
            items.append({
                "id": rule_id("ndrc", url),
                "source": "ndrc",
                "title_raw": title,
                "url": url,
                "date": date.group(1) if date else "",
            })
    # 列表页可能因模板重复出现同一链接
    seen, unique = set(), []
    for item in items:
        if item["id"] not in seen:
            seen.add(item["id"])
            unique.append(item)
    return unique


def _collect_attachments(page_html, base_url):
    out = []
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', page_html, re.S | re.I):
        attrs, text = m.group(1), re.sub(r'<[^>]+>', '', m.group(2))
        href = re.search(r'href="([^"]+)"', attrs, re.I)
        if not href:
            continue
        url = urllib.parse.urljoin(base_url, html.unescape(href.group(1)))
        parsed = urllib.parse.urlparse(url)
        name = urllib.parse.unquote(parsed.path.rsplit('/', 1)[-1])
        query = urllib.parse.parse_qs(parsed.query)
        if query.get('fileName'):
            name = query['fileName'][0]
        ext = os.path.splitext(name)[1].lower().lstrip('.')
        if ext not in ('pdf', 'ofd', 'doc', 'docx'):
            if 'PDF' in text.upper():
                ext = 'pdf'
            elif '文字版' in text:
                ext = 'docx'
            else:
                continue
        looks_like_attachment = re.search(r'/[A-Z]?\d{10,}\.(?:pdf|ofd|docx?)$', parsed.path, re.I)
        if not (looks_like_attachment or any(key in url for key in ('cms_files', 'document/download', 'attach'))):
            continue
        out.append({"url": url, "kind": ext})
    seen, unique = set(), []
    for att in out:
        if att["url"] not in seen:
            seen.add(att["url"])
            unique.append(att)
    return unique


def _attachment_stem(att):
    parsed = urllib.parse.urlparse(att['url'])
    name = urllib.parse.unquote(parsed.path.rsplit('/', 1)[-1])
    query = urllib.parse.parse_qs(parsed.query)
    if query.get('fileName'):
        name = query['fileName'][0]
    return re.sub(r'\.(?:pdf|ofd|docx?)$', '', name, flags=re.I)


def _select_attachments(attachments, source):
    """选择正文附件。

    NDRC 的 PDF/OFD 常是同一文件的两种格式，整组只取优先级最高的格式；
    MOFCOM 的“下载文字版/PDF版”同名文件只取一种，但不同文件（如两个
    负面清单）都要保留；MPS 的文字版 docx 与图片版 pdf 是同一规章的两种
    格式且文件名不同，按格式优先级只取一份。
    """
    if not attachments:
        return []
    if source in ('ndrc', 'mps'):
        for kind in ('ofd', 'docx', 'doc', 'pdf'):
            selected = [a for a in attachments if a['kind'] == kind]
            if selected:
                return selected
        return []
    groups, order = {}, []
    for att in attachments:
        key = _attachment_stem(att) or att['url']
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(att)
    selected = []
    for key in order:
        group = groups[key]
        for kind in ('ofd', 'docx', 'doc', 'pdf'):
            match = [a for a in group if a['kind'] == kind]
            if match:
                selected.append(match[0])
                break
    return selected


def _ndrc_complete(blocks):
    text = '\n'.join(blocks)
    articles = len(re.findall(r'第[一二三四五六七八九十百零〇]+条', text))
    chapters = len(re.findall(r'第[一二三四五六七八九十百零〇]+章', text))
    return (articles >= 3 and len(text) >= 600) or (chapters >= 1 and len(text) >= 800)


def parse_ndrc_detail(page_html, item):
    title_raw = ''
    m = re.search(r'<meta name="ArticleTitle" content="([^"]*)"', page_html)
    if m:
        title_raw = html.unescape(m.group(1))
    if not title_raw:
        m = re.search(r'<h2 class="article_title">(.*?)</h2>', page_html, re.S)
        title_raw = re.sub(r'<[^>]+>', '', m.group(1)) if m else item["title_raw"]
    title = clean_ndrc_title(title_raw) or clean_ndrc_title(item["title_raw"])

    article = re.search(r'<div class="article_l[^"]*">(.*?)<div class="article_r">', page_html, re.S)
    section = article.group(1) if article else page_html
    con = re.search(r'<div class="article_con[^"]*">(.*?)</div>\s*<div class="attachment"', section, re.S)
    if not con:
        con = re.search(r'<div class="article_con[^"]*">(.*?)<!--endprint-->', section, re.S)
    notice_blocks = rule_text.html_to_blocks(con.group(1) if con else '')
    notice_text = '\n'.join(notice_blocks)

    generic_with_number = re.search(r'令\s*(?:20\d{2}年?\s*)?第?\s*[一二三四五六七八九十百零〇\d]+\s*号\s*$', title)
    if GENERIC_NDRC_TITLE.match(title) or generic_with_number or '（《' in title or '(《' in title:
        enacted = re.search(
            r'《([^》]{2,})》[^。]{0,100}?(?:已经|业经)[^。]{0,150}?'
            r'(?:审议通过|讨论通过|批准|同意)[^。]{0,100}?(?:现予公布|现予发布|现予以发布)', notice_text)
        if enacted:
            title = enacted.group(1)

    dates = dates_in(notice_text)
    publish = dates[-1] if dates else item_date(item)
    effective = effective_date(notice_text, publish)
    office = "国家发展计划委员会" if '国家发展计划委员会' in (notice_text + title) else "国家发展和改革委员会"

    attachments = _collect_attachments(section, item['url'])
    body = None
    if _ndrc_complete(notice_blocks):
        body = rule_text.body_blocks_markdown(notice_blocks, title)
    elif not attachments and len(notice_text) >= 80:
        # 短小的废止/修改决定：全文就在详情页公告里，没有附件
        body = rule_text.blocks_markdown(notice_blocks, title)

    return {
        "title": title,
        "office": office,
        "publish": publish,
        "effective_date": effective,
        "status": "",
        "url": item["url"],
        "notice_blocks": notice_blocks,
        "body": body,
        "attachments": attachments,
        "download_link_word": "",
        "download_link_pdf": "",
        "download_link_html": "",
    }


# ---------- MOFCOM 商务部规章 ----------

def mofcom_list_items():
    items = []
    page = 1
    while page <= 20:  # 防死循环；当前栏目 152 条，两页取完
        params = dict(MOFCOM_PARAMS)
        params["paramJson"] = json.dumps({
            "pageNo": page, "pageSize": 100, "loadEnabled": True, "search": "{}"
        }, ensure_ascii=False)
        url = MOFCOM_API + '?' + urllib.parse.urlencode(params)
        data, _, _ = get(url)
        payload = json.loads(data.decode('utf-8'))
        table = (payload.get('data') or {}).get('html') or ''
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', table, re.S)
        page_items = []
        for row in rows:
            m = re.search(r'<a[^>]+href="([^"]+)"[^>]*title="([^"]*)"[^>]*class="zc_list_tit"', row)
            if not m:
                continue
            url = m.group(1) if m.group(1).startswith('http') else 'https://www.mofcom.gov.cn' + m.group(1)
            sub = re.search(r'<span class="zc_list_con"[^>]*>(.*?)</span>', row, re.S)
            sub_text = html.unescape(re.sub(r'<[^>]+>', '', sub.group(1))).strip() if sub else ''
            page_items.append({
                "id": rule_id("mofcom", url),
                "source": "mofcom",
                "title_raw": html.unescape(m.group(2)).strip(),
                "url": url,
                "date": '',
                "sub": sub_text,
            })
        if not page_items:
            break
        items.extend(page_items)
        page += 1
    return items


def _mofcom_region(page_html):
    start = page_html.find('<div class="bd rules-bd">')
    if start >= 0:
        end = page_html.find('<div class="rules-ft">', start)
        return page_html[start:end if end >= 0 else len(page_html)]
    start = page_html.find('id="zoom"')
    if start >= 0:
        start = page_html.rfind('<div', 0, start)
        end = page_html.find('<div class="article-tool', start)
        return page_html[start:end if end >= 0 else len(page_html)]
    m = re.search(r'<div class="article_con">(.*?)<!--endprint-->', page_html, re.S)
    return m.group(1) if m else page_html


def _mofcom_office(subtitle, title_raw):
    source = subtitle or title_raw
    m = re.search(r'([\u4e00-\u9fa5、]{2,}?)令', source)
    if m:
        office = m.group(1)
        office = re.sub(r'^.*?日', '', office)
        office = office.strip('（(）) ')
        if office:
            return office
    return "商务部"


def parse_mofcom_detail(page_html, item):
    title_raw = ''
    m = re.search(r'<meta name="ArticleTitle" content="([^"]*)"', page_html)
    if m:
        title_raw = html.unescape(m.group(1))
    if not title_raw:
        m = re.search(r'<div id="artitle"[^>]*>(.*?)</div>', page_html, re.S)
        title_raw = re.sub(r'<[^>]+>', '', m.group(1)) if m else item["title_raw"]
    title = clean_mofcom_title(title_raw) or clean_mofcom_title(item["title_raw"])

    subtitle = ''
    m = re.search(r'<div class="art-tit">.*?<p>(.*?)</p>', page_html, re.S)
    if m:
        subtitle = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip()

    region = _mofcom_region(page_html)
    region = re.sub(r'(?is)<div class="art-tit">.*?</div>', '', region)
    region = re.sub(r'(?is)<div class="art-con-gonggao">.*?</div>', '', region)
    blocks = rule_text.html_to_blocks(region)
    blocks = [b for b in blocks
              if b != title and b != '商务部规章'
              and not (b.startswith('附件') and len(b) < 12)
              and not re.search(r'\.(?:pdf|ofd|docx?)$', b, re.I)
              and not b.startswith('【发布单位】') and not b.startswith('【发布文号】') and not b.startswith('【发文日期】')]

    full_text = '\n'.join(blocks)
    articles = len(re.findall(r'第[一二三四五六七八九十百零〇]+条', full_text))
    chapters = len(re.findall(r'第[一二三四五六七八九十百零〇]+章', full_text))
    complete = len(full_text) >= 800 and (articles >= 3 or chapters >= 1)

    dates = dates_in(subtitle) or dates_in(full_text)
    publish = dates[0] if dates else item.get('date') or item_date(item)
    effective = effective_date(subtitle + '\n' + full_text, publish)
    office = _mofcom_office(subtitle, title_raw)

    notice_blocks = ([subtitle] if subtitle else []) + blocks
    if complete:
        body = rule_text.body_blocks_markdown(notice_blocks, title)
    elif not _collect_attachments(page_html, item['url']) and len(full_text) >= 80:
        body = rule_text.blocks_markdown(notice_blocks, title)
    else:
        body = None

    return {
        "title": title,
        "office": office,
        "publish": publish,
        "effective_date": effective,
        "status": "有效",  # “商务部规章”栏目检索范围为现行有效规章
        "url": item["url"],
        "notice_blocks": notice_blocks,
        "body": body,
        "attachments": _collect_attachments(page_html, item['url']),
        "download_link_word": "",
        "download_link_pdf": "",
        "download_link_html": "",
    }


# ---------- 详情 -> 法规记录 ----------

def _parse_attachment(att, referer, title):
    data, _, _ = get_binary(att["url"], referer=referer)
    kind = att["kind"]
    if kind == 'pdf':
        if not data.startswith(b'%PDF'):
            raise RuntimeError('附件不是 PDF')
        text = rule_text.pdf_markdown(data, title)
    elif kind == 'ofd':
        if not data.startswith(b'PK'):
            raise RuntimeError('附件不是 OFD')
        text = rule_text.ofd_markdown(data, title)
    elif kind == 'docx':
        if not data.startswith(b'PK'):
            raise RuntimeError('附件不是 DOCX')
        text = rule_text.docx_markdown(data, title)
    else:
        raise RuntimeError('不支持 .doc 二进制格式')
    if not text.strip():
        raise NoTextLayer('附件无可提取文本（可能是扫描件/图片版）')
    return text


# ---------- MPS 公安部规章 ----------

MPS_LIST = "https://app.mps.gov.cn/gdnps/zc/list.jsp"
MPS_API = "https://app.mps.gov.cn/gdnps/zc/searchIndex.jsp"
MPS_SUBJECT_DN = "/1/2257048/7387898/8244390/8244395"  # 信息公开 → 规章
MPS_FILE_BASE = "https://app.mps.gov.cn/gdnps/files/c{}/"  # 正文附件（docx/pdf）
MPS_PAGE_SIZE = 15


def mps_api(params):
    """调用公安部信息公开检索接口（JSONP，去回调后即普通 JSON）。"""
    query = dict(params, zhengce="1", ownSubjectDn=MPS_SUBJECT_DN)
    url = MPS_API + "?" + urllib.parse.urlencode(query, safe="/")
    text = get_text(url)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise RuntimeError(f"公安部接口返回非 JSON: {url}")
    return json.loads(text[start:end + 1])


def mps_list_items():
    """抓取公安部“规章”栏目全部条目（栏目检索范围为现行有效规章）。"""
    first = mps_api({"goPage": 1, "pageSize": MPS_PAGE_SIZE})
    total_pages = int(first.get("totalPageNum") or 1)
    rows = list(first.get("resultMap") or [])
    for page in range(2, total_pages + 1):
        data = mps_api({"goPage": page, "pageSize": MPS_PAGE_SIZE})
        rows.extend(data.get("resultMap") or [])

    items, seen = [], set()
    for row in rows:
        remote_id = str(row.get("id") or "").strip()
        if not remote_id or remote_id in seen:
            continue
        seen.add(remote_id)
        title = _collapse(row.get("mc") or row.get("title"))
        if not title:
            continue
        items.append({
            # 详情页均为 content.jsp?id=N，URL token 不唯一，故用 id 构造
            "id": f"mps-{remote_id}",
            "source": "mps",
            "remote_id": remote_id,
            "title_raw": title,
            "url": f"https://app.mps.gov.cn/gdnps/zc/content.jsp?id={remote_id}",
            "date": (row.get("zlrq") or "").replace("-", "/"),
            "sub": _collapse(row.get("fbt")),
            "meta": row,
        })
    return items


def _mps_office(fbt, title):
    """从题注“2026年8月7日公安部令第176号发布”取发文机关，联合规章保留全部机关。"""
    source = fbt or title
    m = re.search(r'([\u4e00-\u9fa5、]{2,}?)令\s*第', source)
    if m:
        office = re.sub(r'^.*?日', '', m.group(1)).strip('（(）) ')
        if office:
            return office
    return "公安部"


def _mps_strip_toc(blocks):
    """去掉正文前置的目录块。

    MPS 的 htmlContent 常把「目 录」连同章节标题列表一并带上，且长标题在
    版式里会折行成独立文本块（如「第三节　犯罪嫌疑人逃匿、死亡案件违法 /
    所得的没收程序」），因此不能按「连续章/节标题」判断目录边界。改为：
    目录后首条条文之前最近的章/节标题即正文起点，折行残片自然被跳过。
    """
    for i, block in enumerate(blocks):
        if re.sub(r'\s+', '', block) != '目录':
            continue
        art = next((k for k in range(i + 1, len(blocks)) if rule_text.ARTICLE.match(blocks[k])), None)
        if art is None:
            return blocks
        start = art
        j = art - 1
        while j > i:
            if rule_text.CHAPTER.match(blocks[j]) or rule_text.SECTION.match(blocks[j]):
                start = j
                break
            j -= 1
        return blocks[:i] + blocks[start:]
    return blocks


def _mps_effective_date(text, publish):
    """MPS 题注/正文的施行日期。

    在公共 effective_date 之外补充公安部文书常见的「自颁布之日起实施」
    「本规定自公布之日起施行」等写法；「自发布之日起施行」仍返回发布日。
    """
    found = effective_date(text, publish)
    if found:
        return found
    if re.search(r'自(?:发布|公布|颁布)之日起(?:施行|实施)', text or ''):
        return publish
    return ""


def _today():
    return datetime.date.today().isoformat()


def _mps_status(record, effective):
    """时效性：上游栏目标记为有效时，再按施行日期区分「尚未生效」。

    「规章」栏目的检索范围为现行有效，但栏目会在施行日前就挂出新规章
    （如 2026-06 公布、2027-01-01 施行的《公安机关人民警察证使用管理规定》），
    这类条目的 yxx 已是「是」，直接用「有效」会早于实际生效日。
    """
    if (record.get("yxx") or "是") != "是":
        return ""
    if effective and effective > _today():
        return "尚未生效"
    return "有效"


def parse_mps_detail(item):
    """公安部规章详情：正文取自检索接口的 htmlContent，题注提供发布/施行日期。"""
    remote_id = item["remote_id"]
    detail = mps_api({"goPage": 1, "pageSize": 20, "id": remote_id})
    record = (detail.get("resultMap") or [{}])[0]
    title = _collapse(record.get("mc") or record.get("title")) or item["title_raw"]
    fbt = _collapse(record.get("fbt") or item.get("sub"))

    blocks = _mps_strip_toc(rule_text.html_to_blocks(record.get("htmlContent") or ""))
    text = "\n".join(blocks)
    publish = (dates_in(fbt) or [""])[0] or item_date(item)
    effective = _mps_effective_date(fbt, publish)
    if not effective:  # 题注未写施行日期的，回正文找“本规定自……起施行”
        effective = _mps_effective_date(text, publish)

    body = None
    if len(text) >= 40:  # 废止/修改决定正文常不足百字，但已在 htmlContent 内
        body = rule_text.body_blocks_markdown(blocks, title)
        # 长篇规章的 htmlContent 直接从「第一章」开始，题注里的令号与修正沿革需补为
        # 首段；短篇废止/修改决定的正文本身已带圆括号题注，不必重复。
        if body and fbt and _collapse(fbt) not in _collapse(body):
            body = fbt + "\n\n" + body

    base = MPS_FILE_BASE.format(remote_id)
    attachments = []
    if record.get("wzb"):
        attachments.append({"url": base + record["wzb"], "kind": "docx"})
    if record.get("tpb"):
        attachments.append({"url": base + record["tpb"], "kind": "pdf"})

    return {
        "title": title,
        "office": _mps_office(fbt, title),
        "publish": publish,
        "effective_date": effective,
        "status": _mps_status(record, effective),
        "url": item["url"],
        "notice_blocks": [fbt] if fbt else [],
        "body": body,
        "attachments": attachments,
        "download_link_word": "",
        "download_link_pdf": "",
        "download_link_html": "",
    }


def fetch_rule(item):
    """抓取一条部门规章，返回可直接写入文档树的字段（含 content）。"""
    if item["source"] == "mps":
        spec = parse_mps_detail(item)
    else:
        page_html = get_text(item["url"])
        if item["source"] == "ndrc":
            spec = parse_ndrc_detail(page_html, item)
        else:
            spec = parse_mofcom_detail(page_html, item)

    body = spec["body"]
    if not body:
        selected = _select_attachments(spec["attachments"], item["source"])
        if not selected:
            raise RuntimeError('详情页无正文，且未找到可解析的附件')
        texts, errors, only_no_text = [], [], True
        for att in selected:
            try:
                text = _parse_attachment(att, item["url"], spec["title"])
                if text.strip():
                    texts.append(text)
            except NoTextLayer as exc:
                errors.append(f"{att['kind']}: {exc}")
            except Exception as exc:  # noqa: BLE001 - 单个附件失败继续尝试其他格式
                only_no_text = False
                errors.append(f"{att['kind']}: {exc}")
        if not texts:
            message = '附件解析失败: ' + '; '.join(errors)
            if only_no_text and errors:
                raise NoTextLayer(message)
            raise RuntimeError(message)
        notice = rule_text.blocks_markdown(spec["notice_blocks"], spec["title"]) if spec["notice_blocks"] else ''
        body = (notice + '\n\n' if notice else '') + '\n\n'.join(texts)

    compact = re.sub(r'\s+', '', body)
    if len(compact) < 300 and re.search(r'\.(?:pdf|ofd|docx?)(?![\w])', body) \
            and not re.search(r'第[一二三四五六七八九十百零〇]+条', body):
        raise NoTextLayer('附件仅有文件链接，正文可能是扫描件/图片版')

    word = next((a['url'] for a in spec["attachments"] if a['kind'] in ('doc', 'docx')), '')
    pdf = next((a['url'] for a in spec["attachments"] if a['kind'] == 'pdf'), '')
    return {
        "title": spec["title"],
        "office": spec["office"],
        "publish": spec["publish"],
        "effective_date": spec["effective_date"],
        "type": "部门规章",
        "status": spec["status"],
        "url": spec["url"],
        "download_link_word": word,
        "download_link_pdf": pdf,
        "download_link_html": "",
        "content": body.strip(),
    }
