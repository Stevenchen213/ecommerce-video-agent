# -*- coding: utf-8 -*-
"""把人工标签表 + segments.json 合成 asset_index（四维标签 + 剔除标记）。

标签表在本文件 TAGS 中维护：idx -> (desc, function, subject, size, move, 产品, 标记)
"""
import json
from pathlib import Path

WORK = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\doujiang")
OUT = WORK / "asset_index_doujiang.json"

BLACK = "疆小娃 五黑豆浆粉"
RED = "疆小娃 五红豆浆粉"

# idx: (desc, function, subject, size, move, product, quality_flags)
TAGS = {
    1: ("两袋五黑豆浆粉立在花瓶旁，白色摇摇杯入镜", "SHOW", "PROD", "MCU", "STA", BLACK, []),
    2: ("双手举起两袋五黑豆浆粉展示正面包装", "SHOW", "PROD", "MCU", "HAND", BLACK, []),
    3: ("手持单袋五黑豆浆粉，正面朝镜头", "SHOW", "PROD", "CU", "HAND", BLACK, []),
    4: ("手指捏住袋口把包装立起来", "SHOW", "DETAIL", "CU", "HAND", BLACK, []),
    5: ("摇摇杯与五黑豆浆粉并排放置", "SHOW", "PROD", "CU", "STA", BLACK, []),
    6: ("一只手握包装一只手持摇摇杯", "SHOW", "PROD", "MCU", "HAND", BLACK, []),
    7: ("四袋五黑豆浆粉立在桌面上", "SHOW", "PROD", "MCU", "STA", BLACK, []),
    8: ("包装袋斜向堆叠俯拍", "SHOW", "PROD", "CU", "STA", BLACK, []),
    9: ("手指点住包装底部净含量与厂名小字", "EXPLAIN", "TEXT", "ECU", "HAND", BLACK, ["手指遮挡"]),
    10: ("两袋五黑豆浆粉并排平铺", "SHOW", "PROD", "CU", "STA", BLACK, []),
    11: ("手持包装，手指点底部文字区域", "EXPLAIN", "DETAIL", "CU", "HAND", BLACK, ["手指遮挡"]),
    12: ("手持包装贴近镜头展示", "SHOW", "PROD", "CU", "HAND", BLACK, []),
    13: ("包装贴近镜头，手指指入画面", "SHOW", "DETAIL", "ECU", "HAND", BLACK, ["手指遮挡"]),
    14: ("多袋五黑豆浆粉与花瓶同框", "SHOW", "PROD", "WIDE", "STA", BLACK, []),
    15: ("手持包装正面，手指点住卖点位置", "SHOW", "PROD", "CU", "HAND", BLACK, ["手指遮挡"]),
    16: ("一袋五黑豆浆粉斜靠在桌面上", "SHOW", "PROD", "CU", "STA", BLACK, []),
    17: ("包装斜置于深色背景前", "SHOW", "PROD", "CU", "STA", BLACK, []),
    18: ("多袋包装堆叠成扇形展开", "SHOW", "PROD", "CU", "STA", BLACK, []),
    19: ("手拿一袋，其余几袋堆叠在旁", "SHOW", "PROD", "CU", "HAND", BLACK, []),
    20: ("手持包装转到背面，展示配料表与营养成分", "PROVE", "TEXT", "MCU", "HAND", BLACK, []),
    21: ("多袋平铺，其中一袋斜放", "SHOW", "PROD", "WIDE", "STA", BLACK, []),
    22: ("十几条五黑豆浆粉条装堆叠", "SHOW", "PROD", "CU", "STA", BLACK, []),
    23: ("手指夹起一条条装展示", "SHOW", "PROD", "CU", "HAND", BLACK, []),
    24: ("单手握住条装竖立展示", "SHOW", "PROD", "CU", "HAND", BLACK, []),
    25: ("摇摇杯、条装与袋装摆在一起", "SHOW", "PROD", "MCU", "STA", BLACK, []),
    26: ("条装、袋装与摇摇杯混放在桌面", "SHOW", "PROD", "WIDE", "STA", BLACK, []),
    27: ("双手举起两袋五红豆浆粉展示正面", "SHOW", "PROD", "MCU", "HAND", RED, []),
    28: ("多袋五红豆浆粉平铺在桌面", "SHOW", "PROD", "CU", "STA", RED, []),
    29: ("手拨动几袋五红豆浆粉", "SHOW", "PROD", "MCU", "HAND", RED, []),
    30: ("五红豆浆粉条装斜向摆放", "SHOW", "PROD", "CU", "STA", RED, []),
    31: ("手持五红条装展示", "SHOW", "PROD", "CU", "HAND", RED, []),
    32: ("五红条装与摇摇杯并排", "SHOW", "PROD", "CU", "STA", RED, []),
    33: ("五黑豆浆粉包装与摇摇杯并排", "SHOW", "PROD", "CU", "STA", BLACK, []),
    34: ("摇摇杯特写，旁边露出五黑包装", "SHOW", "PROD", "CU", "STA", BLACK, []),
    35: ("多袋五黑豆浆粉排在花瓶前", "SHOW", "PROD", "WIDE", "STA", BLACK, []),
    36: ("双手各持一袋五黑豆浆粉", "SHOW", "PROD", "MCU", "HAND", BLACK, []),
    37: ("一手持包装一手扶摇摇杯", "SHOW", "PROD", "MCU", "HAND", BLACK, []),
    38: ("手持五黑包装正面近景", "SHOW", "PROD", "CU", "HAND", BLACK, []),
    39: ("单袋五黑豆浆粉居中平放", "SHOW", "PROD", "CU", "STA", BLACK, []),
}


def main() -> None:
    segs = json.loads((WORK / "segments.json").read_text(encoding="utf-8"))
    out = []
    for s in segs:
        t = TAGS.get(s["idx"])
        if not t:
            print(f"缺标签: #{s['idx']}")
            continue
        desc, fn, subj, size, move, prod, flags = t
        file = "疆小娃/" + s["file"]
        sid = "JD_" + Path(file).stem.split("-")[-1].zfill(2) + f"_{len(out)+1:03d}"
        out.append({
            "id": sid,
            "file": file,
            "start": s["start"],
            "end": s["end"],
            "duration": s["duration"],
            "desc": desc,
            "tags": [prod, desc[:6], fn, subj, size, move],
            "tags4": {"function": fn, "subject": subj, "size": size, "move": move},
            "quality_flags": flags,
            "product": prod,
            "reject": None,
            "source": "人工标注（豆包看图）",
        })
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"写入 {OUT}  条目 {len(out)}")

    from collections import Counter
    print("产品分布:", dict(Counter(x["product"] for x in out)))
    print("function:", dict(Counter(x["tags4"]["function"] for x in out)))
    print("subject:", dict(Counter(x["tags4"]["subject"] for x in out)))
    print("size:", dict(Counter(x["tags4"]["size"] for x in out)))
    print("move:", dict(Counter(x["tags4"]["move"] for x in out)))


if __name__ == "__main__":
    main()
