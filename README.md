# 中国法律法规数据库 · China Laws & Regulations Database

每日从[国家法律法规数据库](https://flk.npc.gov.cn)（flk.npc.gov.cn）同步的中国法律法规全文数据集：宪法、法律、行政法规、监察法规、司法解释、地方性法规（31 个省级行政区），另补充国家发展改革委、商务部、公安部部门规章，共 3.2 万+ 部。每个法规一个 Markdown 文件，元数据写在 YAML frontmatter（含时效性状态），无需数据库、无需运行时，Agent / RAG 可直接 `grep` 检索。

A daily-synced open dataset of China's laws and regulations, synced from the NPC's official database (flk.npc.gov.cn): 32,000+ documents in Markdown with structured YAML metadata and validity status — Agent- and RAG-ready. Chinese originals only; see [English](#english) and [相关项目与资源](#相关项目与资源) for translations.

![规模](https://img.shields.io/badge/法规-32%2C600%2B-blue) ![同步](https://img.shields.io/badge/同步-每日_06:00_(Asia%2FShanghai)-green) ![许可](https://img.shields.io/badge/License-MIT-yellow)

**导航**：[数据一览](#数据一览) · [快速开始](#快速开始) · [数据格式](#数据格式) · [常用法律直达](#常用法律直达) · [按主题查找](#按主题查找) · [FAQ](#faq) · [English](#english)

## 数据一览

截至 2026-12-20，文档树共 **32,607** 个 Markdown 文件（`find markdown -type f -name '*.md' | wc -l`）。每日 06:00（Asia/Shanghai）自动同步并刷新时效性状态；以下数字随每日同步增长，以现场命令结果为准。

| 类型 | 条数 |
| --- | --- |
| 地方性法规（31 个省级行政区 + 未识别省份目录） | 27,270 |
| 修改、废止的决定 | 2,298 |
| 司法解释 | 866 |
| 行政法规 | 854 |
| 法律 | 497 |
| 部门规章（发改委委令 216 + 商务部规章 150 + 公安部规章 62） | 428 |
| 有关法律问题和重大问题的决定 | 188 |
| 法规性决定 | 168 |
| 法律解释 | 27 |
| 宪法 | 7 |
| 监察法规 | 3 |
| 未分类 | 1 |

时效性状态分布（同一时刻实测）：有效 17,687 · 已修改 8,689 · 已废止 3,474 · 空 2,606 · 尚未生效 103 · "7"（未映射状态码）48。已废止文件保留在库并打标，引用前先看 `status`。

## 为什么用它

1. **来源覆盖更广**：国家法律法规数据库（flk.npc.gov.cn）同步范围全量，另补充发改委委令、商务部规章、公安部规章——多数同类 GitHub 库只有 flk 来源。
2. **每法规一个 Markdown + YAML frontmatter**：`id` / `title` / `office` / `publish` / `effective_date` / `type` / `status` / `url` / 官方下载链接，无数据库、无运行时，`grep` / `find` 即可检索。
3. **时效性维护**：每日自动同步并刷新 `status`；已废止文件保留并标记，部门规章另有 `repealed_by` / `repealed_date`。
4. **Agent-ready**：配套 [SKILL.md](SKILL.md)，9 类只读查询配方可直接执行；也适合作为 RAG 语料或 LLM 微调（SFT）的原始语料。
5. **零依赖流水线**：同步脚本只用 Python 标准库（≥ 3.8）；脚本与文档 MIT 开源。

## 快速开始

### 直接用数据（不跑脚本）

clone 后即用，以下命令均实测可跑（在仓库根目录执行）：

```bash
git clone https://github.com/whthomas/china-laws.git
cd china-laws

# 按法律名找文件
find markdown -type f -name '*劳动合同法*.md' | sort

# 检索条文（「第X条」用中文数字，行首锚定避免命中对其他条文的引用）
grep -nP '^\s*第五百七十七条' 'markdown/法律/中华人民共和国民法典.md'

# 读一部法规的元数据（标题/日期/时效性/官方链接）
grep -E '^(title|publish|effective_date|status|url):' 'markdown/法律/中华人民共和国劳动合同法.md'

# 全库时效性状态统计
grep -rh '^status:' markdown --include='*.md' | sort | uniq -c | sort -rn
```

更多查询配方见 [查询配方](#查询配方) 与 [SKILL.md](SKILL.md)。

### 同步最新数据

各脚本参数与注意事项详见 [script/README.md](script/README.md)：

```bash
python3 script/fetch_new_list.py    # ① 抓取全量法规索引 → new_list.json
python3 script/fetch_new_laws.py    # ② 新法规正文直接写入 markdown/（支持断点续传）
python3 script/update_status.py     # ③ 刷新存量法规的时效性状态
python3 script/verify_all.py        # ④ 校验文档树（可选）
```

部门规章（发改委 / 商务部 / 公安部）单独同步：

```bash
python3 script/fetch_new_rules_list.py   # 抓取三站规章索引 → new_rules.json
python3 script/fetch_new_rules.py        # 抓取新增规章正文 → markdown/部门规章/（支持断点续传）
python3 script/find_repeals.py           # 只读抽取废止条款 → repeal_candidates.md（不改数据）
python3 script/apply_repeals.py --apply  # 按批准清单 script/approved_repeals.json 标「已废止」
```

- 仅依赖 Python 标准库（≥ 3.8）；② 可先 `--dry-run` 查看待抓取量，大批量用 `python3 script/supervise_crawl.py` 监督模式。
- 本仓库主检出每天 06:00（Asia/Shanghai）自动同步，需要较新数据时接受最多一天延迟即可，无需自己跑脚本。

### 接入 Agent

把仓库根目录的 [SKILL.md](SKILL.md) 提供给 Agent（Claude Code / Codex / Cursor 等编码检索类 Agent 均适用）：它把目录布局、frontmatter 字段、9 类只读查询配方与注意事项固化为可执行指令，Agent 据此查找法条、判断现行有效性、回溯引用来源。典型场景：法律问答与条文引用、合同审查比对现行条文、合规属地检查、RAG 检索语料、条文溯源比对。

## 目录结构

```
china-laws/
├── markdown/              # 主数据：法规文档树
│   ├── 宪法/
│   ├── 法律/
│   ├── 行政法规/
│   ├── 部门规章/          # 发改委委令、商务部规章、公安部规章
│   ├── 司法解释/
│   ├── 地方性法规/         # 按省份拆分子目录
│   └── ...
├── SKILL.md               # AI Agent 使用 skill（9 类只读查询配方）
├── new_list.json          # flk 远端全量索引快照
├── new_rules.json         # 部门规章索引快照
├── README.md
├── LICENSE                # MIT（脚本与文档）
└── script/                # 更新流水线脚本（详细使用说明见 script/README.md）
    ├── md_tree.py          # 公共模块：frontmatter 解析/渲染、id 索引、命名与省份规则
    ├── fetch_new_list.py   # ① 抓取 flk 全量法规列表
    ├── fetch_new_laws.py   # ② 下载新增法规正文，直接写 md 文件
    ├── fetch_new_rules_list.py  # ①' 抓取发改委/商务部/公安部部门规章索引
    ├── fetch_new_rules.py       # ②' 下载新增部门规章正文
    ├── find_repeals.py          # 只读抽取部门规章废止条款，生成拟标记清单
    ├── apply_repeals.py        # 按批准清单把被废止的部门规章标为已废止
    ├── update_status.py    # ③ 刷新时效性状态
    ├── verify_all.py       # ④ 全量校验
    └── README.md           # 使用说明
```

## 数据格式

每个法规一个 Markdown 文件，路径为 `markdown/<类型>/<文件名>.md`，地方性法规额外按省份拆分（`markdown/地方性法规/<省份>/<文件名>.md`）。文件名取法规标题（非法字符替换为下划线；重名追加发布年份，仍重名再追加 id 前缀）。统一 LF 换行。

元数据字段（YAML frontmatter，每文件一条记录，即本数据集的结构化格式）：

| 字段 | 说明 |
| --- | --- |
| `id` | flk 条目：`urlencode(base64(bbbs 的 ASCII 十六进制串))`，bbbs 为国家法律法规数据库主键；部门规章条目：`<source>-<详情页 URL token>`（如 `mps-<N>`） |
| `title` | 法规标题（同时用作文件名） |
| `office` | 发布机关 |
| `publish` / `effective_date` | 发布 / 施行日期（可能为空；格式有 `YYYY-MM-DD`、`YYYY-MM-DD 00:00:00` 等，筛选用前缀匹配） |
| `type` | 类型（见[数据一览](#数据一览)） |
| `status` | 时效性：有效 / 已修改 / 已废止 / 尚未生效（上游无标注时为空） |
| `repealed_by` / `repealed_date` | 可选，仅被标「已废止」的部门规章有：废止它的文件 `id`、废止生效日 |
| `url` | 官方详情页链接 |
| `download_link_word` / `download_link_html` / `download_link_pdf` | 官方文档下载链接（部分条目为空） |

文件示例：

```markdown
---
id: "..."
title: "中华人民共和国居民身份证法"
office: "全国人民代表大会常务委员会"
publish: "2011-10-29 00:00:00"
effective_date: "2012-01-01 00:00:00"
type: "法律"
status: "有效"
url: "https://flk.npc.gov.cn/detail2.html?..."
download_link_word: "..."
download_link_html: ""
download_link_pdf: "..."
---

# 中华人民共和国居民身份证法

（正文……）
```

<details>
<summary>索引快照结构（new_list.json / new_rules.json）</summary>

`new_list.json` 为 flk 远端索引快照，结构为 `{"total", "fetched", "rows": [...]}`，`rows` 内是新版 API 的原始行（`bbbs` 为法规主键，`zdjgCodeId` 用于地方性法规的省份归属）。`new_rules.json` 为部门规章索引快照，结构为 `{"generated", "sources", "total", "items": [...]}`，`items` 每项含 `id/source/title_raw/url/date[/sub]`。

索引快照与文档树不完全一致；引用法规请以 `markdown/` 文档树为准。

</details>

## 常用法律直达

以下文件均已核实存在且 `status: "有效"`（截至 2026-12-20）：

| 法律 | 文件 | 施行日期 |
| --- | --- | --- |
| 宪法（2018 年修正文本） | [markdown/宪法/中华人民共和国宪法（2018年修正文本）.md](markdown/宪法/中华人民共和国宪法（2018年修正文本）.md) | 2018-03-11 |
| 民法典 | [markdown/法律/中华人民共和国民法典.md](markdown/法律/中华人民共和国民法典.md) | 2021-01-01 |
| 刑法 | [markdown/法律/中华人民共和国刑法（2020）.md](markdown/法律/中华人民共和国刑法（2020）.md) | 2021-03-01 |
| 公司法 | [markdown/法律/中华人民共和国公司法（2023）.md](markdown/法律/中华人民共和国公司法（2023）.md) | 2024-07-01 |
| 劳动合同法 | [markdown/法律/中华人民共和国劳动合同法.md](markdown/法律/中华人民共和国劳动合同法.md) | 2013-07-01 |
| 劳动法 | [markdown/法律/中华人民共和国劳动法.md](markdown/法律/中华人民共和国劳动法.md) | 2018-12-29 |
| 个人信息保护法 | [markdown/法律/中华人民共和国个人信息保护法.md](markdown/法律/中华人民共和国个人信息保护法.md) | 2021-11-01 |
| 数据安全法 | [markdown/法律/中华人民共和国数据安全法.md](markdown/法律/中华人民共和国数据安全法.md) | 2021-09-01 |
| 网络安全法 | [markdown/法律/中华人民共和国网络安全法（2025）.md](markdown/法律/中华人民共和国网络安全法（2025）.md) | 2026-01-01 |
| 食品安全法 | [markdown/法律/中华人民共和国食品安全法（2025）.md](markdown/法律/中华人民共和国食品安全法（2025）.md) | 2025-12-01 |
| 电子商务法 | [markdown/法律/中华人民共和国电子商务法.md](markdown/法律/中华人民共和国电子商务法.md) | 2019-01-01 |
| 消费者权益保护法 | [markdown/法律/中华人民共和国消费者权益保护法.md](markdown/法律/中华人民共和国消费者权益保护法.md) | 2014-03-15 |
| 个人所得税法 | [markdown/法律/中华人民共和国个人所得税法.md](markdown/法律/中华人民共和国个人所得税法.md) | 2019-01-01 |
| 税收征收管理法 | [markdown/法律/中华人民共和国税收征收管理法.md](markdown/法律/中华人民共和国税收征收管理法.md) | 2015-04-24 |
| 社会保险法 | [markdown/法律/中华人民共和国社会保险法.md](markdown/法律/中华人民共和国社会保险法.md) | 2018-12-29 |
| 行政处罚法 | [markdown/法律/中华人民共和国行政处罚法.md](markdown/法律/中华人民共和国行政处罚法.md) | 2021-07-15 |
| 民事诉讼法 | [markdown/法律/中华人民共和国民事诉讼法（2023）.md](markdown/法律/中华人民共和国民事诉讼法（2023）.md) | 2024-01-01 |
| 刑事诉讼法 | [markdown/法律/中华人民共和国刑事诉讼法.md](markdown/法律/中华人民共和国刑事诉讼法.md) | 2018-10-26 |
| 专利法 | [markdown/法律/中华人民共和国专利法.md](markdown/法律/中华人民共和国专利法.md) | 2021-06-01 |
| 著作权法 | [markdown/法律/中华人民共和国著作权法.md](markdown/法律/中华人民共和国著作权法.md) | 2021-06-01 |

同名多版本时，基础文件名可能是历史版（如《公司法》基础文件为已修改版，现行版带年份后缀）；引用前先比较各版本的 `status` / `effective_date`。

## 按主题查找

**AI / 数据**：

```bash
grep -rlE '^title: ".*(个人信息|数据安全|网络安全|网络数据)' markdown/法律 markdown/行政法规 --include='*.md'
```

[个人信息保护法](markdown/法律/中华人民共和国个人信息保护法.md) · [数据安全法](markdown/法律/中华人民共和国数据安全法.md) · [网络安全法（2025）](markdown/法律/中华人民共和国网络安全法（2025）.md) · [网络数据安全管理条例](markdown/行政法规/网络数据安全管理条例.md)

**劳动**：

```bash
find markdown -type f -name '*劳动*.md' | sort
```

[劳动法](markdown/法律/中华人民共和国劳动法.md) · [劳动合同法](markdown/法律/中华人民共和国劳动合同法.md) · [劳动合同法实施条例](markdown/行政法规/中华人民共和国劳动合同法实施条例.md) · [工会法](markdown/法律/中华人民共和国工会法.md)

**公司 / 市场监管**：

```bash
grep -rlE '^status: "有效"' markdown/法律 --include='*.md' | grep -E '(公司|反不正当竞争|反垄断|广告法)'
```

[公司法（2023）](markdown/法律/中华人民共和国公司法（2023）.md) · [反不正当竞争法（2025）](markdown/法律/中华人民共和国反不正当竞争法（2025）.md) · [反垄断法](markdown/法律/中华人民共和国反垄断法.md) · [广告法](markdown/法律/中华人民共和国广告法.md)

**税务**：

```bash
grep -rlE '^title: ".*(税|发票)' markdown/法律 markdown/行政法规 --include='*.md'
```

[个人所得税法](markdown/法律/中华人民共和国个人所得税法.md) · [税收征收管理法](markdown/法律/中华人民共和国税收征收管理法.md) · [增值税法](markdown/法律/中华人民共和国增值税法.md)

## 查询配方

完整 9 类只读配方（按名称找文件、按条文行首锚定检索、按日期筛、状态过滤统计、主题检索、组合筛选元数据、按 `id` 回溯）见 [SKILL.md](SKILL.md)。常用三条：

- 按发布年份筛选：`grep -rlE '^publish: "2025-0[1-6]-' markdown --include='*.md' | wc -l`
- 某类型的有效文件：`grep -rl '^status: "有效"' markdown/法律 --include='*.md'`
- 正文关键词：`grep -rl '食品安全' markdown --include='*.md'`

<details>
<summary>组合筛选元数据（类型 + 状态 + 日期，只读 Python）</summary>

```bash
python3 - <<'PY'
import glob, re
for p in sorted(glob.glob('markdown/法律/*.md')):
    head = open(p, encoding='utf-8').read(4096)
    fm = dict(re.findall(r'^([a-z_]+): "(.*)"$', head, re.M))
    if fm.get('status') == '有效' and fm.get('publish', '').startswith('2025-'):
        print(f"{fm['publish'][:10]}\t{fm['title']}\t{p}")
PY
```

</details>

## 数据来源与更新机制

| 来源 | 覆盖 | 目录 |
| --- | --- | --- |
| [国家法律法规数据库](https://flk.npc.gov.cn) | 宪法、法律、行政法规、监察法规、司法解释、地方性法规及各类决定（flk 同步范围全量） | `markdown/` 除部门规章外全部 |
| 国家发展改革委「发展改革委令」 | 部门规章 | `markdown/部门规章/` |
| 商务部「规章」 | 部门规章 | `markdown/部门规章/` |
| 公安部「规章」 | 部门规章 | `markdown/部门规章/` |

每日 06:00（Asia/Shanghai）自动执行同步流水线：抓取远端索引 → 下载新增法规正文 → 刷新存量法规的时效性状态（`update_status.py`）。部门规章的废止标记走独立流程：`find_repeals.py` 只读抽取废止条款生成拟标记清单 → 人工过目 → `apply_repeals.py` 写入 `status: 已废止`、`repealed_by`、`repealed_date`。

## 时效性与效力等级速查

`status` 四态：

| 值 | 含义 |
| --- | --- |
| `有效` | 现行文本，可引用 |
| `已修改` | 历史版本，已被后续修订取代 |
| `已废止` | 失效，文件保留但不可作为现行依据 |
| `尚未生效` | 已发布、施行日在未来 |

`status` 为空或 `"7"`（未映射状态码）视为未知，不能当作有效；必要时用 frontmatter 的 `url` 查官方页面。效力位阶（宪法 > 法律 > 行政法规 > 地方性法规 / 规章 等）请以库内[《中华人民共和国立法法》](markdown/法律/中华人民共和国立法法.md)原文为准，本 README 不另行转述。

## 相关项目与资源

**官方**：

- [国家法律法规数据库](https://flk.npc.gov.cn)（本库数据来源）
- [中国人大网英文法律库](http://www.npc.gov.cn/zgrdw/englishnpc/Law/Integrated_index.html)（法律与行政法规英译本）
- [国家规章库](https://www.gov.cn/zhengce/xxgk/gjgzk/index.htm)（部门规章与地方政府规章）

**社区项目**（形态与规模以各自仓库为准）：

- [Theonefkguy/Chinese-Laws](https://github.com/Theonefkguy/Chinese-Laws)：Markdown + SQLite 索引，含历史版本与废止关系
- [tlgzs/china-law-search](https://github.com/tlgzs/china-law-search)：SQLite + FastAPI + MCP 的离线检索
- [lawtext/laws](https://github.com/lawtext/laws)：在线文库，原始文件来自 flk
- [lexifina/china-law](https://github.com/lexifina/china-law)：每次生效一个 commit 的 law history
- [THUboran/china-law-mcp](https://github.com/THUboran/china-law-mcp)：MCP 检索 + 引用核验
- [senrylee/chinese-laws](https://huggingface.co/datasets/senrylee/chinese-laws)（Hugging Face）：含党内规范性文件的大规模语料
- [13098806890/laws-data](https://github.com/13098806890/laws-data)：抓取流水线 + 法考模式

**译本**：[中国人大网英文法律库](http://www.npc.gov.cn/zgrdw/englishnpc/Law/Integrated_index.html)、[PKULaw English](https://www.pkulaw.com/english)、[China Law Translate](https://www.chinalawtranslate.com)。本库为中文原文，不含译本。

## FAQ

**国家法律法规数据库是什么？是官网吗？**
是。flk.npc.gov.cn 由全国人大常委会办公厅建立维护，是中国法律法规的官方在线数据库；本仓库的数据即从该官方数据库同步。

**flk.npc.gov.cn 有 API 吗？**
官方未公开承诺 API；本仓库通过其页面接口抓取（脚本内置限速），并把索引快照保存在 `new_list.json` / `new_rules.json`。想要稳定的本地检索，直接 clone 本仓库即可。

**法律法规数据怎么离线使用 / 下载？**
`git clone https://github.com/whthomas/china-laws.git` 即得全部 3.2 万+ 部法规的 Markdown 文本，离线可用 `grep` / `find` 检索（见[快速开始](#快速开始)）；单部法规另有 frontmatter 里的官方 Word/HTML/PDF 下载链接。

**数据多久更新？**
每日 06:00（Asia/Shanghai）自动同步并刷新时效性状态；本页数字标注了对应的「截至」日期。

**已废止的法规还在吗？**
在。已废止文件保留在库并标 `status: "已废止"`（截至 2026-12-20 共 3,474 条），便于查历史版本与废止沿革；引用前必须核对 `status`。

**有英文版吗？**
没有，本库只有中文原文。英译本见[中国人大网英文法律库](http://www.npc.gov.cn/zgrdw/englishnpc/Law/Integrated_index.html)、[PKULaw English](https://www.pkulaw.com/english) 等译本资源。

**可以商用吗？**
法规文本数据来自官方公开页面，仅供学习研究使用，请勿用于商业用途；仓库的脚本与文档以 MIT 开源。正式引用以官方发布为准。

**中国现行有效法律有多少部？**
据[中国人大网《现行有效法律目录（306件）》](http://www.npc.gov.cn/npc/c2597/c5854/c5855/202611/P020261116508927780567.pdf)（2026-11-16 发布），截至 2026-11-06（十四届全国人大常委会第二十五次会议闭幕）现行有效法律 306 件。本库 `markdown/法律` 下 `status: "有效"` 的文件截至 2026-12-20 为 316 个：这里是数据文件数，统计口径与官方「件」不同（含修正案、修改决定等单独文件），数字仅供参考。

**Agent 怎么引用？**
引用时附上 `markdown/...` 文件路径、条文原文与 frontmatter 的 `url`（官方详情页）；判断现行有效以 `status: "有效"` 为准。完整规范见 [SKILL.md](SKILL.md)。

## English

**What it is.** An open Chinese law dataset and an offline mirror of China's official law database: synced daily from the National Database of Laws and Regulations — the NPC's official database at flk.npc.gov.cn — plus ministerial rules from NDRC, MOFCOM and MPS. One Markdown file per law, with structured YAML frontmatter: no database, no runtime; grep is the query engine.

**Coverage.** 32,600+ documents as of 2026-12-20: Constitution, statutes (法律), administrative regulations, supervisory regulations, judicial interpretations, local regulations across 31 provincial-level regions, plus ministerial rules; status distribution and per-type counts in [数据一览](#数据一览).

**Quick start.** `git clone https://github.com/whthomas/china-laws.git`, then `find markdown -name '*keyword*.md'` / `grep` the text; see [快速开始](#快速开始).

**Metadata fields.** `id`, `title`, `office`, `publish`, `effective_date`, `type`, `status`, `url`, official download links; repealed ministerial rules carry `repealed_by`/`repealed_date`. See [数据格式](#数据格式).

**Status values.** `有效` (in force) · `已修改` (superseded/historic) · `已废止` (repealed) · `尚未生效` (not yet in force); empty or `"7"` = unknown. Always check `status` before citing.

**English translations.** Not included — Chinese originals only. Try the [NPC English law database](http://www.npc.gov.cn/zgrdw/englishnpc/Law/Integrated_index.html), [PKULaw English](https://www.pkulaw.com/english) or [China Law Translate](https://www.chinalawtranslate.com).

**License.** Scripts and docs are MIT; the law texts follow the source sites' public terms of use and are for study/research, not commercial use.

## 注意事项

- **已废止法规仍在库中**：不能因为文件存在就认为有效，引用前必须看 `status`。
- **`status` 为空或 `"7"` 不代表有效**：必要时用 `url` 查官方页面。
- **同名多版本常见，基础文件名不一定是现行版**：同一标题的多个版本通过 `（发布年份）`、`_<id前8位>` 等文件名后缀区分，检索时先列出所有匹配文件，再比较元数据。
- **日期需前缀匹配且可能为空**：筛选时用前缀匹配，不能仅凭日期判断现行有效。
- **以 `markdown/` 文档树为准**：不要把本 README、`repeal_candidates.md`、`script/` 文档或索引快照当作法规正文；索引快照与文档树不完全一致。
- **上游标题偶有漂移**：本地标题以实际文档为准，`verify_all.py` 对此仅告警、不自动同步。
- **抓取脚本内置限速与重试**，请合理使用，避免对源站造成压力。

### 写操作守则

- **默认只读**：只使用 `find` / `grep` / `python3` 读取与引用，不修改文件；不要在共享主检出上运行写入型脚本（如 `fetch_new_laws.py`、`update_status.py`、`apply_repeals.py`、`fetch_new_rules.py`）。
- **主检出由定时任务维护**：项目维护方的主检出（`main` 分支）每天 06:00（Asia/Shanghai）自动 `git pull`。不要在其上提交、切换分支、变基或手动 pull，也不要运行长驻任务；需要较新数据时接受最多一天延迟，或申请独立副本。
- **确需修改时另开独立副本与分支**：clone 到其他目录后新建分支再改，不要直接向 `main` 提交或推送。

## 说明 · 许可

- 数据来源为国家法律法规数据库、国家发展改革委、商务部、公安部公开页面，仅供学习研究使用，请勿用于商业用途；正式引用以官方发布为准。
- 本仓库的脚本与文档以 [MIT License](LICENSE) 开源。法规文本数据来自国家法律法规数据库，其使用遵循来源网站的公开使用条款，不在 MIT 许可范围内。
