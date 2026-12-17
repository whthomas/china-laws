---
name: china-laws
description: >-
  当需要查找中国法律法规原文、按条文检索或判断法规是否现行有效时使用。
---

# china-laws — 中国法律法规原文库

## 快速上手

- 本地主检出：`/home/longxia/dev/agent/luxsynthesis/china-laws`（分支 `main`），直接只读使用。下文查询配方都从该目录执行，每个配方代码块已带 `cd`。
- 找某部法律：按名称 `find markdown -type f -name '*关键词*.md'`。
- 引某条原文：在目标文件上 `grep -nP '^\s*第X条'`（X 用中文数字，如 `第五百七十七条`）。
- 判断是否现行有效：读 frontmatter 的 `status`；只有 `有效` 是现行文本，`已修改` / `已废止` / `尚未生效` / 空 / `"7"` 都不能直接当作现行有效条文引用。
- 回答引用时给出 `markdown/...` 文件路径、条文原文和 frontmatter 的 `url`（官方详情页）；正式用途以官方发布为准。

## 仓库与更新

- 内容：从[国家法律法规数据库](https://flk.npc.gov.cn)（flk.npc.gov.cn）同步的宪法、法律、行政法规、司法解释、地方性法规等，另补充国家发展改革委、商务部、公安部三站的部门规章。每部法规一个 Markdown 文件，frontmatter 存元数据，正文为官方原文。
- 本地路径：`/home/longxia/dev/agent/luxsynthesis/china-laws`（`main` 分支，文档树在 `markdown/`）。
- 远端：`https://github.com/whthomas/china-laws`（本地 `origin` 为 `git@github.com:whthomas/china-laws.git`）。
- 更新机制：每天 06:00（Asia/Shanghai）自动对主检出执行 `git pull`，数据持续增长。本 skill 的数量均为截至 2026-12-16 的快照，现场数量以命令结果为准。
- 取数方式：本地主检出优先，直接读，无需数据库、服务或第三方依赖（`find` / `grep` / `python3` 足够）。仅当本地目录不存在或需要独立副本时，clone 到其他目录（如 `/tmp/china-laws`）：

  ```bash
  git clone https://github.com/whthomas/china-laws.git /tmp/china-laws
  ```

  使用备用克隆时，把下文命令里的路径替换为克隆目录。
- 不相关目录：独立仓库 `~/dev/agent/luxsynthesis/china-laws-web` 是 Web 前端，不含法规数据；主检出的实验分支 `feat/landing-page` 与数据无关。都不要动。

## 数据概况（截至 2026-12-16）

- 总量：截至 2026-12-16 约 32,540 条（`markdown/**/*.md`；复核精确值 32,540；每日 pull 会增长）。
- 已废止：截至 2026-12-16 约 3,464 条（`status: "已废止"`；复核精确值 3,464；文件仍保留在库中）。
- 覆盖范围：12 个顶层类别目录；地方性法规按 31 个省级行政区 + `未识别省份` 拆分，共 32 个子目录。
- 发布 / 施行时间跨度：`publish` 最早 1950-01-01、最新 2026-11-24；`effective_date` 最早 1899-12-31（1 条异常值）、最晚 2027-04-01（未来施行日）。
- 部门规章 428 条：发改委 `ndrc` 216、商务部 `mofcom` 150、公安部 `mps` 62；另有 5 条官方仅扫描件无文本层未入库（记录在 `script/rules_no_text.json`）。

类型分布（截至 2026-12-16 快照）：

| 顶层目录（= `type`） | 条数 |
| --- | ---: |
| 地方性法规 | 27,219 |
| 修改、废止的决定 | 2,283 |
| 司法解释 | 866 |
| 行政法规 | 853 |
| 法律 | 497 |
| 部门规章 | 428 |
| 有关法律问题和重大问题的决定 | 188 |
| 法规性决定 | 168 |
| 法律解释 | 27 |
| 宪法 | 7 |
| 监察法规 | 3 |
| 未分类 | 1 |
| **合计** | **32,540** |

效力状态分布（截至 2026-12-16 快照）：

| `status` | 条数 | 含义 / 注意 |
| --- | ---: | --- |
| `"有效"` | 17,698 | 现行有效 |
| `"已修改"` | 8,643 | 已被修改的历史版本，不作为现行文本引用 |
| `"已废止"` | 3,464 | 已废止，文件仍保留 |
| `""`（空） | 2,591 | 上游无时效性标注（多为决定类、发改委规章）；不等于有效 |
| `"尚未生效"` | 96 | 施行日在未来 |
| `"7"` | 48 | 上游状态码未映射，视为未知，需查官方来源 |

## 目录与文件组织

```text
/home/longxia/dev/agent/luxsynthesis/china-laws/
├── markdown/                    # 唯一数据源（只在这里检索）
│   ├── 宪法/
│   ├── 法律/
│   ├── 行政法规/
│   ├── 监察法规/
│   ├── 司法解释/
│   ├── 地方性法规/
│   │   ├── 北京市/
│   │   ├── 上海市/
│   │   ├── ...                # 共 31 个省级行政区目录
│   │   └── 未识别省份/         # 6 条未能归属省份的地方性法规
│   ├── 部门规章/                # 发改委令、商务部规章、公安部规章
│   ├── 修改、废止的决定/
│   ├── 有关法律问题和重大问题的决定/
│   ├── 法规性决定/
│   ├── 法律解释/
│   └── 未分类/
├── new_list.json                # flk 远端索引快照（无正文，非文档树替代品）
├── new_rules.json               # 部门规章索引快照（无正文）
├── repeal_candidates.md         # 部门规章拟废止候选清单（人工审核前，不是最终状态）
├── script/                      # 更新流水线脚本与说明（用法见 script/README.md）
├── README.md
└── LICENSE
```

- 路径规则：一般类型为 `markdown/<类型>/<文件名>.md`；地方性法规为 `markdown/地方性法规/<省份>/<文件名>.md`。
- 文件命名：取法规标题；非法字符 `/ \ : * ? " < > |` 及控制字符替换为 `_`，最长 80 字符。同一目录重名时依次追加 `（发布年份）`、`_<id前8位>`、`_2` 等；没有发布年份时追加 `_1`。因此**文件名可能不等于 `title` 字段**（例如 `_1`、`（2025）` 后缀）。
- 单文件格式：YAML frontmatter（`---` 包裹）+ 一级标题 `# <title>` + 官方正文。全部文件为 UTF-8、LF 换行、无 BOM；frontmatter 的字符串值用双引号（JSON 风格转义）。
- 检索时只跑 `markdown/`，不要把仓库根目录的 `README.md`、`repeal_candidates.md`、`script/` 文档当成法规。

单文件示例：

```markdown
---
id: "..."
title: "中华人民共和国食品安全法"
office: "全国人民代表大会常务委员会"
publish: "2025-09-12 00:00:00"
effective_date: "2025-12-01 00:00:00"
type: "法律"
status: "有效"
url: "https://flk.npc.gov.cn/detail?..."
download_link_word: ""
download_link_html: ""
download_link_pdf: ""
---

# 中华人民共和国食品安全法

（正文……）
```

### frontmatter 字段

| 字段 | 说明 |
| --- | --- |
| `id` | 唯一 ID（全库无重复）。flk 条目：`urlencode(base64(bbbs 的 ASCII 十六进制串))`；部门规章条目：`<source>-<详情页 URL token>`，`source` 为 `ndrc` / `mofcom` / `mps`（公安部为 `mps-<N>`）。 |
| `title` | 法规标题，不含版本年份后缀；可能被多个版本的文件共用，且与文件名不一定相同。 |
| `office` | 发布机关。 |
| `publish` | 发布日期。多数为 `"YYYY-MM-DD 00:00:00"`，部门规章为 `"YYYY-MM-DD"`，少数为 `"YYYY-MM-DD 23:00:00"`；也可能为空。 |
| `effective_date` | 施行日期，格式同 `publish`；可能为空，也可能晚于当前日期。 |
| `type` | 类型，与一级目录名一致（`法律`、`行政法规`、`地方性法规`、`司法解释`、`部门规章` 等）。 |
| `status` | 时效性：`"有效"` / `"已修改"` / `"已废止"` / `"尚未生效"` / `""`（无标注）/ `"7"`（未映射的未知值）。 |
| `url` | 官方详情页链接，用于引用溯源。 |
| `download_link_word` / `download_link_html` / `download_link_pdf` | 官方文档下载链接，可能为空字符串。 |
| `repealed_by` | 可选，仅出现在 51 条已废止部门规章上：废止它的文件的 `id`。 |
| `repealed_date` | 可选，同上：废止生效日 `YYYY-MM-DD`。 |

### 条文写法

- 条号用中文数字，常见形式为 `第五百七十七条　当事人一方……`（条号后多为全角空格 U+3000）。
- 格式并不完全统一：部分文件（尤其司法解释和部分地方性法规）会把条号单独成行（如 `　　第一条` 换行后接正文），也有行首缩进。因此下面的 `grep` 配方用 `^\s*` 兼容行首空白；条号单独成行时加 `-A1` 读取下一行。
- 正文里也会出现对其他条文的引用（如“依照本法第五百七十七条规定”），所以检索条文时用 `^` 锚定行首。
- 存在 `第X条之Y` 形式（共 53 行），检索这一类时把条号写全或使用更宽的 `第[一二三四五六七八九十百千万零〇两0-9]+条` 模式。

## 查询配方

以下命令均已在 2026-12-16 的主检出上实际只读运行验证（退出码均为 0，除非另有说明）；命中数为当时结果。所有命令只读，不会修改仓库。

### 1. 按法律名找文件

模糊查找（示例：食品安全法相关文件，8 个命中）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
find markdown -type f -name '*食品安全法*.md' | sort
```

精确文件名查找（示例：民法典，1 个命中）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
find markdown -type f -name '中华人民共和国民法典.md'
```

### 2. 按条文检索（引某条原文）

普通法律（示例：民法典第五百七十七条，行 2513，1 条命中）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -nP '^\s*第五百七十七条' 'markdown/法律/中华人民共和国民法典.md'
```

条号单独成行的情况（示例：司法解释第一条，命中 1 条，输出 2 行）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -nP -A1 '^\s*第一条' 'markdown/司法解释/人民法院在线调解规则.md'
```

### 3. 判断是否现行有效 / 读元数据

查看单个版本的关键元数据（示例：食品安全法 2025 版，5 行输出）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -E '^(title|publish|effective_date|status|url):' 'markdown/法律/中华人民共和国食品安全法（2025）.md'
```

同名多版本对比（示例：食品安全法 4 个版本；基础文件名 `中华人民共和国食品安全法.md` 是 2021 年 `已修改` 版，现行版是 `（2025）.md` 的 `有效` 版）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
for f in markdown/法律/中华人民共和国食品安全法*.md; do
  printf '%s\t' "$f"
  grep -m1 '^status:' "$f"
done
```

### 4. 按发布 / 施行日期筛

按日期前缀匹配年份和月份（示例：2025 年上半年发布 941 条、施行 1,225 条；去掉 `| wc -l` 即列出文件路径）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rlE '^publish: "2025-(0[1-6])-' markdown --include='*.md' | wc -l
grep -rlE '^effective_date: "2025-(0[1-6])-' markdown --include='*.md' | wc -l
```

也可按单日或单年前缀筛，例如把正则换成 `^publish: "2025-12-27` 或 `^publish: "2025-`；因为时间部分不一致（`00:00:00` / `23:00:00` / 无时间），不要写死完整时间戳。

### 5. 按效力状态过滤与统计

全库状态分布（6 行输出）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rh '^status:' markdown --include='*.md' | sort | uniq -c | sort -rn
```

列出某一状态下某个类别的文件（示例：现行有效法律 316 条、已废止法律 35 条）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rl '^status: "有效"' markdown/法律 --include='*.md' | wc -l
grep -rl '^status: "已废止"' markdown/法律 --include='*.md' | sort
```

### 6. 按主题找相关法规（示例：食品安全）

按文件名/标题关键词（示例：包含“食品”的文件，151 个命中）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
find markdown -type f -name '*食品*.md' | sort
```

按正文全文关键词（示例：正文含“食品安全”，1,109 个文件命中）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rl '食品安全' markdown --include='*.md' | wc -l
```

主题检索并同时看效力状态（示例：法律目录中正文含“食品安全”的 19 个文件）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rl '食品安全' markdown/法律 --include='*.md' | while IFS= read -r f; do
  printf '%s\t' "$f"
  grep -m1 '^status:' "$f"
done
```

### 7. 统计类操作

全库文件数（32540）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
find markdown -type f -name '*.md' | wc -l
```

按顶层类别统计（12 行）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
for d in markdown/*/; do
  printf '%s\t%s\n' "$(basename "$d")" "$(find "$d" -type f -name '*.md' | wc -l)"
done | sort -k2,2nr
```

按省份统计地方性法规（32 行，含 `未识别省份`）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
for d in markdown/地方性法规/*/; do
  printf '%s\t%s\n' "$(basename "$d")" "$(find "$d" -type f -name '*.md' | wc -l)"
done | sort -k2,2nr
```

### 8. 组合筛选元数据（类型 + 状态 + 日期）

示例：`markdown/法律/` 中 2025 年发布且 `status` 为 `有效` 的法规（21 行，TSV：发布日期、标题、路径）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
python3 - <<'PY'
import glob, re
for p in sorted(glob.glob('markdown/法律/*.md')):
    head = open(p, encoding='utf-8').read(4096)
    fm = dict(re.findall(r'^([a-z_]+): "(.*)"$', head, re.M))
    if fm.get('status') == '有效' and fm.get('publish', '').startswith('2025-'):
        print(f"{fm['publish'][:10]}\t{fm['title']}\t{p}")
PY
```

frontmatter 最多约 1,701 字符，读取前 4096 字符足够解析；按需修改 `glob` 路径、状态值或日期前缀即可。

### 9. 按 `id` 回溯文件（例如解析 `repealed_by`）

按 id 找文件（示例：食品安全法 2025 版，1 个命中）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rl '^id: "N2I1YTc2ZDA0NjE3NDVhMDhkM2Y5NjQ5MTZiODdlZjM%3D"' markdown --include='*.md'
```

按被引用 id 找废止它的规章（示例：`ndrc-t20230824_1360043`，命中 `markdown/部门规章/粮食质量安全监管办法.md`）：

```bash
cd /home/longxia/dev/agent/luxsynthesis/china-laws
grep -rl '^id: "ndrc-t20230824_1360043"' markdown --include='*.md'
```

## 数据注意点

- **已废止法规仍在库中**：3,464 条 `status: "已废止"` 文件不会被删除，正文仍可读。不能因为文件存在就认为有效，引用前必须看 `status`。其中 51 条已废止部门规章额外带 `repealed_by` / `repealed_date`；其余已废止条目没有废止依据链接，只有状态标记。
- **状态值有特殊值**：2,591 条 `status` 为空（主要是 `修改、废止的决定`、`有关法律问题和重大问题的决定` 以及 166 条发改委规章），空值不等于有效；48 条 `status: "7"` 是上游未映射码（47 条为修改/废止决定，1 条为地方性法规废止决定），按未知处理，必要时用 `url` 查官方页面。
- **同名多版本常见**：`title` 字段不含版本后缀（复核时 7,060 组同名 `title` 覆盖 16,463 个文件）；同一目录重名通过文件名后缀 `（发布年份）`、`_<id前8位>` 区分。基础文件名不一定是现行版（如《食品安全法》的基础文件是 2021 年 `已修改` 版，现行版是 `（2025）.md`）。找某部法律时先列出所有匹配文件，再比较 `publish` / `effective_date` / `status`。
- **文件名可能被截断或替换字符**：非法字符替换为 `_` 且最长 80 字符，复核时有 9,467 个文件的文件名与 `title` 不一致。另有 2 个文件的 `title` 含转义换行 `\n`（文件名中变成 `_`，如 `markdown/地方性法规/山西省/山西省人大常委会关于大气污染物_和水污染物环境保护税适用税额的决定.md`），用完整标题匹配可能漏掉，可改用短关键词分段搜。按名称找不到时，用 `grep -rl '^title: ".*关键词.*"' markdown --include='*.md'` 或正文关键词检索。
- **日期字段不完整且格式混杂**：`publish` 有 4,187 条为空（地方性法规 4,065、有关决定 122），`effective_date` 有 8,109 条为空（地方性法规 7,470、行政法规 581、部门规章 56、有关决定 2）；部门规章多为 `YYYY-MM-DD`，个别历史条目带 `23:00:00`，因此筛选要用前缀匹配，不能假定完整时间戳。另有 103 个文件施行日晚于 2026-12-16（其中 96 个 `尚未生效`，7 个状态为空），不要仅凭日期判断现行有效。
- **编码与简繁**：全部文件为 UTF-8、LF、无 BOM，官方原文以简体中文为主；复核时仅发现 1 个文件含个别繁体字（`markdown/地方性法规/四川省/凉山彝族自治州文明行为促进条例.md` 中的“與”），引用时保持原文，不要自行改字。
- **索引快照与文档树不完全一致**：`new_list.json`（31,806 条）比 flk 文档树少 306 条（旧版本/下架条目等），`new_rules.json` 为 436 条而入库 428 条（含 5 条无文本层未入库）。一律以 `markdown/` 文档树为准，不要用 JSON 索引判断法规是否存在；`repeal_candidates.md` 是待人工审核的候选清单，不能当作最终废止状态。
- **正文结构**：每个文件都有非空正文和一级标题 `# <title>`；正文可能先出现目录、题注，再出现条文章节，检索时注意只匹配行首条号，避免命中目录中的“第一章”或条文间的引用。

## 使用守则（写操作与主检出）

- **默认只读**：只做 `find` / `grep` / `python3` 读取、读取文件和引用，不修改主检出中的任何文件；不要在主检出运行写入/刷新脚本（如 `script/fetch_new_laws.py`、`script/update_status.py`、`script/apply_repeals.py`、`script/fetch_new_rules.py` 等）。
- **主检出由定时任务维护**：`/home/longxia/dev/agent/luxsynthesis/china-laws` 每天 06:00（Asia/Shanghai）自动 `git pull`。不要在主检出切换分支、提交、变基、手动 pull，也不要跑长驻或写入型任务；需要较新数据时接受最多一天的延迟，或申请独立副本。
- **确需修改时开新分支，绝不直接动 `main` 与主检出工作区**：在独立克隆/工作区中新建分支再改，例如：

  ```bash
  git clone https://github.com/whthomas/china-laws.git /tmp/china-laws-work
  cd /tmp/china-laws-work
  git switch -c <your-branch>
  ```

  不要直接向 `main` 提交或推送，不碰 `feat/landing-page` 分支，不碰 `~/dev/agent/luxsynthesis/china-laws-web`。修改前先看 `script/README.md` 了解数据格式和流水线约定。
- **引用与合规**：法规文本来自官方公开页面，仅供学习研究使用；引用时附上文件路径和 `url`，正式法律意见或商业用途以官方发布为准。
