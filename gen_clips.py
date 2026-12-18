#!/usr/bin/env python3
"""Make the three change-over clips with Kling on GMI Cloud, from a start and an end picture.

Usage: python3 gen_clips.py 3 --dry-run   (prints the cost only)
       GMI_API_KEY=... python3 gen_clips.py 3 4 5
Clips go to clips/kling/shot-N.mp4; every request is logged in clips_runs.json.
"""
import base64
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"
HEADERS = {"Content-Type": "application/json", "User-Agent": "gmi-implant-care-explainer/0.1"}
RUNS = Path("clips_runs.json")


def call(method, url, body=None):
    headers = dict(HEADERS, Authorization=f"Bearer {os.environ['GMI_API_KEY']}")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read())


def wait(request_id):
    while True:
        try:
            status = call("GET", f"{API}/{request_id}")
        except (TimeoutError, OSError):  # slow status check: wait and ask again, never resubmit
            time.sleep(8)
            continue
        state = status.get("status")
        if state == "success":
            outcome = status.get("outcome") or {}
            if outcome.get("video_url"):          # Veo puts the clip here
                return outcome["video_url"]
            item = outcome["media_urls"][0]       # Kling puts it here
            return item if isinstance(item, str) else item.get("url")
        if state in ("failed", "cancelled", "error"):
            raise RuntimeError(f"request {request_id} {state}: {json.dumps(status)[:400]}")
        time.sleep(8)


def main():
    dry = "--dry-run" in sys.argv
    if not dry and not os.environ.get("GMI_API_KEY"):
        sys.exit("GMI_API_KEY is empty (1Password not unlocked?). Nothing was sent.")
    spec = json.load(open("clips.json", encoding="utf-8"))
    if "--list" in sys.argv:  # GMI's own record of the last requests, without the pictures
        voice = json.load(open("narration.json", encoding="utf-8"))["model"]
        for r in [x for m in (spec["model"], voice) for x in call("GET", f"{API}?model_id={m}&limit=3")["requests"]]:
            r["payload"] = {k: (v if len(str(v)) < 400 else f"({len(str(v))} characters)") for k, v in r["payload"].items()}
            print(json.dumps(r, indent=1))
        return
    clips = {c["shot"]: c for c in spec["clips"]}
    shots = [int(x) for x in sys.argv[1:] if not x.startswith("--")]
    total = sum(clips[s]["seconds"] for s in shots)
    print(f"{spec['model']} {spec['mode']}: shots {shots}, {total} s, "
          f"list price USD {total * spec['usd_per_second'][spec['mode']]:.2f}", flush=True)
    if dry:
        return
    runs = json.loads(RUNS.read_text()) if RUNS.exists() else []
    lock = threading.Lock()
    out_dir = Path("clips/kling")
    out_dir.mkdir(parents=True, exist_ok=True)

    def picture(i):
        return base64.b64encode((Path(spec["input_dir"]) / f"frame-{i:02d}.jpg").read_bytes()).decode()

    def make(shot):
        clip = clips[shot]
        payload = {"mode": spec["mode"], "sound": spec["sound"], "image": picture(clip["start"]),
                   "image_tail": picture(clip["end"]), "prompt": clip["motion"],
                   "negative_prompt": spec["negative_prompt"], "duration": str(clip["seconds"])}
        job = call("POST", API, {"model": spec["model"], "payload": payload})
        request_id = job.get("request_id") or job.get("id")
        record = {"shot": shot, "model": spec["model"], "mode": spec["mode"], "seconds": clip["seconds"],
                  "start": clip["start"], "end": clip["end"], "request_id": request_id, "motion": clip["motion"], "queued": time.strftime("%Y-%m-%d %H:%M:%S")}
        with lock:  # log the request at once, so it is never lost
            runs.append(record)
            RUNS.write_text(json.dumps(runs, indent=2, ensure_ascii=False))
        print(f"  shot {shot} queued {request_id}", flush=True)
        url = wait(request_id)
        out = out_dir / f"shot-{shot}.mp4"
        subprocess.run(["curl", "-sS", "-L", "--retry", "3", "--max-time", "600", "-o", str(out), url], check=True)
        with lock:
            record.update(url=url, file=str(out), done=time.strftime("%Y-%m-%d %H:%M:%S"))
            RUNS.write_text(json.dumps(runs, indent=2, ensure_ascii=False))
        print(f"  shot {shot} done: {out}", flush=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(make, shots))


if __name__ == "__main__":
    main()
