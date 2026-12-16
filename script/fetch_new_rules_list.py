#!/usr/bin/env python3
"""抓取部门规章索引（发改委“发展改革委令”+ 商务部“规章”+ 公安部“规章”），保存为 new_rules.json。"""
import datetime
import json
import os
import tempfile

import rule_source

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "new_rules.json")


def write_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main():
    ndrc = rule_source.ndrc_list_items()
    print(f"发改委发展改革委令: {len(ndrc)} 条")
    mofcom = rule_source.mofcom_list_items()
    print(f"商务部规章: {len(mofcom)} 条")
    mps = rule_source.mps_list_items()
    print(f"公安部规章: {len(mps)} 条")
    items = ndrc + mofcom + mps
    write_json(OUT, {
        "generated": datetime.date.today().isoformat(),
        "sources": {
            "ndrc": {"name": "国家发展改革委 发展改革委令", "url": rule_source.NDRC_LIST},
            "mofcom": {"name": "商务部 规章", "url": "https://www.mofcom.gov.cn/zfxxgk/zc/gz/index.html"},
            "mps": {"name": "公安部 规章", "url": rule_source.MPS_LIST},
        },
        "total": len(items),
        "items": items,
    })
    print(f"已写入 {os.path.relpath(OUT, ROOT)}: {len(items)} 条")
    hit49 = [x for x in items if x["source"] == "ndrc" and "2026年第49号" in x["title_raw"]]
    if hit49:
        print("49 号令:", hit49[0]["title_raw"], hit49[0]["url"], hit49[0]["id"])


if __name__ == "__main__":
    main()
