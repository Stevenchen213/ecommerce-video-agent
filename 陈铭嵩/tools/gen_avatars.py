"""生成脚本里的数字人镜头（platform: feiying），直接落到 library/feiying/<id>.mp4。

已有且大于 1MB 的默认跳过，避免重复计费。

用法：
  python gen_avatars.py --script <yaml> [--force] [--workers 2] [--only a1_hook,a2_proof]
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
sys.path.insert(0, str(ROOT))

from video_pipeline.config import load_settings              # noqa: E402
from video_pipeline.providers.feiying import FeiyingProvider  # noqa: E402
from video_pipeline.schema import Shot                        # noqa: E402


def make_one(shot, s, p, out_dir: Path, force: bool, person_id: str = ""):
    sid = shot["id"]
    dst = out_dir / f"{sid}.mp4"
    if not force and dst.exists() and dst.stat().st_size > 1_000_000:
        return f"[skip] {sid} 已有数字人镜头"
    try:
        sp = Shot(id=sid, role=shot.get("role", "host"), platform="feiying",
                  text=(shot.get("text") or "").strip(),
                  duration_sec=float(shot.get("duration_sec", 4.0)),
                  person_id=(person_id or s.default_person_id), voice_id=s.default_voice_id,
                  extra={"title": sid, "poll_timeout_sec": 900})
        p.generate(sp, dst)
        return f"[ok]   {sid} {len(sp.text)}字 → {dst.stat().st_size/1048576:.1f}MB"
    except Exception as e:  # noqa: BLE001
        return f"[fail] {sid} {type(e).__name__}: {str(e)[:180]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--out-dir", default=str(ROOT / "video_pipeline" / "library" / "feiying"))
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--person-id", default="", help="覆盖默认数字人形象（飞影 avatar id）")
    a = ap.parse_args()
    if a.person_id:
        print(f"覆盖数字人形象 → {a.person_id}", flush=True)

    spec = yaml.safe_load(Path(a.script).read_text(encoding="utf-8"))
    s = load_settings()
    p = FeiyingProvider(api_key=s.feiying_api_key,
                        default_voice_id=s.default_voice_id,
                        default_person_id=s.default_person_id)
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    todo = [sh for sh in spec["shots"]
            if sh.get("platform") == "feiying" and (not only or sh["id"] in only)]
    print(f"待生成数字人 {len(todo)} 段", flush=True)
    ok = 0
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for f in [ex.submit(make_one, sh, s, p, out_dir, a.force, a.person_id) for sh in todo]:
            msg = f.result()
            print(msg, flush=True)
            ok += msg.startswith("[ok]")
    print(f"完成 {ok}/{len(todo)}", flush=True)


if __name__ == "__main__":
    main()
