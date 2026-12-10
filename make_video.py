#!/usr/bin/env python3
"""Maakt 1 TikTok-video (9:16) uit de volgende regel in scripts.json.
Stem: edge-tts (gratis) | Beeld: Pexels API (gratis) | Muziek: zelf gegenereerd | Ondertiteling: ingebrand."""
import os, sys, json, re, subprocess, asyncio, random, math, wave, urllib.request, urllib.parse, shutil
from pathlib import Path
import numpy as np

ROOT = Path(__file__).parent
OUT, WORK = ROOT / "output", ROOT / "work"
W, H, FPS = 1080, 1920, 30
VOICE = os.environ.get("TTS_VOICE", "en-US-AndrewNeural")
PEXELS = os.environ.get("PEXELS_API_KEY", "")
TEST_SILENT = os.environ.get("TEST_SILENT") == "1"   # alleen voor testen zonder stem
DEFAULT_TAGS = "#space #spacefacts #astronomy #science #didyouknow #learnontiktok #fyp"

def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(r.stderr[-1500:]); raise SystemExit(f"Commando mislukt: {cmd[0]}")
    return r

def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)]).stdout)

# ---------- 1. stem + woordtiming ----------
def estimate_words(text, total):
    toks = text.split(); wts = [len(t) + 2 for t in toks]; s = sum(wts); t = 0.0; out = []
    for tok, w in zip(toks, wts):
        d = total * w / s; out.append((t, t + d, tok)); t += d
    return out

async def edge_tts_run(text, out_mp3):
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, VOICE, rate="+4%", boundary="WordBoundary")
    except TypeError:
        comm = edge_tts.Communicate(text, VOICE, rate="+4%")
    words = []
    with open(out_mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return words

def make_voice(text, wav):
    mp3 = WORK / "voice.mp3"; words = []
    try:
        words = asyncio.run(edge_tts_run(text, mp3))
        if not mp3.exists() or mp3.stat().st_size < 1000: raise RuntimeError("lege audio")
        run(["ffmpeg", "-y", "-i", str(mp3), "-ar", "44100", "-ac", "1", str(wav)])
    except Exception as e:
        print("edge-tts mislukt:", e)
        if shutil.which("espeak-ng"):
            print("Noodstem: espeak-ng")
            run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", str(WORK / "e.wav"), text])
            run(["ffmpeg", "-y", "-i", str(WORK / "e.wav"), "-ar", "44100", "-ac", "1", str(wav)])
        elif TEST_SILENT:
            n = len(text.split()); run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono", "-t", str(n / 2.6), str(wav)])
        else:
            raise SystemExit("Geen stem beschikbaar.")
        words = []
    d = duration(wav)
    if not words or abs(words[-1][1] - d) > d * 0.35:
        words = estimate_words(text, d - 0.15)
    return words, d

# ---------- 2. muziek (zelf gegenereerd, geen rechten) ----------
def make_music(seed, dur, path):
    sr = 44100; n = int((dur + 1) * sr); t = np.arange(n) / sr
    rng = random.Random(seed); root = rng.choice([55.0, 61.74, 65.41, 73.42])
    ratios = [1, 1.189, 1.498, 2, 2.378, 3]
    sig = np.zeros(n)
    for i, r in enumerate(ratios):
        for det in (-0.4, 0.4):
            f = root * r + det
            sig += np.sin(2 * np.pi * f * t + i) * (0.5 / (i + 1)) * (0.6 + 0.4 * np.sin(2 * np.pi * (0.05 + 0.02 * i) * t + i))
    sig += 0.25 * np.sin(2 * np.pi * root * 0.5 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.5 * t))  # zachte puls
    sig /= np.max(np.abs(sig)); sig *= 0.6
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((sig * 32767).astype(np.int16).tobytes())

# ---------- 3. beelden ----------
def pexels_clip(query, seed, dest):
    if not PEXELS: return None
    try:
        url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode({"query": query, "orientation": "portrait", "per_page": 10})
        req = urllib.request.Request(url, headers={"Authorization": PEXELS, "User-Agent": "spacebites"})
        data = json.load(urllib.request.urlopen(req, timeout=30))
        vids = [v for v in data.get("videos", []) if v.get("duration", 0) >= 4]
        if not vids: return None
        v = random.Random(seed).choice(vids)
        files = [f for f in v["video_files"] if f.get("height", 0) > f.get("width", 0) and 720 <= f.get("width", 0) <= 1440] or v["video_files"]
        f = sorted(files, key=lambda x: abs(x.get("width", 0) - 1080))[0]
        urllib.request.urlretrieve(f["link"], dest); return dest
    except Exception as e:
        print("Pexels mislukt:", e); return None

