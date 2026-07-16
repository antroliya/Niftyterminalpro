"""
=========================================
NiftyTerminal Pro v3
signal_history.py

Tracks signal changes SERVER-SIDE so the
history keeps recording even when no
browser tab is open. Previously this lived
only in the frontend's JS memory, which
reset on every page reload and captured
nothing at all unless a browser was
actively connected.

Persisted to a JSON file so it also
survives server restarts.
=========================================
"""

import json
import os
from datetime import datetime

from config import SIGNAL_HISTORY_FILE, SIGNAL_HISTORY_MAX, IST_OFFSET_SECONDS


class SignalHistoryStore:

    def __init__(self):

        self._entries = self._load()

        self._last_signal = (
            self._entries[0]["signal"] if self._entries else None
        )

    # ==========================
    # PERSISTENCE
    # ==========================

    def _load(self):

        if not os.path.exists(SIGNAL_HISTORY_FILE):
            return []

        try:
            with open(SIGNAL_HISTORY_FILE, "r") as f:
                return json.load(f)

        except (json.JSONDecodeError, OSError):
            return []

    def _save(self):

        try:
            with open(SIGNAL_HISTORY_FILE, "w") as f:
                json.dump(self._entries, f)

        except OSError:
            pass

    # ==========================
    # PUBLIC API
    # ==========================

    async def record_if_changed(
        self, signal, confidence=None, entry=None, reasons=None
    ):
        """
        Called on every background poll. Only actually stores an
        entry when the signal differs from the last one seen, and
        skips persisting HOLD entries (same rule the old
        frontend-only version used) - but still tracks HOLD as the
        "last seen" signal so a later real change is detected.

        reasons: the list of confirmation-layer strings from
        signals.py (e.g. "PCR Bullish (0.65)", "Volume Confirms") -
        stored so a signal that turns out wrong can be diagnosed
        later (which layers fired, which didn't).
        """

        if signal == self._last_signal:
            return False

        self._last_signal = signal

        if signal == "HOLD":
            return False

        entry_record = {
            "time": datetime.now().strftime("%I:%M:%S %p"),
            # FIX: added alongside the display string above so the
            # chart can match history entries to candle timestamps
            # (Unix epoch, IST-shifted the same way candles are) -
            # the display string alone can't be matched back to a
            # specific candle.
            "timestamp": int(datetime.now().timestamp()) + IST_OFFSET_SECONDS,
            "signal": signal,
            "confidence": confidence,
            "entry": entry,
            "reasons": reasons or []
        }

        self._entries.insert(0, entry_record)

        if len(self._entries) > SIGNAL_HISTORY_MAX:
            self._entries = self._entries[:SIGNAL_HISTORY_MAX]

        self._save()

        return True

    async def get_recent(self):
        return self._entries
