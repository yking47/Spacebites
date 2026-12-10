#!/usr/bin/env python3
"""Optioneel: post de video automatisch via een betaalde dienst (Upload-Post).
Zet PUBLISH_PROVIDER=uploadpost en de secrets UPLOADPOST_API_KEY + UPLOADPOST_USER.
LET OP: controleer de actuele velden in de documentatie van Upload-Post; deze koppeling is hier niet getest."""
import os, json, sys
from pathlib import Path
ROOT = Path(__file__).parent; out = ROOT / "output"
if os.environ.get("PUBLISH_PROVIDER", "none") != "uploadpost":
    print("Geen automatische publicatie ingesteld. Video staat klaar in output/."); sys.exit(0)
import requests
meta = json.load(open(out / "latest.json"))
r = requests.post("https://api.upload-post.com/api/upload",
    headers={"Authorization": "Apikey " + os.environ["UPLOADPOST_API_KEY"]},
    data={"user": os.environ["UPLOADPOST_USER"], "platform[]": "tiktok", "title": meta["caption"]},
    files={"video": open(out / meta["video"], "rb")}, timeout=300)
print(r.status_code, r.text[:500]); r.raise_for_status()
