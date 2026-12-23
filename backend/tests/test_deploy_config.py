"""Phase 3: the Render deploy settings, and proof that the login limit sees real addresses.

These tests read `render.yaml` (the host's blueprint) and run the exact start command
through uvicorn's own option parser, so they check what the host will really run.
No network, no secrets, no real database.
"""
import asyncio
import ipaddress
import re
import shlex
from pathlib import Path

import httpx
import pytest
import uvicorn
from uvicorn.main import main as uvicorn_cli

import main
import ratelimit

ROOT = Path(__file__).resolve().parents[2]
BLUEPRINT = ROOT / "render.yaml"

# Where the host's front door sits:
LOAD_BALANCER = "10.20.30.40"        # a private address: the direct caller of our server
INSIDE_HOP = "10.9.9.9"              # another private machine the request may pass through
PUBLIC_CLOUDFLARE = "104.16.5.6"     # a public address inside a Cloudflare range (anyone can send from there)

# Exactly these settings, and no others, may appear in the blueprint.
SECRETS_TYPED_BY_OWNER = {"SUPABASE_URL", "SUPABASE_SECRET_KEY", "GEMINI_API_KEY",
                          "SUPABASE_PUBLISHABLE_KEY"}
GENERATED_BY_HOST = {"IBRAHIM_TOKEN_SECRET"}


def _text():
    assert BLUEPRINT.exists(), "render.yaml is missing from the repository root"
    return BLUEPRINT.read_text()


def _service_value(key):
    """The value of a one-line `key: value` setting of the service (quotes removed)."""
    m = re.search(rf"^\s*(?:-\s*)?{key}:[ \t]*(.+?)[ \t]*$", _text(), re.MULTILINE)
    assert m, f"render.yaml has no {key}"
    value = m.group(1)
    if value[:1] == value[-1:] and value[:1] in "'\"":
        value = value[1:-1]
    return value


def _env_vars():
    """{name: {property: value}} for the `envVars:` list, without needing a YAML library."""
    lines = _text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "envVars:")
    found, current = {}, None
    for line in lines[start + 1:]:
        if line.strip() and not line.startswith(" "):
            break
        stripped = line.strip()
        if stripped.startswith("- key:"):
            current = found.setdefault(stripped.split(":", 1)[1].strip(), {})
        elif current is not None and ":" in stripped and not stripped.startswith("#"):
            name, value = stripped.split(":", 1)
            current[name.strip()] = value.strip()
    return found


def _start_params():
    command = _service_value("startCommand").replace("$PORT", "10000")
    words = shlex.split(command)
    assert words[0] == "uvicorn", "the server must be started with uvicorn"
    return uvicorn_cli.make_context("uvicorn", words[1:]).params


# --- the blueprint itself ------------------------------------------------------

def test_one_free_python_web_service_in_the_backend_folder():
    assert len(re.findall(r"^\s*-\s*type:", _text(), re.MULTILINE)) == 1
    assert _service_value("type") == "web"
    assert _service_value("runtime") == "python"
    assert _service_value("plan") == "free"
    assert _service_value("rootDir") == "backend"


def test_the_health_check_is_the_plain_health_page():
    assert _service_value("healthCheckPath") == "/health"


def test_installs_only_the_pinned_runtime_packages():
    assert _service_value("buildCommand") == "pip install -r requirements.txt"


def test_python_version_is_one_the_automatic_checks_run_on():
    wanted = (ROOT / ".python-version").read_text().strip()
    assert re.fullmatch(r"3\.\d+", wanted), "use major.minor only, so Render picks the latest patch"
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text()
    tested = re.search(r"python-version:\s*\[(.*?)\]", workflow).group(1)
    assert wanted in re.findall(r"\d+\.\d+", tested)


def test_the_python_version_file_is_in_both_places_render_may_look():
    """Render's docs say the repository root; the service runs from backend/. Keep both equal."""
    root_copy = (ROOT / ".python-version").read_text()
    assert (ROOT / "backend" / ".python-version").read_text() == root_copy


def test_only_the_expected_settings_exist():
    assert set(_env_vars()) == SECRETS_TYPED_BY_OWNER | GENERATED_BY_HOST


