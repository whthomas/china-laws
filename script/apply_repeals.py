#!/usr/bin/env python3
"""按批准清单把被废止的部门规章标为已废止（写回 frontmatter）。

输入 script/approved_repeals.json：find_repeals.py 出的拟标记清单经人工过目后保留的条目，
每项含目标文件 id / title、废止它的文件 id（repealed_by）、废止生效日（repealed_date）。
对每条，在 markdown/部门规章/ 定位 id 对应的文件，frontmatter 写入：
    status: "已废止"      与 flk 时效性映射（md_tree.STATUS_MAP）同一写法
    repealed_by:          废止它的文件 id，与 frontmatter id 同格式
    repealed_date:        废止生效日 YYYY-MM-DD
正文与其余字段原样回写。重跑幂等：三个字段已一致的文件跳过。
update_status.py / verify_all.py 对带 repealed_by 的文件不再按索引刷新、核对 status。

默认只预览；加 --apply 才写盘。批准清单有任一条无法定位（id 不存在、title 不符、
repealed_by 不是部门规章库内 id、日期格式错误）则整体不写、非 0 退出。

用法:
    python3 script/apply_repeals.py            # 预览将改动的文件
    python3 script/apply_repeals.py --apply    # 落盘
"""
import json
import os
import re
import sys

import md_tree

APPROVED = os.path.join(md_tree.ROOT, "script", "approved_repeals.json")
DEPT_DIR = os.path.join(md_tree.MD_ROOT, md_tree.RULE_TYPE)
REPEALED = "已废止"
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def load_approved():
    with open(APPROVED, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items") or []
    seen = set()
    for item in items:
        for key in ("id", "title", "repealed_by", "repealed_date"):
            if not item.get(key):
                sys.exit(f"批准清单条目缺 {key}: {item}")
        if not DATE_RE.fullmatch(item["repealed_date"]):
            sys.exit(f"批准清单 repealed_date 不是 YYYY-MM-DD: {item}")
        if item["id"] in seen:
            sys.exit(f"批准清单重复 id: {item['id']}")
        seen.add(item["id"])
    return items


def load_tree():
    """部门规章 id -> (path, frontmatter, body)。"""
    tree = {}
    for fn in sorted(os.listdir(DEPT_DIR)):
        if not fn.endswith(".md"):
            continue
        path = os.path.join(DEPT_DIR, fn)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        fm, body = md_tree.parse(text)
        if fm is None:
            sys.exit(f"frontmatter 无法解析: {path}")
        if fm.get("id") in tree:
            sys.exit(f"部门规章 id 重复: {fm.get('id')}")
        tree[fm.get("id")] = (path, fm, body)
    return tree


def main():
    apply = "--apply" in sys.argv[1:]
    items = load_approved()
    tree = load_tree()
    errors, changes = [], []
    done = 0
    for item in items:
        entry = tree.get(item["id"])
        if not entry:
            errors.append(f"{item['id']} 在 markdown/部门规章/ 无对应文件")
            continue
        path, fm, body = entry
        rel = os.path.relpath(path, md_tree.MD_ROOT)
        if fm.get("title") != item["title"]:
            errors.append(f"{rel}: title 与批准清单不符（清单 {item['title']!r}，文件 {fm.get('title')!r}）")
            continue
        if item["repealed_by"] not in tree:
            errors.append(f"{rel}: repealed_by={item['repealed_by']} 不是部门规章库内的 id")
            continue
        want = {"status": REPEALED, "repealed_by": item["repealed_by"],
                "repealed_date": item["repealed_date"]}
        if all(fm.get(k) == v for k, v in want.items()):
            done += 1
            continue
        changes.append((path, fm, body, want))
        print(f"{rel}: status {fm.get('status') or '空'} -> 已废止, "
              f"repealed_by {fm.get('repealed_by') or '空'} -> {want['repealed_by']}, "
              f"repealed_date {fm.get('repealed_date') or '空'} -> {want['repealed_date']}")
    if errors:
        for err in errors:
            print("错误:", err, file=sys.stderr)
        sys.exit(1)
    if apply:
        for path, fm, body, want in changes:
            fm.update(want)
            md_tree.write_atomic(path, md_tree.render(fm, body))
    verb = "已写入" if apply else "待写入"
    suffix = "" if apply or not changes else "（预览模式，加 --apply 落盘）"
    print(f"批准清单 {len(items)} 条：{verb} {len(changes)}，已一致跳过 {done}{suffix}")


if __name__ == "__main__":
    main()
