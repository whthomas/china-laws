#!/usr/bin/env python3
"""只读抽取部门规章中的废止条款，生成拟标记清单（不修改任何数据）。

扫描 markdown/部门规章/*.md 的正文与附则，识别「《X》（…令 YYYY 年第 N 号）同时废止」
及其变体（同时废止 / 予以废止 / 自行废止 / 自…起废止 / 废止《…》等），按目标拆行，
输出表格与未匹配清单到仓库根目录的 repeal_candidates.md。

废止标记分两步：本脚本出清单 → 人工过目，把成立的条目保留到 script/approved_repeals.json
（--json PATH 可导出同格式草稿）→ apply_repeals.py --apply 落盘。
再次运行时按清单对照，已匹配行分别标为〔已标〕〔已批准待落盘〕〔新候选〕〔已排除〕。

本脚本只读 markdown 文档树，绝不写回任何 md 文件；--out 可改输出路径。

用法:
    python3 script/find_repeals.py [--out PATH] [--json PATH]
"""
import argparse
import datetime
import json
import os
import re
import sys

import md_tree

DEPT_DIR = os.path.join(md_tree.MD_ROOT, "部门规章")
DEFAULT_OUT = os.path.join(md_tree.ROOT, "repeal_candidates.md")
APPROVED = os.path.join(md_tree.ROOT, "script", "approved_repeals.json")

YEAR = r"\d{4}"
DATE = rf"({YEAR})\s*年\s*(\d{{1,2}})\s*月\s*(\d{{1,2}})\s*日"

# 库内文件与引用括号里的令号。按命中位置取最早的一条，避免把正文里的旧令号
# 当成文件自身令号；同一位置优先带年份的写法。
ORDER_PATTERNS = [
    re.compile(r"令\s*[\[〔【(（]\s*(" + YEAR + r")\s*[\]〕】)）]\s*第?\s*(\d+)\s*号"),
    re.compile(r"(" + YEAR + r")\s*年[^。]{0,60}?令\s*[\[〔【(（]?\s*第?\s*(\d+)\s*号"),
    re.compile(r"令\s*(" + YEAR + r")\s*年\s*第\s*(\d+)\s*号"),
    re.compile(r"(" + YEAR + r")\s*年\s*第\s*(\d+)\s*号令"),
    re.compile(r"令\s*(" + YEAR + r")\s*第\s*(\d+)\s*号"),
    re.compile(r"(" + YEAR + r")\s*第\s*(\d+)\s*号令"),
    re.compile(r"令\s*第\s*(\d+)\s*号"),
    re.compile(r"第\s*(\d+)\s*号令"),
]

# 发文机关归一化：用于剔除「同号不同机关」的令号碰撞。
ISSUER_PATTERNS = [
    (re.compile(r"国家发展和改革委员会|国家发展改革委|国家发展计划委员会|国家计委|发改委"),
     "ndrc"),
    (re.compile(r"国家经济贸易委员会|国家经贸委"), "setc"),
    (re.compile(r"对外贸易经济合作部|对外经济贸易部|外经贸部"), "mofcom_old"),
    (re.compile(r"商务部"), "mofcom"),
    (re.compile(r"财政部"), "mof"),
    (re.compile(r"海关总署"), "customs"),
    (re.compile(r"国家电力监管委员会|电监会"), "sebc"),
    (re.compile(r"电力工业部"), "mep"),
    (re.compile(r"煤炭工业部"), "mci"),
    (re.compile(r"公安部"), "mps"),
    (re.compile(r"国家工商行政管理总局|工商总局"), "saic"),
    (re.compile(r"国家质量监督检验检疫总局|质检总局"), "aqsiq"),
    (re.compile(r"国家税务总局|税务总局"), "tax"),
    (re.compile(r"国家粮食局"), "grain"),
    (re.compile(r"水利部"), "mwr"),
    (re.compile(r"科学技术部|科技部"), "most"),
    (re.compile(r"农业部"), "moa"),
    (re.compile(r"卫生部"), "moh"),
    (re.compile(r"建设部"), "moc"),
    (re.compile(r"信息产业部"), "mii"),
    (re.compile(r"铁道部"), "mor"),
    (re.compile(r"交通部"), "mot"),
    (re.compile(r"中国民用航空总局|民航总局"), "caac"),
    (re.compile(r"国家广播电影电视总局|广播电影电视总局"), "sarft"),
]


def issuer_tokens(text):
    found = set()
    for pat, token in ISSUER_PATTERNS:
        if pat.search(text or ""):
            found.add(token)
    return found


CUE_RE = re.compile(
    r"(同时废止|同步废止|即行废止|自行废止|一并废止|予以废止"
    r"|(?<!不得)(?<!禁止)(?<!擅自)废止(?!的|程序|后|前|目录|决定|行为))"
)
TITLE_RE = re.compile(r"《([^《》]*)》")
SIMPLE_GAP_RE = re.compile(r"^[\s、，,和及与原]*$")
# 跨目标左扩时，间隙里出现这些词就认为进入了另一个分句（不是同一串目标）。
GAP_STOP_RE = re.compile(
    r"决定|修订|修改|予以|现将|现予|制定|批准|根据|依据|按照|执行|失效|宣布|进行"
)
ANNEX_RE = re.compile(r"^附件\s*(?:[：:0-9、]|$)")

