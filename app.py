"""AI Trader dashboard. View the bot's books and Kite account, run scans and backtests. Never places orders."""
import datetime as dt
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import bot
import kite


def rupees(value):
    return f"₹{value:,.2f}"


def table(data, empty):
    frame = pd.DataFrame(data)
    if frame.empty:
        st.info(empty)
    else:
        st.dataframe(frame, hide_index=True)


def overview(status):
    mode = status["mode"]
    colour = "red" if mode == "LIVE" else "green"
    st.markdown(f"### :{colour}[{mode}] · {status['strategy_name'] or 'no strategy'} {status['version'] or ''}")
    cols = st.columns(4)
    cols[0].metric("Equity", rupees(status["equity"]))
    cols[1].metric("Cash", rupees(status["cash"]))
    cols[2].metric("This week", rupees(status["week_pnl"]), f"{status['week_pnl_pct']}%")
    cols[3].metric("Drawdown", f"{status['drawdown_pct']}%")
    if status["new_entries_blocked"]:
        st.warning("New buys are blocked: " + ", ".join(status["block_reasons"]))

    st.subheader("Equity")
    daily = bot.read_csv("daily.csv")
    if daily.empty:
        st.info("No history yet. A row is added each time the bot runs a trading day.")
    else:
        daily["equity"] = pd.to_numeric(daily["equity"], errors="coerce")
        st.line_chart(daily, x="date", y="equity")


def positions_and_trades(status):
    st.subheader("Open positions")
    table(status["open_positions"], "No open positions.")

    trades = bot.read_csv("trades.csv")
    st.subheader("Closed trades")
    closed = trades[trades["status"] == "CLOSED"] if not trades.empty else trades
    table(closed, "No closed trades yet.")

    st.subheader("Trade events")
    events = bot.read_csv("trade_events.csv")
    if events.empty:
        st.info("No events yet.")
    else:
        choice = st.selectbox("Trade", sorted(events["trade_id"].unique(), reverse=True))
        table(events[events["trade_id"] == choice], "No events for this trade.")

    st.subheader("Decisions")
    table(bot.read_csv("decisions.csv"), "No decisions logged yet.")


def choose_strategy(status, key):
    found = bot.strategies()
    if not found:
        st.info("No strategies yet.")
        return None, None
    names = list(found)
    active = status["strategy"]
    name = st.selectbox("Strategy", names, index=names.index(active) if active in names else 0, key=key,
                        format_func=lambda n: f"{n} (active)" if n == active else n)
    return name, found[name]


def signals(status):
    name, folder = choose_strategy(status, "signals_strategy")
    if not name:
        return
    left, right = st.columns(2)
    if left.button("Update data"):
        with st.spinner("Downloading NSE data..."):
            bot.update_data()
        st.success("Data is up to date.")
    if right.button("Run scan"):
        with st.spinner("Scanning..."):
            bot.scan(folder)
        st.success("Scan finished.")

    result = bot.latest_scan(name)
    if result is None:
        st.info("No scan yet for this strategy. Press Run scan.")
    else:
        allowed = result["regime"]["new_entries_allowed"]
        st.write(f"Data as of **{result['as_of']}** · market filter: "
                 f"**{'new buys allowed' if allowed else 'new buys blocked'}**")
        table(result["signals"], "No buy signals on this date.")
        for title, key in (("Blocked by the market filter", "signals_blocked_by_regime"),
                           ("Blocked by a strategy rule", "signals_blocked_by_strategy_rule"),
                           ("Open positions in this scan", "positions")):
            if result.get(key):
                st.subheader(title)
                table(result[key], "")

    st.subheader("Signal history for one stock")
    symbol = st.text_input("NSE symbol", placeholder="TITAN").strip().upper()
    if symbol:
        with st.spinner("Working..."):
            events = bot.history(folder, symbol)
        table(events, f"No signals found for {symbol}. Check the symbol.")


