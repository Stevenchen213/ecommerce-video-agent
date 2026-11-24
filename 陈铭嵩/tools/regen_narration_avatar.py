"""用「数字人链路」给产品旁白重新出声，再从成片里抽音轨。

为什么：产品旁白原先走 audio/create_by_tts，固定输出 16kHz 单声道；
数字人镜头走 video/create_by_tts，输出 32kHz 立体声。同一个克隆声音，
两条链路出来的带宽/声道不一样，耳机里就是产品段"隔着房间说话"。
这里改成产品台词也提交 video/create_by_tts（同一 avatar + voice），
拿回视频后只取音轨，音色、带宽、声道与数字人完全一致。

用法：
  python regen_narration_avatar.py --script <yaml> --out-dir <library/doubao> [--force] [--workers 4]
"""
import argparse
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
sys.path.insert(0, str(ROOT))

import imageio_ffmpeg                                       # noqa: E402
from video_pipeline.config import load_settings             # noqa: E402
from video_pipeline.providers.feiying import FeiyingProvider  # noqa: E402
from video_pipeline.schema import Shot                     # noqa: E402

FF = imageio_ffmpeg.get_ffmpeg_exe()


def probe_rate(path: Path) -> str:
    err = subprocess.run([FF, "-i", str(path)], capture_output=True,
                         text=True, errors="ignore").stderr
    for line in err.splitlines():
        if "Audio:" in line:
            return line.strip()
    return "?"


def make_one(shot: dict, s, p: FeiyingProvider, out_dir: Path, tmp_dir: Path, force: bool):
    sid = shot["id"]
    text = (shot.get("text") or "").strip()
    dst = out_dir / f"{sid}_narration.wav"
    if not force and dst.exists() and dst.stat().st_size > 1024:
        return f"[skip] {sid} 已有 32k 旁白"
    tmp = tmp_dir / f"{sid}_voice.mp4"
    try:
        sp = Shot(id=sid, role=shot.get("role", "product_detail"),
                  platform="feiying", text=text,
                  duration_sec=float(shot.get("duration_sec", 3.0)),
                  person_id=s.default_person_id, voice_id=s.default_voice_id,
                  extra={"title": f"nar_{sid}", "poll_timeout_sec": 900})
        p.generate(sp, tmp)
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(tmp),
                        "-vn", "-ac", "2", "-ar", "32000",
                        "-c:a", "pcm_s16le", str(dst)], check=True)
        return f"[ok]   {sid} {len(text)}字 → {dst.stat().st_size} bytes | {probe_rate(dst)[:70]}"
    except Exception as e:  # noqa: BLE001
        return f"[fail] {sid} {type(e).__name__}: {str(e)[:180]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--tmp-dir", default="")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="", help="逗号分隔的 shot id，只跑这些")
    args = ap.parse_args()

    spec = yaml.safe_load(Path(args.script).read_text(encoding="utf-8"))
    s = load_settings()
    p = FeiyingProvider(api_key=s.feiying_api_key,
                        default_voice_id=s.default_voice_id,
                        default_person_id=s.default_person_id)
    out_dir = Path(args.out_dir)
    tmp_dir = Path(args.tmp_dir) if args.tmp_dir else Path(args.out_dir).parent / "_voice_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    todo = []
    for shot in spec["shots"]:
        if shot.get("platform") == "feiying":
            continue  # 数字人镜头自带口播
        if not (shot.get("text") or "").strip():
            continue
        if only and shot["id"] not in only:
            continue
        todo.append(shot)

    print(f"待出声 {len(todo)} 条，并发 {args.workers}", flush=True)
    lock = threading.Lock()
    green = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(make_one, sh, s, p, out_dir, tmp_dir, args.force) for sh in todo]
        for f in futs:
            msg = f.result()
            with lock:
                print(msg, flush=True)
            if msg.startswith("[ok]"):
                green.append(msg)
    print(f"完成 {len(green)}/{len(todo)}", flush=True)


if __name__ == "__main__":
    main()
