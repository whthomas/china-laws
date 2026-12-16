# 法律条款更新脚本使用说明

本目录存放法律条款更新流水线的全部脚本，用于把[国家法律法规数据库](https://flk.npc.gov.cn)（flk.npc.gov.cn）以及国家发展改革委、商务部、公安部公开栏目中的部门规章同步到本地。

## 设计：markdown/ 文档树是唯一数据源

每条法规的全部元数据都以 YAML frontmatter 保存在对应的 Markdown 文件里，更新流水线直接读写文档树：

- 新法规抓取成功后立即落盘为一个 md 文件，格式与存量文件完全一致；
- 时效性状态变化通过原地改写 frontmatter 的 `status` 行同步；
- 断点续传以文件为单位：某条法规抓取成功 = 文档树中存在对应 md 文件，重跑自动跳过；
- flk 的辅助状态文件是 `new_list.json`（约 12MB）：远端全量索引快照，用于判断"哪些是新增法规"和刷新时效性状态，不存正文。
- 部门规章的辅助状态文件是 `new_rules.json`：发改委/商务部/公安部规章索引快照，用于判断新增和刷新 status，不存正文。

### 公共模块 md_tree.py

frontmatter 解析/渲染、id ↔ bbbs 转换、文件命名与省份归属规则、文档树 id 索引扫描等公共逻辑都集中在这里，各脚本 `import md_tree` 复用，保证新增文件与存量树格式逐字节一致。

省份归属优先级：`zdjgCodeId` 省份码（权威）→ `MANUAL_PROV` 手工表 → 机关名/标题的省份前缀 → `CITY2PROV` 城市归属表（327 个市/自治州/盟，2026-09 上游对市级法规改打 `zdjgCodeId=9999` 后的主要兜底；仍无法归属时入 `地方性法规/未识别省份/`）。市/自治州级机关名（如"杭州市人民代表大会常务委员会"）经 `CITY2PROV` 解析，县级法规按 `MANUAL_PROV` 逐条维护。

部门规章的 `id` 不使用 flk 的 bbbs：规则为 `<source>-<详情页 URL 文件名去扩展名>`（`source` 为 `ndrc`、`mofcom` 或 `mps`；公安部详情页 URL 只有 `?id=N` 这一 token，故直接取 `mps-<N>`），`scan_ids()` 会跳过 `type: 部门规章` 的文件，避免混入 flk 的 id 索引。

## 前置条件

- Python ≥ 3.8（仅依赖标准库，无需安装第三方包）
- 可访问 `flk.npc.gov.cn`、`www.ndrc.gov.cn`、`www.mofcom.gov.cn`、`app.mps.gov.cn` 的网络环境

脚本通过自身所在位置定位仓库根目录（`script/` 的上一级），**在任意工作目录下执行均可**；下文命令以仓库根目录为执行目录示例。

## 流水线总览

| 顺序 | 脚本 | 输入 | 输出 | 耗时 |
| --- | --- | --- | --- | --- |
| ① | `fetch_new_list.py` | 远端列表 API | `new_list.json` | 数分钟 |
| ② | `fetch_new_laws.py` | `new_list.json` + `markdown/` | 新法规 md 文件直接写入 `markdown/` | 视新增量而定，大批量可达数小时 |
| ①' | `fetch_new_rules_list.py` | 发改委/商务部/公安部列表页 | `new_rules.json` | 约 30–40 秒 |
| ②' | `fetch_new_rules.py` | `new_rules.json` + `markdown/部门规章/` + `rules_no_text.json` | 新规章 md 文件 | 视新增量而定；逐条限速 1.5s |
| ③' | `find_repeals.py`（只读） | `markdown/部门规章/` + `approved_repeals.json` | `repeal_candidates.md` 拟标记清单（不入库） | 约 1 秒 |
| ④' | `apply_repeals.py --apply`（③' 清单人工过目后） | `approved_repeals.json` + `markdown/部门规章/` | 被废止文件的 status / repealed_by / repealed_date | 约 1 秒 |
| ③ | `update_status.py` | `new_list.json` + `new_rules.json` + `markdown/` | 原地刷新两类 md 的 status | 1–2 分钟 |
| ④ | `verify_all.py`（可选） | `new_list.json` + `new_rules.json` + `markdown/` | 校验报告 | 1–2 分钟 |

`supervise_crawl.py` 是 ② 的监督包装，可选，适合无人值守场景。

## 快速开始

```bash
python3 script/fetch_new_list.py           # ① 抓取全量列表
python3 script/fetch_new_laws.py --dry-run # ② 先看待抓取量（不下载）
python3 script/fetch_new_laws.py           # ② 实际抓取，直接写入 markdown/
python3 script/update_status.py            # ③ 刷新存量法规时效性状态
python3 script/verify_all.py               # ④ 最终校验（可选）
```

部门规章单独同步：

```bash
python3 script/fetch_new_rules_list.py        # ①' 抓取发改委/商务部规章索引
python3 script/fetch_new_rules.py --dry-run   # ②' 先看待抓取量
python3 script/fetch_new_rules.py             # ②' 抓取正文，写入 markdown/部门规章/
python3 script/find_repeals.py                  # ③' 只读扫描废止条款 → repeal_candidates.md（汇报「新增候选」，不自动落盘）
python3 script/apply_repeals.py --apply         # ④' 按批准清单落盘「已废止」（幂等；新候选须先人工过目）
python3 script/update_status.py               # ③ 同时刷新 flk 与部门规章
python3 script/verify_all.py                  # ④ 全库校验
```

② 耗时过长或经常卡死时，改用监督模式：

```bash
python3 script/supervise_crawl.py
```

## 部门规章数据源（发改委 / 商务部 / 公安部）

部门规章不在 flk 收录范围内，由三个官方栏目补充：

| source | 栏目 | 入口 | 抓取范围 |
| --- | --- | --- | --- |
| `ndrc` | 国家发展改革委 → 政务公开 → 政策 → 发展改革委令 | <https://www.ndrc.gov.cn/xxgk/zcfb/fzggwl/> | 栏目全部分页（2026-12-02 快照 221 条委令，另有 6 条新闻稿不纳入；含 2017 年第 11 号令、2026 年第 49 号令） |
| `mofcom` | 商务部 → 政府信息公开 → 规章 | <https://www.mofcom.gov.cn/zfxxgk/zc/gz/index.html> | 规章库全部条目（快照 152 条，栏目检索范围为现行有效） |
| `mps` | 公安部 → 信息公开 → 规章 | <https://app.mps.gov.cn/gdnps/zc/list.jsp> | 规章栏目全部条目（2026-12-09 快照 62 条，栏目检索范围为现行有效；含《公安机关办理刑事案件程序规定》《公安机关办理行政案件程序规定》等） |

- `fetch_new_rules_list.py`：抓取三站列表，写入 `new_rules.json`（`{generated, sources, total, items}`；每项含 `id/source/title_raw/url/date[/sub]`）。
- `fetch_new_rules.py`：按 `id` 断点续传，逐条抓详情并写入 `markdown/部门规章/`。`--dry-run` 预览；`--source ndrc|mofcom|mps` 只跑单站；`--limit N` 限制条数；`--retry-no-text` 忽略无文本层跳过表重试。已存在的 `id` 自动跳过；不同源标题（统一全/半角括号与空白）和发布年份相同的视为同一条，先入库者优先；无文本层条目记入 `script/rules_no_text.json` 并默认跳过。
- 三站请求间隔均 ≥1.5s，带普通浏览器 UA，失败重试 3 次；不绕过验证码/登录，不使用镜像站。

### id 规则

`<source>-<详情页 URL 文件名去扩展名>`，示例：

- 发改委 2026 年第 49 号令：`ndrc-t20261022_1408298`
- 商务部 2014 年第 3 号令：`mofcom-art_d59944d4f06047b1879eedb3c94c6578`
- 公安部令第 176 号：`mps-10576548`

来源前缀 + URL token 稳定、可回溯，且不会与 flk 的 `urlencode(base64(bbbs))` 冲突。

### frontmatter 约定

沿用同一组字段，差异：

- `type` 固定为 `部门规章`；
- `publish` / `effective_date` 取自详情页公告或商务部规章副标题（“YYYY年M月D日公布……自……起施行”），不是列表页的网站发布时间；
- `status`：商务部“规章”与公安部“规章”栏目检索范围均为现行有效，写 `有效`；公安部条目若 `effective_date` 晚于当天则写 `尚未生效`（栏目会在施行日前就挂出新规章，如 2026-06 公布、2027-01-01 施行的《公安机关人民警察证使用管理规定》），`update_status.py` 每次按本地 `effective_date` 重算，施行日一到自动翻为 `有效`；发改委“发展改革委令”栏目不提供时效性，留空，不臆测“已废止/已修改”。被废止的规章由 `apply_repeals.py` 按批准清单写 `已废止`，并加 `repealed_by`（废止它的文件 id）+ `repealed_date`（废止生效日），这两个可选字段紧跟 `status`、仅在有值时出现（见下文「部门规章废止标记」）；
- `url` 为详情页；`download_link_word` / `download_link_pdf` 填页面内可下载的 Word/PDF 附件；OFD 仅用于解析正文，不写入下载字段；
- 正文优先详情页 HTML；只有附件时按 OFD > DOCX > DOC > PDF 选择可解析格式。公安部规章的正文取自检索接口的 `htmlContent`，题注（`fbt`，含令号与修正沿革）补为正文首段；`htmlContent` 前置的「目 录 + 章节标题列表」会被剔除（长标题折行产生的残片一并跳过）。OFD/PDF 用标准库解析，DOCX 用 `zipfile` + XML。扫描件/图片版没有文本层时记入 `script/rules_no_text.json`，默认跳过，不计 fail、不写半截文件（2026-12-02 快照 5 条，见下节）。

### 已知限制：无文本层跳过表

官网有 5 条部门规章只提供扫描件/图片版 PDF（无文本层），标准库无法抽取正文。脚本把它们视为永久失败，记入 `script/rules_no_text.json`（随仓库提交），后续默认跳过，不计入 fail、不导致非 0 退出：

| id | 标题 | 来源 |
| --- | --- | --- |
| `ndrc-t20250930_1400839` | 政府粮食储备安全风险事项报告管理办法（试行）2025 年第 32 号令 | 发改委 |
| `ndrc-t20130117_960748` | 粉煤灰综合利用管理办法 2013 年第 19 号令 | 发改委 |
| `ndrc-t20120308_960739` | 中央投资项目招标代理资格管理办法 2012 年第 13 号令 | 发改委 |
| `ndrc-t20110812_960733` | 规章和规范性文件清理结果 2011 年第 10 号令 | 发改委 |
| `mofcom-art_6e9895da81ea46098b25fc52f21c4f47` | 跨境服务贸易特别管理措施（负面清单）等 2 个 2024 年版负面清单 | 商务部 |

表结构为 `{"updated", "items": [{"id", "title", "url", "source", "reason", "recorded"}]}`。默认运行输出会单独显示“已知无文本层跳过 N 条”；超时、HTTP 错误、解析异常仍按临时失败重试 3 次，并在结束时 exit 1。

- 查看跳过表：`cat script/rules_no_text.json`
- 重试全部：`python3 script/fetch_new_rules.py --retry-no-text`；成功入库的 id 自动从表中移除，仍无文本层的会更新 `recorded`。
- 只试单站/单条：`--retry-no-text --source ndrc|mofcom --limit 1`（`--limit` 取过滤后待抓取列表的前 N 条）。
- 官网出文本版后恢复：先 `python3 script/fetch_new_rules_list.py` 刷新索引（若详情页 URL 变化，id 也会变化），再 `python3 script/fetch_new_rules.py --retry-no-text`；成功后对应表项自动消失。若新条目有新的 id，正常跑 `fetch_new_rules.py` 即可入库。
- 表中 id 若已手工入库，下次运行会先自动清理该表项（输出“跳过表清理已入库 N 条”）。

### 部门规章废止标记：find_repeals.py → 人工过目 → apply_repeals.py

发改委栏目不提供时效性，被后续令废止的规章 status 会一直为空。处理分两步，**先出清单、人工过目、再落盘**，不自动写：

```bash
python3 script/find_repeals.py                         # ① 只读扫描 → repeal_candidates.md
python3 script/find_repeals.py --json /tmp/draft.json  # 可选：导出批准清单格式草稿
#   人工过目：删去不成立的条目，保留到 script/approved_repeals.json
python3 script/apply_repeals.py                        # ② 预览将改动的文件
python3 script/apply_repeals.py --apply                #    落盘
```

**① `find_repeals.py`（只读）**

- 只读扫描 `markdown/部门规章/*.md` 的正文与附则，抽取「《X》（…令 YYYY 年第 N 号）同时废止」及变体（同时废止 / 予以废止 / 自行废止 / 自…起废止 / 废止《…》等），一句多目标按目标拆行；
- 依次按令号、标题匹配库内文件，匹配不到再看 `markdown/` 其他类型目录（只记录路径，不标）；每条给出高/低置信度及原因；
- 输出仓库根目录的 `repeal_candidates.md`（`--out` 可改；已加入 `.gitignore`），含拟标记清单（每行带原句可核）、新增候选、未匹配废止句、被多部令废止的文件和低置信度条目；**不修改任何 md 文件**；
- 与 `script/approved_repeals.json` 对照：已匹配行标〔已标〕〔已批准待落盘〕〔新候选〕〔已排除〕，stdout 汇总「批准清单 N 条：已标 a，已批准待落盘 b，已排除 d，新增候选 c」并逐条列出新增候选——每周同步只跑这一步，有新增候选时写进汇报给人工，不自动落盘；
- `--json PATH` 把已匹配行导出为批准清单格式草稿（全部候选），人工删去不成立的再存为批准清单；
- 已知盲区：决定类文件「附件 2 废止目录」的表格在 PDF 提取后列序错乱、字符交错（如 2026 年第 45 号令附件 2），无法可靠解析，不纳入；主文「现决定废止《X》等 N 件规章（附件 1）」里的目标会命中，但标「低」并注明「原文含等N件」。

**批准清单 `script/approved_repeals.json`**

`{"updated", "note", "items": [{"id", "title", "repealed_by", "repealed_date", "conf"}], "rejected": [{"id", "title", "reason"}]}`：`items` 是批准落盘的条目——`id` 为被废止文件的 frontmatter id，`repealed_by` 为废止它的文件 id，`repealed_date` 为废止生效日 `YYYY-MM-DD`，`title` / `conf` 仅供阅读；`rejected` 是人工核过不成立的条目（含原因），只为让 `find_repeals.py` 不再把它们当「新增候选」反复提示，不落盘。首批 items 50 条 = 2026-12-02 清单的高置信度 21 条 + 人工核过的低置信度 29 条，rejected 4 条（见 `note`）。

**② `apply_repeals.py`**

- 按批准清单在 `markdown/部门规章/` 定位文件，frontmatter 写 `status: "已废止"`（与 flk 时效性映射同一写法）、`repealed_by`、`repealed_date`，正文与其余字段原样回写；重跑幂等，三字段已一致的跳过；
- 默认预览，`--apply` 才写盘；任一条无法定位（id 不存在、title 不符、repealed_by 不是部门规章库内 id、日期格式错误）则整体不写、非 0 退出；
- 落盘后 `update_status.py` 不再按索引刷新这些文件的 status，`verify_all.py` 改为核对标记自洽（status 已废止、日期格式、repealed_by 指向库内 id）；`fetch_new_rules.py` 只写新 id，不会覆盖已有文件。

### 与 flk 四步一起跑

先跑 flk 的 ①②，再跑部门规章的 ①'②'，最后统一跑 ③④：

```bash
python3 script/fetch_new_list.py
python3 script/fetch_new_laws.py
python3 script/fetch_new_rules_list.py
python3 script/fetch_new_rules.py
python3 script/find_repeals.py            # 只读，汇报新增候选（不在批准清单里的）
python3 script/update_status.py
python3 script/verify_all.py
```

`update_status.py` 对 flk 条目用 `new_list.json`、对部门规章用 `new_rules.json` 刷新 status；`verify_all.py` 对两类都做 frontmatter/回环/正文非空检查，并分别与各自索引交叉核对。

## 各脚本详细说明

### ① fetch_new_list.py — 抓取全量法规列表

```bash
python3 script/fetch_new_list.py
```

- 调用 `flk.npc.gov.cn` 的列表 API 分页抓取全量法规索引：每页 500 条，页间限速 0.6s，单页失败自动重试 5 次（退避递增）；
- API 对 offset ≥ 30,000 的深分页固定返回 500，因此总量超过 30,000 时自动切换反序分页从尾部补抓，两段合并去重；若合并后仍不足 total 则报错退出（重跑即可）；
- 按 `bbbs`（法规主键）去重后写入 `new_list.json`（结构为 `{"total", "fetched", "rows": [...]}`）；
- 输出只含元数据，**不含正文**。

### ② fetch_new_laws.py — 下载新增法规正文，直接写入文档树

```bash
python3 script/fetch_new_laws.py [--dry-run]
```

对比 `new_list.json` 与文档树的 id 索引找出新增法规，逐条下载正文并立即写为一个 md 文件：

- **主路线**：`download/pc` 接口换取带签名的 OSS 地址下载 docx，纯标准库解析 `word/document.xml` 提取段落（含表格）；
- **兜底路线**：`flfgDetails` → `previewLink` → flkofd reader 按页提取 OFD 文本；
- 内置网宿 WAF 的 302/JS 质询处理（线程本地 cookie + 重定向路径重放）；2 线程并发，每条随机延时 0.6–1.2s，socket 60s 超时，单条最多重试 4 次；
- 写入采用临时文件 + 原子替换，目录/命名/frontmatter 格式与存量树完全一致（规则见 `md_tree.py`）；
- **断点续传**：已存在于文档树的条目自动跳过，中断后直接重跑；
- `--dry-run` 只统计并展示待抓取条目，不发起下载；
- 存在失败条目时结束时列出明细并以非 0 退出，重跑会自动重试失败项。

### supervise_crawl.py — 爬虫监督（可选，配合 ②）

```bash
python3 script/supervise_crawl.py [target]
```

包裹 `fetch_new_laws.py` 运行：若 10 分钟无新的成功条目则 SIGKILL 强杀，冷却 30s 后重启，直至达到目标条数。

- `target` 为可选的目标条数；缺省时自动取当前待抓取条数（`new_list.json` 中不在文档树里的条数，启动时计算一次）；
- 进度即文档树中的文件数，爬虫被强杀不丢数据；
- 连续 3 轮重启无任何新进展则停止监督并报错，避免对永久性失败无限循环。

### ③ update_status.py — 刷新时效性状态

```bash
python3 script/update_status.py
```

用 `new_list.json` 的最新状态刷新 flk 存量法规的时效性（有效/已修改/已废止/尚未生效；新库无时效性标记的决定类条目置空），并用 `new_rules.json` 刷新部门规章的 status；带 `repealed_by` 的部门规章（已按批准清单标已废止）不刷新，单独计入「按批准清单已废止」：

- 原地更新 frontmatter 的 `status` 行，正文与其余字段原样回写——除该行外与原文件逐字节一致（`verify_all.py` 的回环校验可证实）；
- 同时报告"新库有而本地缺失"的条数（提示运行 ② 补抓）；
- flk 的 `id` 无法解码、或任一类 frontmatter 解析失败时判非 0 退出。

### ④ verify_all.py — 一致性校验（可选）

```bash
python3 script/verify_all.py
```

对文档树做全量校验：

- **树自洽**：frontmatter 完整可解析、字段齐全、id 唯一、重新渲染与原文逐字节一致（防格式漂移）、正文非空；
- **flk 条目**：id 可解码回 bbbs，与 `new_list.json` 交叉核对 status（不一致判失败，③ 可修复）；title 不一致仅告警——上游标题本身存在漂移（如给失效决定追加“（失效）”后缀、修订笔误等），本地标题以实际文档为准，不自动同步；
- **部门规章条目**：id 符合 `ndrc-*` / `mofcom-*` 规则，与 `new_rules.json` 的 status 交叉核对；索引中不存在的 id 告警；带 `repealed_by` 的文件不与索引比对，改为核对标记自洽——status 为已废止、`repealed_date` 为 YYYY-MM-DD、`repealed_by` 指向库内 id；
- 新库有而树中缺失的条目计数并给出示例（告警不判失败，抓取失败/待抓取属正常状态）；
- 全部通过打印 `全部通过 ✓` 并以 0 退出。

## 常见问题

- **② 中断了要重来吗？** 不用。已写成功的文件都在树里，直接重跑只处理缺失项。
- **② 长时间卡住不动？** 改用 `python3 script/supervise_crawl.py` 监督模式，卡死会自动强杀重启。
- **误删了几个 md 文件？** 重跑 ②（该条不在树中即视为待抓取，会自动补抓），随后跑一遍 ③④。
- **status 与官网不一致？** 跑 ① 刷新索引，再跑 ③。
- **部门规章某条失败？** 扫描件/图片版无文本层现在会写入 `script/rules_no_text.json` 并默认跳过；临时失败（超时/HTTP/解析异常）才计入失败列表，重跑会自动重试。需要重试跳过表时用 `--retry-no-text`。不要用来源不明的镜像站替代。
- **想要 JSON 格式的全量数据？** frontmatter 就是结构化元数据（每文件一条记录）；如需单一 JSON，可自行遍历 `markdown/` 用 `md_tree.parse` 聚合导出。

## 注意事项

- 数据来源为国家法律法规数据库、国家发展改革委、商务部公开页面，仅供学习研究使用，请勿用于商业用途；正式引用以官方发布为准。
- 发改委“发展改革委令”是历史栏目，不提供时效性；早期少量条目的详情页只有公告/短决定，正文以页面实际公开内容为准。
- 脚本已内置限速与重试，请合理使用，避免对源站造成压力。
