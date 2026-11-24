"""实测飞影计费：跑一条已知时长的短样片，用余额差算出单价。

用法：
  python feiying_cost.py --probe --text "这是一段计费测试"   # 生成一条 → 报告消耗
  python feiying_cost.py --balance                            # 只查余额
"""
import argparse
import sys
from pathlib import Path

import requests

ROOT = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
sys.path.insert(0, str(ROOT))
from video_pipeline.config import load_settings  # noqa: E402
from video_pipeline.providers.feiying import FeiyingProvider  # noqa: E402
from video_pipeline.schema import Shot  # noqa: E402

OUT = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\cost_probe")


def balance(key):
    r = requests.get("https://hfw-api.hifly.cc/api/v2/hifly/account/credit",
                     headers={"Authorization": f"Bearer {key}"}, timeout=30)
    return r.json()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--balance", action="store_true")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--text", default="这是计费测试，用来测算单条视频消耗。")
    a = ap.parse_args()
    s = load_settings()
    before = balance(s.feiying_api_key)
    print("余额(前):", before.get("left"), "| 会员:", before.get("membership_level"), before.get("plan"))
    if not a.probe:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    p = FeiyingProvider(api_key=s.feiying_api_key, default_voice_id=s.default_voice_id,
                        default_person_id=s.default_person_id)
    sp = Shot(id="costprobe", role="host", platform="feiying", text=a.text,
              duration_sec=4.0, person_id="_UGhwmX9LgzscUKD16q3-g", voice_id=s.default_voice_id,
              extra={"title": "cost_probe", "poll_timeout_sec": 600})
    p.generate(sp, OUT / "cost_probe.mp4")
    after = balance(s.feiying_api_key)
    d = (before.get("left") or 0) - (after.get("left") or 0)
    print("余额(后):", after.get("left"), "| 本条消耗:", d, "积分")
    print("样片时长约 4s → 约", round(d / 4, 2), "积分/秒（按视频时长估）")


if __name__ == "__main__":
    main()