def account(status):
    st.caption("Read-only. The first time, your browser opens so you can sign in to Zerodha.")
    if st.button("Refresh from Kite"):
        with st.spinner("Waiting for Kite. Sign in if a browser window opens..."):
            try:
                st.session_state["kite"] = (dt.datetime.now(), kite.fetch())
            except kite.KiteError as error:
                st.error(str(error))
                return
    if "kite" not in st.session_state:
        st.info("Press Refresh from Kite.")
        return
    when, data = st.session_state["kite"]
    holdings = pd.DataFrame(kite.rows(data["holdings"]))
    st.write(f"**{data['profile'].get('user_name', '')}** · as of {when:%d %b %H:%M:%S}")
    cols = st.columns(4)
    cols[0].metric("Cash", rupees(data["margins"]["equity"]["net"]))
    if not holdings.empty:
        quantity = holdings["quantity"] + holdings.get("t1_quantity", 0)
        invested = (quantity * holdings["average_price"]).sum()
        value = (quantity * holdings["last_price"]).sum()
        cols[1].metric("Invested", rupees(invested))
        cols[2].metric("Current value", rupees(value))
        cols[3].metric("P&L", rupees(value - invested))
    st.subheader("Holdings")
    table(holdings, "No holdings.")
    st.subheader("Open positions")
    table(kite.rows(data["positions"]), "No open positions.")


def strategy(status):
    if not status["strategy"]:
        st.info("No active strategy.")
        return
    for line in bot.strategy_summary()["lines"]:
        st.write(line)
    with st.expander("Full settings"):
        st.json(bot.strategy_details(status["strategy"]))


def backtest(status):
    saved_backtests()
    st.subheader("Run a new backtest")
    name, folder = choose_strategy(status, "backtest_strategy")
    if not name:
        return
    today = dt.date.today()
    cols = st.columns(3)
    start = cols[0].date_input("From", dt.date(today.year - 3, 1, 1), min_value=dt.date(2014, 1, 1), max_value=today)
    end = cols[1].date_input("To", today, min_value=dt.date(2014, 1, 1), max_value=today)
    capital = cols[2].number_input("Capital (₹)", min_value=1000, value=int(status["capital"]), step=5000)
    if (end - start).days < 180:
        st.warning("Pick a period of at least 6 months.")
        return

    wanted = (folder, start.isoformat(), end.isoformat(), capital)
    if st.button("Check data needed"):
        with st.spinner("Checking..."):
            st.session_state["plan"] = (wanted, bot.data_plan(*wanted[:3]))

    checked, plan = st.session_state.get("plan", (None, None))
    if checked == wanted:
        needed = plan["download_needed"] or plan.get("benchmark_download_needed")
        agreed = True
        if needed:
            minutes = plan["est_minutes"] + plan.get("benchmark_est_minutes", 0)
            agreed = st.checkbox(f"Download about {plan['est_mb']} MB first (roughly {minutes} min)")
        if st.button("Run backtest", disabled=not agreed):
            out_dir = bot.home() / "backtests" / f"ui-{name}-{dt.datetime.now():%Y%m%d-%H%M%S}"
            with st.spinner("Running. Don't change anything on this page until it finishes."):
                if needed:
                    bot.download(plan)
                bot.backtest(*wanted, out_dir)
                st.rerun()


def saved_backtests():
    st.subheader("Saved backtests")
    folders = bot.backtests()
    if not folders:
        st.info("No finished backtests yet. A running one appears here when it is done.")
        return
    folder = st.selectbox("Backtest", folders, format_func=lambda p: p.name)
    full = json.loads((folder / "summary.json").read_text())["full"]
    cols = st.columns(4)
    cols[0].metric("CAGR", f"{full.get('cagr_pct')}%")
    cols[1].metric("Max drawdown", f"{full.get('max_drawdown_pct')}%")
    cols[2].metric("Trades", full.get("trades"))
    cols[3].metric("Win rate", f"{full.get('win_rate_pct')}%")
    if (folder / "equity.csv").exists():
        st.line_chart(pd.read_csv(folder / "equity.csv"), x="date", y="equity")
    trades = folder / "trades.csv"
    if trades.exists() and trades.stat().st_size:
        with st.expander("All trades"):
            st.dataframe(pd.read_csv(trades), hide_index=True)
    report = folder / "report.html"
    if report.exists():
        st.download_button("Download report.html", report.read_bytes(), file_name=f"{folder.name}.html",
                           mime="text/html")
    st.caption("A backtest describes the past; it is not a forecast.")


def main():
    st.set_page_config(page_title="AI Trader", layout="wide")
    st.title("AI Trader")
    st.caption("View only: this page never places orders. Trade with /ai-trader:trading-day in Claude Code.")
    try:
        status = bot.status()
    except bot.BotError as error:
        st.error(str(error))
        return

    pages = {"Overview": overview, "Kite account": account, "Positions & trades": positions_and_trades, "Signals": signals,
             "Strategy": strategy, "Backtest": backtest}
    for tab, page in zip(st.tabs(list(pages)), pages.values()):
        with tab:
            try:
                page(status)
            except bot.BotError as error:
                st.error(str(error))


main()