CLAUSE_COUNT_RE = re.compile(r"等\s*[一二三四五六七八九十百千0-9]+\s*件")
MODIFY_OR_REPEAL_RE = re.compile(r"(?:修改|修订)\s*(?:或|、|和)\s*废止|废止\s*(?:或|、|和)\s*(?:修改|修订)")
PARTIAL_RE = re.compile(r"中的[^。；]{0,40}(?:部分|内容|措施|条款)")

TAG_MARK = {"已标": "〔已标〕", "已批准待落盘": "〔已批准待落盘〕", "新增": "〔新候选〕", "已排除": "〔已排除〕"}


_INVISIBLE_RE = re.compile(r"[\u00ad\u200b-\u200f\u202a-\u202e\ufeff\ue000-\uf8ff]")


def clean_text(s):
    """去掉 PDF 提取残留的零宽/私用区字符（如 U+E5F1）。"""
    return _INVISIBLE_RE.sub("", s or "")


def norm_space(s):
    return re.sub(r"\s+", "", clean_text(s).replace("　", " "))


def normalize_title(title):
    """标题比较用：去书名号/空白/不可见字符，统一全半角括号。"""
    t = clean_text(title).strip().strip("《》")
    t = t.replace("（", "(").replace("）", ")")
    return norm_space(t)


def cn_digits(s):
    return (s or "").translate(str.maketrans("〇○零一二三四五六七八九", "000123456789"))


def order_candidates(text):
    """返回所有令号候选 [(起点, 终点, 年|None, 号, 是否带年份)]，位置靠前者优先。"""
    text = cn_digits(clean_text(text))
    text = text.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    found = []
    for pat in ORDER_PATTERNS:
        for m in pat.finditer(text):
            if m.lastindex == 2:
                found.append((m.start(), m.end(), int(m.group(1)), int(m.group(2)), True))
            else:
                found.append((m.start(), m.end(), None, int(m.group(1)), False))
    return found


def parse_order(text):
    """取文本中最靠前的一条令号；同位置优先带年份的候选。"""
    cands = order_candidates(text)
    if not cands:
        return None
    cands.sort(key=lambda c: (c[0], not c[4]))
    _, _, year, num, _ = cands[0]
    return (year, num)


def parse_doc_order(text):
    """库内文件自身令号：跳过「根据…令第N号…修订/修改」里的修改决定令号。"""
    clean = clean_text(text)
    cands = order_candidates(clean)
    for start, _end, year, num, _is_year in sorted(cands, key=lambda c: (c[0], not c[4])):
        before = clean[max(0, start - 40):start]
        after = clean[start:start + 60]
        if "根据" in before and re.search(r"修订|修改", after):
            continue
        return (year, num)
    return None


def is_decree_title(title):
    """frontmatter title 只是「…第N号令」而没有法规名（发改委部分令文如此）。"""
    t = clean_text(title).strip()
    return bool(re.search(r"第\s*\d+\s*号令?\s*$", t)) or t.endswith("令")


def display_order(order):
    if not order:
        return ""
    year, num = order
    return f"{year}年第{num}号" if year else f"第{num}号"


def norm_date(value):
    """frontmatter 的 'YYYY-MM-DD 00:00:00' / 'YYYY-MM-DD' -> 'YYYY-MM-DD'。"""
    m = re.match(r"(\d{4}-\d{2}-\d{2})", (value or "").strip())
    return m.group(1) if m else ""


def make_date(y, m, d):
    try:
        return datetime.date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return ""


def split_sentences(body):
    """按行与句末标点切句，跳过标题行；遇到附件标记即停止（附件表格为列序错乱文本）。"""
    out = []
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ANNEX_RE.match(line):
            break
        pos = 0
        for m in re.finditer(r"[。；;]", line):
            sent = line[pos:m.start() + 1].strip()
            if sent:
                out.append(sent)
            pos = m.start() + 1
        tail = line[pos:].strip()
        if tail:
            out.append(tail)
    return out


def title_groups(sentence):
    return [(m.start(), m.end(), m.group(1)) for m in TITLE_RE.finditer(sentence)]


def matching_paren_end(text, start):
    """text[start] 为左括号，返回与之配对的右括号下标（支持同类括号嵌套）。"""
    open_ch = text[start]
    close_ch = "）" if open_ch == "（" else ")"
    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def group_citations(sentence, groups):
    """每个《标题》后紧跟的括号内容及其结束位置（用于跨目标拼接）。"""
    cites = {}
    ends = {}
    for i, (_, end, _) in enumerate(groups):
        j = end
        while j < len(sentence) and sentence[j] in " \t":
            j += 1
        if j < len(sentence) and sentence[j] in "（(":
            close = matching_paren_end(sentence, j)
            if close != -1:
                cites[i] = sentence[j + 1:close]
                ends[i] = close + 1
    return cites, ends


