"""给脚本里每条镜头生成飞影旁白（已有则跳过，避免重复计费）。

用法：
  python tts_narration.py --script <脚本.yaml> --out-dir <library/doubao>
"""
import argparse, sys, time
from pathlib import Path

ROOT = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
sys.path.insert(0, str(ROOT))

from video_pipeline.config import load_settings            # noqa: E402
from video_pipeline.providers.feiying import FeiyingProvider  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    import yaml
    spec = yaml.safe_load(Path(args.script).read_text(encoding="utf-8"))
    s = load_settings()
    p = FeiyingProvider(api_key=s.feiying_api_key,
                        default_voice_id=s.default_voice_id,
                        default_person_id=s.default_person_id)
    out_dir = Path(args.out_dir)

    for shot in spec["shots"]:
        if shot.get("platform") == "feiying":
            continue  # 数字人镜头自带口播音频，不需要单独 TTS
        text = (shot.get("text") or "").strip()
        if not text:
            continue
        dst = out_dir / f"{shot['id']}_narration.wav"
        if dst.exists() and dst.stat().st_size > 1024:
            print(f"[skip] {shot['id']} 已有旁白", flush=True)
            continue
        t0 = time.time()
        try:
            p.generate_audio(text, dst, voice_id=s.default_voice_id, title=shot["id"])
            print(f"[ok]   {shot['id']} {len(text)}字 {time.time()-t0:.0f}s → {dst.stat().st_size} bytes", flush=True)
        except Exception as e:
            print(f"[fail] {shot['id']} {type(e).__name__}: {str(e)[:200]}", flush=True)

    print("DONE", flush=True)


if __name__ == "__main__":
    main()
