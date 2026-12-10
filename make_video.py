#!/usr/bin/env python3
"""Maakt 1 TikTok-video (9:16) uit de volgende regel in scripts.json.
Stem: edge-tts (gratis) | Beeld: Pexels API (gratis) | Muziek: zelf gegenereerd | Ondertiteling: ingebrand."""
import os, sys, json, re, subprocess, asyncio, random, math, wave, urllib.request, urllib.parse, shutil
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import scenes

ROOT = Path(__file__).parent
OUT, WORK = ROOT / "output", ROOT / "work"
W, H, FPS = 1080, 1920, 30
VOICE = os.environ.get("TTS_VOICE", "en-GB-RyanNeural")
PEXELS = os.environ.get("PEXELS_API_KEY", "")
PIXABAY = os.environ.get("PIXABAY_API_KEY", "")
TEST_SILENT = os.environ.get("TEST_SILENT") == "1"   # alleen voor testen zonder stem
DEFAULT_SCENES = ["planet:blue", "galaxy:blue", "nebula:blue", "hole:orange", "star:orange"]
DEFAULT_TAGS = "#mystery #unsolved #truestory #history #creepy #storytime #fyp"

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

def make_dark_music(seed, dur, path):
    sr = 44100; n = int((dur + 1) * sr); t = np.arange(n) / sr; rng = random.Random(seed); root = rng.choice([41.2, 43.65, 46.25, 49.0])
    sw = lambda f, a: np.sin(2 * np.pi * f * t) * a
    out = (sw(root, 0.6) + sw(root * 2, 0.3) + sw(root * 3, 0.1) + sw(root * 2 * 1.0595, 0.1)) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * t))
    for k, r_ in enumerate((4, 4 * 1.189, 4 * 1.498)): out += sw(root * r_, 0.07) * (0.5 + 0.5 * np.sin(2 * np.pi * (0.04 + 0.01 * k) * t + k))
    beat, bt = 0.0, 1.1
    while beat < dur:
        for off, amp in ((0, 1.0), (0.24, 0.6)):
            i0 = int((beat + off) * sr); L = min(int(0.35 * sr), n - i0)
            if L > 0: tt = np.arange(L) / sr; out[i0:i0 + L] += np.sin(2 * np.pi * 52 * tt) * np.exp(-tt * 13) * 0.9 * amp
        bt = max(0.62, 1.1 - 0.48 * beat / dur); beat += bt
    nb = 0.0
    while nb < dur - 3:
        f = root * 8 * rng.choice([1.189, 1.335, 1.498, 1.782]); i0 = int(nb * sr); L = min(int(2.5 * sr), n - i0); tt = np.arange(L) / sr
        out[i0:i0 + L] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 1.7) * 0.07; nb += rng.uniform(4, 8)
    ramp = np.clip((t - (dur - 10)) / 10, 0, 1) ** 2; nz = np.random.default_rng(seed).normal(0, 1, n); k = np.ones(30) / 30
    out += np.convolve(nz, k, "same") * ramp * 0.9
    ir = np.random.default_rng(3).normal(0, 1, int(1.3 * sr)) * np.exp(-np.arange(int(1.3 * sr)) / sr * 3.2); size = 1 << (n + len(ir)).bit_length()
    wet = np.fft.irfft(np.fft.rfft(out, size) * np.fft.rfft(ir, size))[:n]; out = out * 0.65 + wet / (np.abs(wet).max() + 1e-6) * np.abs(out).max() * 0.55
    out = out / np.abs(out).max() * 0.6
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((out * 32767).astype(np.int16).tobytes())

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

def _get_json(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "spacebites", **(headers or {})})
    return json.load(urllib.request.urlopen(req, timeout=30))

def pixabay_clip(query, seed, dest):
    if not PIXABAY: return None
    try:
        data = _get_json("https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": PIXABAY, "q": query, "per_page": 20, "safesearch": "true"}))
        hits = [h for h in data.get("hits", []) if h.get("duration", 0) >= 4]
        if not hits: return None
        h = random.Random(seed).choice(hits); v = h["videos"]
        link = (v.get("large", {}).get("url") or v.get("medium", {}).get("url") or v.get("small", {}).get("url"))
        urllib.request.urlretrieve(link, dest); return dest
    except Exception as e:
        print("Pixabay mislukt:", e); return None

