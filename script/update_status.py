#!/usr/bin/env python3
"""用索引快照刷新文档树的时效性状态（frontmatter 的 status 字段）。

- flk 条目：用 new_list.json 的 sxx 刷新；
- 部门规章条目：用 new_rules.json 的 status 刷新（商务部规章栏目为现行有效，
  发改委委令栏目不提供时效性，status 留空）；带 repealed_by 的文件已按批准清单
  （script/approved_repeals.json）标为已废止，status 以 repealed_by 为准，不再随索引刷新。
  公安部规章（source=mps）的索引项不带 status，改按本地 effective_date 重算
  「尚未生效 / 有效」，使施行日一到能自动翻转。
原地更新 markdown 文件：除 status 行外与原文件逐字节一致。
"""
import datetime
import json
import os
import sys

import md_tree


def load_rules():
    if not os.path.exists(md_tree.NEW_RULES):
        return {}
    data = json.load(open(md_tree.NEW_RULES, encoding="utf-8"))
    return {item["id"]: item for item in data.get("items") or [] if item.get("id")}


def mps_status(effective_date):
    """公安部规章：栏目只收现行有效规章，但施行日之前应为「尚未生效」。"""
    eff = (effective_date or "")[:10]
    if eff and eff > datetime.date.today().isoformat():
        return "尚未生效"
    return "有效"


def main():
    rows = {r["bbbs"]: r for r in json.load(open(md_tree.NEW_LIST, encoding="utf-8"))["rows"]}
    rules = load_rules()
    scanned = updated = nomatch = badid = parsefail = 0
    rule_scanned = rule_updated = rule_unlisted = rule_pinned = 0
    seen = set()
    changes = []
    for dirpath, _, filenames in os.walk(md_tree.MD_ROOT):
        for fn in sorted(filenames):
            if not fn.endswith(".md"):
                continue
            path = os.path.join(dirpath, fn)
            with open(path, encoding="utf-8", newline="") as f:
                text = f.read()
            fm, body = md_tree.parse(text)
            if fm is None:
                parsefail += 1
                print("frontmatter 无法解析:", path, file=sys.stderr)
                continue
            if fm.get("type") == md_tree.RULE_TYPE:
                rule_scanned += 1
                if fm.get("repealed_by"):
                    rule_pinned += 1
                    continue
                item = rules.get(fm.get("id"))
                if not item:
                    rule_unlisted += 1
                    continue
                new_status = item.get("status")
                if not new_status and item.get("source") == "mps":
                    new_status = mps_status(fm.get("effective_date"))
                if new_status and new_status != fm.get("status"):
                    changes.append((path, fm.get("status"), new_status))
                    fm["status"] = new_status
                    md_tree.write_atomic(path, md_tree.render(fm, body))
                    rule_updated += 1
                continue
            scanned += 1
            bbbs = md_tree.bbbs_of_id(fm.get("id") or "")
            if not bbbs:
                badid += 1
                continue
            seen.add(bbbs)
            r = rows.get(bbbs)
            if not r:
                nomatch += 1
                continue
            new_status = md_tree.STATUS_MAP.get(r.get("sxx"))
            if new_status is None or new_status == fm.get("status"):
                continue
            changes.append((path, fm.get("status"), new_status))
            fm["status"] = new_status
            md_tree.write_atomic(path, md_tree.render(fm, body))
            updated += 1

    missing = [r for b, r in rows.items() if b not in seen]
    print(f"扫描 {scanned} 个文件 | status 更新 {updated} | 新库无对应 {nomatch} "
          f"| id 无法解码 {badid} | 解析失败 {parsefail}")
    if rule_scanned:
        print(f"部门规章扫描 {rule_scanned} 个 | status 更新 {rule_updated} "
              f"| 索引无对应 {rule_unlisted} | 按批准清单已废止 {rule_pinned}")
    for p, old, new in changes[:20]:
        print(f"  {old or '空'} -> {new}  {os.path.relpath(p, md_tree.MD_ROOT)}")
    if len(changes) > 20:
        print(f"  ...（共 {len(changes)} 条变更）")
    if missing:
        print(f"新库有而本地缺失 {len(missing)} 条：运行 fetch_new_laws.py 抓取")
    sys.exit(0 if parsefail == 0 else 1)


if __name__ == "__main__":
    main()
