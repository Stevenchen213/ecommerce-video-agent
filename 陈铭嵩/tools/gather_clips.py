import yaml, shutil, pathlib, sys

script, lib, dst = map(pathlib.Path, sys.argv[1:4])
spec = yaml.safe_load(script.read_text(encoding="utf-8"))
dst.mkdir(parents=True, exist_ok=True)
for s in spec["shots"]:
    for sub in ("feiying", "doubao"):
        p = lib / sub / (s["id"] + ".mp4")
        if p.exists():
            shutil.copy2(p, dst / p.name)
            print("copy", s["id"])