def nasa_clip(query, seed, dest):
    try:
        data = _get_json("https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": query, "media_type": "video"}))
        items = data["collection"]["items"]
        if not items: return None
        it = random.Random(seed).choice(items[:20])
        files = _get_json(it["href"])
        mp4 = [f for f in files if f.lower().endswith(".mp4")]
        pick = next((f for f in mp4 if "~medium" in f), None) or next((f for f in mp4 if "~mobile" in f), None) or (mp4[0] if mp4 else None)
        if not pick: return None
        urllib.request.urlretrieve(pick.replace("http://", "https://").replace(" ", "%20"), dest); return dest
    except Exception as e:
        print("NASA mislukt:", e); return None

def get_clip(query, seed, dest):
    return pexels_clip(query, seed, dest) or pixabay_clip(query, seed, dest) or nasa_clip(query, seed, dest)

def _commons(query, seed, dest):
    try:
        url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search",
            "gsrsearch": query + " filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 12, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1400})
        pages = list(_get_json(url).get("query", {}).get("pages", {}).values())
        ok = []
        for p in sorted(pages, key=lambda x: x.get("index", 0)):
            ii = (p.get("imageinfo") or [{}])[0]; lic = (ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "") or "").lower()
            if ii.get("mime") in ("image/jpeg", "image/png") and ii.get("width", 0) >= 700 and ("public domain" in lic or lic.startswith("pd") or "cc0" in lic):
                ok.append(ii.get("thumburl") or ii.get("url"))
        if not ok: return None
        urllib.request.urlretrieve(ok[0] if len(ok) < 2 else random.Random(seed).choice(ok[:3]), dest); return dest
    except Exception as e:
        print("Commons mislukt:", e); return None

def _pixabay_photo(query, seed, dest):
    if not PIXABAY: return None
    try:
        data = _get_json("https://pixabay.com/api/?" + urllib.parse.urlencode({"key": PIXABAY, "q": query, "image_type": "photo", "orientation": "vertical", "per_page": 20, "safesearch": "true"}))
        hits = data.get("hits", [])
        if not hits: return None
        urllib.request.urlretrieve(random.Random(seed).choice(hits[:12])["largeImageURL"], dest); return dest
    except Exception as e:
        print("Pixabay foto mislukt:", e); return None

def get_photo(q, alt, seed, dest):
    if os.environ.get("TEST_PHOTO"): return os.environ["TEST_PHOTO"]
    return _commons(q, seed, dest) or _pixabay_photo(alt, seed, dest)

def render_story_segment(i, e, seed, dur, t0, total, dest):
    ph, alt = e["photos"], e["alt"]; photo = get_photo(ph[i % len(ph)], alt[i % len(alt)], seed, str(WORK / f"photo{i}.jpg"))
    print(f"  foto: {'ja' if photo else 'nee, noodbeeld'}", flush=True)
    if photo:
        try: scenes.render_photo(photo, seed, dur, t0, total, FPS, dest, e.get("mood", "noir")); return
        except Exception as ex: print("  foto-render mislukt:", ex)
    scenes.render_scene("nebula:gray", seed, dur, t0, total, FPS, dest)

def render_segment(i, spec, query, seed, dur, t0, total, dest):
    if os.environ.get("USE_STOCK") == "1":
        src = get_clip(query, seed, WORK / f"clip{i}.mp4")
        if src:
            vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,format=yuv420p"
            run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(src), "-t", f"{dur:.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "8M", "-bufsize", "16M", str(dest)]); return
    scenes.render_scene(spec, seed, dur, t0, total, FPS, dest)

