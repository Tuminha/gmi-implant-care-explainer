# Gum care around a dental implant: a patient video built on GMI Cloud

A 60-second patient-education video about keeping the gum and bone around a dental implant healthy.
It was made with image, video and voice models on GMI Cloud, and checked by a clinician at every step.
It is the second video in a series. The first one is [gmi-gum-health-explainer](https://github.com/Tuminha/gmi-gum-health-explainer), about gum disease around a natural tooth.

> Disclosure: Sponsored by GMI Cloud. I am a GMI Cloud ambassador (Clouder).
> @gmi_cloud #GMICloud #GMIStudio

Written by Francisco Teixeira Barbosa, oral surgeon and co-founder of Periospot.
The video is general education, not personal medical advice. It shows drawn illustrations, not real patients.

**Watch:** [16:9 video](final/implant-care-16x9.mp4) (1080p, 60 s) and [vertical 9:16 video](final/implant-care-9x16.mp4) for Reels and Shorts.

## What the video shows

One implant with its crown, seen from the side, in eight steps:

1. Healthy implant
2. Plaque on the implant crown
3. Peri-implant mucositis: the gum is red and swollen, the bone is unchanged
4. Peri-implantitis: bone is lost around the top threads
5. Treatment: the gum calms down, and the bone that is left is protected
6. Cleaning at home with an interdental brush
7. Check-up: gentle measuring around the implant
8. Professional cleaning

The wording follows the 2017 World Workshop classification (Berglundh et al., J Clin Periodontol 2018, PMID 29926491)
and the EFP S3 guideline on peri-implant diseases (Herrera et al., J Clin Periodontol 2023, PMID 37271498).

## The pipeline

| Step | Tool | File in this repo |
|---|---|---|
| 1. Seven pictures, each an edit of an approved one | `gpt-image-2.5-sunburst-edit` on GMI Cloud (image API) | `frames.json`, `gen_stills.py` |
| 2. Same position, colours and implant in every picture | Python on the Mac, no AI | `finish_stills.py` |
| 3. The probe for the check-up | drawn in code | `draw_probe.py` |
| 4. Clinician check of every picture | (a person) | `stills/`, `docs/stills-approved.png` |
| 5. Three clips, each with a start and an end picture | `kling-v3-image-to-video` on GMI Cloud | `clips.json`, `gen_clips.py` |
| 6. Camera, brush, probe and curette moves for the other five shots | Python and ffmpeg on the Mac | `make_shots.py` |
| 7. Voice | `minimax-tts-speech-2.8-hd` on GMI Cloud (text-to-speech) | `narration.json`, `gen_voice.py`, `align_voice.py` |
| 8. Labels, disclaimer, end card, edit, 16:9 and 9:16 | ffmpeg and PyMuPDF on the Mac | `make_video.py` |

All three model scripts call the same GMI request queue: `POST https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests`,
then poll the request until it says `success`, then download the file it points to.
Every request is logged (`runs.json`, `clips_runs.json`, `voice_runs.json`), so each picture, clip and voice take can be traced back to its exact prompt.

## Step 1: pictures as a chain of edits

Eight pictures made one by one will not show the same implant. So:

- Picture 1 starts from the approved healthy-tooth picture of the [first video](https://github.com/Tuminha/gmi-gum-health-explainer). The edit replaces the natural root with an implant and keeps the view, the crown, the colours and the style. The two videos look like one series.
- Every other picture is an edit of an approved picture: plaque from the healthy implant, mucositis from plaque, peri-implantitis from mucositis, treatment from peri-implantitis. The brush starts from the healthy implant, and the curette from the plaque picture.
- Every prompt starts with the same style lock: flat textbook illustration, side cross-section, a fixed palette, and "no text, no labels, no people, no hands, no blood, no pus".
- No text inside the pictures. Labels are added in the edit.

One picture was made twice. In the first brush picture, the tip of the brush ended inside the crown (`docs/brush-take1-vs-final.jpg`, left).
The second prompt says the brush lies in front of the crown and its tip comes out on the far side (right).

## Step 2: fixing what a chain of edits changes

An edit of an edit slowly drifts. Over the chain, the pictures moved by a few pixels and the background got a little bluer with every edit.
The implant must not change between steps, so `finish_stills.py` does three things, with no new AI call:

1. It moves each picture back to the position of picture 1.
2. It matches the colours to picture 1.
3. It pastes the implant and its connector from picture 1 back, pixel for pixel.

The AI originals stay in `stills/raw/`, the finished pictures in `stills/`.

## Step 3: the probe is drawn, not generated

In the first video, the image model drew the probe wrong twice (through the gum, then too deep and without markings), so the final probe was drawn in code.
This video reuses that drawing (`draw_probe.py`): it slides in beside the crown, parallel to the implant, and stops at a shallow depth above the bone.
When an instrument must have exact geometry, draw it. Let the model do the anatomy around it.

The clinician approved all eight pictures at the first check (`docs/stills-approved.png`).

## Step 4: only three shots need a video model

Only three steps change the anatomy: the gum turns red (mucositis), the bone goes down (peri-implantitis), and the gum calms (treatment).
For these, Kling gets two approved pictures, one to start and one to end, so the model only fills the motion between two checked states.
`make_shots.py` then matches the clip colours to the approved pictures and pastes the crown and the metal back.
No clip needed a retake.

The other five shots move in code: a slow camera move, and the brush, the probe and the curette sliding in.
No model touches the anatomy there.

## Step 5: voice and edit

The narration has 8 lines, one per step, in one voice (English_CalmWoman, the same voice as the first video).
The whole text goes in one request, with a pause marker `<#1.2#>` between the lines. `align_voice.py` cuts the take at the pauses and starts each line at the start of its shot.

`make_video.py` draws every label, the line "General education, not personal medical advice." and the end card as transparent pictures with PyMuPDF, and lays them over the video.

The vertical version uses the same pictures and the same clips, with no new AI call.
Plain background is added above and below each picture, then a tall camera view is cut out.
In the brush step the view is wider, so the whole brush fits.

## What it cost

List prices on GMI Cloud, 15 December 2026. I did not check the exact charges in the console.

| Item | Model | Amount |
|---|---|---|
| 8 pictures (7 steps, 1 retake) | gpt-image-2.5-sunburst-edit, high quality, about USD 0.20 per picture | at most USD 1.60 |
| 1 clip, 5 s, mode `4k` | kling-v3-image-to-video, no sound, USD 0.42 per second | USD 2.10 |
| 2 clips, 10 s, mode `pro` | kling-v3-image-to-video, no sound, USD 0.168 per second | USD 1.68 |
| Voice, 773 characters (plus one failed request, if GMI charged it) | minimax-tts-speech-2.8-hd, USD 0.10 per 1,000 characters | USD 0.08 to 0.16 |
| Probe, instrument moves, vertical version, edit | none (made on the Mac) | USD 0 |
| **Total** | | **at most USD 5.54** |

The `4k` clip came back at 1280x720, the same size as `pro`. At list price, USD 1.26 of it bought nothing extra.

## Practical notes

- If a request fails or times out, do not send it again at once. List your requests first (`gen_stills.py --list`): the file is often made already, and you would pay twice.
- One picture request failed with a server error at GMI. The first voice request failed after 10 minutes with `UPSTREAM_TIMEOUT`; the second one worked.
- Kling `4k` mode returned 1280x720 in this run, like `pro`. Use `pro` unless you check the size first.
- `frames.json` reads picture 1 of the first video from `../gmi-gum-health-explainer`. Clone both repos side by side to make picture 1 again.
- `make_video.py` uses the Arial fonts that come with macOS.

## Run it

```bash
GMI_API_KEY=... python3 gen_stills.py 1          # picture 1; then 2 and 6, then 3 and 8, then 4, then 5
uv run --with pillow --with numpy python finish_stills.py
uv run --with pymupdf python draw_probe.py stills/frame-01.png stills/frame-07.png
uv run --with pillow --with numpy python make_shots.py inputs
GMI_API_KEY=... python3 gen_clips.py 3 4 5      # add --dry-run for the cost only
GMI_API_KEY=... python3 gen_voice.py English_CalmWoman
mkdir -p build && python3 align_voice.py voice/English_CalmWoman.mp3 build/voice.m4a
uv run --with pillow --with numpy python make_shots.py shots
uv run --with pymupdf python make_video.py build/implant-care-16x9.mp4 build/voice.m4a
uv run --with pillow --with numpy python make_shots.py shots --vertical
uv run --with pymupdf python make_video.py build/implant-care-9x16.mp4 build/voice.m4a --vertical
```

## Files

| File | What it is |
|---|---|
| `frames.json` | Style lock and the picture prompts |
| `gen_stills.py` | Makes the pictures with GPT Image 2.5 on GMI Cloud |
| `finish_stills.py` | Matches position, colours and the implant to picture 1 |
| `draw_probe.py` | Draws the probe onto picture 1 for the check-up |
| `clips.json`, `gen_clips.py` | Motion prompts and the Kling requests |
| `make_shots.py` | The eight shots, 16:9 and vertical |
| `narration.json`, `gen_voice.py` | The 8 narration lines and the voice request |
| `align_voice.py` | Places each line at the start of its shot |
| `make_video.py` | Labels, disclaimer, end card and the final edit |
| `runs.json`, `clips_runs.json`, `voice_runs.json` | Every request: model, prompt, request id, time |
| `stills/` | The approved pictures; `stills/raw/` has the AI originals and the first brush picture |
| `clips/` | The Kling clips and the finished shots (16:9 and vertical) |
| `voice/` | The voice take |
| `docs/` | The review sheet of the approved pictures and the brush retake |
| `final/` | The finished videos |
