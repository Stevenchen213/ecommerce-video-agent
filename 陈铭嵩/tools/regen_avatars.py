"""用同一套 TTS 声音驱动数字人：先 TTS 出旁白 wav，再用该 wav 生成数字人视频。

目的：消除「数字人合成音色」与「产品段 TTS 音色」不一致的问题——全片只剩一个声音。

用法：
  python regen_avatars.py --script x.yaml --library <library 根> [--dry-run]
"""
import argparse, os, shutil, sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

REPO = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
sys.path.insert(0, str(REPO))

from video_pipeline.providers.feiying import FeiyingProvider  # noqa: E402
from video_pipeline.schema import Platform, Shot  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--library", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    load_dotenv(REPO / "video_pipeline" / ".env")
    prov = FeiyingProvider(
        api_base=os.getenv("FEIYING_API_BASE", ""),
        api_key=os.getenv("FEIYING_API_KEY", ""),
    )
    lib = Path(a.library)
    spec = yaml.safe_load(Path(a.script).read_text(encoding="utf-8"))

    for s in spec["shots"]:
        if s.get("platform") != "feiying":
            continue
        sid, text = s["id"], (s.get("text") or "").strip()
        if not text:
            continue
        voice_wav = lib / f"{sid}_avatar_voice.wav"
        out = lib / "feiying" / f"{sid}.mp4"
        print(f"[{sid}] TTS {len(text)} 字", flush=True)
        if a.dry_run:
            continue
        if not voice_wav.exists():
            prov.generate_audio(text=text, output_path=voice_wav, title=sid)
        shot = Shot(id=sid, role=s.get("role", "host"), platform=Platform.FEIYING,
                    text=text, duration_sec=float(s.get("duration_sec", 5.0)),
                    person_id=s.get("person_id") or "", voice_id=s.get("voice_id") or "")
        if out.exists():
            shutil.copy2(out, out.with_suffix(".old.mp4"))
        prov.generate_by_audio(shot, voice_wav, out)
        print(f"[{sid}] 数字人已重做 → {out.name}", flush=True)

    print("DONE")


if __name__ == "__main__":
    main()
