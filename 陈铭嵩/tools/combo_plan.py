"""批量排期：在「钩子池 × 证明池 × 场景池 × 收口」里生成不撞车的组合。

约束（硬）：
  1. 任意两条，证明池重合项 ≤ 2
  2. 相邻两条的钩子不同型（钩子可复用，但连着不能撞）
  3. 相邻三条的场景不同（场景可复用，但连着不能撞）
  4. 每条只取 4 个证明角度

用法：
  python combo_plan.py --n 12 --out _work/combo_plan.md
"""
import argparse
import itertools
from pathlib import Path

HOOKS = {
    "赶时间": "早上来不及做早饭，十点就饿",
    "换季没胃口": "换季吃不下饭，不吃又没劲",
    "怕甜怕添加": "想给孩子老人吃，又怕配料表一长串",
    "办公室囤货": "下午三点就饿，外卖又贵又慢",
}

PROOFS = ["用料", "配料表", "工艺", "质地", "味道", "量感", "社会证明", "便利"]
SCENES = ["工位抽屉", "包里常备", "早餐配豆浆"]
CLOSINGS = ["单一动作CTA", "背书+CTA"]


def overlap(a, b):
    return len(set(a["proofs"]) & set(b["proofs"]))


def build(n, seed=7):
    import random
    random.seed(seed)
    combos = []
    pool = list(itertools.product(HOOKS, itertools.combinations(PROOFS, 4), SCENES, CLOSINGS))
    random.shuffle(pool)   # 打散：否则枚举顺序总从「用料+配料表」起，很快把自己锁死
    for hook, proofs, scene, closing in pool:
        cand = {"hook": hook, "proofs": list(proofs), "scene": scene, "closing": closing}
        if combos and combos[-1]["hook"] == hook:
            continue
        if combos and combos[-1]["closing"] == closing:
            continue
        if any(c["scene"] == scene for c in combos[-2:]):
            continue
        if any(overlap(cand, c) > 2 for c in combos):
            continue
        combos.append(cand)
        if len(combos) >= n:
            break
    return combos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rows = build(a.n)
    lines = ["# 批量排期（自动生成）", "",
             "| # | 钩子 | 证明角度（4 项） | 场景 | 收口 |", "|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        lines.append(f"| {i:02d} | {r['hook']} | {' / '.join(r['proofs'])} | {r['scene']} | {r['closing']} |")
    txt = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")
        print(f"写入 {a.out}（{len(rows)} 条）")
    else:
        print(txt)


if __name__ == "__main__":
    main()
