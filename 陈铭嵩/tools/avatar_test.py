"""候选数字人动作稳定性对比：
1) 用同一句文案给 N 个候选形象各生成一条短样片；
2) 逐帧灰度差分，只在画面中上部（人像区）统计，得到"每秒晃动能量"；
3) 输出排序 + 抽帧对比图，供人工复核。

用法：
  python avatar_test.py --gen            # 只生成样片（并发 2，按镜头计费）
  python avatar_test.py --score          # 只测动作幅度
"""
import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
sys.path.insert(0, str(ROOT))
WORK = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\avatar_test")

CANDIDATES = {
    "zhangchenguang": "kE4l-S4fiNxJykzIiH3tdg",   # 张晨光1-视频素材1
    "heshengming": "7GHe7mrRlPdccgiJzZOQGw",      # 何晟铭-视频素材1
    "yapeng3": "uEG5TbILBTlX_1LRtKIBrw",           # 亚鹏3-视频素材1
    "shan": "_UGhwmX9LgzscUKD16q3-g",              # 山-视频素材1
    "pengfa": "UHq11YdsFzjdh5hfaGPbSw",            # 鹏发-视频素材1
}
TEXT = "早上来不及做早饭，十点就饿，光靠面包顶不住。"


def gen_one(name, avatar, s, p):
    out = WORK / f"{name}.mp4"
    if out.exists() and out.stat().st_size > 500_000:
        return f"[skip] {name}"
    from video_pipeline.schema import Shot
    sp = Shot(id=name, role="host", platform="feiying", text=TEXT, duration_sec=4.0,
              person_id=avatar, voice_id=s.default_voice_id,
              extra={"title": f"test_{name}", "poll_timeout_sec": 600})
    p.generate(sp, out)
    return f"[ok] {name} {out.stat().st_size//1024}KB"


def gen():
    from video_pipeline.config import load_settings
    from video_pipeline.providers.feiying import FeiyingProvider
    s = load_settings()
    p = FeiyingProvider(api_key=s.feiying_api_key, default_voice_id=s.default_voice_id,
                        default_person_id=s.default_person_id)
    WORK.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as ex:
        for f in [ex.submit(gen_one, n, a, s, p) for n, a in CANDIDATES.items()]:
            print(f.result(), flush=True)


def score():
    import imageio_ffmpeg
    import numpy as np
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    rows = []
    for name in list(CANDIDATES) + ["__baseline__"]:
        f = WORK / f"{name}.mp4"
        if not f.exists():
            src = ROOT / "video_pipeline" / "library" / "feiying" / "v5a3_offer.mp4"
            if name != "__baseline__" or not src.exists():
                continue
            f = src
        raw = subprocess.run([ff, "-i", str(f), "-vf", "fps=10,scale=360:640",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True).stdout
        n = len(raw) // (360 * 640)
        if n < 3:
            print(f"[skip] {name} 只解出 {n} 帧", flush=True)
            continue
        arr = np.frombuffer(raw[: n * 360 * 640], dtype=np.uint8).reshape(n, 640, 360)
        # 人像区：画面中上部
        crop = arr[60:400, 100:340].astype(np.float32)
        d = np.abs(np.diff(crop, axis=0)).mean(axis=(1, 2))
        rows.append((name, float(d.mean()), float(d.max()), n / 10.0))
    rows.sort(key=lambda r: r[1])
    print(f"{'候选':<16}{'平均帧差':>9}{'峰值':>9}{'时长':>8}")
    for name, mean, mx, dur in rows:
        print(f"{name:<16}{mean:>9.2f}{mx:>9.2f}{dur:>8.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen", action="store_true")
    ap.add_argument("--score", action="store_true")
    a = ap.parse_args()
    if a.gen:
        gen()
    if a.score:
        score()
    if not (a.gen or a.score):
        ap.print_help()


if __name__ == "__main__":
    main()