def test_secrets_are_typed_by_the_owner_and_never_stored_in_the_file():
    env = _env_vars()
    for name in SECRETS_TYPED_BY_OWNER:
        assert env[name] == {"sync": "false"}, f"{name} must be sync: false and have no value"


def test_the_token_signing_secret_is_made_by_the_host_not_by_a_person():
    assert _env_vars()["IBRAHIM_TOKEN_SECRET"] == {"generateValue": "true"}


def test_allowed_origins_stay_unset_until_the_web_app_exists():
    assert "IBRAHIM_ALLOWED_ORIGINS" not in _env_vars()


def test_nothing_that_looks_like_a_key_is_in_the_file():
    text = _text()
    for shape in (r"AIza[0-9A-Za-z_\-]{20,}", r"sb_secret_\w+", r"eyJ[0-9A-Za-z_\-]{20,}",
                  r"service_role"):
        assert not re.search(shape, text), f"render.yaml contains something shaped like {shape}"


# --- the start command -----------------------------------------------------------

def test_start_command_runs_the_app_with_proxy_headers_on_the_hosts_port():
    params = _start_params()
    assert params["app"] == "main:app"
    assert params["host"] == "0.0.0.0"
    assert params["port"] == 10000
    assert params["proxy_headers"] is True


def test_exactly_one_worker_is_asked_for_because_the_login_limit_lives_in_memory():
    """Render also sets WEB_CONCURRENCY; only an explicit --workers 1 beats it."""
    assert _start_params()["workers"] == 1


def test_only_the_hosts_private_network_is_trusted_never_everyone_never_a_public_range():
    """A public range (such as Cloudflare's) is wrong: anyone can send from it, and an address
    in a trusted range is skipped, which would let that visitor's own forged entry be believed.
    Render also sets FORWARDED_ALLOW_IPS=* by default; the explicit flag must override that."""
    trusted = _start_params()["forwarded_allow_ips"]
    assert trusted and "*" not in trusted
    networks = [ipaddress.ip_network(item.strip()) for item in trusted.split(",")]
    assert networks and all(n.is_private for n in networks), f"public range trusted: {trusted}"
    assert ipaddress.ip_network("10.0.0.0/8") in networks


# --- the login limit sees real addresses, and a header cannot fake one ------------

def _stack(forwarded_allow_ips=None):
    """The app wrapped exactly as the start command would wrap it."""
    params = _start_params()
    config = uvicorn.Config(
        main.app, host=params["host"], port=params["port"], log_config=None,
        proxy_headers=params["proxy_headers"],
        forwarded_allow_ips=forwarded_allow_ips or params["forwarded_allow_ips"],
    )
    config.load()
    return config.loaded_app