def render_segment(i, query, seed, dur, dest):
    src = pexels_clip(query, seed, WORK / f"clip{i}.mp4")
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,eq=brightness=-0.04:saturation=1.05,format=yuv420p"
    if src: inp = ["-stream_loop", "-1", "-i", str(src)]
    else:
        inp = ["-f", "lavfi", "-i", f"gradients=s=270x480:c0=0x050a1f:c1=0x2a1250:speed=0.015:rate={FPS}:seed={seed % 1000}"]
        vf = f"scale={W}:{H}:flags=bicubic,fps={FPS},vignette,format=yuv420p"
    run(["ffmpeg", "-y", *inp, "-t", f"{dur:.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "8M", "-bufsize", "16M", str(dest)])

# ---------- 4. ondertiteling (ASS, huidig woord geel) ----------
def ts(x):
    cs = int(round(x * 100)); return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

def make_ass(words, total, path):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,80,80,560,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.!?,]$", w[2]): chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    lines = []
    for ch in chunks:
        for k, (s, e, _) in enumerate(ch):
            end = ch[k + 1][0] if k + 1 < len(ch) else e + 0.12
            txt = " ".join((r"{\c&H00D7FF&}" + t.upper() + r"{\c&HFFFFFF&}") if j == k else t.upper() for j, (_, _, t) in enumerate(ch))
            lines.append(f"Dialogue: 0,{ts(s)},{ts(end)},Default,,0,0,0,,{txt}")
    path.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")

# ---------- hoofdprogramma ----------
def main():
    entries = json.load(open(ROOT / "scripts.json")); state_p = ROOT / "state.json"
    state = json.load(open(state_p)) if state_p.exists() else {"next": 0}
    idx = int(os.environ.get("VIDEO_INDEX", state["next"])) % len(entries); e = entries[idx]
    print(f"Video {idx}: {e['title']}")
    shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir(parents=True); OUT.mkdir(exist_ok=True)

    voice_wav = WORK / "voice.wav"; words, vdur = make_voice(e["script"], voice_wav)
    total = vdur + 0.9
    # segmenten van ~5 sec, op zinsgrenzen
    segs, start, first = [], 0.0, 0
    for i, w in enumerate(words):
        if re.search(r"[.!?]$", w[2]) and (w[1] - start >= 4.5 or i == len(words) - 1):
            segs.append((start, w[1])); start = w[1]
    if not segs or segs[-1][1] < words[-1][1]: segs.append((start, words[-1][1]))
    segs = [(a, b) for a, b in segs]; segs[-1] = (segs[-1][0], total)
    seed = sum(map(ord, e["id"]))
    for i, (a, b) in enumerate(segs):
        render_segment(i, e["queries"][i % len(e["queries"])], seed + i, b - a, WORK / f"seg{i}.mp4")
    (WORK / "list.txt").write_text("".join(f"file 'seg{i}.mp4'\n" for i in range(len(segs))))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(WORK / "list.txt"), "-c", "copy", str(WORK / "video.mp4")])
    make_ass(words, total, WORK / "subs.ass"); make_music(seed, total, WORK / "music.wav")

    name = f"{idx + 1:03d}_{e['id']}"; final = OUT / f"{name}.mp4"
    run(["ffmpeg", "-y", "-i", "video.mp4", "-i", "voice.wav", "-i", "music.wav", "-filter_complex",
         f"[1:a]volume=1.0[v];[2:a]volume=0.10,afade=t=in:d=1,afade=t=out:st={total - 1.5:.2f}:d=1.5[m];"
         f"[v][m]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]",
         "-map", "0:v", "-map", "[a]", "-vf", "ass=subs.ass", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "9M", "-bufsize", "18M",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", "-movflags", "+faststart", str(final.resolve())], cwd=WORK)
    cap = e.get("caption", e["title"]) + "\n\n" + e.get("hashtags", DEFAULT_TAGS)
    (OUT / f"{name}.txt").write_text(cap, encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"video": final.name, "caption": cap, "title": e["title"]}))
    if os.environ.get("UPDATE_STATE", "1") == "1" and "VIDEO_INDEX" not in os.environ:
        state["next"] = idx + 1; json.dump(state, open(state_p, "w"))
    print(f"Klaar: {final}  ({total:.1f}s)")

if __name__ == "__main__": main()
