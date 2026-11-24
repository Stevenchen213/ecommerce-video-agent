"""两遍 loudnorm：先测整体响度，再用同一组实测值做线性（单增益）归一化。

单遍 loudnorm 是动态处理，会在片内不同段落各自调整增益——
口播段与数字人段因此被压得不一样，听起来像两个人、两种空间。
两遍 + linear 只施加一个全局增益，段间相对电平保持不变。

用法：
  python norm_two_pass.py --video in.mp4 --out out.mp4 [--i -14] [--tp -1.5] [--lra 11]
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--i", dest="target_i", default="-14")
    ap.add_argument("--tp", default="-1.5")
    ap.add_argument("--lra", default="11")
    a = ap.parse_args()

    base = f"loudnorm=I={a.target_i}:TP={a.tp}:LRA={a.lra}"
    probe = subprocess.run(
        [FF, "-i", a.video, "-af", base + ":print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, errors="ignore")
    blob = probe.stderr[probe.stderr.rfind("{"):probe.stderr.rfind("}") + 1]
    m = json.loads(blob)
    print(f"  measured I={m['input_i']} TP={m['input_tp']} LRA={m['input_lra']} "
          f"thresh={m['input_thresh']} offset={m['target_offset']}", flush=True)

    second = (
        f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
        f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
        f":offset={m['target_offset']}:linear=true"
    )
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", a.video,
                    "-c:v", "copy", "-af", second, "-ar", "44100",
                    "-c:a", "aac", "-b:a", "192k", a.out], check=True)
    print(f"  两遍线性归一化完成 → {a.out}", flush=True)


if __name__ == "__main__":
    main()
