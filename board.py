import os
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
BOT_TOKEN = os.environ["BOT_TOKEN"]          # token of this TEST bot
PORT = int(os.environ.get("PORT", 10000))    # Render gives PORT automatically
# also needed by abp.py: ABP_KEY, ABP_URL, SHORTENER_API, SHORTENER_KEY

app = Client("board", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True)


async def create(client, m, text):
    uid = m.from_user.id
    try:
        a = await abp.create_verify(client, uid, {"text": text})   # token for the normal way
        b = await abp.create_verify(client, uid, {"text": text})   # token for the bypass test
    except abp.Banned:
        return await m.reply_text("🚫 You are blocked for 24 hours (too many bypass attempts).")
    except Exception as e:
        return await m.reply_text(f"Error: {e}")

    rows = []
    try:
        short = await abp.shorten(a["raw_url"])
        rows.append([InlineKeyboardButton("1️⃣ Verify (through shortener)", url=short)])
    except Exception as e:
        await m.reply_text(f"Shortener error: {e}\n(only the bypass-test button is shown)")
    rows.append([InlineKeyboardButton("2️⃣ Bypass test (skips shortener)", url=b["raw_url"])])

    await m.reply_text(
        "✅ Links ready.\n\n"
        "1️⃣ Normal way: open it, finish the shortener, you should be VERIFIED.\n"
        "2️⃣ Bypass test: skips the shortener, it should be rejected.\n\n"
        "Try both and see which one succeeds.",
        reply_markup=InlineKeyboardMarkup(rows),
        disable_web_page_preview=True,
    )


@app.on_message(filters.command("start") & filters.private)
async def start(client, m):
    state, data = await abp.check_start(m)
    if state is None:
        return await m.reply_text(
            "Hi! Send me any message. I will save it and give you two links:\n"
            "1️⃣ through the shortener, 2️⃣ a bypass test.\n\n"
            "You can also use /genlink your text (or reply to a message with /genlink)."
        )
    if state == "verified":
        return await m.reply_text("✅ VERIFIED - success!\n\nYour saved message:\n\n" + (data or {}).get("text", "(empty)"))
    if state == "bypass":
        return await m.reply_text("❌ BYPASS DETECTED - verification failed.")
    await m.reply_text(f"⚠️ Status: {state}")


@app.on_message(filters.command("genlink") & filters.private)
async def genlink(client, m):
    text = " ".join(m.command[1:])
    if not text and m.reply_to_message:
        text = m.reply_to_message.text or m.reply_to_message.caption
    if not text:
        return await m.reply_text("Use /genlink your text, or reply to a message with /genlink")
    await create(client, m, text)


@app.on_message(filters.text & filters.private & ~filters.command(["start", "genlink"]))
async def any_text(client, m):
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
