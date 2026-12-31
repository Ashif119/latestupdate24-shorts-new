# latestupdate24-shorts

Article → Hinglish script (Claude) → Hindi voiceover → 1080×1920 video with captions + logo → Telegram review → YouTube Shorts upload.
Sab kuch GitHub Actions par roz 3 baar apne aap chalta hai (IST 09:00, 14:00, 19:00).

```
latestupdate24.com ──► shorts.cli build ──► Telegram par video ──► (aapka approval) ──► YouTube upload
 (WordPress API)      script → voice → render     review                GitHub "Environment"     privacy: private/unlisted/public
```

## Kya kya banta hai (har video ke liye, `out/<id>/` aur Actions artifact)
`short.mp4` · `voiceover.mp3` · `subtitles.srt` · `draft_script.json` · `youtube_metadata.json` · `assets/scenes/*.png`

## Setup (ek baar, ~30 min)

### 1. Repo
Is folder ko ek naye GitHub repo mein push karein (public ya private). Repo ke **Settings → Actions → General → Workflow permissions** mein *Read and write permissions* select karein.

### 2. Secrets (Settings → Secrets and variables → Actions → *Secrets*)
| Secret | Kahan se |
|---|---|
| `GEMINI_API_KEY` **ya** `ANTHROPIC_API_KEY` (script likhne ke liye, ek hi kaafi) | Gemini: aistudio.google.com/apikey · Claude: console.anthropic.com → API keys |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | neeche "YouTube setup" |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | optional, neeche "Telegram" |

### 3. YouTube setup
1. console.cloud.google.com → naya project → **APIs & Services → Library → YouTube Data API v3 → Enable**.
2. **OAuth consent screen** banayein (External). Apna Google account *Test user* mein add karein.
3. **Credentials → Create credentials → OAuth client ID → Desktop app** → `client_secret.json` download karein.
4. Apne computer par: `pip install google-auth-oauthlib` phir `python tools/youtube_auth.py client_secret.json`. Browser mein channel wala account chunein. Terminal 3 values dega, unhe secrets mein daal dein.
5. ⚠️ **Consent screen ko "In production" par publish karein** (Audience → Publish app). "Testing" mode mein refresh token 7 din mein expire ho jata hai aur automation ruk jayegi. Apne hi channel ke liye "unverified app" warning normal hai.
6. ⚠️ **Naye Google Cloud projects ke API uploads shuru mein private hi rehte hain** jab tak YouTube ka API compliance audit na ho. Isliye default `private` hai: video upload ho jati hai, aap YouTube Studio mein dekh kar manually Public kar dein. Audit ke baad `YT_PRIVACY=public` kar sakte hain.
7. Quota: ek upload ~1600 units, default quota 10,000/din → roz 6 tak uploads theek.

### 4. Telegram (optional, par review ke liye bahut kaam ka)
@BotFather → `/newbot` → token. Bot ko ek message bhejein, phir `https://api.telegram.org/bot<TOKEN>/getUpdates` kholkar `chat.id` copy karein. Dono ko secrets mein daalein.

### 5. Approval gate (recommended)
**Settings → Environments → New environment** → naam **`youtube-upload`** → *Required reviewers* mein khud ko add karein.
Ab har video ka upload job tab tak ruka rahega jab tak aap GitHub (ya GitHub mobile app) mein **Approve** na dabayein. Telegram par video pehle hi aa chuki hoti hai. (Private repo par required reviewers ki availability GitHub plan par depend karti hai; na mile to environment bina reviewer ke banayein, tab upload `private` hone ki wajah se phir bhi safe rahega.)
Government schemes ke numbers galat gaye to channel ki credibility jati hai, isliye approval step hatane ki salah nahi.

### 6. Pehli baar test
**Actions → Daily Shorts → Run workflow**, `skip_upload` ✔ karke. Video Telegram par aur *Artifacts → shorts-package* mein milegi. Sahi lage to bina `skip_upload` ke chalayein.

## Roz ka flow
- Har run **ek** sabse naya, abhi tak process na hua article uthata hai (`MAX_AGE_DAYS`, default 3 din se purana nahi). Naya article nahi to run chupchap khatam.
- `state/processed.json` mein record rehta hai taaki ek article ka do baar video na bane. Dobara banana ho: Run workflow → `post_id` daalein.
- Din mein 2-3 video chahiye to 3 runs kaafi hain; zyada ke liye `cron` lines badha dein (UTC mein likhi hain: IST − 5:30).
- GitHub ka schedule kabhi 10-30 min late chal sakta hai. Public repo mein 60 din tak koi activity na ho to GitHub schedule band kar deta hai; bot ke state commits aam taur par activity mein ginte hain, phir bhi kabhi-kabhi Actions tab check kar lein.

## Apne maujooda article pipeline ke saath
Agar aapka pipeline pehle se `last_article.json` + image banata hai, to WordPress polling ki jagah apne workflow mein article banne ke baad yeh step jodein (details: `examples/add-to-your-existing-workflow.md.yml`):

```bash
python -m shorts.cli build --article-json last_article.json --image <image.jpg> --link "https://latestupdate24.com/<slug>/" --out out
```

