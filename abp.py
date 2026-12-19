import os
import json

import aiohttp

# ---- environment variables for every bot ----
ABP_URL = os.environ.get("ABP_URL", "http://antibypassfake.kaluanubhav52.workers.dev").rstrip("/")   # your anti-bypass site
ABP_KEY = os.environ.get("ABP_KEY", "CHANGE-ME-secret-for-your-bots")  # TEST default - change it later                 # same as API_KEY in wrangler.toml
SHORTENER_API = os.environ.get("SHORTENER_API", "https://inshorturl.com/api")     # e.g. https://inshorturl.com/api (see your shortener's API page)
SHORTENER_KEY = os.environ.get("SHORTENER_KEY", "59c710c1c971af0407a9be06870613cdff1729fb")     # your API token on that shortener
STORE = os.environ.get("ABP_FILE", "pending.json")


class Banned(Exception):
    """The user tried to bypass too many times and is blocked for 24 hours."""


def _load():
    try:
        with open(STORE) as f:
            return json.load(f)
    except Exception:
        return {}


def _save(d):
    while len(d) > 2000:
        d.pop(next(iter(d)))
    with open(STORE, "w") as f:
        json.dump(d, f)


async def _get(url, params):
    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(timeout=timeout) as s:
        async with s.get(url, params=params) as r:
            return await r.text()


async def shorten(url: str) -> str:
    """Usual shortener publisher API: GET <api>?api=TOKEN&url=URL&format=text"""
    if not SHORTENER_API:
        raise RuntimeError("SHORTENER_API is not set")
    text = (await _get(SHORTENER_API, {"api": SHORTENER_KEY, "url": url, "format": "text"})).strip()
    if text.startswith("http"):
        return text
    try:
        d = json.loads(text)
        return d.get("shortenedUrl") or d.get("shortened_url") or d["url"]
    except Exception:
        raise RuntimeError("Shortener error: " + text[:120])


async def create_verify(client, user_id: int, payload: dict, min_seconds: int = 0) -> dict:
    """Creates a verification token. Returns {"token": ..., "raw_url": ...}. Raises Banned if blocked."""
    me = await client.get_me()
    params = {"key": ABP_KEY, "user": user_id, "bot": me.username}
    if min_seconds:
        params["min"] = min_seconds
    r = json.loads(await _get(ABP_URL + "/api/create", params))
    if r.get("status") == "banned":
        raise Banned()
    if r.get("status") != "success":
        raise RuntimeError("Anti-bypass error: " + str(r))
    d = _load()
    d[r["token"]] = payload
    _save(d)
    return {"token": r["token"], "raw_url": r["url"]}


async def get_verify_link(client, user_id: int, payload: dict, min_seconds: int = 0) -> str:
    """STEP 1: returns the shortener link for the Verify button. Raises Banned if the user is blocked.
    payload = what to send after verification, e.g. {"file_id": "..."}"""
    v = await create_verify(client, user_id, payload, min_seconds)
    return await shorten(v["raw_url"])


async def check_start(m):
    """STEP 2 (inside /start): returns (state, payload).
    state: None (normal /start), "verified", "bypass", "pending", "expired", "used", "wrong_user", "invalid"."""
    arg = m.command[1] if len(m.command) > 1 else ""
    if not arg.startswith("ok_"):
        return None, None
    token = arg[3:]
    r = json.loads(await _get(ABP_URL + "/api/check", {"key": ABP_KEY, "token": token, "user": m.from_user.id}))
    state = r.get("status", "invalid")
    if state == "verified":
        d = _load()
        payload = d.pop(token, None)
        _save(d)
        return "verified", payload
    return state, None
