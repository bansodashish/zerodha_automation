"""Read-only Kite account data through Zerodha's hosted MCP server.

Only the calls in READS can be made: this file has no way to place or change orders.
"""
import asyncio
import json

from mcp import Client
from mcp.client.oauth import BrowserAuth, FileOAuthStore

import bot

URL = "https://mcp.kite.trade/mcp"
READS = {"profile", "margins", "holdings", "positions"}


class KiteError(Exception):
    pass


def token_dir():
    """Where the sign-in is kept (readable only by you). Delete the folder to sign out."""
    return bot.home() / "dashboard_kite"


async def _read(client, mode):
    if mode not in READS:
        raise KiteError(f"{mode} is not a read call")
    result = await client.call_tool("portfolio", {"mode": mode, "limit": 500})
    text = "".join(getattr(part, "text", "") for part in result.content)
    if result.is_error:
        raise KiteError(text or f"Kite could not return {mode}")
    return json.loads(text)


async def _fetch():
    store = FileOAuthStore(token_dir(), encryption_key=None)
    auth = BrowserAuth("AI Trader dashboard", store=store)
    async with Client(URL, auth=auth) as client:
        return {mode: await _read(client, mode) for mode in sorted(READS)}


def rows(payload):
    """Holdings and positions arrive either as a list or wrapped in {"data": [...]}."""
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    if isinstance(data, dict):
        data = data.get("net", [])
    return data or []


def fetch():
    """Profile, cash, holdings and positions. Opens the browser to sign in when needed."""
    try:
        return asyncio.run(_fetch())
    except KiteError:
        raise
    except BaseException as error:  # the library wraps failures in exception groups
        if isinstance(error, KeyboardInterrupt):
            raise
        while getattr(error, "exceptions", None):
            error = error.exceptions[0]
        raise KiteError(f"Could not read from Kite: {error}")
