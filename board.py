import os
import time
import asyncio
import logging

from aiohttp import web
from pyrogram import Client, filters, idle
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import abp  # anti-bypass helper (abp.py must be in the same folder)

logging.basicConfig(level=logging.INFO)

# ---- Environment Variables (Render) ----
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]                  # token of this TEST bot
PORT = int(os.environ.get("PORT", 10000))            # Render gives PORT automatically
TEST_MODE = os.environ.get("TEST_MODE", "1") == "1"  # 1 = also show the "bypass test" button and the details
OWNER_ID = int(os.environ.get("OWNER_ID", "0"))      # optional: only this Telegram id may use the test bot
COOLDOWN = int(os.environ.get("COOLDOWN", "8"))      # seconds between two link requests per user
# also used by abp.py: ABP_KEY, ABP_URL, SHORTENER_API, SHORTENER_KEY

app = Client("board", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True)
last_req = {}  # user id -> time of the last request

MESSAGES = {
    "bypass": "❌ BYPASS DETECTED - verification failed.\nPlease complete the shortener steps properly.",
    "pending": "⏳ Verification is not finished yet. Open the Verify button and complete it first.",
    "expired": "⌛ This link expired. Please request a new one.",
    "used": "ℹ️ This link was already used. Please request a new one.",
    "wrong_user": "🚫 This link belongs to another user.",
    "invalid": "⚠️ This link is not valid. Please request a new one.",
}


def allowed(m):
    return not (TEST_MODE and OWNER_ID and m.from_user and m.from_user.id != OWNER_ID)


async def create(client, m, text):
    uid = m.from_user.id
    now = time.time()
    if now - last_req.get(uid, 0) < COOLDOWN:
        return await m.reply_text(f"⏱ Please wait {COOLDOWN} seconds between requests.")
    last_req[uid] = now

    try:
        a = await abp.create_verify(client, uid, {"text": text})          # token for the normal way
        b = await abp.create_verify(client, uid, {"text": text}) if TEST_MODE else None  # token for the bypass test
    except abp.Banned:
        return await m.reply_text("🚫 You are blocked for 24 hours (too many bypass attempts).")
    except Exception as e:
        return await m.reply_text(f"Error: {e}")

    rows = []
    try:
        short = await abp.shorten(a["raw_url"])
        rows.append([InlineKeyboardButton("1️⃣ Verify" if TEST_MODE else "✅ Verify", url=short)])
    except Exception as e:
        await m.reply_text(f"Shortener error: {e}" + ("\n(only the bypass-test button is shown)" if TEST_MODE else ""))
    if b:
        rows.append([InlineKeyboardButton("2️⃣ Bypass test (skips shortener)", url=b["raw_url"])])
    if not rows:
        return

    text_out = "✅ Link ready. It is valid for 10 minutes."
    if TEST_MODE:
        text_out += ("\n\n1️⃣ Normal way: complete the shortener (in its app or in the browser), you should be VERIFIED."
                     "\n2️⃣ Bypass test: skips the shortener, it should be rejected."
                     "\n\nYou can also copy the link from the shortener app and open it in Telegram/Chrome to test the cheat.")
    await m.reply_text(text_out, reply_markup=InlineKeyboardMarkup(rows), disable_web_page_preview=True)


@app.on_message(filters.command(["start", "help"]) & filters.private)
async def start(client, m):
    if not allowed(m):
        return await m.reply_text("This is a private test bot.")
    try:
        r = await abp.check_token(m)
    except Exception as e:
        return await m.reply_text(f"Error: {e}")
    state = r["state"]
    if state is None:
        return await m.reply_text(
            "Hi! Send me any message. I will save it and give you a verification link.\n\n"
            "You can also use /genlink your text (or reply to a message with /genlink)."
        )
    if state == "verified":
        out = "✅ VERIFIED - success!\n\nYour saved message:\n\n" + (r["payload"] or {}).get("text", "(empty)")
    else:
        out = MESSAGES.get(state, f"⚠️ Status: {state}")
    if TEST_MODE and state in ("verified", "bypass"):
        out += (f"\n\n— test details —\nresult: {state}\nreason: {r['reason'] or '-'}"
                f"\nreferrer: {r['ref'] or '-'}\napp (XRW): {r['xrw'] or '-'}")
    await m.reply_text(out)


@app.on_message(filters.command("genlink") & filters.private)
async def genlink(client, m):
    if not allowed(m):
        return await m.reply_text("This is a private test bot.")
    text = " ".join(m.command[1:])
    if not text and m.reply_to_message:
        text = m.reply_to_message.text or m.reply_to_message.caption
    if not text:
        return await m.reply_text("Use /genlink your text, or reply to a message with /genlink")
    await create(client, m, text)


@app.on_message(filters.text & filters.private & ~filters.command(["start", "help", "genlink"]))
async def any_text(client, m):
    if not allowed(m):
        return await m.reply_text("This is a private test bot.")
    await create(client, m, m.text)


async def health(_):
    return web.Response(text="ok")


async def main():
    web_app = web.Application()
    web_app.add_routes([web.get("/", health)])
    runner = web.AppRunner(web_app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()   # keeps Render happy
    await app.start()
    me = await app.get_me()
    print("Bot started as @" + me.username, flush=True)
    await idle()
    await app.stop()


if __name__ == "__main__":
    # use the SAME event loop that Pyrogram created
    asyncio.get_event_loop().run_until_complete(main())
