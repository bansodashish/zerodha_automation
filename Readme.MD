# AI Trader dashboard

A local web page for the AI Trader plugin: positions, trades, signals, strategy rules and backtests.
It never places orders. The Kite account tab only reads. To trade, run `/ai-trader:trading-day` in Claude Code.

## Run
```
python3 -m venv .venv                              # first time only
.venv/bin/pip install -r requirements.txt          # first time only
.venv/bin/streamlit run app.py
```
Open http://localhost:8501. Stop with Ctrl+C.

It reads `~/ai-trader` (or `AI_TRADER_HOME`) and uses the installed plugin's scripts.

## Notes
- "Refresh from Kite" signs in through your browser. The sign-in is kept in `~/ai-trader/dashboard_kite/`;
  delete that folder to sign out. It is stored unencrypted and could be used to request orders, so keep it private.
- "Run scan" rewrites that date's file in `~/ai-trader/runs`, sized with the bot's own equity.
- Backtests are saved in `~/ai-trader/backtests/ui-<time>/`.

## Test
```
.venv/bin/python -m unittest discover tests
```
