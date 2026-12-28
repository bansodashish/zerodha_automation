"""Data layer for the dashboard: reads ~/ai-trader and runs the AI Trader plugin's scripts.

Nothing here talks to the broker or places orders.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

PLUGIN_ROOT = Path.home() / ".claude/plugins/cache/karan-rohra/ai-trader"

JOURNAL = "trade-journal/scripts/journal.py"
SCAN = "scanner/scripts/scan.py"
STRATEGY = "strategies/scripts/strategy.py"


class BotError(Exception):
    """A script failed or the plugin is missing; the message is shown in the page."""


def home():
    return Path(os.environ.get("AI_TRADER_HOME", Path.home() / "ai-trader"))


def skills_dir():
    def version(path):
        return tuple(int(p) if p.isdigit() else 0 for p in path.name.split("."))

    found = sorted((p for p in PLUGIN_ROOT.glob("*") if (p / "skills").is_dir()), key=version)
    if not found:
        raise BotError(f"The ai-trader plugin was not found under {PLUGIN_ROOT}")
    return found[-1] / "skills"


def run(script, *args, timeout=600):
    """Run a plugin script and return its stdout."""
    cmd = [sys.executable, str(skills_dir() / script), *map(str, args)]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise BotError(f"{Path(script).name} did not finish within {timeout} seconds")
    if done.returncode != 0:
        # The scripts report problems either as JSON on stdout or as text on stderr.
        raise BotError((done.stdout.strip() or done.stderr.strip() or "unknown error")[-3000:])
    return done.stdout


def run_json(script, *args, timeout=600):
    text = run(script, *args, timeout=timeout)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise BotError(f"{Path(script).name} did not return JSON:\n{text[-2000:]}")


def read_csv(name):
    """A journal CSV as text columns; empty if it doesn't exist yet."""
    path = home() / "journal" / name
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path, dtype=str).fillna("")


def latest_scan(strategy_id):
    """The newest saved scan for this strategy, or None."""
    files = sorted((home() / "runs").glob(f"scan_*_{strategy_id}_*.json"),
                   key=lambda f: (f.name.split("_")[1], f.stat().st_mtime))
    return json.loads(files[-1].read_text()) if files else None


def status():
    return run_json(JOURNAL, "status")


def strategy_summary():
    return run_json(STRATEGY, "summary")


def strategy_details(strategy_id):
    return run_json(STRATEGY, "show", "--id", strategy_id)


def update_data(start=None, end=None):
    args = ["update"]
    if start:
        args += ["--from", start]
    if end:
        args += ["--to", end]
    return run(SCAN, *args, timeout=3600)


def strategies():
    """{id: folder} for saved strategies and unfinished drafts (a saved one wins)."""
    root = home() / "strategies"
    found = {}
    for folder in [*sorted((root / "drafts").glob("*")), *sorted(root.glob("*"))]:
        if (folder / "strategy.json").exists() and (folder / "strategy.py").exists():
            found[folder.name] = str(folder)
    return found


def scan(folder):
    """Today's scan, sized with the bot's own equity. Does not write to the shadow book."""
    return run_json(SCAN, "scan", "--strategy", folder, "--equity", status()["equity"], "--no-shadow")


def history(folder, symbol):
    """Recent buy and sell signals for one stock."""
    helper = Path(__file__).resolve().parent / "signals.py"  # an absolute path replaces skills_dir()
    return run_json(helper, (skills_dir() / SCAN).parent, folder, symbol)


def backtests():
    """Folders of saved backtests, newest first."""
    found = (p.parent for p in (home() / "backtests").glob("*/summary.json"))
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def data_plan(folder, start, end):
    return run_json(SCAN, "data-plan", "--strategy", folder, "--from", start, "--to", end)


def download(plan):
    """Fetch everything a data plan lists as missing."""
    if plan["download_needed"]:
        for chunk in plan["chunks"]:
            update_data(chunk["from"], chunk["to"])
    if plan.get("benchmark_download_needed"):
        run(SCAN, "update-indices", "--from", plan["backtest_from"], "--to", plan["to"], timeout=3600)


def backtest(folder, start, end, capital, out_dir):
    """Run a backtest and return its summary.json."""
    run(SCAN, "backtest", "--strategy", folder, "--from", start, "--to", end, "--capital", capital, "--out", out_dir, timeout=3600)
    return json.loads((Path(out_dir) / "summary.json").read_text())
