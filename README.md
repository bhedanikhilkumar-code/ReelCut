# ReelCut ✂️🎬

[![CI](https://github.com/bhedanikhilkumar-code/ReelCut/actions/workflows/ci.yml/badge.svg)](https://github.com/bhedanikhilkumar-code/ReelCut/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/bhedanikhilkumar-code/ReelCut)](https://github.com/bhedanikhilkumar-code/ReelCut/releases/latest)
[![License: MIT](https://img.shields.io/github/license/bhedanikhilkumar-code/ReelCut)](LICENSE)

**Turn any long video into ready-to-post YouTube Shorts and Instagram Reels, with Hindi, Gujarati or English captions. Free, and it runs on your own computer.**

Paste a YouTube link (or pick a video from your phone/computer) → ReelCut finds the best moments → you get vertical clips with captions, a title and hashtags, ready to post.

> Developer? See [CONTRIBUTING.md](CONTRIBUTING.md). What changed in each version: [CHANGELOG.md](CHANGELOG.md).

---

## What you get
- ✅ Works with a **YouTube video link**, a **YouTube playlist**, or your **own video file** (MP4, MOV, MKV, WEBM)
- ✅ Picks the most interesting parts automatically
- ✅ Captions in **Hindi, Gujarati or English**, word by word
- ✅ **Hinglish / Gujlish captions**: Hindi or Gujarati speech written in Roman letters, the way people type on WhatsApp ("aaj hum kya karenge"), with one tap
- ✅ Keeps the speaker's face in the middle of the frame
- ✅ Sizes for **Shorts / Reels (9:16)**, **Instagram feed (4:5)** and **square (1:1)**
- ✅ Catchy title, description and hashtags for every clip
- ✅ Optional background music that gets quieter when someone talks
- ✅ Check and edit clips before they are made
- ✅ Download each clip, or **publish straight to YouTube Shorts and Instagram Reels**

---

## Install (one time, about 10 minutes)

### Windows (easiest, no Python needed)
1. Go to the [latest release](https://github.com/bhedanikhilkumar-code/ReelCut/releases/latest) and download **ReelCut-Setup-x.y.z.exe**.
2. Double-click it and click **Next** until it finishes.
   If Windows shows "Windows protected your PC", click **More info** → **Run anyway** (ReelCut is free and not yet code-signed).
3. Open **ReelCut** from the Start menu or desktop. Your browser opens ReelCut automatically. 🎉

Keep the black ReelCut window open while you use it. Close it when you are done.
Your clips are saved in `%LOCALAPPDATA%\ReelCut`. To remove ReelCut, use **Settings → Apps → ReelCut → Uninstall**.

<details>
<summary>Other way: run from the ZIP with Python</summary>

1. Install **Python** from [python.org/downloads](https://www.python.org/downloads/) and tick **"Add Python to PATH"**.
2. Click the green **Code** button → **Download ZIP**, then **Extract All**.
3. Double-click **`start.bat`** in that folder (the first run installs FFmpeg and takes a few minutes).
</details>

### Mac / Linux
1. Install Python 3.12 or newer and FFmpeg (Mac: `brew install python ffmpeg`, Ubuntu 24.04 or newer: `sudo apt install python3 python3-venv ffmpeg`).
2. Download the ZIP as above and extract it.
3. Open Terminal in that folder and run `./start.sh`.
4. Open **http://localhost:8000** in your browser.

### Already have Docker Desktop?
Open the folder in a terminal, run `docker compose up`, then open **http://localhost:8000**.

**Next time:** open ReelCut from the Start menu (or run `start.bat` / `./start.sh` again).

---

## How to make Shorts

ReelCut speaks English, हिंदी and ગુજરાતી: switch with **EN / हिं / ગુ** at the top. English is the default.

1. **Add your video**: paste a YouTube link in the big box (or tap **Paste**), or drag a video file onto it / click **browse files**.
   A playlist link is spotted automatically; choose how many of its videos to use (3, 5 or 10).
2. **Choose style**: tap a caption look. The **Preview** on the right shows it live on a sample clip.
   - **Hormozi** big caps with a yellow word, **Beast** heavy caps with a green word, **Pop** orange word that grows, **Neon** soft glow, **Single** one big word at a time, **Karaoke** highlights each word, **Boxed** text on a dark box, **Minimal** plain text, or **No captions**.
   - Below the styles, set the caption **Size** and **Top / Middle / Bottom**.
   - **Caption letters**: keep the **Original script** (हिंदी / ગુજરાતી) or pick **Hinglish (Roman)** to write the same words in English letters. English words like "video" or "phone" come out spelled in English.
3. **Settings** tab (optional, ReelCut remembers your choices next time)
   | Setting | What it means |
   |---|---|
   | Spoken language | Auto, हिंदी, ગુજરાતી or English |
   | Format | **9:16** for Shorts, Reels and Stories. **4:5** for Instagram feed. **1:1** square |
   | How many clips | 1 to 10 |
   | Framing | **Auto** follows the speaker's face. **Blurred background card** fits the whole video. **Centre crop** cuts the middle |
   | Clip length | Shortest and longest clip in seconds. Shorts must be **60 seconds or less** |
   | Background music | Pick a song, or tap **＋** to add one. The slider sets how loud it is |
   | Hook title on top | A big catchy headline for the first seconds |
   | Let me check clips first | Change start/end times and titles, or untick clips you don't want, before they are made |
   Tap **Reset** anytime.
4. Click **Make Shorts**. You'll see each step: Download → Listen → Pick moments → Make clips.
   A 10-minute video usually takes a few minutes; the very first run also downloads the speech model.
   If something fails, ReelCut tells you why in plain words and gives a **Try again** button.
5. **Get your clips**: the best one is marked **⭐ Best moment**. For each clip you can
   download the **Video**, copy the **Caption** (title + hashtags) in one tap, get **Subtitles (.srt)**,
   or post it to YouTube or Instagram. **Download all** saves every clip.
6. Your past videos are listed under **Recent**; click one to open it again.

Tip: the 🌓 button at the top switches between light and dark mode.

---|---|
   | Language | Language spoken in the video. Not sure? Pick **Auto detect** |
   | Clips | How many Shorts you want (1 to 10) |
   | Min sec / Max sec | Shortest and longest clip length. Shorts must be **60 seconds or less** |
   | Format | **9:16** for Shorts, Reels and Stories. **4:5** for Instagram feed. **1:1** square |
   | Framing | **Auto** follows the face. **Blurred card** fits the whole video with a blurred background. **Crop** cuts the centre |
   | Captions | **hormozi**, **beast**, **pop**, **neon**, **single**, **karaoke**, **boxed**, **minimal** or **none** |
   | Caption position | Bottom, middle or top of the screen |
   | Caption letters | **native** (original script) or **roman** (Hinglish / Gujlish) |
   | Background music | Pick a song you added (use **Add a music track**), or None |
   | Music volume | 0.12 is soft background. Higher is louder |
   | Hook title on top | Shows a short catchy title at the start of the clip |
   | Let me review clips | Lets you change start/end times and titles before the clips are made |
3. Click **Make Shorts** and wait. You'll see the progress bar.
   A 10-minute video usually takes a few minutes; the very first run also downloads the speech model.
4. **Get your clips**: watch each one, then click **Download MP4** or **SRT** (subtitle file).
   Each clip shows its title and hashtags. Copy them when you post.

---

## Post directly to YouTube (optional)

ReelCut can upload clips to your own channel with one click. Set it up once (about 5 minutes).

**Easiest way:** in ReelCut click **Accounts → YouTube Shorts → Step-by-step setup guide**. It shows every step with direct links, in English, हिंदी or ગુજરાતી, and you connect right from the last step. The same steps are below.


**A. Get your Google key file**
1. Open [console.cloud.google.com](https://console.cloud.google.com/) and create a new project (any name, like "ReelCut").
2. Search for **YouTube Data API v3** and click **Enable**.
3. Go to **APIs & Services → OAuth consent screen**: choose **External**, fill in the app name and your email, and under **Test users** add the Gmail you use for YouTube.
4. Go to **Credentials → Create credentials → OAuth client ID**, choose **Desktop app**, then click **Download JSON**.

**B. Connect inside ReelCut**
1. Click **Accounts** at the top right of ReelCut. In the **YouTube Shorts** card, click **Upload client_secret.json** and choose that file.
2. Click **Connect YouTube** and sign in with your channel's Google account. If Google says the app isn't verified, click **Continue** (it's your own app).
3. The card shows **Connected** and the dot next to Accounts turns green. Every finished clip has a **Publish to YouTube** button (uploads as Private).

Clips upload as **private** first, so you can check them in YouTube Studio before making them public.

**More than one channel?** After the first one is connected, type a name (for example `gaming`) under
**Add another channel** in the same card and sign in with that channel's Google account. When you **Schedule**
a clip you can pick which channel posts it.

---

## Post directly to Instagram Reels (optional)

**Easiest way:** in ReelCut click **Accounts → Instagram Reels → Step-by-step setup guide** (English, हिंदी or ગુજરાતી). The same steps are below.

You need an Instagram **Professional account** (Business or Creator) that is **linked to a Facebook Page**.
(Instagram app → Settings → Account type and tools → Switch to professional account. Then link a Facebook Page under Accounts Center.)

**A. Get your access token (about 5 minutes)**
1. Open [developers.facebook.com/apps](https://developers.facebook.com/apps), click **Create app**, choose **Other → Business**, and give it a name.
2. Open the [Graph API Explorer](https://developers.facebook.com/tools/explorer/), pick your app at the top right.
3. Under **Permissions**, add: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`.
4. Click **Generate Access Token**, log in, choose your Page and Instagram account, then copy the token.

**B. Connect inside ReelCut**
1. Click **Accounts** at the top right. In the **Instagram Reels** card, paste the token and click **Connect Instagram**.
2. The card shows **Connected** and **Posting as @yourname**. Every finished clip has a **Post as Reel** button.
3. **More Instagram accounts:** in **Accounts → More platforms**, choose **Instagram**, type a name, paste that
   account's token and click **Connect**. Pick the account when you **Schedule** a clip.
3. Click it and confirm. Uploading takes 1 to 2 minutes, then the button turns into an **On Instagram** link to your new Reel.

Tip: for your first try, post a short, safe test clip.

The token from step A lasts about 1 hour. To stay connected for 60 days, open **Keep me connected for 60 days** and also paste your **App ID** and **App secret** (your app → **App settings → Basic**).

⚠️ Instagram posts are **public** right away. ReelCut asks you to confirm before posting.

---

## Pro features (free)

Other clip apps charge for these. In ReelCut they are free and run on your computer.
Open the **Pro** tab next to Settings. Everything starts switched off, so nothing changes until you turn it on.

- **Clipping:** clip types (viral, educational, funny, story, podcast Q&A …), "find clips about …", a viral score with
  Hook / Pacing / Engagement for every clip, find moments by what is said, loudness, laughter, action on screen or
  faces on camera, Find other clips, auto-clip new videos from a channel, YouTube trends,
  **Reddit post to reel** (paste a public post link, pick your own background video; read aloud if Piper is installed).
- **Captions:** your colours and font, word animations, auto emoji, key-word highlight, curse-word censor with bleep,
  your own spellings for names, translation, 99 spoken languages.
- **Edit & Audio:** cut silences, filler words and bad takes, click words to cut them, auto zoom, clean audio,
  sound effects, B-roll (free Pexels key), text and pictures on screen, split screen with gameplay, square frame,
  follow the speaker, a framing slider, one-switch full auto edit, "Ask to edit" in plain words, a teleprompter.
- **Brand:** logo or watermark, brand colour, intro and outro, saved presets (brand kits), media library.
- **Export:** 16:9, 2K and 4K, 60 fps, thumbnails, posts written for every platform, ZIP download,
  Premiere / DaVinci / Final Cut timelines, Save to Google Drive.
- **Publish:** schedule posts; TikTok, LinkedIn, X, Facebook, Threads, Bluesky and Pinterest (your own app token and board ID) with several accounts; several YouTube channels and Instagram accounts; view counts.
- **Integrations:** share pages with embed code, webhooks for Zapier / Make / n8n, use from Claude, ChatGPT or Cursor.

Some features need a free key or an extra install (Pexels, an AI model, Piper voices). The Pro tab says so next to them.

## Common problems

| Problem | Fix |
|---|---|
| Instagram: "No Business/Creator account found" | Switch to a professional account and link it to a Facebook Page, then make a new token with all 4 permissions |
| Instagram: token expired | Make a new token (step A4), or use the 60-day option |
| Google says "Access blocked" | Add your Gmail under **Test users** on the OAuth consent screen (step A3) |
| "Windows protected your PC" | Click **More info** → **Run anyway** |
| "Python is not installed" | Reinstall Python and tick **Add Python to PATH** |
| "FFmpeg is missing" | Windows: run `start.bat` again. Mac: `brew install ffmpeg` |
| Page doesn't open | Make sure the black window is still open, then go to http://localhost:8000 |
| YouTube link fails | Check the video is public, not private or age-restricted |
| Very slow | Use shorter videos, or fewer clips. A computer with an NVIDIA GPU is much faster |
| Captions in the wrong language | Choose the language yourself instead of Auto detect |

Still stuck? [Open an issue](https://github.com/bhedanikhilkumar-code/ReelCut/issues) and describe what happened.

---

## Privacy
Everything runs on your own computer. Your videos are not uploaded anywhere unless you click **Publish to YouTube**.

## License
Free and open source under the [MIT License](LICENSE).