def prefix_citation(sentence, group_start):
    """标题前紧跟的令号（如「商务部令2014年第4号《X》」），仅在标题后无括号时使用。"""
    text = sentence[max(0, group_start - 60):group_start]
    best = None
    for start, end, year, num, _has_year in order_candidates(text):
        gap = text[end:]
        if len(gap) > 30:
            continue
        if re.search(r"[《》。；)）]|根据|决定|修订|修改|废止|现予|现将|或", gap):
            continue
        if best is None or start > best[0]:
            best = (start, year, num)
    if not best:
        return ""
    _, year, num = best
    return f"令{year}年第{num}号" if year else f"令第{num}号"


def gap_ok(gap):
    """判断两个目标标题之间是否只是并列连接/日期机关定语。"""
    if SIMPLE_GAP_RE.match(gap):
        return True
    stripped = gap.lstrip()
    if not stripped:
        return True
    if stripped[0] not in "、，,和及与":
        return False
    return not GAP_STOP_RE.search(gap)


def extract_targets(sentence, groups, cites, cite_ends):
    """返回 [(标题, 括号原文, 标题起点, 标题终点, 触发句式)]。"""
    spans = [(a, b) for a, b, _ in groups]

    def inside_title(pos):
        return any(a <= pos < b for a, b in spans)

    hits = []
    for m in CUE_RE.finditer(sentence):
        if inside_title(m.start()):
            continue
        cues = m.group(1)
        tail = sentence[m.end():m.end() + 8]
        prefix = bool(re.match(r"^[\s了：:]*《", tail))
        if cues in ("同时废止", "同步废止", "即行废止", "自行废止", "一并废止", "予以废止"):
            prefix = False
        before = [i for i, (_, b, _) in enumerate(groups) if b <= m.start()]
        after = [i for i, (a, _, _) in enumerate(groups) if a >= m.end()]
        def group_end(i):
            return cite_ends.get(i, groups[i][1])

        chosen = []
        if prefix:
            prev_end = m.end()
            for i in after:
                a, _, _ = groups[i]
                gap = sentence[prev_end:a]
                if chosen and not gap_ok(gap):
                    break
                if not chosen and gap.strip(" \t了：:") != "":
                    break
                chosen.append(i)
                prev_end = group_end(i)
        else:
            if not before:
                continue
            cur = before[-1]
            chosen = [cur]
            while True:
                previous = [k for k in before if k < cur]
                if not previous:
                    break
                k = previous[-1]
                gap = sentence[group_end(k):groups[cur][0]]
                if not gap_ok(gap):
                    break
                chosen.insert(0, k)
                cur = k
        for i in chosen:
            a, b, title = groups[i]
            cite = cites.get(i, "") or prefix_citation(sentence, a)
            hits.append((title, cite, a, b, cues))
    return hits


def doc_effective(body, fm):
    """来源文件的施行日：正文「自…起施行/实施/执行」优先，其次 frontmatter。"""
    publish = norm_date(fm.get("publish"))
    explicit = None
    for sent in re.split(r"(?<=[。；;])", body):
        if not re.search(r"施行|实施|执行", sent):
            continue
        m = re.search(r"(?:自|于)\s*" + DATE + r"\s*起\s*(?:正式)?\s*(?:施行|实施|执行)", sent)
        if m:
            d = make_date(m.group(1), m.group(2), m.group(3))
            if d:
                explicit = d
            continue
        if re.search(r"自(?:公布|发布|印发)之日起", sent):
            m = re.search(r"自(?:公布|发布|印发)之日起\s*(30|三十)?\s*日后?\s*(?:施行|实施|执行)", sent)
            if m and publish:
                days = 30 if m.group(1) else 0
                try:
                    d = datetime.date.fromisoformat(publish) + datetime.timedelta(days=days)
                    explicit = d.isoformat()
                except ValueError:
                    pass
    if explicit:
        return explicit
    return norm_date(fm.get("effective_date")) or publish


def clause_effective(sentence, doc_date, publish):
    """句内「自…起废止」优先；否则用来源文件施行日。"""
    m = re.search(r"自\s*" + DATE + r"\s*起\s*(?:，)?\s*(?:废止|失效)", sentence)
    if not m:
        m = re.search(DATE + r"\s*起\s*(?:，)?\s*(?:废止|失效)", sentence)
    if m:
        d = make_date(m.group(1), m.group(2), m.group(3))
        if d:
            return d
    if re.search(r"自(?:公布|发布|印发)之日起[^。]{0,12}(?:废止|失效)", sentence):
        if publish:
            return publish
    return doc_date


