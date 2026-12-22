"""Phase 3: the small helpers in scripts/live_check.py that make it work against a hosted address.

The script itself needs the owner's password and real services, so only its
decision-making helpers are tested here, with fake network calls.
"""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "live_check.py"
spec = importlib.util.spec_from_file_location("live_check", SCRIPT)
live_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live_check)


# --- the address ---------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("https://ibrahim.onrender.com", "https://ibrahim.onrender.com"),
    ("https://ibrahim.onrender.com/", "https://ibrahim.onrender.com"),
    ("  https://ibrahim.onrender.com  ", "https://ibrahim.onrender.com"),
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000"),
    ("http://localhost:8000/", "http://localhost:8000"),
])
def test_good_addresses_are_cleaned_up(raw, expected):
    assert live_check.normalise_backend_url(raw) == expected


@pytest.mark.parametrize("raw", [
    "",
    "ibrahim.onrender.com",                       # no scheme
    "http://ibrahim.onrender.com",                # passwords and tokens must never travel in the clear
    "ftp://ibrahim.onrender.com",
    "https://user:pass@ibrahim.onrender.com",     # secrets do not belong in an address
    "https://ibrahim.onrender.com/health",        # give the address, not a page
    "https://ibrahim.onrender.com/?a=1",
])
def test_unsafe_or_wrong_addresses_are_refused(raw):
    with pytest.raises(ValueError):
        live_check.normalise_backend_url(raw)


# --- waiting for the host to wake up ----------------------------------------------

class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def _wait(replies, **kwargs):
    t = FakeTime()
    replies = iter(replies)

    def get():
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    said = []
    seconds = live_check.wait_for_health(get, sleep=t.sleep, clock=t.clock, say=said.append, **kwargs)
    return seconds, said, t


def test_an_awake_server_answers_at_once():
    seconds, said, t = _wait([(200, {"status": "ok"})])
    assert seconds == 0 and t.slept == []


def test_it_waits_while_the_host_is_waking_up():
    seconds, said, t = _wait([(503, None), (502, None), (200, {"status": "ok"})], interval=5)
    assert seconds == 10 and t.slept == [5, 5]
    assert any("waking" in line.lower() for line in said)


def test_connection_errors_while_waking_are_not_fatal():
    import httpx
    seconds, _, _ = _wait([httpx.ConnectError("down"), httpx.ReadTimeout("slow"),
                           (200, {"status": "ok"})], interval=5)
    assert seconds == 10


def test_a_loading_page_with_status_200_is_not_mistaken_for_ok():
    seconds, _, _ = _wait([(200, None), (200, {"status": "waking"}), (200, {"status": "ok"})], interval=5)
    assert seconds == 10


def test_it_gives_up_after_the_patience_runs_out():
    with pytest.raises(TimeoutError):
        _wait([(503, None)] * 100, patience=30, interval=5)


# --- the spoof probe ------------------------------------------------------------

def test_probe_reports_the_attempt_where_the_limit_kicked_in():
    codes = iter([401] * 10 + [429] * 5)
    first = live_check.first_blocked_attempt(lambda headers: next(codes), attempts=15)
    assert first == 11


def test_probe_reports_none_when_the_limit_never_kicks_in():
    assert live_check.first_blocked_attempt(lambda headers: 401, attempts=15) is None


def test_probe_sends_a_different_made_up_address_every_time():
    seen = []

    def post(headers):
        seen.append(headers["X-Forwarded-For"])
        return 401

    live_check.first_blocked_attempt(post, attempts=20)
    assert len(set(seen)) == 20


# --- the limit check only makes sense against the hosted address ---------------------

def test_the_local_server_is_recognised_so_the_limit_check_can_refuse_it():
    assert live_check.is_local("http://127.0.0.1:8000")
    assert live_check.is_local("http://localhost:8000")
    assert not live_check.is_local("https://ibrahim-backend.onrender.com")


# --- the database address and friendly endings -----------------------------------------

def test_the_database_address_must_be_https():
    assert live_check.normalise_supabase_url("https://abc.supabase.co/") == "https://abc.supabase.co"
    for bad in ("http://abc.supabase.co", "abc.supabase.co", "http://127.0.0.1:54321", ""):
        with pytest.raises(ValueError):
            live_check.normalise_supabase_url(bad)


def test_a_host_that_stays_down_ends_with_a_sentence_not_a_traceback():
    def stays_down():
        raise TimeoutError("No healthy answer after 240 seconds")

    with pytest.raises(SystemExit) as ended:
        live_check.run_friendly(stays_down)
    assert "240 seconds" in str(ended.value) and "Render" in str(ended.value)


def test_a_connection_failure_also_ends_with_a_sentence():
    import httpx

    def cannot_connect():
        raise httpx.ConnectError("name not known")

    with pytest.raises(SystemExit) as ended:
        live_check.run_friendly(cannot_connect)
    assert "reach" in str(ended.value).lower()


def test_normal_results_pass_straight_through():
    assert live_check.run_friendly(lambda: 7) == 7