def _login(stack, peer, forwarded_for=None):
    """One failing login attempt arriving from `peer`; returns the status code."""
    headers = {} if forwarded_for is None else {"x-forwarded-for": forwarded_for}

    async def go():
        transport = httpx.ASGITransport(app=stack, client=(peer, 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            return (await c.post("/auth/login", json={"device_name": "x"}, headers=headers)).status_code

    return asyncio.run(go())


@pytest.fixture
def three_a_minute(monkeypatch):
    monkeypatch.setattr(ratelimit, "auth_limiter", ratelimit.SlidingWindow(limit=3, window=60))


# What the host's front door appends after the real client, in each private-only shape.
CHAINS = {
    "client-only": lambda ip: ip,
    "client-then-inside-hop": lambda ip: f"{ip}, {INSIDE_HOP}",
    "client-then-two-inside-hops": lambda ip: f"{ip}, {INSIDE_HOP}, 10.8.8.8",
}


@pytest.mark.parametrize("chain", CHAINS)
def test_each_real_client_has_its_own_budget(three_a_minute, chain):
    stack = _stack()
    hit = lambda ip: _login(stack, LOAD_BALANCER, CHAINS[chain](ip))
    assert [hit("198.51.100.7") for _ in range(4)] == [401, 401, 401, 429]
    assert hit("198.51.100.8") == 401          # a different person is not slowed down


@pytest.mark.parametrize("chain", CHAINS)
def test_a_made_up_address_in_the_header_does_not_dodge_the_limit(three_a_minute, chain):
    stack = _stack()
    codes = []
    for fake in ("6.6.6.6", "7.7.7.7", "10.0.0.1", "104.16.0.1"):   # even fake "trusted" ones
        codes.append(_login(stack, LOAD_BALANCER, f"{fake}, " + CHAINS[chain]("198.51.100.7")))
    assert codes == [401, 401, 401, 429]


def test_a_made_up_address_cannot_use_up_someone_elses_budget(three_a_minute):
    stack = _stack()
    victim = "198.51.100.99"
    for _ in range(4):                                        # the attacker names the victim
        _login(stack, LOAD_BALANCER, f"{victim}, " + CHAINS["client-then-inside-hop"]("198.51.100.7"))
    assert _login(stack, LOAD_BALANCER, CHAINS["client-then-inside-hop"](victim)) == 401


def test_headers_from_a_direct_caller_are_ignored(three_a_minute):
    stack = _stack()
    outsider = "203.0.113.50"          # not a trusted address, so its headers mean nothing
    codes = [_login(stack, outsider, f"9.9.9.{n}") for n in range(4)]
    assert codes == [401, 401, 401, 429]


def test_a_visitor_sending_from_a_public_cloudflare_address_cannot_choose_their_own_key(three_a_minute):
    """Anyone can send from a Cloudflare range (a free Worker does). The front door appends that
    real address, so it must count as the visitor, and the forged entry on its left must not."""
    stack = _stack()
    codes = [_login(stack, LOAD_BALANCER, f"{fake}, {PUBLIC_CLOUDFLARE}")
             for fake in ("6.6.6.6", "7.7.7.7", "8.8.8.8", "9.9.9.9")]
    assert codes == [401, 401, 401, 429]


def test_if_the_front_door_added_a_public_hop_nobody_could_dodge_though_visitors_would_share(three_a_minute):
    """The safe way to be wrong: if Render's chain ended in a public address, every visitor would
    share that address's budget (too strict), and still nobody could escape it by forging."""
    stack = _stack()
    codes = [_login(stack, LOAD_BALANCER, f"{ip}, {PUBLIC_CLOUDFLARE}")
             for ip in ("198.51.100.1", "198.51.100.2", "198.51.100.3", "198.51.100.4")]
    assert codes == [401, 401, 401, 429]


def test_ipv6_clients_are_told_apart_by_their_network(three_a_minute):
    stack = _stack()
    hit = lambda ip: _login(stack, LOAD_BALANCER, ip)
    assert [hit("2001:db8:1:1::1") for _ in range(4)] == [401, 401, 401, 429]
    assert hit("2001:db8:1:2::1") == 401              # a different network is a different person


def test_one_ipv6_network_cannot_buy_unlimited_budgets_by_changing_the_last_half(three_a_minute):
    """A phone or home line owns a whole /64 (billions of addresses): count the network, not the address."""
    stack = _stack()
    codes = [_login(stack, LOAD_BALANCER, f"2001:db8:1:1::{n:x}") for n in range(1, 5)]
    assert codes == [401, 401, 401, 429]


def test_the_test_would_catch_trusting_everyone(three_a_minute):
    """Proof the checks above can fail: with '*', uvicorn believes the leftmost (forgeable)
    entry, so rotating fake addresses escapes the limit entirely."""
    stack = _stack(forwarded_allow_ips="*")
    codes = [_login(stack, LOAD_BALANCER, f"{fake}, 198.51.100.7")
             for fake in ("6.6.6.6", "7.7.7.7", "8.8.8.8", "9.9.9.9")]
    assert 429 not in codes


def test_without_proxy_settings_every_visitor_looks_like_the_host(three_a_minute):
    """The Phase 2 problem this phase fixes: uvicorn's default trusts only localhost."""
    stack = _stack(forwarded_allow_ips="127.0.0.1,::1")
    codes = [_login(stack, LOAD_BALANCER, f"198.51.100.{n}") for n in range(1, 5)]
    assert codes[-1] == 429            # four different people, one shared budget
