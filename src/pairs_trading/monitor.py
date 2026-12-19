"""Offline end-of-day operating report for the benchmark ledger."""
from html import escape

import numpy as np


def render(frame, output):
    last = frame.iloc[-1]
    alerts = frame[~frame.status.isin(["FILLED", "IDLE"])]
    alerts.to_csv(output/"alerts.csv", index=False)
    metrics = [("Net liquidation", f"${last.nav:,.2f}"), ("Filled orders", str((frame.qty != 0).sum())),
               ("Modeled cost", f"${frame.slippage.sum():,.2f}"), ("Exceptions", str(len(alerts)))]
    cards = "".join(f"<div>{name}<strong>{value}</strong></div>" for name, value in metrics)
    lo = min(frame.nav.min(), frame.frictionless.min())
    hi = max(frame.nav.max(), frame.frictionless.max())

    def curve(values, color):
        points = " ".join(f"{x:.2f},{y:.2f}" for x,y in zip(
            np.linspace(5,995,len(values)), 214-200*(values-lo)/max(hi-lo,1)))
        return f'<polyline points="{points}" stroke="{color}" stroke-width="2" fill="none"/>'

    recent = frame[frame.requested != 0].tail(8).iloc[::-1]
    table = recent[["day","requested","qty","fill","slippage","status"]].to_html(
        index=False, border=0, float_format=lambda x: f"{x:,.2f}")
    html = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>SPY | Offline execution</title><style>
    body{{max-width:1020px;margin:4% auto;padding:0 3%;font:16px system-ui;color:#17304a}}
    section{{display:flex;gap:16px;flex-wrap:wrap}}div{{background:#eef5f6;flex:1;padding:18px}}
    strong{{display:block;font-size:24px}}table{{width:100%;font-size:14px}}
    td,th{{text-align:right;border-bottom:1px solid #ddd;padding:7px}}
    main{{overflow:auto}} small{{color:#476075}}</style>
    <small>SPY · OFFLINE REPLAY · NO BROKER</small><h1>Execution monitor</h1>
    <section>{cards}</section><h2>Account value · USD</h2>
    <b style="color:#00756b">After costs</b> &nbsp; <b style="color:#b95920">Same fills before costs</b>
    <p>Range ${lo:,.0f} – ${hi:,.0f}</p>
    <svg viewBox="0 0 1000 225" width="100%">{curve(frame.frictionless,'#b95920')}{curve(frame.nav,'#00756b')}</svg>
    <small>{escape(frame.day.iloc[0])} through {escape(last.day)} · {len(frame)} sessions</small>
    <p>Cash ${last.cash:,.2f} · Shares {last.shares} · Next request {last.next_request} · Ledger reconciled</p>
    <h2>Latest requests</h2><main>{table}</main>
    <h2>Exceptions</h2>{alerts[['day','status']].tail(10).to_html(index=False) if len(alerts) else 'None'}
    <p>Illustrative timing benchmark. Fixed five basis points per side. No live or forward performance.</p>"""
    (output/"monitor.html").write_text(html, encoding="utf-8")
