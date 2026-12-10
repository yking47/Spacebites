#!/usr/bin/env python3
"""Vult scripts.json aan met nieuwe video-ideeen via de Claude API (kost centen).
Draait alleen als er minder dan 5 ongebruikte scripts zijn. Vereist ANTHROPIC_API_KEY."""
import os, json, urllib.request
from pathlib import Path
ROOT = Path(__file__).parent
KEY = os.environ.get("ANTHROPIC_API_KEY")
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
entries = json.load(open(ROOT / "scripts.json")); nxt = json.load(open(ROOT / "state.json"))["next"]
if not KEY or len(entries) - nxt >= 5:
    print("Geen nieuwe ideeen nodig (of geen API-sleutel)."); raise SystemExit
used = [e["title"] for e in entries]
prompt = f"""Write 7 NEW TikTok space/science fact scripts for a faceless channel. Rules:
- Only well-established, verifiable facts (NASA/ESA-level). If a number is uncertain, say 'about' or give a range. No myths.
- 120-150 words each (about 45-55 seconds when spoken). Hook in the first sentence. Plain spoken English, no emojis, numbers written as words.
- End each with: Follow for a new space fact every day.
- Do not repeat these topics: {used}
Return ONLY a JSON array. Each item: {{"id": short-slug, "title": str, "script": str, "queries": [4 short stock-video search terms], "scenes": [5 items from: planet:blue, venus:orange, moon:gray, star:orange, galaxy:purple, nebula:blue, hole:orange; palettes allowed: blue, purple, orange, green, red, gray], "caption": short caption with one emoji}}"""
req = urllib.request.Request("https://api.anthropic.com/v1/messages",
    data=json.dumps({"model": MODEL, "max_tokens": 6000, "messages": [{"role": "user", "content": prompt}]}).encode(),
    headers={"x-api-key": KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"})
text = json.load(urllib.request.urlopen(req, timeout=120))["content"][0]["text"]
new = json.loads(text[text.index("["): text.rindex("]") + 1])
ids = {e["id"] for e in entries}
entries += [n for n in new if n["id"] not in ids]
json.dump(entries, open(ROOT / "scripts.json", "w"), indent=1, ensure_ascii=False)
print(f"{len(new)} nieuwe scripts toegevoegd.")
