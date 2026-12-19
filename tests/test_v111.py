"""1.1.1: stability + fixes from the screenshots."""
import json
import struct
import time
from datetime import datetime, timedelta
from pathlib import Path

from orrery import __version__, tailnet, whatsnew
from orrery.info import status_words

ROOT = Path(__file__).resolve().parents[1]


def test_version():
    assert whatsnew.RELEASES[0]["version"] == __version__ and any(r["version"] == "1.1.1" for r in whatsnew.RELEASES)


def test_handed_to_gateway_fades():
    assert "gateway" in status_words("delivery_queued", datetime.now() - timedelta(minutes=30))
    assert status_words("delivery_queued", datetime.now() - timedelta(days=2)) == "done"
    assert status_words("delivery_queued", time.time() - 3 * 86400) == "done"
    assert "gateway" in status_words("delivery_queued")          # no time: unchanged
    assert status_words("error", datetime.now() - timedelta(days=2)) == "error"


def test_magicdns_parser():
    qname = "5.4.3.100.in-addr.arpa"
    enc = lambda n: b"".join(bytes([len(x)]) + x.encode() for x in n.split(".")) + b"\0"
    q = struct.pack(">HHHHHH", 1, 0x8180, 1, 1, 0, 0) + enc(qname) + struct.pack(">HH", 12, 1)
    name = enc("lukes-mac.tail1234.ts.net")
    data = q + b"\xc0\x0c" + struct.pack(">HHIH", 12, 1, 600, len(name)) + name
    n, i = tailnet._dns_name(data, 12)
    assert n == qname
    n2, _ = tailnet._dns_name(data, i + 4)
    assert n2 == qname


def test_remembers_address(hermes, monkeypatch):
    tailnet._remember("lukes-mac.tail1234.ts.net")
    assert tailnet._remembered() == "lukes-mac.tail1234.ts.net"
    monkeypatch.setattr(tailnet, "_status_local", lambda: (_ for _ in ()).throw(LookupError()))
    monkeypatch.setattr(tailnet, "_status_dns", lambda: (_ for _ in ()).throw(LookupError()))

    def hang():
        import subprocess
        raise subprocess.TimeoutExpired("tailscale", 20)
    monkeypatch.setattr(tailnet, "_status_cmd", hang)
    monkeypatch.setattr(tailnet, "_serving_text", lambda: "")
    out = tailnet._probe(9231)
    assert out["dns"] == "lukes-mac.tail1234.ts.net" and out.get("remembered") and "error" not in out
    assert tailnet.clean_env()["TAILSCALE_BE_CLI"] == "1"


def test_api_survives_errors():
    src = (ROOT / "src" / "orrery" / "api.py").read_text()
    assert "def _safe(" in src and "self._safe(self._do_GET)" in src and "self._safe(self._do_POST)" in src
    d = (ROOT / "src" / "orrery" / "daemon.py").read_text()
    assert "this round failed" in d


def test_css_and_phone_pill():
    css = (ROOT / "renderer" / "app.css").read_text()
    assert "@keyframes ncring" in css and "offset-path:none" in css
    assert "v111.js" in (ROOT / "renderer" / "index.html").read_text()
    js = (ROOT / "renderer" / "v111.js").read_text()
    assert "insertBefore(pill, stage)" in js
