"""按参考片的叙事语法，从素材索引里抓取镜头并生成可跑的分镜脚本。

思路：把「四维标签」再映射到剪辑用的三个新维度
  beat  : 这一镜在片子里干什么（钩子/亮相/细节/配料/口感/背书/福利/场景/CTA）
  pace  : 它能撑多长（快切 S / 中 M / 长 L）
  room  : 画面有没有留白压字幕
然后按脚本的节拍逐句挑镜，带多样性约束（不连取同一条源片、不重复景别）。

用法：
  python pick_shots.py --beats beats_八珍糕.json --index asset_index_jiangxiaowa.json --out script.yaml
"""
import argparse, json, re, random
from pathlib import Path

# ---- beat 规则：由现有 function/subject/desc 推导 ----
TASTE_WORDS = ("吃", "咬", "咀嚼", "试吃", "喝")
DETAIL_WORDS = ("掰", "撕", "剖", "断面", "切面", "切片", "剪", "撕开", "掰开", "特写")
INGRED_WORDS = ("配料", "原料", "成分", "碗", "罐装", "粉", "丝", "果", "豆", "芝麻", "红枣", "莲", "山药", "枇杷", "梨")
INGRED_ACT = ("泡水", "冲泡", "冲开", "晕开", "倒入", "倾倒", "洒", "下锅", "熬", "倒出", "铺", "玻璃杯", "高脚杯", "桑葚水", "泡开")
TRUST_WORDS = ("主播", "达人", "师傅", "工厂", "车间", "产地", "基地", "古法", "石磨", "柴火", "蒸笼", "库房")
MESSY_WORDS = ("杂乱", "背景乱", "糊", "背光", "偏暗", "过曝")
OFFER_WORDS = ("多盒", "整盘", "堆满", "堆成", "一把", "多袋", "多罐", "一排", "满桌", "量大", "整箱", "摆满", "铺满", "加量")
CTA_WORDS = ("购物车", "下单", "小黄车", "链接", "橱窗", "拍下")
PACK_WORDS = ("包装", "袋", "盒子", "铁盒", "罐", "小包装", "独立包")
HOLD_WORDS = ("手持", "贴近", "举起", "展示", "举到", "递给", "托", "拿", "取出", "拉开", "立起")
SCENE_WORDS = ("竹匾", "筐", "院落", "院中", "晾晒", "晒", "摊")


def beat_of(rec):
    f, subj, desc = rec["tags4"]["function"], rec["tags4"]["subject"], rec["desc"]
    if any(w in desc for w in CTA_WORDS):
        return "CTA"
    if f == "CTA":                      # 口播类 CTA 但画面里没有点购动作 → 当背书用
        return "TRUST"
    if f == "REACT" or any(w in desc for w in TASTE_WORDS):
        return "PROOF_TASTE"
    if any(w in desc for w in TRUST_WORDS):
        return "TRUST"
    if any(w in desc for w in OFFER_WORDS):
        return "OFFER"
    if any(w in desc for w in INGRED_ACT) or (any(w in desc for w in INGRED_WORDS) and subj in ("INGRED", "PROCESS")):
        return "PROOF_INGRED"
    if any(w in desc for w in PACK_WORDS) and any(w in desc for w in HOLD_WORDS):
        return "REVEAL"
    if any(w in desc for w in DETAIL_WORDS):
        return "DETAIL"
    if f == "BROLL" or subj == "SCENE" or any(w in desc for w in SCENE_WORDS):
        return "SCENE"
    if f == "PROVE":
        return "DETAIL"
    if subj == "HOST":
        return "TRUST"
    SUBJ_BEAT = {"PROD": "REVEAL", "HOST": "TRUST", "PROCESS": "PROOF_INGRED",
                 "INGRED": "PROOF_INGRED", "DETAIL": "DETAIL", "FOOD": "PROOF_TASTE",
                 "SCENE": "SCENE", "PROP": "SCENE"}
    return SUBJ_BEAT.get(subj, "SHOW")


def pace_of(d):
    if d < 1.6:
        return "S"
    if d < 3.2:
        return "M"
    return "L"


def room_of(rec):
    return "满" if rec["tags4"]["size"] in ("CU", "ECU") else "留白"


def enrich(idx):
    for r in idx:
        r["_beat"] = beat_of(r)
        r["_pace"] = pace_of(r["duration"])
        r["_room"] = room_of(r)
    return idx


# ---- beat 与素材的匹配矩阵：每个节拍期望什么 ----
# AI 补镜允许进入的节拍位：只给「氛围/动作/福利」用，证据段一律锁死真素材
AI_ALLOWED = ()          # 默认：纯抓取，AI 补镜一律不参与
AI_ALLOWED_WHEN_ENABLED = ("HOOK", "PAIN", "SCENE", "OFFER", "CTA")   # --allow-ai 时才放行


def ai_generated(rec):
    return bool(rec.get("ai_generated")) or rec.get("source_kind") == "ai"


def usable_for(rec, beat, allow_ai=None):
    if not ai_generated(rec):
        return True
    allowed = AI_ALLOWED_WHEN_ENABLED if allow_ai else AI_ALLOWED
    return beat in allowed


