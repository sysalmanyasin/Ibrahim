"""Phase 2.5: slow down guessing on /auth/login and /auth/refresh."""
import ratelimit


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_allows_up_to_the_limit_then_blocks():
    w = ratelimit.SlidingWindow(limit=3, window=60, clock=Clock())
    assert [w.check("a") for _ in range(4)] == [True, True, True, False]


def test_window_slides_so_the_client_can_try_again_later():
    clock = Clock()
    w = ratelimit.SlidingWindow(limit=2, window=60, clock=clock)
    assert w.check("a") and w.check("a") and not w.check("a")
    clock.now += 61
    assert w.check("a")


def test_a_blocked_attempt_does_not_extend_the_block():
    clock = Clock()
    w = ratelimit.SlidingWindow(limit=2, window=60, clock=clock)
    w.check("a"); w.check("a")
    clock.now += 59
    assert not w.check("a")          # blocked, and must not be recorded
    clock.now += 1.5                  # 60.5 s after the first two attempts
    assert w.check("a")


def test_clients_are_counted_separately():
    w = ratelimit.SlidingWindow(limit=1, window=60, clock=Clock())
    assert w.check("a") and not w.check("a")
    assert w.check("b")


def test_retry_after_says_how_long_to_wait():
    clock = Clock()
    w = ratelimit.SlidingWindow(limit=1, window=60, clock=clock)
    w.check("a")
    clock.now += 20
    assert w.retry_after("a") == 40


def test_idle_clients_are_forgotten_so_memory_cannot_grow_forever():
    clock = Clock()
    w = ratelimit.SlidingWindow(limit=5, window=60, clock=clock)
    w.check("a")
    clock.now += 61
    w.check("b")
    assert len(w) == 1


def test_number_of_tracked_clients_is_capped():
    w = ratelimit.SlidingWindow(limit=5, window=60, clock=Clock(), max_keys=2)
    for key in ("a", "b", "c"):
        assert w.check(key)
    assert len(w) == 2


def test_default_is_ten_attempts_a_minute():
    assert ratelimit.DEFAULT_AUTH_PER_MINUTE == 10


def _tight(monkeypatch, limit=3):
    monkeypatch.setattr(ratelimit, "auth_limiter", ratelimit.SlidingWindow(limit=limit, window=60))


def test_login_is_limited_per_client(client, monkeypatch):
    _tight(monkeypatch)
    codes = [client.post("/auth/login", json={"device_name": "x"}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_the_429_tells_the_client_when_to_retry(client, monkeypatch):
    _tight(monkeypatch, limit=1)
    client.post("/auth/login", json={"device_name": "x"})
    r = client.post("/auth/login", json={"device_name": "x"})
    assert r.status_code == 429
    assert 1 <= int(r.headers["retry-after"]) <= 60


def test_refresh_is_limited_too(client, monkeypatch):
    _tight(monkeypatch)
    body = {"refresh_token": "x" * 12}
    codes = [client.post("/auth/refresh", json=body).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_login_and_refresh_share_one_budget(client, monkeypatch):
    _tight(monkeypatch, limit=2)
    assert client.post("/auth/login", json={"device_name": "x"}).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": "x" * 12}).status_code == 401
    assert client.post("/auth/login", json={"device_name": "x"}).status_code == 429


def test_other_endpoints_are_not_limited(client, monkeypatch):
    _tight(monkeypatch, limit=1)
    assert [client.get("/health").status_code for _ in range(5)] == [200] * 5


# --- who counts as "the same client" ------------------------------------------------

def test_ipv4_addresses_are_their_own_key():
    assert ratelimit.client_key("198.51.100.7") == "198.51.100.7"


def test_ipv6_addresses_in_the_same_network_share_one_key():
    assert ratelimit.client_key("2001:db8:1:2:aaaa:bbbb:cccc:dddd") == ratelimit.client_key("2001:db8:1:2::1")


def test_ipv6_addresses_in_different_networks_have_different_keys():
    assert ratelimit.client_key("2001:db8:1:2::1") != ratelimit.client_key("2001:db8:1:3::1")


def test_an_ipv4_address_written_the_ipv6_way_is_the_same_client():
    assert ratelimit.client_key("::ffff:198.51.100.7") == ratelimit.client_key("198.51.100.7")


def test_something_that_is_not_an_address_is_kept_as_it_is_and_nothing_is_unknown():
    assert ratelimit.client_key("testclient") == "testclient"
    assert ratelimit.client_key(None) == "unknown"
