# 🤖 LinkedIn Post Bot

Send a topic to Telegram → Claude drafts a LinkedIn post → You approve → It goes live.

```
You (Telegram) ──► Claude AI ──► Draft Preview ──► Your Approval ──► LinkedIn
```

---

## Setup (15 minutes total)

### Step 1 — Create a Telegram Bot

1. Open Telegram, search **@BotFather**
2. Send `/newbot` → follow prompts → copy the **bot token**
3. Find your Telegram User ID: message **@userinfobot** → copy the number

### Step 2 — Create a LinkedIn Developer App

1. Go to [linkedin.com/developers/apps](https://www.linkedin.com/developers/apps) → **Create app**
2. Fill in name, LinkedIn Page (create a free one if needed), logo
3. Under **Products** tab, request:
   - ✅ **Sign In with LinkedIn using OpenID Connect**
   - ✅ **Share on LinkedIn**
4. Under **Auth** tab, add redirect URL: `http://localhost:8000/callback`
5. Copy your **Client ID** and **Client Secret**

### Step 3 — Configure .env

```bash
cp .env.example .env
```

Fill in all values in `.env`:
- `TELEGRAM_BOT_TOKEN` — from BotFather
- `ALLOWED_TELEGRAM_USER_IDS` — your Telegram user ID
- `ANTHROPIC_API_KEY` — from [console.anthropic.com](https://console.anthropic.com)
- `LINKEDIN_CLIENT_ID` / `LINKEDIN_CLIENT_SECRET` — from LinkedIn Developer Portal

### Step 4 — Install dependencies

```bash
pip install -r requirements.txt
```

### Step 5 — Authorize LinkedIn (one-time)

```bash
python linkedin_auth.py
```

This opens your browser → you log into LinkedIn → it prints your `LINKEDIN_ACCESS_TOKEN` and `LINKEDIN_PERSON_URN`. Copy both into your `.env`.

> ⚠️ Token expires in 60 days. Re-run `linkedin_auth.py` to refresh it.

### Step 6 — Run the bot

```bash
python bot.py
```

---

## Usage

Open your Telegram bot and send any instruction:

```
Write a post about building DMRC Saarthi with 190k daily users
```

The bot will reply with a draft and 4 buttons:

| Button | Action |
|--------|--------|
| ✅ Post it! | Publishes immediately to LinkedIn |
| 🔄 Regenerate | Claude rewrites with a different angle |
| ✏️ Edit manually | You edit the text, then re-approve |
| ❌ Cancel | Discard and start over |

---

## Example Instructions

- `Write about why I chose native modules over JS bridges for DMRC`
- `Post about transitioning from React Native to iOS/SwiftUI`
- `Share a win: our app handles 180k transactions daily`
- `Thought leadership post on payment integrations in mobile apps`
- `Job search post: I'm open to senior remote React Native roles`

---

## Running as a Background Service (optional)

### Using screen (simple)
```bash
screen -S linkedin-bot
python bot.py
# Ctrl+A, D to detach
```

### Using systemd (production)
Create `/etc/systemd/system/linkedin-bot.service`:
```ini
[Unit]
Description=LinkedIn Post Telegram Bot
After=network.target

[Service]
WorkingDirectory=/path/to/linkedin_bot
ExecStart=/usr/bin/python3 bot.py
Restart=always
EnvironmentFile=/path/to/linkedin_bot/.env

[Install]
WantedBy=multi-user.target
```
Then: `sudo systemctl enable linkedin-bot && sudo systemctl start linkedin-bot`

---

## File Structure

```
linkedin_bot/
├── bot.py            # Main bot — Telegram + Claude + LinkedIn
├── linkedin_auth.py  # One-time OAuth setup to get token
├── requirements.txt
├── .env.example      # Template — copy to .env and fill in
└── README.md
```
