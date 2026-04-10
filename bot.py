"""
LinkedIn Post Bot — Telegram → Claude AI → LinkedIn
Flow: You send a topic/instruction → Claude drafts the post → You approve/edit/regenerate → Published to LinkedIn
"""

import os
import json
import logging
import asyncio
import requests
from anthropic import Anthropic
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─── Config ────────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN       = os.getenv("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY    = os.getenv("ANTHROPIC_API_KEY")
LINKEDIN_ACCESS_TOKEN = os.getenv("LINKEDIN_ACCESS_TOKEN")
LINKEDIN_PERSON_URN  = os.getenv("LINKEDIN_PERSON_URN")   # urn:li:person:XXXXXXX
ALLOWED_USER_IDS     = set(
    int(x) for x in os.getenv("ALLOWED_TELEGRAM_USER_IDS", "").split(",") if x.strip()
)

anthropic = Anthropic(api_key=ANTHROPIC_API_KEY)

# In-memory state per user: {user_id: {"draft": str, "instruction": str}}
user_state = {}  # {user_id: {"draft": str, "instruction": str}}

# ─── LinkedIn API ───────────────────────────────────────────────────────────────
def post_to_linkedin(text: str) -> dict:
    """Publish a text post to LinkedIn using the Posts API (v2)."""
    url = "https://api.linkedin.com/v2/posts"
    headers = {
        "Authorization": f"Bearer {LINKEDIN_ACCESS_TOKEN}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
        "LinkedIn-Version": "202504",
    }
    payload = {
        "author": LINKEDIN_PERSON_URN,
        "commentary": text,
        "visibility": "PUBLIC",
        "distribution": {
            "feedDistribution": "MAIN_FEED",
            "targetEntities": [],
            "thirdPartyDistributionChannels": [],
        },
        "lifecycleState": "PUBLISHED",
        "isReshareDisabledByAuthor": False,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=15)
    resp.raise_for_status()
    return resp.json() if resp.text else {"status": "published"}


# ─── Claude AI ─────────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a LinkedIn content strategist for a Senior React Native Developer in India.
You write high-performing LinkedIn posts that build personal brand, attract international remote opportunities, and showcase technical expertise.

Post style rules:
- Start with a powerful hook (first line must stop the scroll)
- Use short punchy paragraphs (1-2 lines max)
- Include 1 concrete metric or specific detail when relevant
- End with a call-to-action or thought-provoking question
- Add 3-5 relevant hashtags at the bottom
- Keep total length between 150-300 words
- Tone: confident, authentic, not salesy

The developer's key credentials:
- 3+ years React Native experience
- Built DMRC Saarthi: metro ticketing app with 190,000+ daily users, 180,000+ daily transactions
- Expert in native modules (Swift/Kotlin), payment integrations (UPI, iPay), CI/CD
- Working toward iOS development with SwiftUI
- Based in Jaipur, India, targeting remote international roles"""


def generate_post(instruction: str, previous_draft: str = None) -> str:
    """Ask Claude to write or rewrite a LinkedIn post."""
    messages = [{"role": "user", "content": instruction}]

    if previous_draft:
        messages = [
            {"role": "user", "content": f"Original instruction: {instruction}"},
            {"role": "assistant", "content": previous_draft},
            {
                "role": "user",
                "content": (
                    "Please rewrite the post above. Keep the same topic but try a "
                    "different angle, hook, or structure to make it better."
                ),
            },
        ]

    response = anthropic.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=messages,
    )
    return response.content[0].text.strip()


# ─── Keyboards ──────────────────────────────────────────────────────────────────
def approval_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Post it!", callback_data="approve"),
            InlineKeyboardButton("🔄 Regenerate", callback_data="regenerate"),
        ],
        [
            InlineKeyboardButton("✏️ Edit manually", callback_data="edit"),
            InlineKeyboardButton("❌ Cancel", callback_data="cancel"),
        ],
    ])


# ─── Auth guard ────────────────────────────────────────────────────────────────
def is_allowed(update: Update) -> bool:
    uid = update.effective_user.id
    if not ALLOWED_USER_IDS:
        return True  # open if no allowlist set
    return uid in ALLOWED_USER_IDS


# ─── Handlers ───────────────────────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        return
    await update.message.reply_text(
        "👋 *LinkedIn Post Bot*\n\n"
        "Just tell me what to write and I'll draft a LinkedIn post using Claude AI.\n\n"
        "*Examples:*\n"
        "• _Write a post about handling 190k daily users in DMRC_\n"
        "• _Post about why I'm moving toward iOS development_\n"
        "• _Share a lesson learned integrating UPI payments natively_\n\n"
        "Send me your instruction anytime!",
        parse_mode="Markdown",
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update):
        await update.message.reply_text("⛔ Unauthorized.")
        return

    uid = update.effective_user.id
    text = update.message.text.strip()

    # Check if user is in "edit" mode — they're sending an edited post manually
    if user_state.get(uid, {}).get("awaiting_edit"):
        user_state[uid]["draft"] = text
        user_state[uid]["awaiting_edit"] = False
        await update.message.reply_text(
            f"📝 *Your edited post:*\n\n{text}\n\n_Ready to publish?_",
            parse_mode="Markdown",
            reply_markup=approval_keyboard(),
        )
        return

    # New instruction — generate a post
    user_state[uid] = {"instruction": text, "draft": None, "awaiting_edit": False}
    thinking_msg = await update.message.reply_text("✍️ Claude is writing your post...")

    try:
        draft = generate_post(text)
        user_state[uid]["draft"] = draft

        await thinking_msg.edit_text(
            f"📋 *Here's your LinkedIn post:*\n\n{draft}\n\n"
            f"_{len(draft)} characters_",
            parse_mode="Markdown",
            reply_markup=approval_keyboard(),
        )
    except Exception as e:
        logger.error(f"Claude error: {e}")
        await thinking_msg.edit_text(f"❌ Error generating post: {e}")


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id

    if not is_allowed(update):
        return

    state = user_state.get(uid, {})
    draft = state.get("draft", "")
    instruction = state.get("instruction", "")

    # ── Approve ──────────────────────────────────────────────────────────────
    if query.data == "approve":
        if not LINKEDIN_ACCESS_TOKEN or not LINKEDIN_PERSON_URN:
            await query.edit_message_text(
                "⚠️ LinkedIn credentials not configured.\n"
                "Set LINKEDIN_ACCESS_TOKEN and LINKEDIN_PERSON_URN in your .env file."
            )
            return

        await query.edit_message_text("🚀 Publishing to LinkedIn...")
        try:
            post_to_linkedin(draft)
            await query.edit_message_text(
                f"✅ *Posted to LinkedIn!*\n\n{draft}",
                parse_mode="Markdown",
            )
            user_state.pop(uid, None)
        except requests.HTTPError as e:
            await query.edit_message_text(
                f"❌ LinkedIn API error: {e.response.status_code}\n{e.response.text}"
            )
        except Exception as e:
            await query.edit_message_text(f"❌ Failed to publish: {e}")

    # ── Regenerate ────────────────────────────────────────────────────────────
    elif query.data == "regenerate":
        await query.edit_message_text("🔄 Rewriting with a different angle...")
        try:
            new_draft = generate_post(instruction, previous_draft=draft)
            user_state[uid]["draft"] = new_draft
            await query.edit_message_text(
                f"📋 *New version:*\n\n{new_draft}\n\n_{len(new_draft)} characters_",
                parse_mode="Markdown",
                reply_markup=approval_keyboard(),
            )
        except Exception as e:
            await query.edit_message_text(f"❌ Error regenerating: {e}")

    # ── Edit manually ─────────────────────────────────────────────────────────
    elif query.data == "edit":
        user_state[uid]["awaiting_edit"] = True
        await query.edit_message_text(
            f"✏️ *Edit mode*\n\nHere's the current draft — copy, edit, and send it back:\n\n{draft}",
            parse_mode="Markdown",
        )

    # ── Cancel ────────────────────────────────────────────────────────────────
    elif query.data == "cancel":
        user_state.pop(uid, None)
        await query.edit_message_text("❌ Cancelled. Send a new instruction anytime.")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*LinkedIn Post Bot — Help*\n\n"
        "Just send any message describing what you want to post about.\n\n"
        "*After Claude drafts the post, you can:*\n"
        "• ✅ Post it directly to LinkedIn\n"
        "• 🔄 Ask Claude to rewrite with a different angle\n"
        "• ✏️ Edit the draft manually yourself\n"
        "• ❌ Cancel\n\n"
        "*Commands:*\n"
        "/start — Welcome message\n"
        "/help — This message",
        parse_mode="Markdown",
    )


# ─── Main ───────────────────────────────────────────────────────────────────────
def main():
    if not TELEGRAM_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN not set in .env")
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not set in .env")

    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
