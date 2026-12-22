"""Responsive percentage graphics with readable counts and no external assets."""

from html import escape

import streamlit as st

COLORS = ("#0DACA0", "#5284ED", "#A173E0", "#E48C35")


def percent(numerator, denominator):
    return 100 * numerator / denominator if denominator else None


def _items(rows):
    for i, (label, n, total, detail) in enumerate(rows):
        pct = percent(n, total)
        if pct is None:
            continue
        fill = min(100, max(0, pct))
        yield escape(label), escape(detail), f"{pct:,.1f}%", fill, COLORS[i % len(COLORS)]


def rings(rows) -> None:
    cards = []
    for label, detail, text, fill, color in _items(rows):
        cards.append(f"""
          <div class="riq-progress-card">
            <div class="riq-circle" style="--paint:{color};--fill:{fill}%">
              <strong>{text}</strong>
            </div>
            <div><b>{label}</b><small>{detail}</small></div>
          </div>""")
    if cards:
        st.html('<div class="riq-rings">' + "".join(cards) + "</div>")


def bars(rows) -> None:
    lines = []
    for label, detail, text, fill, color in _items(rows):
        lines.append(f"""
          <div class="riq-progress-line">
            <div><b>{label}</b><strong>{text}</strong></div>
            <div class="riq-track"><div style="width:{fill}%;background:{color}"></div></div>
            <small>{detail}</small>
          </div>""")
    if lines:
        st.html('<div class="riq-bars">' + "".join(lines) + "</div>")


def radial(rows) -> None:
    """Independent, concentric progress tracks. Legend follows outside-in order."""
    tracks, legend = [], []
    for i, (label, detail, text, fill, color) in enumerate(_items(rows)):
        tracks.append(f'<div class="riq-arc" style="inset:{i*12}%;--paint:{color};--fill:{fill}%"></div>')
        legend.append(f"""
            <div style="border-left:4px solid {color}; padding-left:12px">
              <b>{label}</b> · <strong>{text}</strong><small>{detail}</small>
            </div>""")
    if tracks:
        st.html(f"""
        <div class="riq-radial">
          <div class="riq-orbit" aria-hidden="true">{"".join(tracks)}</div>
          <div class="riq-key">{"".join(legend)}</div>
        </div>""")


def availability(rows):
    known = [r for r in rows if r["stock"] is not None]
    planned = [r for r in rows if r["suggested"] is not None]
    groups = [("In stock", sum(r["stock"] > 0 for r in known), len(known)),
              ("Out of stock", sum(r["stock"] == 0 for r in known), len(known)),
              ("Reorder suggested", sum(r["suggested"] > 0 for r in planned), len(planned))]
    return [(label, n, total, f"{n:,} of {total:,} products") for label, n, total in groups if total]
