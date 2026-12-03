"""The adapter inside a real NautilusTrader v2 LiveNode (offline, fake broker).

Each scenario of ``live_node_scenarios`` runs in its own process: a node owns process-wide state.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


def _run(name):
    p = subprocess.run([sys.executable, "-m", "tests.live_node_scenarios", name],
                       cwd=Path(__file__).parent.parent, capture_output=True, text=True, timeout=240)
    lines = [x for x in p.stdout.splitlines() if x.startswith("RESULT ")]
    assert p.returncode == 0 and lines, (p.stdout + p.stderr)[-4000:]
    return json.loads(lines[-1][len("RESULT "):])


def test_trading_lifecycle():
    r = _run("trading")
    names = [e[0] for e in r["events"]]
    assert r["instrument_at_start"] and r["history"] > 0
    assert r["position"] == ["LONG", "1"] and names.count("filled") == 1
    assert r["modified"] == ["3290.0", True]      # the replace's new venue id reached NT
    assert r["after_query"] == "ACCEPTED"
    assert r["fast_ack_s"] < 2.0                  # a 3 s POST does not hold back the next order
    assert r["group"] == ["BRK"]
    assert "rejected" not in names and r["closed"]


def test_streamed_bar_and_fill_are_delivered_once():
    r = _run("streaming")
    assert len(r["bars"]) == 1
    assert [e[0] for e in r["events"]] == ["accepted", "filled"]


@pytest.mark.parametrize("name,event,price", [
    ("lost_amend_applied", "updated", "3290.0"),
    ("lost_amend_refused", "modify_rejected", "3300.0"),
])
def test_lost_amend_is_decided_by_the_broker(name, event, price):
    r = _run(name)
    assert r["events"][-1][0] == event and r["final"] == ["ACCEPTED", price]


@pytest.mark.skipif(not os.getenv("TS_SLOW_TESTS"), reason="60 s; set TS_SLOW_TESTS=1")
def test_unknown_amend_is_decided_before_nt_gives_up():
    """NT's in-flight resolver must not fabricate OrderCanceled before our 60-90 s deadline."""
    r = _run("lost_amend_unknown")
    assert r["events"][-1][0] == "updated" and r["final"] == ["ACCEPTED", "3295.0"]


def test_filter_makes_order_and_fill_reports_inert_without_a_position():
    r = _run("filter_orders")
    assert r["orders"] == [] and r["positions"] == []


def test_control_without_filter_creates_external_orders():
    assert all(o[0] == "EXTERNAL" and o[1] for o in _run("nofilter_orders")["orders"])


def test_filter_with_position_keeps_the_broker_position_and_adopts_no_order():
    """v2 differs from v1: to reconcile the day's fills with the position it adds synthetic
    EXTERNAL fills that bypass the filter. The resulting position and the absence of adopted
    (VENUE) orders are what must hold."""
    base, r = _run("filter_position"), _run("filter_orders_position")
    assert r["positions"] == base["positions"] == [["GCJ26.TRADESTATION", "LONG", "3"]]
    for o in r["orders"]:
        assert o[0] == "EXTERNAL" and not o[1] and o[2] == "FILLED" and o[5] == ["RECONCILIATION"]