class Doc:
    __slots__ = ("path", "rel", "fm", "title", "norm_title", "order", "publish", "effective",
                 "body", "issuers")

    def __init__(self, path, rel, fm, title, order, publish, effective, body, issuers):
        self.path = path
        self.rel = rel
        self.fm = fm
        self.title = title
        self.norm_title = normalize_title(title)
        self.order = order
        self.publish = publish
        self.effective = effective
        self.body = body
        self.issuers = issuers


def load_docs():
    docs = []
    for fn in sorted(os.listdir(DEPT_DIR)):
        if not fn.endswith(".md"):
            continue
        path = os.path.join(DEPT_DIR, fn)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        fm, body = md_tree.parse(text)
        if fm is None:
            print("frontmatter 无法解析，跳过:", path, file=sys.stderr)
            continue
        title = fm.get("title") or fn[:-3]
        publish = norm_date(fm.get("publish"))
        order = parse_order(title)
        if order is None:
            # 正文首部的「第N号」；去掉 # 标题行，避免把标题里的年份当令号年份。
            plain = "\n".join(line for line in body.splitlines()
                              if not line.lstrip().startswith("#"))
            m = re.search(r"第一条", plain)
            head = plain[:m.start()] if m else plain[:1500]
            order = parse_doc_order(head)
            if order is None:
                # 少数发改委页面没有「令」字，只有单独一行的「第N号」。
                for line in head.splitlines():
                    if re.fullmatch(r"第\s*\d+\s*号", line.strip()):
                        order = (None, int(re.search(r"\d+", line).group(0)))
                        break
            if order and order[0] is None and publish:
                order = (int(publish[:4]), order[1])
        effective = doc_effective(body, fm)
        docs.append(Doc(path, os.path.relpath(path, md_tree.ROOT), fm, title, order,
                        publish, effective, body, issuer_tokens(fm.get("office") or title)))
    return docs


def build_other_index():
    """其他类型目录的 文件名(去 .md) -> [相对路径]；只用于未命中部门规章时的记录。"""
    index = {}
    for dirpath, _, filenames in os.walk(md_tree.MD_ROOT):
        if dirpath == DEPT_DIR:
            continue
        for fn in filenames:
            if not fn.endswith(".md"):
                continue
            stem = normalize_title(fn[:-3])
            rel = os.path.relpath(os.path.join(dirpath, fn), md_tree.ROOT)
            index.setdefault(stem, []).append(rel)
    return index