def make_fx(starts, dur, path):
    sr = 44100; n = int((dur + 1) * sr); out = np.zeros(n, np.float32); rng = np.random.default_rng(1)
    for st in starts:
        L = int(0.55 * sr); i0 = int(st * sr)
        if i0 + L > n: continue
        t = np.arange(L) / sr; nz = rng.normal(0, 1, L).astype(np.float32); k = np.ones(60, np.float32) / 60
        nz = np.convolve(np.convolve(nz, k, "same"), k, "same") * 6
        env = np.minimum(t / 0.22, 1) * np.exp(-np.maximum(t - 0.22, 0) * 7)
        thump = np.sin(2 * np.pi * (70 - 40 * t / 0.5) * t) * np.exp(-t * 8)
        out[i0:i0 + L] += (nz * env * 0.5 + thump * 0.7).astype(np.float32)
    out = np.clip(out, -1, 1) * 0.6
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((out * 32767).astype(np.int16).tobytes())

# ---------- 4. ondertiteling (ASS, huidig woord geel) ----------
def ts(x):
    cs = int(round(x * 100)); return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

def make_ass(words, total, path, title=""):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Title,DejaVu Sans,96,&H0000D7FF,&H0000D7FF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,8,3,8,70,70,300,1\nStyle: Default,DejaVu Sans,86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,80,80,560,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.!?,]$", w[2]): chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    lines = []
    if title: lines.append(f"Dialogue: 1,{ts(0)},{ts(3.0)},Title,,0,0,0,,{{\\fad(120,400)\\fscx55\\fscy55\\t(0,260,\\fscx100\\fscy100)}}{title.upper()}")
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
        if re.search(r"[.!?]$", w[2]) and (w[1] - start >= 4.0 or i == len(words) - 1):
            segs.append((start, w[1])); start = w[1]
    if not segs or segs[-1][1] < words[-1][1]: segs.append((start, words[-1][1]))
    segs = [(a, b) for a, b in segs]; segs[-1] = (segs[-1][0], total)
    seed = sum(map(ord, e["id"]))
    specs = e.get("scenes") or DEFAULT_SCENES
    for i, (a, b) in enumerate(segs):
        print(f"Scene {i + 1}/{len(segs)}", flush=True)
        if "photos" in e: render_story_segment(i, e, seed + i, b - a, a, total, WORK / f"seg{i}.mp4")
        else: render_segment(i, specs[i % len(specs)], e["queries"][i % len(e["queries"])], seed + i, b - a, a, total, WORK / f"seg{i}.mp4")
    (WORK / "list.txt").write_text("".join(f"file 'seg{i}.mp4'\n" for i in range(len(segs))))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(WORK / "list.txt"), "-c", "copy", str(WORK / "video.mp4")])
    make_ass(words, total, WORK / "subs.ass", e["title"]); (make_dark_music if "photos" in e else make_music)(seed, total, WORK / "music.wav"); make_fx([a for a, _ in segs], total, WORK / "fx.wav")

    name = f"{idx + 1:03d}_{e['id']}"; final = OUT / f"{name}.mp4"
    run(["ffmpeg", "-y", "-i", "video.mp4", "-i", "voice.wav", "-i", "music.wav", "-i", "fx.wav", "-filter_complex",
         f"[1:a]volume=1.0[v];[2:a]volume=0.10,afade=t=in:d=1,afade=t=out:st={total - 1.5:.2f}:d=1.5[m];[3:a]volume=0.5[x];"
         f"[v][m][x]amix=inputs=3:duration=longest:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]",
         "-map", "0:v", "-map", "[a]", "-vf", "ass=subs.ass", "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-maxrate", "6M", "-bufsize", "12M",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", "-movflags", "+faststart", str(final.resolve())], cwd=WORK)
    cap = e.get("caption", e["title"]) + "\n\n" + e.get("hashtags", DEFAULT_TAGS)
    (OUT / f"{name}.txt").write_text(cap, encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"video": final.name, "caption": cap, "title": e["title"]}))
    if os.environ.get("UPDATE_STATE", "1") == "1" and "VIDEO_INDEX" not in os.environ:
        state["next"] = idx + 1; json.dump(state, open(state_p, "w"))
    print(f"Klaar: {final}  ({total:.1f}s)")

if __name__ == "__main__": main()
