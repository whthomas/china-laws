#!/usr/bin/env python3
"""部门规章正文提取工具：HTML、OFD、PDF、DOCX 统一转 Markdown 段落。

只依赖标准库。OFD 是 ZIP + XML（TextObject/TextCode 直接存 Unicode 文本）；
PDF 解析实现覆盖本项目源站常见的 Acrobat 导出文件（FlateDecode、对象流、
Type0/Identity-H 字体、ToUnicode CMap、Tj/TJ 文本操作符）。
"""
import html
import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

# ---------- HTML ----------

def html_to_blocks(text):
    """把 HTML 片段转成按块拆分的纯文本行（标题/段落各成一行）。"""
    text = re.sub(r'(?is)<(script|style)[^>]*>.*?</\1>', '', text)
    text = re.sub(r'(?i)<br\s*/?>', '\n', text)
    text = re.sub(r'(?i)</(p|div|h[1-6]|li|tr|table|section|article)>', '\n', text)
    text = re.sub(r'(?i)<(p|div|h[1-6]|li|tr|table|section|article)[^>]*>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = html.unescape(text).replace('\u00a0', ' ')
    out = []
    for line in text.splitlines():
        line = re.sub(r'[ \t\r\f\v]+', ' ', line).strip()
        if line:
            out.append(line)
    return out


# ---------- DOCX ----------

W_NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
ZERO_WIDTH = dict.fromkeys(map(ord, '\u200b\u200c\u200d\ufeff\u2060'))


def _para_text(el):
    parts = []
    for node in el.iter():
        tag = node.tag.split('}')[-1]
        if tag == 't' and node.text:
            parts.append(node.text)
        elif tag == 'tab':
            parts.append('\t')
        elif tag in ('br', 'cr'):
            parts.append('\n')
    return ''.join(parts).translate(ZERO_WIDTH)


def docx_blocks(data):
    """提取 docx 正文段落与表格行（表格行用 " | " 连接单元格）。"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read('word/document.xml'))
    body = root.find('w:body', W_NS)
    out = []
    if body is None:
        return out
    for child in body:
        tag = child.tag.split('}')[-1]
        if tag == 'p':
            t = _para_text(child).strip()
            if t:
                out.append(t)
        elif tag == 'tbl':
            for row in child.findall('.//w:tr', W_NS):
                cells = [_para_text(tc).strip() for tc in row.findall('.//w:tc', W_NS)]
                if any(cells):
                    out.append(' | '.join(cells))
    return out


# ---------- OFD ----------

OFD_NS = '{http://www.ofdspec.org/2016}'


def _ofd_page_lines(page):
    """同一基线上的 TextObject 按 x 排序拼接；页面内按 y 升序（OFD 的 y 从上往下）。"""
    lines = []
    for y, x, text in page:
        for line in lines:
            if abs(line[0] - y) <= 1.2:
                line[1].append((x, text))
                break
        else:
            lines.append([y, [(x, text)]])
    out = []
    for _, parts in sorted(lines, key=lambda item: item[0]):
        parts.sort()
        out.append(''.join(text for _, text in parts))
    return out


def ofd_pages(data):
    """返回 OFD 每页的文本行。"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read('OFD.xml'))
        docroot = None
        for el in root.iter():
            if el.tag.endswith('DocRoot') and (el.text or '').strip():
                docroot = el.text.strip()
                break
        if not docroot:
            docroot = 'Doc_0/Document.xml'
        doc = ET.fromstring(z.read(docroot))
        base = docroot.rsplit('/', 1)[0]
        pages = []
        for page in doc.iter():
            if not (page.tag.endswith('Page') and page.get('BaseLoc')):
                continue
            node = ET.fromstring(z.read(base + '/' + page.get('BaseLoc')))
            items = []
            for obj in node.iter(f'{OFD_NS}TextObject'):
                boundary = obj.get('Boundary', '0 0 0 0').split()
                try:
                    x, y = float(boundary[0]), float(boundary[1])
                except (ValueError, IndexError):
                    x = y = 0.0
                text = ''.join(tc.text or '' for tc in obj.iter(f'{OFD_NS}TextCode'))
                if text.strip():
                    items.append((y, x, text))
            pages.append(_ofd_page_lines(items))
        return pages


# ---------- PDF ----------

class PDF:
    """极简 PDF 对象/流读取器。"""

    def __init__(self, data):
        self.data = data
        self.objs = {}
        self._scan()

    def _scan(self):
        data = self.data
        for m in re.finditer(rb'(?<![0-9])(\d+)\s+(\d+)\s+obj\b', data):
            num, start = int(m.group(1)), m.end()
            end = data.find(b'endobj', start)
            if end >= 0:
                self.objs[num] = data[start:end]
        # 展开对象流（PDF 1.5+），字体/ToUnicode 常放在这里
        for body in list(self.objs.values()):
            if b'/ObjStm' not in body:
                continue
            raw = self.stream_of(body)
            if raw is None:
                continue
            mn = re.search(rb'/N\s+(\d+)', body)
            mf = re.search(rb'/First\s+(\d+)', body)
            if not mn or not mf:
                continue
            first = int(mf.group(1))
            offsets = [int(x) for x in raw[:first].split()]
            pairs = list(zip(offsets[0::2], offsets[1::2]))
            for i, (onum, off) in enumerate(pairs):
                start = first + off
                end = first + pairs[i + 1][1] if i + 1 < len(pairs) else len(raw)
                self.objs.setdefault(onum, raw[start:end])

    def stream_of(self, body):
        m = re.search(rb'stream\r?\n', body)
        if not m:
            return None
        start, end = m.end(), body.find(b'endstream', m.end())
        if end < 0:
            return None
        raw = body[start:end]
        if raw.endswith(b'\r\n'):
            raw = raw[:-2]
        elif raw.endswith((b'\n', b'\r')):
            raw = raw[:-1]
        length = re.search(rb'/Length\s+(\d+)', body[:m.start()])
        if length and int(length.group(1)) <= len(raw):
            raw = raw[:int(length.group(1))]
        filters = re.findall(rb'/(\w+)', (re.search(rb'/Filter\s*(\[[^\]]*\]|/\w+)', body[:m.start()]) or [b'', b''])[1])
        for name in filters:
            if name not in (b'FlateDecode', b'Fl'):
                return None
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                return None
        return raw

    def ref(self, body, key):
        m = re.search(rb'/' + key + rb'\s+(\d+)\s+\d+\s+R', body)
        return int(m.group(1)) if m else None


def _parse_cmap(data):
    cmap = {}
    text = data.decode('latin1')
    for block in re.findall(r'beginbfchar(.*?)endbfchar', text, re.S):
        for src, dst in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', block):
            cmap[int(src, 16)] = bytes.fromhex(dst).decode('utf-16-be', 'ignore')
    for block in re.findall(r'beginbfrange(.*?)endbfrange', text, re.S):
        for lo, hi, dst in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', block):
            lo, hi, base = int(lo, 16), int(hi, 16), int(dst, 16)
            for code in range(lo, hi + 1):
                cmap[code] = chr(base + code - lo)
        for lo, hi, arr in re.findall(r'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]', block, re.S):
            for code, dst in zip(range(int(lo, 16), int(hi, 16) + 1),
                                 re.findall(r'<([0-9A-Fa-f]+)>', arr)):
                cmap[code] = bytes.fromhex(dst).decode('utf-16-be', 'ignore')
    return cmap


class _Font:
    def __init__(self, pdf, ref):
        body = pdf.objs.get(ref, b'')
        self.two_byte = b'/Type0' in body.replace(b' ', b'')
        self.cmap = {}
        to_unicode = pdf.ref(body, b'ToUnicode')
        if to_unicode and to_unicode in pdf.objs:
            raw = pdf.stream_of(pdf.objs[to_unicode])
            if raw:
                self.cmap = _parse_cmap(raw)

    def decode(self, data):
        out = []
        if self.two_byte:
            for i in range(0, len(data) - 1, 2):
                out.append(self.cmap.get((data[i] << 8) | data[i + 1], ''))
        else:
            for byte in data:
                out.append(self.cmap.get(byte, bytes([byte]).decode('cp1252', 'ignore')))
        return ''.join(out)


TOKEN_RE = re.compile(
    rb'''(?P<ws>\s+)|(?P<comment>%[^\r\n]*)|(?P<num>[+-]?(?:\d+\.\d*|\.\d+|\d+))'''
    rb'''|(?P<name>/[^\s/<>\[\](){}%]+)|(?P<str>\((?:[^()\\]|\\.|\([^)]*\))*\))'''
    rb'''|(?P<hex><[0-9A-Fa-f\s]*>)|(?P<arr>[\[\]])|(?P<dict><<|>>)'''
    rb'''|(?P<op>[A-Za-z'"*][A-Za-z0-9'"*]*)''', re.X | re.S)


def _tokens(data):
    pos = 0
    while pos < len(data):
        m = TOKEN_RE.match(data, pos)
        if not m:
            pos += 1
            continue
        pos = m.end()
        if m.lastgroup not in ('ws', 'comment'):
            yield m.lastgroup, m.group(m.lastgroup)


def _unescape(data):
    data = data[1:-1]
    out = bytearray()
    i = 0
    escapes = {110: 10, 114: 13, 116: 9, 98: 8, 102: 12, 40: 40, 41: 41, 92: 92}
    while i < len(data):
        ch = data[i]
        if ch == 92 and i + 1 < len(data):
            nxt = data[i + 1]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
            elif 48 <= nxt <= 55:
                j = i + 1
                digits = b''
                while j < len(data) and j < i + 4 and 48 <= data[j] <= 55:
                    digits += bytes([data[j]])
                    j += 1
                out.append(int(digits, 8))
                i = j
            elif nxt in (10, 13):
                i += 2
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return bytes(out)


def _page_fonts(pdf, page):
    body = pdf.objs.get(page, b'')
    resources = body
    ref = pdf.ref(body, b'Resources')
    if ref and ref in pdf.objs:
        resources = pdf.objs[ref]
    m = re.search(rb'/Font\s*<<(.*?)>>', resources, re.S)
    if not m:
        ref = pdf.ref(resources, b'Font')
        if ref and ref in pdf.objs:
            font_dict = pdf.objs[ref]
            m = re.search(rb'<<(.*?)>>', font_dict, re.S)
            if m:
                resources = font_dict
    fonts = {}
    if m:
        for name, ref in re.findall(rb'/([^\s/<>\[\]]+)\s+(\d+)\s+\d+\s+R', m.group(1)):
            fonts[name.decode('latin1')] = _Font(pdf, int(ref))
    return fonts


def _page_content(pdf, page):
    body = pdf.objs.get(page, b'')
    contents = pdf.ref(body, b'Contents')
    if contents is not None and contents in pdf.objs:
        return pdf.stream_of(pdf.objs[contents]) or b''
    m = re.search(rb'/Contents\s*\[(.*?)\]', body, re.S)
    if not m:
        return b''
    return b'\n'.join(pdf.stream_of(pdf.objs[int(ref)]) or b''
                      for ref in re.findall(rb'(\d+)\s+\d+\s+R', m.group(1)))


def _pdf_pages(pdf):
    catalog = [n for n, b in pdf.objs.items() if b'/Type/Catalog' in b.replace(b' ', b'')]
    if not catalog:
        return []
    root = pdf.ref(pdf.objs[catalog[0]], b'Pages')
    pages, seen = [], set()

    def walk(num):
        if num in seen or num not in pdf.objs:
            return
        seen.add(num)
        body = pdf.objs[num]
        if re.search(rb'/Type\s*/Pages', body):
            kids = re.search(rb'/Kids\s*\[(.*?)\]', body, re.S)
            if kids:
                for kid in re.findall(rb'(\d+)\s+\d+\s+R', kids.group(1)):
                    walk(int(kid))
        else:
            pages.append(num)

    walk(root)
    return pages


def _pdf_page_lines(pdf, page):
    fonts = _page_fonts(pdf, page)
    data = _page_content(pdf, page)
    font = None
    leading = 0.0
    tx = ty = lx = ly = 0.0
    fragments = []
    operands = []
    stack = []

    def add(value):
        if font is None:
            return
        if isinstance(value, list):
            text = ''.join(font.decode(x) if isinstance(x, bytes) else '' for x in value)
        else:
            text = font.decode(value)
        if text.strip():
            fragments.append((ty, tx, text))

    for kind, value in _tokens(data):
        if kind == 'op':
            op = value.decode('latin1')
            if op == 'BT':
                tx = ty = lx = ly = 0.0
            elif op == 'Tf' and len(operands) >= 2:
                font = fonts.get(operands[-2].decode('latin1').lstrip('/'))
            elif op == 'TL' and operands:
                leading = float(operands[-1])
            elif op == 'Tm' and len(operands) >= 6:
                lx = tx = float(operands[-2])
                ly = ty = float(operands[-1])
            elif op == 'Td' and len(operands) >= 2:
                lx += float(operands[-2])
                ly += float(operands[-1])
                tx, ty = lx, ly
            elif op == 'TD' and len(operands) >= 2:
                leading = -float(operands[-1])
                lx += float(operands[-2])
                ly += float(operands[-1])
                tx, ty = lx, ly
            elif op == 'T*':
                ly -= leading
                tx, ty = lx, ly
            elif op == "'" and operands:
                ly -= leading
                tx, ty = lx, ly
                add(operands[-1])
            elif op == '"' and len(operands) >= 3:
                ly -= leading
                tx, ty = lx, ly
                add(operands[-1])
            elif op in ('Tj', 'TJ') and operands:
                add(operands[-1])
            operands = []
        elif kind == 'arr':
            if value == b'[':
                stack.append([])
            elif stack:
                arr = stack.pop()
                (stack[-1] if stack else operands).append(arr)
        elif kind == 'num':
            (stack[-1] if stack else operands).append(float(value))
        elif kind == 'str':
            (stack[-1] if stack else operands).append(_unescape(value))
        elif kind == 'hex':
            raw = re.sub(rb'\s', b'', value[1:-1])
            if len(raw) % 2:
                raw += b'0'
            try:
                raw = bytes.fromhex(raw.decode())
            except ValueError:
                raw = b''
            (stack[-1] if stack else operands).append(raw)
        elif kind == 'name':
            operands.append(value)

    fragments.sort(key=lambda item: (-round(item[0], 1), item[1]))
    lines, current = [], []
    for y, x, text in fragments:
        if current and abs(y - current[0][0]) > 0.6:
            lines.append(current)
            current = []
        current.append((y, x, text))
    if current:
        lines.append(current)
    return [''.join(text for _, _, text in line) for line in lines]


def pdf_pages(data):
    pdf = PDF(data)
    return [_pdf_page_lines(pdf, page) for page in _pdf_pages(pdf)]


# ---------- 文本行 -> Markdown ----------

CHAPTER = re.compile(r'^第[一二三四五六七八九十百零〇]+章')
SECTION = re.compile(r'^第[一二三四五六七八九十百零〇]+节')
ARTICLE = re.compile(r'^第[一二三四五六七八九十百零〇]+条')
PAREN_ITEM = re.compile(r'^（[一二三四五六七八九十百]+）')
CN_ITEM = re.compile(r'^[一二三四五六七八九十百]+、')
NUM_ITEM = re.compile(r'^\d+[.、]')


def lines_to_markdown(pages, title=''):
    """把按阅读顺序排列的文本行拼成 Markdown。

    段落以“第X条/第X章/第X节/（一）/一、”为界；跨行的正文直接拼接。
    这样不依赖 PDF/OFD 的缩进信息，也能把同一段被拆成多行的文字合回去。
    """
    paragraphs = []
    buf = ''

    def flush():
        nonlocal buf
        if buf.strip():
            paragraphs.append(buf.strip())
        buf = ''

    pending_title = title.replace(' ', '') if title else ''
    at_start = True
    for lines in pages:
        for raw in lines:
            text = raw.strip()
            if not text:
                continue
            if re.fullmatch(r'[-—–]?\s*\d{1,3}\s*[-—–]?', text):
                continue
            normalized = text.replace(' ', '')
            if pending_title and at_start:
                head = pending_title[:8]
                idx = normalized.find(head) if len(head) >= 4 else -1
                if idx >= 0 and pending_title.startswith(normalized[idx:]):
                    pending_title = pending_title[len(normalized) - idx:]
                    continue
                at_start = False
            if title and normalized == title.replace(' ', ''):
                continue
            if CHAPTER.match(text) or SECTION.match(text):
                flush()
                paragraphs.append('HEAD:' + text)
            elif ARTICLE.match(text) or PAREN_ITEM.match(text) or CN_ITEM.match(text) or NUM_ITEM.match(text):
                flush()
                buf = text
            else:
                if buf and re.search(r'[A-Za-z0-9]$', buf) and re.match(r'[A-Za-z0-9]', text):
                    buf += ' '
                buf += text
    flush()

    pieces = []
    for para in paragraphs:
        if para.startswith('HEAD:'):
            pieces.append(para[5:])
            continue
        for part in re.split(r'(?<=。)(?=第[一二三四五六七八九十百零〇]+(?:条|章|节))', para):
            pieces.extend(x for x in re.split(r'(?<=[。；])(?=（[一二三四五六七八九十百]+）)', part) if x)

    markdown = []
    for para in pieces:
        if CHAPTER.match(para):
            m = re.match(r'^(第[一二三四五六七八九十百零〇]+章)\s*(.*)$', para)
            markdown.append('## ' + m.group(1) + (('　' + m.group(2)) if m.group(2) else ''))
        elif SECTION.match(para):
            m = re.match(r'^(第[一二三四五六七八九十百零〇]+节)\s*(.*)$', para)
            markdown.append('### ' + m.group(1) + (('　' + m.group(2)) if m.group(2) else ''))
        elif ARTICLE.match(para):
            m = re.match(r'^(第[一二三四五六七八九十百零〇]+条)\s*(.*)$', para)
            markdown.append(m.group(1) + '　' + m.group(2) if m.group(2) else m.group(1))
        else:
            markdown.append(para)
    return '\n\n'.join(markdown)


def blocks_markdown(blocks, title=''):
    return '\n\n'.join(b for b in blocks if b and (not title or b != title))


def body_blocks_markdown(blocks, title=''):
    """公告头与正文分开排版：正文从第一个章/节/条开始走段落规则。"""
    split = next((i for i, b in enumerate(blocks)
                  if CHAPTER.match(b) or SECTION.match(b) or ARTICLE.match(b)), None)
    if split is None:
        return blocks_markdown(blocks, title)
    head = blocks_markdown(blocks[:split], title)
    body = lines_to_markdown([blocks[split:]], title)
    return '\n\n'.join(x for x in (head, body) if x)


def html_markdown(html_text, title=''):
    return lines_to_markdown([html_to_blocks(html_text)], title)


def ofd_markdown(data, title=''):
    return lines_to_markdown(ofd_pages(data), title)


def pdf_markdown(data, title=''):
    return lines_to_markdown(pdf_pages(data), title)


def docx_markdown(data, title=''):
    return lines_to_markdown([docx_blocks(data)], title)