def find_match(title, cited_order, cite_issuers, hint_year, src,
               dept_by_order, dept_by_num, dept_by_title):
    """返回 (doc|None, 置信度, 原因)。doc 为 None 表示未匹配。"""
    tnorm = normalize_title(title)
    title_pool = list(dept_by_title.get(tnorm, []))
    title_others = [d for d in title_pool if d.path != src.path]
    reasons = []
    notes = []

    def title_only(prefix=""):
        suffix = "；" + "；".join(notes) if notes else ""
        if len(title_others) == 1:
            d = title_others[0]
            note = ""
            if hint_year:
                d_year = d.order[0] if d.order else (
                    int(d.publish[:4]) if d.publish[:4].isdigit() else None)
                if d_year and d_year != hint_year:
                    note = (f"；原文年份 {hint_year} 与库内文件年份 {d_year} 不一致，"
                            "需核对是否同名旧版本")
            return d, "低", prefix + "仅标题匹配，未取得可核对的令号" + note + suffix
        if len(title_others) > 1:
            if hint_year:
                same_year = [d for d in title_others
                             if d.publish[:4] == str(hint_year)
                             or (d.order and d.order[0] == hint_year)]
                if len(same_year) == 1:
                    return same_year[0], "低", (
                        prefix + f"标题有多个同名候选，按原文年份 {hint_year} 确定" + suffix)
            names = "；".join(d.rel for d in title_others[:4])
            return None, "低", prefix + f"标题对应多个候选（{names}）" + suffix
        if title_pool:  # 只有来源文件自己同名：通常是旧版本被新版本废止
            return None, "低", prefix + "目标与来源文件同名（旧版本），部门规章库内无对应文件" + suffix
        return None, "低", prefix + "标题在部门规章库内无精确匹配" + suffix

    if cited_order:
        year, num = cited_order
        cands = []
        if year is not None:
            cands = list(dept_by_order.get((year, num), []))
            if not cands:
                cands = list(dept_by_num.get(num, []))
                if cands:
                    reasons.append("令号年份与库内文件不一致，改按序号匹配")
        else:
            cands = list(dept_by_num.get(num, []))
            reasons.append("令号缺年份，只能按序号匹配")
        cands = [d for d in cands if d.path != src.path]
        if cands and cite_issuers:
            compatible = [d for d in cands
                          if not d.issuers or (d.issuers & cite_issuers)]
            if len(compatible) != len(cands):
                excluded = [d for d in cands if d not in compatible]
                notes.append("同令号但发文机关不一致，已排除 "
                             + "、".join(f"《{d.title}》" for d in excluded[:3]))
                cands = compatible
        if cands:
            exact = [d for d in cands if d.norm_title == tnorm]
            if len(exact) == 1:
                if cited_order[0] is not None and not reasons:
                    detail = "令号与标题均一致"
                    if notes:
                        detail += "（" + "；".join(notes) + "）"
                    return exact[0], "高", detail
                if cited_order[0] is None and hint_year:
                    d = exact[0]
                    d_year = d.order[0] if d.order else (
                        int(d.publish[:4]) if d.publish[:4].isdigit() else None)
                    if d_year and d_year != hint_year:
                        reasons.append(
                            f"原文年份 {hint_year} 与库内文件年份 {d_year} 不一致，"
                            "需核对是否同名旧版本")
                reasons.append(f"同令号有 {len(cands)} 个候选，按标题唯一确定")
                return exact[0], "低", "；".join(reasons + notes)
            # 令号命中但标题不一致：优先按标题找真正目标，避免把同号的其它机关规章当成目标
            if len(title_others) == 1:
                return title_others[0], "低", "；".join(notes + [
                    f"令号与标题矛盾：令号指向《{cands[0].title}》，标题匹配到本文件"])
            if len(title_others) > 1:
                names = "；".join(d.rel for d in title_others[:4])
                return None, "低", "；".join(notes + [
                    f"令号与标题矛盾，且标题有多个候选（{names}）"])
            if len(cands) == 1 and title_pool and is_decree_title(cands[0].title):
                return cands[0], "低", "；".join(notes + reasons + [
                    f"令号匹配但标题不一致（库内仅见令文《{cands[0].title}》，"
                    "正文可能即该规章，需人工核对）"])
            if title_pool:
                return None, "低", "；".join(notes + reasons + [
                    "目标与来源文件同名（旧版本），部门规章库内无对应文件"])
            if len(cands) == 1:
                detail = f"令号指向《{cands[0].title}》，但标题在库内无匹配（令号与标题矛盾）"
            else:
                detail = (f"同令号有 {len(cands)} 个候选，标题均与引用不一致"
                          f"（如《{cands[0].title}》）")
            return None, "低", "；".join(reasons + notes + [detail])
        # 令号在部门规章内无命中，退回标题匹配
        if title_others:
            prefix = "令号在部门规章内无匹配，" if not reasons else "；".join(reasons) + "；"
            return title_only(prefix)
        if title_pool:  # 同名文件只有来源文件自己
            return None, "低", "；".join(notes + reasons + [
                "目标与来源文件同名（旧版本），部门规章库内无对应文件"])
        if reasons or notes:
            return None, "低", "；".join(reasons + notes + ["标题亦无匹配"])
        return None, "低", "令号与标题均无匹配"
    # 没有可解析令号：括号是文号/公告号，或原文未注明
    return title_only()


def md_cell(text, limit=800):
    s = (text or "").replace("\n", " ").replace("|", "\\|")
    if len(s) > limit:
        s = s[:limit].rstrip() + "…（截断）"
    return s


