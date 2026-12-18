#!/usr/bin/env python3
"""Cut a narration take at its pauses and place each sentence at the start of its shot.

Usage: python3 align_voice.py voice/English_CalmWoman.mp3 out.m4a
The take must have one pause between each of the 8 lines (gen_voice.py puts them there).
A line that is longer than its shot starts a little earlier, so it never runs into the next line.
"""
import re
import subprocess
import sys

from make_video import SHOTS

LEAD = 0.3      # seconds after a shot starts before its line begins
GAP = 0.25      # minimum silence between two lines
SPILL = 0.2     # a line may run this far into the next shot


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def pauses(path):
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-af", "silencedetect=noise=-38dB:d=0.8", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", log)]
    return list(zip(starts, ends))


def main():
    take, out = sys.argv[1], sys.argv[2]
    gaps = pauses(take)
    if len(gaps) != len(SHOTS) - 1:
        sys.exit(f"expected {len(SHOTS) - 1} pauses, found {len(gaps)}")
    total = duration(take)
    bounds = [0.0] + [e for _, e in gaps]
    stops = [s for s, _ in gaps] + [total]
    segments = [(max(0.0, a - 0.05), min(total, b + 0.1)) for a, b in zip(bounds, stops)]

    shot_starts, t = [], 0.0
    for path, _ in SHOTS:
        shot_starts.append(t)
        t += duration(path)
    shot_starts.append(t)  # start of the end card

    placed, prev_end = [], 0.0
    for i, (a, b) in enumerate(segments):
        length = b - a
        start = max(shot_starts[i] + LEAD, prev_end + GAP)
        latest = shot_starts[i + 1] + SPILL - length
        if start > latest:  # too long for its shot: start earlier, but never before the previous line ends
            start = max(prev_end + GAP, latest)
        placed.append((a, b, start))
        prev_end = start + length
        print(f"line {i + 1}: {length:4.1f} s, starts at {start:5.2f} s (shot starts {shot_starts[i]:5.2f} s)")

    chains, labels = [], []
    for i, (a, b, start) in enumerate(placed):
        ms = int(round(start * 1000))
        chains.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,adelay={ms}|{ms}[l{i}]")
        labels.append(f"[l{i}]")
    graph = ";".join(chains) + ";" + "".join(labels) + f"amix=inputs={len(placed)}:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", take, "-filter_complex", graph, "-map", "[aout]",
                    "-ar", "48000", "-c:a", "aac", "-b:a", "192k", out], check=True)
    print("saved", out, f"(voice ends at {prev_end:.1f} s; video {shot_starts[-1] + 4:.1f} s)")


if __name__ == "__main__":
    main()
