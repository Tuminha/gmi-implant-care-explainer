#!/usr/bin/env python3
"""Make the still frames of the implant-care explainer with GPT Image 2.5 Sunburst (edit) on GMI Cloud.

Usage: GMI_API_KEY=... python3 gen_stills.py 1        (the master frame)
       GMI_API_KEY=... python3 gen_stills.py 2 6      (frames that use a finished frame as reference)
       python3 gen_stills.py --dry-run 1              (print the request, send nothing, no key needed)
Each frame is saved to stills/frame-NN.png, and every request is logged in runs.json.
"""
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"
HEADERS = {"Content-Type": "application/json", "User-Agent": "gmi-implant-care-explainer/0.1"}
RUNS = Path("runs.json")


def call(method, url, body=None):
    headers = dict(HEADERS, Authorization=f"Bearer {os.environ['GMI_API_KEY']}")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:  # the answer can take as long as the picture
            return json.loads(resp.read())
    except urllib.error.HTTPError as err:  # show GMI's own message, not only the number
        print(f"  HTTP {err.code}: {err.read().decode(errors='replace')[:600]}", flush=True)
        raise


def first_url(media_urls):
    item = media_urls[0]
    return item if isinstance(item, str) else item.get("url")


def generate(model, payload):
    job = call("POST", API, {"model": model, "payload": payload})
    request_id = job.get("request_id") or job.get("id")
    print(f"  queued {request_id}", flush=True)
    while True:
        try:
            status = call("GET", f"{API}/{request_id}")
        except (TimeoutError, OSError):  # slow status check: wait and ask again, never resubmit
            time.sleep(6)
            continue
        state = status.get("status")
        if state == "success":
            return request_id, first_url(status["outcome"]["media_urls"])
        if state in ("failed", "cancelled", "error"):
            raise RuntimeError(f"request {request_id} {state}: {json.dumps(status)[:300]}")
        time.sleep(4)


def build(spec, frames, latest, frame_id, dry=False):
    frame = frames[frame_id]
    if frame.get("make") == "code":
        sys.exit(f"frame {frame_id} is drawn in code, not by the image model")
    ref = frame["ref"]
    if ref == "series":  # frame 1 starts from the approved gum-health picture, so both videos match
        series = spec["series_ref"]
        url = [r for r in json.load(open(series["runs"])) if r["frame"] == series["frame"]][-1]["url"]
    elif ref in latest:
        url = latest[ref]["url"]
    elif dry:
        url = f"<picture of frame {ref}>"
    else:
        sys.exit(f"frame {frame_id} needs frame {ref} first. Nothing was sent.")
    prompt = f"{spec['style']} {frame.get('prefix', spec['edit_prefix'])} {frame['change']}"
    # quality must always be sent: GMI bills a missing quality at the "max" price, 4 times "high"
    return {"size": spec["size"], "quality": spec["quality"], "output_format": "png", "prompt": prompt, "image": [url]}


def list_price(spec):
    """Upper list price of one picture in USD: output by pixel count, one reference picture, about 400 prompt tokens."""
    per_square = {"low": 0.0059, "medium": 0.0132, "high": 0.0527, "xhigh": 0.0937, "max": 0.2107}[spec["quality"]]
    width, height = map(int, spec["size"].split("x"))
    return per_square * width * height / 1024 ** 2 + 0.0123 + 0.002


def main():
    dry = "--dry-run" in sys.argv
    if not dry and not os.environ.get("GMI_API_KEY"):
        sys.exit("GMI_API_KEY is empty (1Password not unlocked?). Nothing was sent.")
    spec = json.load(open("frames.json", encoding="utf-8"))
    frames = {f["id"]: f for f in spec["frames"]}
    runs = json.loads(RUNS.read_text()) if RUNS.exists() else []
    latest = {r["frame"]: r for r in runs}
    if "--list" in sys.argv:  # what GMI has on record for this model: use it before any retry
        for r in call("GET", f"{API}?model_id={spec['model']}")["requests"]:
            print(r["request_id"], r["status"], {k: v for k, v in r.items() if "price" in k or "cost" in k or "charge" in k})
        return
    wanted = [int(x) for x in sys.argv[1:] if x != "--dry-run"]
    payloads = {i: build(spec, frames, latest, i, dry) for i in wanted}  # stop before spending if a frame is not ready
    if dry:
        print(json.dumps(payloads, indent=2, ensure_ascii=False))
        return

    def make(frame_id):
        frame = frames[frame_id]
        payload = payloads[frame_id]
        started = time.time()
        request_id, url = generate(spec["model"], payload)
        out = Path("stills") / f"frame-{frame_id:02d}.png"
        urllib.request.urlretrieve(url, out)
        print(f"frame {frame_id} ({frame['stage']}): {out} in {time.time() - started:.0f} s", flush=True)
        record = {"frame": frame_id, "stage": frame["stage"], "model": spec["model"], "request_id": request_id,
                  "url": url, "file": str(out), "ref": frame.get("ref"), "prompt": payload["prompt"],
                  "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        with lock:  # save each frame as soon as it is done
            runs.append(record)
            RUNS.write_text(json.dumps(runs, indent=2, ensure_ascii=False))
        return record

    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(make, wanted))
    print(f"{len(results)} image(s) made. List price: up to USD {list_price(spec) * len(results):.2f}.")


if __name__ == "__main__":
    main()
