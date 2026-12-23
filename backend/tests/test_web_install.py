import os
import shutil
import subprocess

import pytest


def test_the_app_can_be_installed(client):
    manifest = client.get("/web/manifest.json").json()
    assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
    for icon in manifest["icons"]:
        r = client.get(icon["src"])
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        size = int(icon["sizes"].split("x")[0])
        assert int.from_bytes(r.content[16:20], "big") == size
    assert client.get("/sw.js").status_code == 200


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_service_worker_only_ever_caches_app_files():
    script = os.path.join(os.path.dirname(__file__), "sw_check.js")
    done = subprocess.run(["node", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
