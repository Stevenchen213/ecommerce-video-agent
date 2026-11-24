import sys

import requests

sys.path.insert(0, r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版")
from video_pipeline.config import load_settings  # noqa: E402

s = load_settings()
h = {"Authorization": f"Bearer {s.feiying_api_key}"}
paths = ["account/credit/log", "account/credit/list", "account/bill",
         "account/records", "account/usage", "account/credit/detail",
         "project/list"]
for p in paths:
    try:
        r = requests.get(f"https://hfw-api.hifly.cc/api/v2/hifly/{p}", headers=h,
                         params={"page": 1, "size": 5}, timeout=20)
        print(p, r.status_code, r.text[:120].replace("\n", " "))
    except Exception as e:  # noqa: BLE001
        print(p, "ERR", type(e).__name__, str(e)[:60])