def build_rows(docs):
    dept_by_order = {}
    dept_by_num = {}
    dept_by_title = {}
    for d in docs:
        if d.order:
            dept_by_order.setdefault(d.order, []).append(d)
            dept_by_num.setdefault(d.order[1], []).append(d)
        dept_by_title.setdefault(d.norm_title, []).append(d)

    other_index = build_other_index()
    rows = []
    seen = set()
    clause_keys = set()
    for src in docs:
        for sentence in split_sentences(src.body):
            groups = title_groups(sentence)
            if not groups:
                continue
            cites, cite_ends = group_citations(sentence, groups)
            targets = extract_targets(sentence, groups, cites, cite_ends)
            if not targets:
                continue
            clause_keys.add((src.path, sentence))
            for title, cite, start, _, cue in targets:
                key = (src.path, normalize_title(title), norm_space(sentence))
                if key in seen:
                    continue
                seen.add(key)
                cited_order = parse_order(cite) if cite else None
                years = re.findall(r"(?:19|20)\d{2}\s*年",
                                   sentence[max(0, start - 60):start])
                hint_year = int(re.search(r"\d{4}", years[-1]).group(0)) if years else None
                doc, conf, reason = find_match(
                    title, cited_order, issuer_tokens(cite), hint_year, src,
                    dept_by_order, dept_by_num, dept_by_title)
                if cite and not cited_order:
                    reason = "引用括号未解析出令号（文号/公告号或格式异常），" + reason
                if doc is None:
                    # 其他类型目录只记录路径，不参与高置信度
                    other = [p for p in other_index.get(
                        normalize_title(md_tree.sanitize(title)), [])
                        if p != src.rel]
                    if not other:
                        other = [p for p in other_index.get(normalize_title(title), [])
                                 if p != src.rel]
                    if len(other) == 1:
                        doc_path = other[0]
                        conf = "低"
                        reason = "仅其他类型目录命中（非部门规章，不标）"
                        target_order = ""
                    elif len(other) > 1:
                        doc_path = ""
                        conf = "低"
                        reason = f"其他类型目录有 {len(other)} 个同名候选"
                        target_order = ""
                    else:
                        doc_path = ""
                        conf = "—"
                        reason = reason or "未匹配到库内文件"
                        target_order = display_order(cited_order) if cited_order else (cite or "")
                else:
                    doc_path = doc.rel
                    target_order = display_order(doc.order) if doc.order else ""

                low_flags = []
                if CLAUSE_COUNT_RE.search(sentence):
                    low_flags.append("原文含「等N件」，仅列出了一部分目标")
                if MODIFY_OR_REPEAL_RE.search(sentence):
                    low_flags.append("原文为「修改或废止」，不能确定该目标被废止")
                # 目标标题与句末「同时废止」之间若描述的是部分内容
                between = ""
                for m in TITLE_RE.finditer(sentence):
                    if normalize_title(m.group(1)) == normalize_title(title):
                        # 找到该标题在句中的位置，截取其后的短片段
                        tail = sentence[m.end():m.end() + 80]
                        if "同时废止" in tail:
                            between = tail.split("同时废止", 1)[0]
                        break
                if between and PARTIAL_RE.search(between):
                    low_flags.append("仅废止目标的部分内容")
                if low_flags:
                    if conf == "高":
                        conf = "低"
                    reason = "；".join([reason] + low_flags) if reason else "；".join(low_flags)
                if cue:
                    reason = f"{reason}；匹配依据：{cue}" if reason else f"匹配依据：{cue}"

                effective = clause_effective(sentence, src.effective, src.publish)
                rows.append({
                    "target_path": doc_path,
                    "target_title": title,
                    "target_order": target_order,
                    "source_path": src.rel,
                    "source_order": display_order(src.order),
                    "source_publish": src.publish,
                    "effective": effective,
                    "sentence": sentence,
                    "conf": conf,
                    "reason": reason,
                })
    # 同一来源对同一目标可能先出现「（第号令）」再出现明确令号：保留信息更全的一行。
    def rank(r):
        conf_rank = 0 if r["conf"] == "高" else (1 if r["conf"] == "低" else 2)
        return (conf_rank, 0 if r["target_path"] else 1,
                0 if r["target_order"] else 1, 0 if r["effective"] else 1)

    best = {}
    for r in rows:
        key = (r["source_path"], normalize_title(r["target_title"]))
        if key not in best or rank(r) < rank(best[key]):
            best[key] = r
    rows = list(best.values())
    rows.sort(key=lambda r: (r["target_path"] == "", r["target_path"],
                             r["target_title"], r["source_path"]))
    return rows, clause_keys


def load_approved():
    """script/approved_repeals.json -> (批准条目 {目标 id: 条目}, 已排除 {目标 id: 条目})；文件不存在则为空。"""
    if not os.path.exists(APPROVED):
        return {}, {}
    with open(APPROVED, encoding="utf-8") as f:
        data = json.load(f)
    approved = {item["id"]: item for item in data.get("items") or [] if item.get("id")}
    rejected = {item["id"]: item for item in data.get("rejected") or [] if item.get("id")}
    return approved, rejected


def tag_rows(rows, docs, approved, rejected):
    """已匹配行按清单标状态：已标 / 已批准待落盘 / 新增 / 已排除。返回 (计数, 新增行)。"""
    by_path = {d.rel: d for d in docs}
    counts = {"已标": 0, "已批准待落盘": 0, "新增": 0, "已排除": 0}
    fresh = []
    for r in rows:
        r["tag"] = ""
        if not r["target_path"]:
            continue
        d = by_path[r["target_path"]]
        item = approved.get(d.fm.get("id"))
        if item is None:
            r["tag"] = "已排除" if d.fm.get("id") in rejected else "新增"
        elif (d.fm.get("status") == "已废止" and d.fm.get("repealed_by") == item.get("repealed_by")
              and d.fm.get("repealed_date") == item.get("repealed_date")):
            r["tag"] = "已标"
        else:
            r["tag"] = "已批准待落盘"
        counts[r["tag"]] += 1
        if r["tag"] == "新增":
            fresh.append(r)
    return counts, fresh


def write_json_draft(path, rows, docs):
    """已匹配行导出为批准清单格式（全部候选，删去不成立的再存为 approved_repeals.json）。"""
    by_path = {d.rel: d for d in docs}
    items = [{
        "id": by_path[r["target_path"]].fm.get("id"),
        "title": by_path[r["target_path"]].title,
        "repealed_by": by_path[r["source_path"]].fm.get("id"),
        "repealed_date": r["effective"],
        "conf": r["conf"],
    } for r in rows if r["target_path"]]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"updated": datetime.date.today().isoformat(), "items": items},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")


