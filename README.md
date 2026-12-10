# SpaceBites – dagelijkse ruimtevideo's (Engels, 9:16)

Elke dag: script → stem → beeld → ondertiteling → muziek → klaar voor TikTok.

## Eenmalig instellen
1. Maak op github.com een nieuwe **Public** repository (bijv. `spacebites`).
2. Zet alle bestanden uit deze map erin (zelfde mapstructuur, ook `.github/workflows/daily.yml`).
3. Repo → Settings → Secrets and variables → Actions → **New repository secret**:
   - `PEXELS_API_KEY` (gratis op pexels.com/api) – voor de beelden
   - `ANTHROPIC_API_KEY` (optioneel, centen per dag) – voor automatisch nieuwe ideeen
4. Tab **Actions** → "Dagelijkse ruimtevideo" → **Run workflow** om te testen.
5. Open de afgelopen run → onderaan **Artifacts → video-van-vandaag** → download de mp4 + caption (.txt).

## Posten op TikTok (kies 1)
- **A. Handmatig, 30 sec per dag (gratis):** download de video uit Actions en upload in TikTok met de caption uit het .txt-bestand. Zet "AI-gegenereerde inhoud" aan.
- **B. Volledig automatisch (betaald):** een dienst met TikTok-API, bijv. Upload-Post (rond 14 euro/maand, TikTok alleen in betaalde plannen; controleer prijs en velden). Zet secrets `UPLOADPOST_API_KEY` en `UPLOADPOST_USER` en een *variable* `PUBLISH_PROVIDER` = `uploadpost`.
- **C. Planner (Buffer):** download een batch en plan ze in Buffer op 18:00.

## Eerlijke beperkingen
- Gratis stem (edge-tts) is een onofficiele route en kan ooit stoppen. Dan valt het systeem terug op een robotstem; vervang desnoods door een betaalde stem.
- TikTok-posts via de API blijven privé tot de app door TikTok is goedgekeurd; gebruik daarom een goedgekeurde dienst (optie B).
- Door AI geschreven feiten kunnen fout zijn. Lees nieuwe scripts in scripts.json eerst na.
- GitHub kan de start enkele minuten vertragen, dus "rond 18:00".
- Test lokaal: `TEST_SILENT=1 python make_video.py`
