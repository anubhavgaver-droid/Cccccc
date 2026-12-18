import os
import asyncio
import logging
import secrets

import aiohttp
from aiohttp import web
from pyrogram import Client, filters, idle
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

logging.basicConfig(level=logging.INFO)

# ---- settings (set these as Environment Variables on Render) ----
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]                # token of this TEST bot
LINKPRO_API_KEY = os.environ["LINKPRO_API_KEY"]    # from LinkPro > Tools page
LINKPRO_URL = os.environ.get("LINKPRO_URL", "https://linkpro.kaluanubhav52.workers.dev").rstrip("/")
PORT = int(os.environ.get("PORT", 10000))          # Render gives PORT automatically

app = Client("board", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, in_memory=True)
saved = {}  # id -> saved message (memory only, this is just a test bot)


async def make_link(dest):
    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(timeout=timeout) as s:
        async with s.get(f"{LINKPRO_URL}/api", params={"api": LINKPRO_API_KEY, "url": dest}) as r:
            return await r.json(content_type=None)


async def create(client, message, text):
    sid = secrets.token_hex(4)
    saved[sid] = text
    me = await client.get_me()
    dest = f"https://t.me/{me.username}?start=v_{sid}"
    try:
        d = await make_link(dest)
    except Exception as e:
        return await message.reply_text(f"LinkPro error: {e}")
    link = d.get("telegramUrl") or d.get("shortenedUrl")
    if d.get("status") != "success" or not link:
        return await message.reply_text(f"Link error: {d.get('message', d)}")
    await message.reply_text(
        "✅ Link generated successfully!\n\n" + link + "\n\nTap Verify to test the ad flow.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✅ Verify", url=link)]]),
        disable_web_page_preview=True,
    )


@app.on_message(filters.command("start") & filters.private)
async def start(client, m):
    if len(m.command) > 1 and m.command[1].startswith("v_"):
        t = saved.get(m.command[1][2:])
        if t:
            return await m.reply_text("✅ Verified! Here is your saved message:\n\n" + t)
        return await m.reply_text("This link expired. (Test bot keeps messages in memory only.)")
    await m.reply_text(
        "Hi! Send me any message and I will save it and give you a link.\n"
        "Open the link, watch the ad, and you will get your message back.\n\n"
        "You can also use: /genlink your text   (or reply to a message with /genlink)"
    )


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
    await web.TCPSite(runner, "0.0.0.0", PORT).start()  # keeps Render happy
    await app.start()
    me = await app.get_me()
    print("Bot started as @" + me.username, flush=True)
    await idle()
    await app.stop()


if __name__ == "__main__":
    # use the SAME event loop that Pyrogram created (asyncio.run() makes a new one and handlers never fire)
    asyncio.get_event_loop().run_until_complete(main())
