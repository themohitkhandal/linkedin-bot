# CLAUDE.md — LinkedIn Post Bot

## What This Project Does
A Telegram bot that lets the user describe a LinkedIn post topic → Claude AI drafts the post → user approves/edits/regenerates via Telegram inline buttons → published directly to LinkedIn via API.

```
Telegram message → Claude generates draft → Inline buttons → LinkedIn API
```

---

## Project Structure

```
linkedin_bot/
├── bot.py              # Entire bot: Telegram handlers + Claude + LinkedIn publisher
├── linkedin_auth.py    # One-time OAuth script to get LinkedIn access token + URN
├── requirements.txt    # Python dependencies
├── .env                # Secret credentials (never commit)
├── .env.example        # Template for .env
└── CLAUDE.md           # This file
```

---

## Running the Project

```bash
# Activate virtual environment first (always)
source venv/bin/activate

# Run the bot
python bot.py

# Re-authorize LinkedIn (when token expires every 60 days)
python linkedin_auth.py
```

---

## Environment Variables (.env)

| Variable | Description |
|---|---|
| `TELEGRAM_BOT_TOKEN` | From @BotFather on Telegram |
| `ALLOWED_TELEGRAM_USER_IDS` | Comma-separated Telegram user IDs. Empty = allow all |
| `ANTHROPIC_API_KEY` | From console.anthropic.com |
| `LINKEDIN_CLIENT_ID` | From LinkedIn Developer Portal app Auth tab |
| `LINKEDIN_CLIENT_SECRET` | From LinkedIn Developer Portal app Auth tab |
| `LINKEDIN_ACCESS_TOKEN` | Auto-filled by `linkedin_auth.py` (expires in 60 days) |
| `LINKEDIN_PERSON_URN` | Auto-filled by `linkedin_auth.py` (format: `urn:li:person:XXXXX`) |

---

## Architecture: bot.py

### Key globals
- `user_state: dict[int, dict]` — in-memory per-user state. Each entry: `{"instruction": str, "draft": str, "awaiting_edit": bool}`
- `SYSTEM_PROMPT` — Claude's persona and LinkedIn post style rules. Tuned for a Senior React Native Developer in India (Mohit's profile).

### Core functions

**`generate_post(instruction, previous_draft=None) → str`**
Calls Anthropic API (`claude-sonnet-4-20250514`) to write a LinkedIn post.
- First call: generates fresh post from instruction
- Subsequent calls (regenerate): passes previous draft as assistant turn, asks for a different angle

**`post_to_linkedin(text) → dict`**
Posts to LinkedIn using the v2 Posts API (`https://api.linkedin.com/v2/posts`).
Uses `LinkedIn-Version: 202504` header. Requires `LINKEDIN_ACCESS_TOKEN` and `LINKEDIN_PERSON_URN`.

**`approval_keyboard() → InlineKeyboardMarkup`**
Returns the 4-button Telegram inline keyboard: ✅ Post it | 🔄 Regenerate | ✏️ Edit | ❌ Cancel

### Telegram handlers
| Handler | Trigger | Action |
|---|---|---|
| `start` | `/start` command | Welcome message with examples |
| `help_command` | `/help` command | Usage instructions |
| `handle_message` | Any text message | If `awaiting_edit=True` → treat as edited draft. Otherwise → generate new post via Claude |
| `handle_callback` | Inline button press | Routes to approve / regenerate / edit / cancel logic |

### Conversation states (via `user_state`)
- Normal → user sends instruction → Claude generates → shows draft with buttons
- `awaiting_edit=True` → next message from user is treated as the manually edited post text
- After approve or cancel → state cleared with `user_state.pop(uid)`

---

## LinkedIn API Details

- **Endpoint:** `POST https://api.linkedin.com/v2/posts`
- **Auth:** Bearer token in `Authorization` header
- **Required headers:** `LinkedIn-Version: 202504`, `X-Restli-Protocol-Version: 2.0.0`
- **Visibility:** `PUBLIC`
- **Rate limit:** 100 posts/day, 1 post/minute per member
- **Token expiry:** 60 days. Refresh by running `python linkedin_auth.py`
- **Scopes needed:** `openid`, `profile`, `w_member_social`

---

## Claude API Details

- **Model:** `claude-sonnet-4-20250514`
- **Max tokens:** 1000
- **System prompt location:** `SYSTEM_PROMPT` constant in `bot.py`
- The system prompt encodes: post style rules (hook, short paragraphs, hashtags, CTA) + Mohit's credentials (DMRC Saarthi, 190k users, React Native, Swift/Kotlin)

---

## Common Tasks for Claude Code

### Change the post style / persona
Edit `SYSTEM_PROMPT` in `bot.py`. The credentials and tone rules are all there.

### Add image support to LinkedIn posts
`post_to_linkedin()` currently posts text only. To add images:
1. Upload image to LinkedIn using `POST https://api.linkedin.com/v2/images?action=initializeUpload`
2. PUT the image bytes to the upload URL returned
3. Add `"content": {"media": {"id": image_urn}}` to the post payload

### Add post scheduling
Replace the immediate `post_to_linkedin()` call in the `approve` branch with a scheduler (e.g. APScheduler). Store pending posts in a SQLite db.

### Add post history / analytics
Create a `posts.db` SQLite file. On each successful publish, log: `(timestamp, instruction, draft, linkedin_post_id)`.

### Persist state across restarts
`user_state` is in-memory and lost on restart. Move it to SQLite or Redis if needed.

### Add a `/history` command
Query the posts SQLite table and return the last N posts to the user in Telegram.

### Refresh LinkedIn token automatically
LinkedIn issues refresh tokens (valid 365 days) alongside access tokens. Store the refresh token in `.env` and call `POST https://www.linkedin.com/oauth/v2/accessToken` with `grant_type=refresh_token` to get a new access token without user interaction.

### Deploy to a server (keep bot running 24/7)
```bash
# Using systemd
sudo nano /etc/systemd/system/linkedin-bot.service
# See README.md for the full service file template
sudo systemctl enable linkedin-bot && sudo systemctl start linkedin-bot
```

---

## Known Limitations / Watch Out For

- `user_state` is in-memory only — lost on bot restart. Any active sessions are dropped.
- LinkedIn access token expires every 60 days — bot will silently fail to publish until refreshed.
- `linkedin_auth.py` requires a browser and localhost — can't run on a headless server. Run it locally, then copy the token to the server's `.env`.
- The `edit` flow requires the user to send the full edited post as a plain message. There's no inline text editing in Telegram.
- Telegram Markdown in `reply_text` uses legacy `parse_mode="Markdown"` (v1). If adding special characters like `_`, `*`, `` ` `` inside dynamic content, escape them or switch to `parse_mode="MarkdownV2"`.
