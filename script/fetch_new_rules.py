#!/usr/bin/env python3
"""抓取部门规章正文，直接写入 markdown/部门规章/。

new_rules.json 由 fetch_new_rules_list.py 生成。已存在于文档树的 id 自动跳过，
因此中断后重跑即可续传；--dry-run 只统计待抓取量。
"""
import json
import os
import re
import sys

import md_tree
import rule_source

TYPE_DIR = os.path.join(md_tree.MD_ROOT, "部门规章")


def title_key(title, publish):
    """跨数据源去重键：标题（统一括号/空白）+ 发布年份。"""
    text = (title or '').replace('（', '(').replace('）', ')')
    text = re.sub(r'\s+', '', text).replace('《', '').replace('》', '')
    return text, (publish or '')[:4]


def existing_index():
    ids, keys = set(), set()
    if not os.path.isdir(TYPE_DIR):
        return ids, keys
    for dirpath, _, filenames in os.walk(TYPE_DIR):
        for fn in filenames:
            if not fn.endswith(".md"):
                continue
            path = os.path.join(dirpath, fn)
            with open(path, encoding="utf-8", newline="") as f:
                fm, _ = md_tree.parse(f.read())
            if not fm:
                continue
            if fm.get("id"):
                ids.add(fm["id"])
            keys.add(title_key(fm.get("title"), fm.get("publish")))
    return ids, keys


def main():
    dry = "--dry-run" in sys.argv
    source = None
    limit = None
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--source" and i + 1 < len(args):
            source = args[i + 1]
        elif arg == "--limit" and i + 1 < len(args):
            limit = int(args[i + 1])

    if not os.path.exists(md_tree.NEW_RULES):
        print("缺少 new_rules.json，请先运行 python3 script/fetch_new_rules_list.py", file=sys.stderr)
        sys.exit(2)
    snapshot = json.load(open(md_tree.NEW_RULES, encoding="utf-8"))
    items = snapshot.get("items") or []
    if source:
        items = [item for item in items if item.get("source") == source]
    have, have_keys = existing_index()
    todo = [item for item in items if item.get("id") not in have]
    if limit is not None:
        todo = todo[:limit]
    print(f"待抓取: {len(todo)}（new_rules.json 共 {len(items)} 条，文档树已有 {len(have)} 条）", flush=True)
    if dry:
        for item in todo[:10]:
            print("  -", item.get("title_raw"))
        return
    if not todo:
        return

    ok = fail = skipped = 0
    failed = []
    for n, item in enumerate(todo, 1):
        try:
            law = rule_source.fetch_rule(item)
            law["id"] = item["id"]
            key = title_key(law["title"], law["publish"])
            if key in have_keys:
                skipped += 1
                print(f"[{n}/{len(todo)}] skip 已存在同标题同年份: {law['title']}", flush=True)
                continue
            path = md_tree.unique_path(TYPE_DIR, law)
            md_tree.write_atomic(path, md_tree.render(law))
            have_keys.add(key)
            ok += 1
            print(f"[{n}/{len(todo)}] ok {os.path.relpath(path, md_tree.MD_ROOT)}", flush=True)
        except Exception as exc:  # noqa: BLE001 - 单条失败不阻塞其余条目
            fail += 1
            failed.append((item.get("title_raw") or item["id"], item["url"], str(exc)))
            print(f"[{n}/{len(todo)}] FAIL {item.get('title_raw')} | {exc}", file=sys.stderr, flush=True)

    print(f"完成: ok={ok} fail={fail} skip={skipped}", flush=True)
    if failed:
        print(f"失败 {len(failed)} 条（重跑本脚本会自动重试）:", flush=True)
        for title, url, err in failed[:20]:
            print(f"  - {title}\n    {url}\n    {err}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