def write_report(path, docs, rows, clause_keys, counts, fresh):
    matched = [r for r in rows if r["target_path"]]
    high = [r for r in rows if r["conf"] == "高"]
    low = [r for r in rows if r["conf"] == "低"]
    unmatched = [r for r in rows if not r["target_path"]]

    by_target = {}
    for r in matched:
        by_target.setdefault(r["target_path"], []).append(r)
    multi = {p: rs for p, rs in by_target.items()
             if len({r["source_path"] for r in rs}) > 1}

    unmatched_sents = {}
    for r in rows:
        if not r["target_path"]:
            unmatched_sents.setdefault((r["source_path"], r["sentence"]), []).append(r)

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    out = []
    out.append("# 部门规章废止标记 — 拟标记清单\n")
    out.append("> 本文件由 `script/find_repeals.py` 只读扫描生成，**未修改任何 markdown 数据**。"
               "成立的条目保留到 `script/approved_repeals.json`，再由 `apply_repeals.py --apply` 落盘；"
               "〔新候选〕需人工过目。\n")
    out.append("## 概览\n")
    out.append(f"- 生成时间：{now}")
    out.append(f"- 扫描文件数：{len(docs)}（`markdown/部门规章/*.md`）")
    out.append(f"- 命中废止句：{len(clause_keys)} 条；拆分后目标行：{len(rows)} 行")
    out.append(f"- 高置信度：{len(high)} 行；低置信度：{len(low)} 行；未匹配：{len(unmatched)} 行")
    out.append(f"- 未匹配废止句：{len(unmatched_sents)} 条（去重后）")
    out.append(f"- 批准清单：{counts['清单']} 条；已标 {counts['已标']}，已批准待落盘 {counts['已批准待落盘']}，"
               f"已排除 {counts['已排除']}，新增候选 {counts['新增']}")
    out.append(f"- 被多部令废止的文件：{len(multi)} 个\n")

    out.append("## 置信度规则\n")
    out.append("- **高**：目标括号内令号解析成功（含年份），与库内部门规章文件推导的令号一致，"
               "且《标题》去空白/全半角括号后完全一致；同时原文没有「等N件」「修改或废止」"
               "「仅废止部分内容」等歧义。")
    out.append("- **低**：仅按标题匹配；令号缺年份或格式无法解析（文号、公告号）；"
               "令号与标题矛盾；同令号/同标题多个候选；目标与来源文件同名（旧版本，库内无对应文件时）；"
               "仅其他类型目录命中（只记录路径，不标）；原文含「等N件」或「修改或废止」；"
               "仅废止目标的部分内容。")
    out.append("- **—**：未匹配到库内文件；**不猜**，目标文件路径留空，另见未匹配清单。")
    out.append("- 库内令号来源：frontmatter `title` 中如含「YYYY年第N号令」优先；否则取正文首部"
               "「第N号」（年份缺失时取 `publish` 年）。商务部规章多写在正文首行括号内"
               "「YYYY年…令第N号公布」。")
    out.append("- 匹配顺序：部门规章令号 → 部门规章标题 → markdown/ 其他类型目录标题"
               "（只记录路径，不标）。")
    out.append("- 废止生效日：优先取句内「自…起废止」；否则取来源文件正文「自…起施行」"
               "（相对「公布之日」按 `publish` 换算），再退回 frontmatter `effective_date`。")
    out.append("- 匹配依据：触发该目标行的废止句式（同时废止 / 予以废止 / 自行废止 / "
               "自…起废止 / 废止《…》等）。\n")

    out.append("## 拟标记清单\n")
    out.append("| 目标文件路径 | 目标标题 | 目标令号 | 废止它的文件 | 废止令号/日期 "
               "| 废止生效日 | 原句摘录 | 置信度/原因 |")
    out.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        src_order_date = " / ".join(x for x in (r["source_order"], r["source_publish"]) if x)
        out.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
            md_cell(r["target_path"] or ""),
            md_cell(r["target_title"], 120),
            md_cell(r["target_order"] or "", 40),
            md_cell(r["source_path"], 160),
            md_cell(src_order_date or "", 60),
            md_cell(r["effective"] or "", 20),
            md_cell(r["sentence"]),
            md_cell(TAG_MARK.get(r["tag"], "") + ("**高**" if r["conf"] == "高" else
                     ("**低**" if r["conf"] == "低" else "—")) + "：" + (r["reason"] or ""), 240),
        ))
    out.append("\n## 新增候选（不在批准清单里，需人工过目）\n")
    if not fresh:
        out.append("（无）\n")
    else:
        out.append("| 目标文件路径 | 目标标题 | 废止它的文件 | 废止生效日 | 置信度/原因 |")
        out.append("| --- | --- | --- | --- | --- |")
        for r in fresh:
            out.append("| {} | {} | {} | {} | {} |".format(
                md_cell(r["target_path"], 160), md_cell(r["target_title"], 120),
                md_cell(r["source_path"], 160), md_cell(r["effective"] or "", 20),
                md_cell(("**高**" if r["conf"] == "高" else "**低**") + "：" + (r["reason"] or ""), 240)))

    out.append("\n## 未匹配到库内文件的废止句\n")
    if not unmatched_sents:
        out.append("（无）\n")
    else:
        out.append("| 来源文件 | 目标标题（括号内为原文令号/文号） | 原句摘录 | 说明 |")
        out.append("| --- | --- | --- | --- |")
        for (src_path, sentence), rs in sorted(unmatched_sents.items()):
            titles = "；".join(
                f"《{r['target_title']}》" + (f"（{r['target_order']}）" if r["target_order"] else "")
                for r in rs
            )
            note = "；".join(sorted({r["reason"] for r in rs}))
            out.append("| {} | {} | {} | {} |".format(
                md_cell(src_path, 160), md_cell(titles, 300),
                md_cell(sentence), md_cell(note, 240)))

    out.append("\n## 一个文件被多部令废止\n")
    if not multi:
        out.append("（无）\n")
    else:
        out.append("| 目标文件路径 | 目标标题 | 废止它的文件（部数） | 生效日 | 置信度 |")
        out.append("| --- | --- | --- | --- | --- |")
        for target_path, rs in sorted(multi.items()):
            sources = sorted({r["source_path"] for r in rs})
            effectives = sorted({r["effective"] for r in rs if r["effective"]})
            confs = "、".join(sorted({r["conf"] for r in rs}))
            out.append("| {} | {} | {}（{} 部） | {} | {} |".format(
                md_cell(target_path, 160), md_cell(rs[0]["target_title"], 120),
                "<br>".join(md_cell(s, 160) for s in sources), len(sources),
                md_cell("、".join(effectives), 60), confs))

    out.append("\n## 置信度低的条目\n")
    if not low:
        out.append("（无）\n")
    else:
        out.append("| 目标文件路径 | 目标标题 | 废止它的文件 | 原因 |")
        out.append("| --- | --- | --- | --- |")
        for r in low:
            out.append("| {} | {} | {} | {} |".format(
                md_cell(r["target_path"] or "—", 160), md_cell(r["target_title"], 120),
                md_cell(r["source_path"], 160), md_cell(r["reason"], 300)))

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out).rstrip() + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="只读抽取部门规章废止条款，生成拟标记清单（不修改数据）")
    parser.add_argument("--out", default=DEFAULT_OUT, help="输出路径（默认 repeal_candidates.md）")
    parser.add_argument("--json", dest="json_path",
                        help="把已匹配行导出为批准清单格式草稿（删去不成立的再存为 "
                             "script/approved_repeals.json）")
    args = parser.parse_args()

    md_root = os.path.abspath(md_tree.MD_ROOT)
    out_path = os.path.abspath(args.out)
    json_path = os.path.abspath(args.json_path) if args.json_path else None
    for label, p in (("--out", out_path), ("--json", json_path)):
        if p and (p == md_root or p.startswith(md_root + os.sep)):
            parser.error(f"{label} 不能指向 markdown/ 内（本脚本只读数据树）")

    docs = load_docs()
    rows, clause_keys = build_rows(docs)
    approved, rejected = load_approved()
    counts, fresh = tag_rows(rows, docs, approved, rejected)
    counts["清单"] = len(approved)
    write_report(out_path, docs, rows, clause_keys, counts, fresh)
    if json_path:
        write_json_draft(json_path, rows, docs)

    high = sum(1 for r in rows if r["conf"] == "高")
    low = sum(1 for r in rows if r["conf"] == "低")
    unmatched = sum(1 for r in rows if not r["target_path"])
    unmatched_sents = len({(r["source_path"], r["sentence"]) for r in rows if not r["target_path"]})
    by_target = {}
    for r in rows:
        if r["target_path"]:
            by_target.setdefault(r["target_path"], set()).add(r["source_path"])
    multi = sum(1 for v in by_target.values() if len(v) > 1)
    print(f"扫描 {len(docs)} 个文件，命中废止句 {len(clause_keys)} 条，目标 {len(rows)} 行")
    print(f"高置信度 {high}，低置信度 {low}，未匹配 {unmatched}；"
          f"未匹配废止句 {unmatched_sents} 条，被多部令废止 {multi} 个")
    print(f"批准清单 {len(approved)} 条：已标 {counts['已标']}，已批准待落盘 {counts['已批准待落盘']}，"
          f"已排除 {counts['已排除']}，新增候选 {counts['新增']}")
    if counts["已批准待落盘"]:
        print("  已批准待落盘的条目：运行 python3 script/apply_repeals.py --apply")
    if fresh:
        print("新增候选（不在批准清单里，需人工过目后再加入 script/approved_repeals.json）：")
        for r in fresh:
            print(f"  - [{r['conf']}] {os.path.basename(r['target_path'])} ← "
                  f"{os.path.basename(r['source_path'])[:-3]}（{r['effective'] or '日期未知'}）")
    print("已写入", out_path)
    if json_path:
        print("已写入", json_path)


if __name__ == "__main__":
    main()
