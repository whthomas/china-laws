#!/usr/bin/env python3
"""抓取部门规章正文，直接写入 markdown/部门规章/。

new_rules.json 由 fetch_new_rules_list.py 生成。已存在于文档树的 id 自动跳过，
因此中断后重跑即可续传；--dry-run 只统计待抓取量。

正文抽取判定为“附件无文本层/扫描件”的条目是永久失败，记入
script/rules_no_text.json，后续默认跳过，不计入 fail、不导致非 0 退出；
用 --retry-no-text 可忽略跳过表重试，成功入库后自动从表中移除。
"""
import datetime
import json
import os
import re
import sys

import md_tree
import rule_source

TYPE_DIR = os.path.join(md_tree.MD_ROOT, "部门规章")
NO_TEXT_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules_no_text.json")


def today():
    return datetime.date.today().isoformat()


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


def load_no_text():
    if not os.path.exists(NO_TEXT_TABLE):
        return {"updated": "", "items": []}
    data = json.load(open(NO_TEXT_TABLE, encoding="utf-8"))
    items = [item for item in data.get("items") or [] if item.get("id")]
    return {"updated": data.get("updated") or "", "items": items}


def save_no_text(table):
    table["updated"] = today()
    table["items"].sort(key=lambda item: item.get("id", ""))
    text = json.dumps(table, ensure_ascii=False, indent=1) + "\n"
    md_tree.write_atomic(NO_TEXT_TABLE, text)
    os.chmod(NO_TEXT_TABLE, 0o644)


def record_no_text(table, item, reason):
    entry = {
        "id": item["id"],
        "title": item.get("title_raw") or item["id"],
        "url": item["url"],
        "source": item.get("source", ""),
        "reason": reason,
        "recorded": today(),
    }
    table["items"] = [x for x in table["items"] if x.get("id") != item["id"]] + [entry]
    save_no_text(table)


def drop_no_text(table, law_id):
    before = len(table["items"])
    table["items"] = [x for x in table["items"] if x.get("id") != law_id]
    if len(table["items"]) != before:
        save_no_text(table)
        return True
    return False


def main():
    dry = "--dry-run" in sys.argv
    retry_no_text = "--retry-no-text" in sys.argv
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
    table = load_no_text()
    table_ids = {entry["id"] for entry in table["items"]}

    # 已手工/重试入库的 id 不再需要跳过
    if not dry:
        stale = [entry for entry in table["items"] if entry["id"] in have]
        if stale:
            table["items"] = [entry for entry in table["items"] if entry["id"] not in have]
            save_no_text(table)
            table_ids = {entry["id"] for entry in table["items"]}
            print(f"跳过表清理已入库 {len(stale)} 条", flush=True)

    table_known = {item["id"] for item in items if item["id"] in table_ids}
    todo = [item for item in items
            if item.get("id") not in have and (retry_no_text or item.get("id") not in table_ids)]
    if limit is not None:
        todo = todo[:limit]
    print(f"待抓取: {len(todo)}（new_rules.json 共 {len(items)} 条，文档树已有 {len(have)} 条）", flush=True)
    if retry_no_text:
        print(f"跳过表已知无文本层 {len(table_known)} 条（--retry-no-text 本次重试）", flush=True)
    else:
        print(f"已知无文本层跳过 {len(table_known)} 条", flush=True)
    if dry:
        for item in todo[:10]:
            print("  -", item.get("title_raw"))
        return

    ok = fail = skipped = no_text = 0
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
            if drop_no_text(table, item["id"]):
                table_ids.discard(item["id"])
                print(f"[{n}/{len(todo)}] ok {os.path.relpath(path, md_tree.MD_ROOT)}（已从跳过表移除）", flush=True)
            else:
                print(f"[{n}/{len(todo)}] ok {os.path.relpath(path, md_tree.MD_ROOT)}", flush=True)
        except rule_source.NoTextLayer as exc:
            record_no_text(table, item, "官网附件为扫描件/图片版，无文本层")
            table_ids.add(item["id"])
            no_text += 1
            print(f"[{n}/{len(todo)}] NO-TEXT {item.get('title_raw')} | {exc}（已写入跳过表）",
                  file=sys.stderr, flush=True)
        except Exception as exc:  # noqa: BLE001 - 临时失败不阻塞其余条目
            fail += 1
            failed.append((item.get("title_raw") or item["id"], item["url"], str(exc)))
            print(f"[{n}/{len(todo)}] FAIL {item.get('title_raw')} | {exc}", file=sys.stderr, flush=True)

    known_total = len({item["id"] for item in items if item["id"] in table_ids})
    print(f"完成: ok={ok} fail={fail} skip={skipped} no-text={no_text} known={known_total}", flush=True)
    if failed:
        print(f"临时失败 {len(failed)} 条（重跑本脚本会自动重试）:", flush=True)
        for title, url, err in failed[:20]:
            print(f"  - {title}\n    {url}\n    {err}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
