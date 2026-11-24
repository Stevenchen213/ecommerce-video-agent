"""把人工簇标签铺到每个镜头，生成 asset_index 片段（prod4）。

用法：python build_index_lib.py --tag tierA --clusters clusters_tierA.json --tags tags_prod4.py --product-map 紫米饼=五黑桑葚紫米饼,桑葚干=桑葚干/桑葚丸
"""
import argparse, importlib.util, json, re
from pathlib import Path

WORK = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\library")

PRODUCT_BY_DIR = {
    "五黑桑葚紫米饼": "疆小娃 五黑桑葚紫米饼",
    "桑葚干": "疆小娃 桑葚干/桑葚丸",
    "小米山药八珍糕": "疆小娃 小米山药八珍糕",
    "秋梨膏": "疆小娃 秋梨膏/梨膏块",
}


def load_tags(path):
    spec = importlib.util.spec_from_file_location("tagsmod", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.TAGS


def infer_product(desc, d):
    if "紫米饼" in desc:
        return "疆小娃 五黑桑葚紫米饼"
    if "八珍糕" in desc:
        return "疆小娃 小米山药八珍糕"
    if "梨膏" in desc:
        return "疆小娃 秋梨膏/梨膏块"
    if any(k in desc for k in ("黑丸", "桑葚")):
        return "疆小娃 桑葚干/桑葚丸"
    return PRODUCT_BY_DIR.get(d, d)


def slug(s):
    return re.sub(r"[^\w\u4e00-\u9fa5]+", "", s)[:6]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--clusters", required=True)
    ap.add_argument("--tags", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    shots = json.loads((WORK / f"shots_{args.tag}.json").read_text(encoding="utf-8"))
    cl = json.loads((WORK / args.clusters).read_text(encoding="utf-8"))["clusters"]
    tags = load_tags(args.tags)
    out = []
    miss = 0
    for c in cl:
        t = tags.get(c["cid"])
        if not t:
            miss += 1
            continue
        desc, fn, subj, size, move, flags = t
        for i in c["members"]:
            s = shots[i]
            d = s["file"].split("/")
            prod = infer_product(desc, d[1])
            out.append(dict(
                id=f"JD_{slug(d[1])}_{i+1:03d}",
                file=s["file"], start=s["start"], end=s["end"], duration=s["dur"],
                desc=desc,
                tags=[prod, desc],
                tags4=dict(function=fn, subject=subj, size=size, move=move),
                quality_flags=flags,
                product=prod, reject=bool([f for f in flags if "废镜" in f or "过暗" in f]),
                source="manual_cluster",
            ))
    out.sort(key=lambda x: x["file"])
    p = WORK / args.out
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写出 {len(out)} 条 → {p}")
    if miss:
        print(f"未打标簇 {miss} 个（已跳过）")
    import collections
    print("function:", dict(collections.Counter(x["tags4"]["function"] for x in out)))
    print("subject:", dict(collections.Counter(x["tags4"]["subject"] for x in out)))


if __name__ == "__main__":
    main()
