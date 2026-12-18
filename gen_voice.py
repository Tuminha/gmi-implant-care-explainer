#!/usr/bin/env python3
"""Make narration takes with a GMI text-to-speech model.

Usage: GMI_API_KEY=... python3 gen_voice.py English_CalmWoman [more voice ids]  (add --dry-run for the cost only)
Each take goes to voice/<voice id>.mp3; every request is logged in voice_runs.json.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"
HEADERS = {"Content-Type": "application/json", "User-Agent": "gmi-implant-care-explainer/0.1"}
RUNS = Path("voice_runs.json")


def call(method, url, body=None):
    headers = dict(HEADERS, Authorization=f"Bearer {os.environ['GMI_API_KEY']}")
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers), timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        sys.exit(f"GMI said {err.code}: {err.read()[:400].decode(errors='replace')}")


def find_url(obj):
    """Return the first http link to an audio file anywhere in the outcome."""
    if isinstance(obj, str):
        return obj if obj.startswith("http") else None
    if isinstance(obj, dict):
        obj = list(obj.values())
    if isinstance(obj, list):
        for item in obj:
            found = find_url(item)
            if found:
                return found
    return None


def main():
    voices = [a for a in sys.argv[1:] if not a.startswith("--")]
    spec = json.load(open("narration.json", encoding="utf-8"))
    text = f" {spec['pause']} ".join(spec["lines"])
    cost = len(text) / 1000 * spec["usd_per_1k_chars"]
    print(f"{spec['model']}: {len(voices)} take(s), {len(text)} characters each, list price about USD {cost * len(voices):.2f}", flush=True)
    if "--dry-run" in sys.argv:
        return
    if not os.environ.get("GMI_API_KEY"):
        sys.exit("GMI_API_KEY is empty (1Password not unlocked?). Nothing was sent.")
    runs = json.loads(RUNS.read_text()) if RUNS.exists() else []
    Path("voice").mkdir(exist_ok=True)
    for voice in voices:
        payload = dict(spec["settings"], text=text, voice_id=voice)
        job = call("POST", API, {"model": spec["model"], "payload": payload})
        request_id = job.get("request_id") or job.get("id")
        record = {"voice": voice, "request_id": request_id, "characters": len(text), "queued": time.strftime("%Y-%m-%d %H:%M:%S")}
        runs.append(record)
        RUNS.write_text(json.dumps(runs, indent=2))
        while True:
            try:
                status = call("GET", f"{API}/{request_id}")
            except (TimeoutError, OSError):
                time.sleep(5)
                continue
            if status.get("status") == "success":
                break
            if status.get("status") in ("failed", "cancelled", "error"):
                sys.exit(f"{voice}: {status.get('status')}: {json.dumps(status)[:300]}")
            time.sleep(3)
        url = find_url(status.get("outcome"))
        out = Path("voice") / f"{voice}.mp3"
        subprocess.run(["curl", "-sS", "-L", "--retry", "3", "-o", str(out), url], check=True)
        record.update(url=url, file=str(out), done=time.strftime("%Y-%m-%d %H:%M:%S"))
        RUNS.write_text(json.dumps(runs, indent=2))
        print(f"  {voice}: {out}", flush=True)


if __name__ == "__main__":
    main()