BEAT_PREF = {
    "HOOK":         dict(beats=("REVEAL", "DETAIL", "PROOF_TASTE"), sizes=("CU", "ECU", "MCU"), subj=("PROD", "HOST")),
    "PAIN":         dict(beats=("SCENE", "TRUST", "REVEAL"), sizes=("MED", "MCU"), subj=("HOST", "SCENE")),
    "REVEAL":       dict(beats=("REVEAL", "TRUST"), sizes=("MCU", "CU", "MED"), subj=("PROD", "HOST")),
    "DETAIL":       dict(beats=("DETAIL", "REVEAL"), sizes=("CU", "ECU"), subj=("PROD", "DETAIL")),
    "PROOF_INGRED": dict(beats=("PROOF_INGRED",), sizes=("CU", "WIDE", "MCU"), subj=("INGRED", "PROCESS")),
    "PROOF_TASTE":  dict(beats=("PROOF_TASTE",), sizes=("CU", "ECU", "MCU"), subj=("HOST", "PROD")),
    "TRUST":        dict(beats=("TRUST",), sizes=("MCU", "MED", "CU"), subj=("HOST", "PROCESS", "SCENE")),
    "OFFER":        dict(beats=("OFFER", "REVEAL", "DETAIL"), sizes=("MCU", "CU", "WIDE"), subj=("PROD",)),
    "SCENE":        dict(beats=("SCENE", "OFFER", "TRUST"), sizes=("WIDE", "MED"), subj=("SCENE", "HOST")),
    "CTA":          dict(beats=("CTA", "TRUST", "REVEAL", "OFFER"), sizes=("MCU", "CU"), subj=("HOST", "PROD")),
}


def score(rec, beat, product, need_dur, used_files, used_sizes):
    pref = BEAT_PREF[beat]
    s = 0.0
    if product and rec["product"] == product:
        s += 3.0
    elif product:
        s -= 2.0
    if rec["_beat"] in pref["beats"]:
        s += 2.2
    if rec["tags4"]["size"] in pref["sizes"]:
        s += 1.0
    if rec["tags4"]["subject"] in pref["subj"]:
        s += 0.8
    # 时长：够用最好，超出一点也能裁
    d = rec["duration"]
    if d >= need_dur:
        s += 1.2 if d - need_dur < 1.5 else 0.6
    else:
        s -= 1.5
    # 多样性
    if rec["file"] in used_files:
        s -= 1.6
    if rec["tags4"]["size"] in used_sizes:
        s -= 0.5
    # 质量
    if rec.get("reject"):
        s -= 6.0
    if rec.get("quality_flags"):
        s -= 0.8
    if ai_generated(rec):           # 同等条件下真素材优先
        s -= 0.8
    if any(w in rec["desc"] for w in MESSY_WORDS):
        s -= 1.0
    if rec["tags4"]["move"] == "HAND":
        s += 0.3
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--beats", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default=None)
    ap.add_argument("--min-score", type=float, default=2.0)
    ap.add_argument("--allow-ai", action="store_true", help="允许 AI 补镜参与 CTA/SCENE/OFFER/HOOK/PAIN 位")
    args = ap.parse_args()

    idx = json.loads(Path(args.index).read_text(encoding="utf-8"))
    idx = enrich(idx)
    spec = json.loads(Path(args.beats).read_text(encoding="utf-8"))
    product = spec.get("product")
    cps = spec.get("chars_per_sec", 4.0)   # 实测语音约 3.7-4.2 字/秒，5.5 会低估旁白长度
    used_files, used_sizes, used_keys = set(), set(), set()
    shots, report = [], []
    for i, b in enumerate(spec["beats"], 1):
        text = b["text"]
        need = b.get("duration") or max(1.0, round(len(text) / cps, 1))
        beat = b["beat"]
        base = [r for r in idx if (r["file"], r["start"]) not in used_keys and usable_for(r, beat, args.allow_ai)]
        strict = [r for r in base if (r["_beat"] in BEAT_PREF[beat]["beats"] or beat in ("HOOK", "PAIN", "SCENE", "OFFER", "CTA")) and (not product or r["product"] == product)]
        if len(strict) >= 3:
            base = strict
        cands = [(score(r, beat, product, need, used_files, used_sizes), r) for r in base]
        cands.sort(key=lambda x: -x[0])
        best = cands[0]
        if best[0] < args.min_score:
            # 放宽：忽略产品限制再试一次
            cands2 = [(score(r, beat, None, need, used_files, used_sizes), r) for r in base]
            cands2.sort(key=lambda x: -x[0])
            best = cands2[0]
        r = best[1]
        used_files.add(r["file"])
        used_keys.add((r["file"], r["start"]))
        used_sizes.add(r["tags4"]["size"])
        shots.append(dict(id=f"s{i:02d}_{beat.lower()}", role=b.get("role", "product"),
                          platform="doubao", text=text, duration_sec=need,
                          asset_refs=[f'{r["file"]}@{r["start"]}-']))
        report.append(dict(no=i, beat=beat, text=text, need=need, score=round(best[0], 2),
                           picked=r["id"], file=r["file"], start=r["start"], duration=r["duration"],
                           desc=r["desc"], tags4=r["tags4"]))

    yaml = [f"# {spec['title']}", "# 由 pick_shots.py 按参考片语法自动抓镜生成", f"title: {spec['title']}", "brand:", "  enable: false", "extra: {}", "shots:"]
    for s in shots:
        yaml += [f"  - id: {s['id']}", f"    role: {s['role']}", "    platform: doubao",
                 f'    text: "{s["text"]}"', f"    duration_sec: {s['duration_sec']}",
                 f'    asset_refs: ["{s["asset_refs"][0]}"]']
    Path(args.out).write_text("\n".join(yaml) + "\n", encoding="utf-8")
    print(f"脚本 {args.out}（{len(shots)} 镜，总时长 {sum(s['duration_sec'] for s in shots):.1f}s）")
    for x in report:
        print(f"  {x['no']:02d} {x['beat']:<13} {x['need']:>4.1f}s score{x['score']:>5.1f}  {x['desc'][:24]}  [{x['tags4']['size']}/{x['tags4']['move']}] {x['file'].split('/')[-1][:22]} @{x['start']}")
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