## Settings (Settings → Variables → Actions, sab optional)
`LLM_PROVIDER` (auto/gemini/anthropic; auto = Claude key ho to Claude, warna Gemini) · `GEMINI_MODEL` (default `gemini-3.8-flash`; naam badal jaye to ai.google.dev/gemini-api/docs/pricing dekhein) · `SITE_URL` · `TTS_ENGINE` (auto/edge/piper) · `EDGE_VOICE` (`hi-IN-SwaraNeural` female, `hi-IN-MadhurNeural` male) · `ANTHROPIC_MODEL` · `MAX_AGE_DAYS` · `YT_PRIVACY` (private/unlisted/public) · `YT_CATEGORY_ID`.

## Local par chalana
```bash
pip install -r requirements.txt            # + ffmpeg system par
export GEMINI_API_KEY=...      # ya ANTHROPIC_API_KEY=...
python -m shorts.cli build --post-id 123 --out out --no-state
# bina API key ke demo (sample article + sample script, offline Piper voice):
python -m shorts.cli build --article-json examples/sample_article.json --script-json examples/sample_script.json --tts piper --no-state
python -m unittest discover -s tests       # offline tests
```

## Google Pro subscription vs Gemini API key
Google AI Pro (consumer subscription) aur Gemini **API** alag cheezein hain. Forum par users report karte hain ki Pro subscription API ke rate limits nahi badhata. API key aistudio.google.com/apikey se banti hai, aur uska apna free tier hai (Flash models, rate-limited) jo roz 3 scripts ke liye kaafi hona chahiye. Free tier ke limits aur data-use terms Google ke pricing/terms page par check kar lein, kyunki yeh badalte rehte hain.

## Gaming / film / brand news (GTA VI jaise trending topics)
- **Naye templates:** `facts` (release date, platforms, price jaisi key-value list) aur `timeline` (dates ke saath delays/announcements). Hook par optional badge: `CONFIRMED`/`OFFICIAL` (hara) ya `RUMOUR` (orange), taaki afwah ko fact ki tarah na dikhaya jaye. Test sample: `examples/sample_gaming_script.json` (test content hai, asli use se pehle facts verify karein).
- **Game ka footage ya screenshot kabhi use nahi hota.** Rockstar ki [policy](https://support.rockstargames.com/articles/7bNaeoMFTV0iUDGhStTXvz) sirf non-commercial fan use allow karti hai, monetized channel ke liye nahi. Isliye title/keyword mein `gta`, `rockstar`, `playstation`, `xbox`, `marvel`, `netflix`, `trailer` jaise words hon to video article ki photo ke bina, sirf gradient + text + logo se banti hai (log mein: `article image is NOT used`).
- Keyword list badalne ke liye variable `NO_PHOTO_KEYWORDS` (comma separated, default list ko replace karta hai). Agar aapki article images aapki apni ya AI-bani hain aur aap hamesha photo chahte hain: `KEEP_PHOTO=1`.
- Script ke prompt mein rule hai: leaks/spoilers describe nahi karne, har fact ke saath bataana ki kisne announce kiya, aur article jise rumour kahe use unconfirmed label karna.

## Quality aur safety ke guardrails
- Claude ko sirf article ke facts use karne ka instruction hai. Phir har number (screen + narration) article text se match kiya jata hai; na mile to **Telegram caption aur `draft_script.json` mein warning** aati hai ("30 hazaar" jaisi bolchaal ko 30,000 se match karta hai).
- Har article ke hisaab se 4 color themes mein se ek chuna jata hai aur 6 templates (hook, stat, bars, checklist, steps, cta) mein se jo article ke data se fit ho wahi use hote hain. YouTube repetitive, mass-produced content ko demonetize kar sakta hai, isliye hook/visuals ko vary karte rahein aur review step mein weak videos reject karein.
- Description mein "Voiceover: AI-generated" aur official source link (sirf wahi jo article mein ho) apne aap jata hai.

## Jo is repo mein NAHI hai
- Instagram Reels / Facebook upload (Graph API ke liye business account + public video URL chahiye). Chahein to alag step ke roop mein jod sakte hain.
- Trending audio/music. Sirf voiceover hai.

## Files
`shorts/articles.py` source · `scriptgen.py` Claude + fact-check · `tts.py` Edge/Piper · `render.py` templates + ffmpeg · `package.py` SRT/metadata · `notify.py` Telegram · `youtube.py` upload · `cli.py` commands · `.github/workflows/daily-shorts.yml`.


## Real footage (stock clips + screen recording)
Videos ab sirf graphic cards nahi hain: script ke beech ke scenes `clip` hote hain jinke peeche asli video chalti hai, aur har ~3.5 second par cut/zoom aata hai.

- **Stock clips**: Pexels API se (free). pexels.com/api par free key banayein aur GitHub secret `PEXELS_API_KEY` me daalein. Bina key ke clip scenes graphic fallback par chalte hain. Clip ka credit video description me apne aap aa jata hai.
- **Screen recording**: jab narration kisi official website ki baat kare, script article ke hi link ko `screen_url` banati hai aur Playwright us **public** page ko scroll karke record karta hai (koi login/form nahi). Kuch sarkari sites GitHub ke servers ko block karti hain; aisa hone par stock clip ya graphic use hota hai.
- Band karna ho: repo variable `FOOTAGE=0` (sab graphic) ya `SCREEN_RECORD=0` (sirf screen recording band). `CUT_EVERY` (default 3.5) cuts ka gap badalta hai.
- AI-generated video nahi hai, isliye "Altered content" label ki zaroorat nahi, par stock clip kisi asli ghatna ka saboot nahi hai: script ko generic mahaul wale clips hi maangne ko kaha gaya hai. Telegram par review ke waqt check zaroor karein.
