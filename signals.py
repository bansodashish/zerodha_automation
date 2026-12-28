"""Print one stock's recent buy and sell signals as JSON. Run by bot.py.

Usage: signals.py <plugin scanner scripts folder> <strategy id or folder> <SYMBOL>
"""
import json
import sys

sys.path.insert(0, sys.argv[1])
import engine  # noqa: E402
import scan  # noqa: E402

strategy, symbol = engine.load(sys.argv[2]), sys.argv[3]
panel = scan.Panel(symbols={symbol})
index = engine.IndexData(panel.index)
events = []
for series in panel.series.values():
    result = strategy.run_series(series, panel, index)
    for i in range(len(series.c)):
        day, price = panel.dates[series.di[i]].isoformat(), round(series.c[i], 2)
        if result.buy[i]:
            events.append({"date": day, "signal": "BUY", "close": price})
        elif result.sell and result.sell[i] and i and not result.sell[i - 1]:
            events.append({"date": day, "signal": "SELL", "close": price})
print(json.dumps(sorted(events, key=lambda e: e["date"], reverse=True)[:30]))
