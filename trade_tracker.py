"""
=========================================
NiftyTerminal Pro v3
trade_tracker.py

Tracks each confirmed BUY/SELL signal as a
"paper trade" and watches subsequent price
action to see whether it would have hit its
Target (WIN) or Stop Loss (LOSS) first.

This is NOT a backtest against historical
data - it only tracks trades from the
moment this feature was turned on, going
forward, checked against live price on
every background poll.

Also does simple statistical attribution:
which reason-tags (from signals.py) show up
disproportionately often in LOSING trades
vs WINNING ones - a lightweight, rule-based
answer to "what tends to make trades lose",
not a machine-learning model.
"""

import json
import os
import time
from collections import Counter

from config import TRADE_HISTORY_FILE, TRADE_HISTORY_MAX


class TradeTracker:

    def __init__(self):
        self._trades = self._load()

    # ==========================
    # PERSISTENCE
    # ==========================

    def _load(self):

        if not os.path.exists(TRADE_HISTORY_FILE):
            return []

        try:
            with open(TRADE_HISTORY_FILE, "r") as f:
                return json.load(f)

        except (json.JSONDecodeError, OSError):
            return []

    def _save(self):

        try:
            with open(TRADE_HISTORY_FILE, "w") as f:
                json.dump(self._trades, f)

        except OSError:
            pass

    # ==========================
    # OPENING A TRADE
    # ==========================

    async def open_trade(
        self, signal, entry, stoploss, target1, confidence, reasons
    ):
        """
        Called whenever signal_history records a genuinely NEW
        signal (BUY/STRONG BUY/SELL/STRONG SELL - HOLD is never
        traded). Opens a pending trade to track against live price.
        """

        if signal not in ("BUY", "STRONG BUY", "SELL", "STRONG SELL"):
            return

        trade = {
            "id": int(time.time() * 1000),
            "signal": signal,
            "direction": "LONG" if "BUY" in signal else "SHORT",
            "entry": entry,
            "stoploss": stoploss,
            "target1": target1,
            "confidence": confidence,
            "reasons": reasons or [],
            "opened_at": time.strftime("%I:%M:%S %p"),
            "opened_timestamp": int(time.time()),
            "status": "OPEN",
            "exit_price": None,
            "closed_at": None
        }

        self._trades.insert(0, trade)

        if len(self._trades) > TRADE_HISTORY_MAX:
            self._trades = self._trades[:TRADE_HISTORY_MAX]

        self._save()

    # ==========================
    # CHECKING OPEN TRADES
    # ==========================

    async def check_open_trades(self, current_price):
        """
        Called on every background poll (see app.py). For each still-
        OPEN trade, checks whether current price has hit its target
        (WIN) or stoploss (LOSS) first - direction-aware, since a
        SHORT (SELL) trade wins by price FALLING to target, not
        rising to it.
        """

        if current_price is None:
            return

        changed = False

        for trade in self._trades:

            if trade["status"] != "OPEN":
                continue

            if trade["direction"] == "LONG":

                if current_price >= trade["target1"]:
                    trade["status"] = "WIN"
                elif current_price <= trade["stoploss"]:
                    trade["status"] = "LOSS"

            else:  # SHORT

                if current_price <= trade["target1"]:
                    trade["status"] = "WIN"
                elif current_price >= trade["stoploss"]:
                    trade["status"] = "LOSS"

            if trade["status"] != "OPEN":
                trade["exit_price"] = current_price
                trade["closed_at"] = time.strftime("%I:%M:%S %p")
                changed = True

        if changed:
            self._save()

    # ==========================
    # STATS / ANALYSIS
    # ==========================

    async def get_stats(self):

        closed = [t for t in self._trades if t["status"] in ("WIN", "LOSS")]
        wins = [t for t in closed if t["status"] == "WIN"]
        losses = [t for t in closed if t["status"] == "LOSS"]
        open_trades = [t for t in self._trades if t["status"] == "OPEN"]

        win_rate = (
            round(len(wins) / len(closed) * 100, 1)
            if closed else None
        )

        # FIX (the actual ask): counts how often each reason-tag
        # appears in WINNING trades vs LOSING trades. A reason that
        # shows up in, say, 80% of losses but only 20% of wins is a
        # strong candidate for "this tends to precede a losing
        # trade" - simple frequency comparison, not ML, but a
        # genuinely useful, honest starting point.
        win_reason_counts = Counter()
        loss_reason_counts = Counter()

        for t in wins:
            for r in t["reasons"]:
                win_reason_counts[_normalize_reason(r)] += 1

        for t in losses:
            for r in t["reasons"]:
                loss_reason_counts[_normalize_reason(r)] += 1

        reason_breakdown = []

        all_reasons = set(win_reason_counts) | set(loss_reason_counts)

        for reason in all_reasons:

            win_count = win_reason_counts.get(reason, 0)
            loss_count = loss_reason_counts.get(reason, 0)
            total = win_count + loss_count

            if total < 2:
                # Not enough samples to say anything meaningful yet.
                continue

            loss_rate = round(loss_count / total * 100, 1)

            reason_breakdown.append({
                "reason": reason,
                "seen_in_wins": win_count,
                "seen_in_losses": loss_count,
                "loss_rate_percent": loss_rate
            })

        # Worst offenders (highest loss rate, most samples) first.
        reason_breakdown.sort(
            key=lambda r: (
                r["loss_rate_percent"],
                r["seen_in_wins"] + r["seen_in_losses"]
            ),
            reverse=True
        )

        return {
            "total_closed": len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "open": len(open_trades),
            "win_rate_percent": win_rate,
            "reason_breakdown": reason_breakdown[:10]
        }

    async def get_all(self):
        return self._trades


def _normalize_reason(reason):
    """
    Strips off specific numbers so "PCR Bullish (0.62)" and
    "PCR Bullish (0.58)" count as the same reason-tag for
    aggregation, instead of being treated as unrelated one-off
    strings.
    """

    if "(" in reason:
        return reason.split("(")[0].strip()

    return reason
