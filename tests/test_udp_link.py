"""Unit tests for UdpLink without starting the simulator (#209)."""
from __future__ import annotations

import json
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.udp_link import PROTOCOL_VERSION, UdpLink, pick_free_udp_port


def _poll_until(link: UdpLink, expected: int = 1, timeout: float = 0.5) -> list[dict]:
    deadline = time.monotonic() + timeout
    got: list[dict] = []
    while len(got) < expected and time.monotonic() < deadline:
        got.extend(link.receive())
        if len(got) < expected:
            time.sleep(0.005)
    return got


def test_udp_round_trip_and_echo_filtering() -> None:
    port = pick_free_udp_port()
    now = [10.0]
    with (
        UdpLink(port=port, origin="d0", clock=lambda: now[0]) as a,
        UdpLink(port=port, origin="d1", clock=lambda: now[0]) as b,
    ):
        payload = {
            "id": 0,
            "t": 10.0,
            "xy": [1.5, 2.5],
            "z": 6.5,
            "state": "PATROL",
            "battery": 0.92,
            "row": 2,
            "done": [[0, 4.2]],
            "finds": [["person", 12.0, 8.0]],
        }
        a.send(payload)
        got_b = _poll_until(b, expected=1)
        assert got_b == [payload]
        # Sender must ignore its own multicast echo.
        time.sleep(0.02)
        assert a.receive() == []
        assert a.echo_dropped >= 1


def test_udp_size_limit_drops_oversized_send_and_receive() -> None:
    port = pick_free_udp_port()
    with (
        UdpLink(port=port, origin="d0", max_bytes=120) as a,
        UdpLink(port=port, origin="d1", max_bytes=120) as b,
        UdpLink(port=port, origin="d2", max_bytes=512) as big_sender,
    ):
        # Oversized on send is refused locally.
        a.send({"id": 0, "blob": "x" * 200})
        assert a.oversize_dropped == 1
        assert a.sent == 0

        # Oversized packet arriving from another peer with a larger limit is dropped on receive.
        big_sender.send({"id": 2, "blob": "y" * 200})
        time.sleep(0.03)
        assert b.receive() == []
        assert b.oversize_dropped >= 1


def test_udp_age_drop_and_version_check() -> None:
    port = pick_free_udp_port()
    tx_clock = [100.0]
    rx_clock = [100.0]
    with (
        UdpLink(port=port, origin="d0", clock=lambda: tx_clock[0], max_age=2.0) as a,
        UdpLink(port=port, origin="d1", clock=lambda: rx_clock[0], max_age=2.0) as b,
    ):
        # Fresh packet passes.
        a.send({"id": 0, "seq": 1})
        assert _poll_until(b, expected=1) == [{"id": 0, "seq": 1}]

        # Stale packet (older than max_age) is dropped.
        tx_clock[0] = 95.0
        rx_clock[0] = 100.0
        a.send({"id": 0, "seq": 2})
        time.sleep(0.03)
        assert b.receive() == []
        assert b.age_dropped >= 1

        # Wrong protocol version or corrupt JSON is dropped cleanly without raising.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as raw_sock:
            raw_sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton("127.0.0.1"))
            bad_ver = json.dumps({"v": PROTOCOL_VERSION + 1, "origin": "x", "t": 100.0, "msg": {"id": 9}}).encode()
            raw_sock.sendto(bad_ver, (b.group, port))
            raw_sock.sendto(b"not-json{", (b.group, port))
        time.sleep(0.03)
        assert b.receive() == []
        assert b.malformed_dropped >= 2


def test_udp_non_blocking_delay_loss_and_down_knobs() -> None:
    port = pick_free_udp_port()
    clk = [10.0]
    with (
        UdpLink(port=port, origin="d0", clock=lambda: clk[0]) as a,
        UdpLink(port=port, origin="d1", clock=lambda: clk[0], delay=0.5, loss=0.0, down=(20.0, 30.0), seed=42) as b,
    ):
        # Empty socket returns immediately without blocking.
        t0 = time.monotonic()
        assert b.receive() == []
        assert time.monotonic() - t0 < 0.05

        # Delayed delivery: arrives only once clock advances past t + delay.
        a.send({"id": 0, "tag": "delayed"})
        time.sleep(0.02)
        assert b.receive() == []  # queued, not due yet
        clk[0] = 10.55
        assert b.receive() == [{"id": 0, "tag": "delayed"}]

        # Link-down window drops packets whose due time falls inside [20.0, 30.0).
        clk[0] = 21.0
        a.send({"id": 0, "tag": "during-down"})
        time.sleep(0.02)
        assert b.receive() == []
        clk[0] = 21.6
        assert b.receive() == []
        assert b.lost >= 1

    # 100% loss knob drops all messages deterministically.
    port2 = pick_free_udp_port()
    with (
        UdpLink(port=port2, origin="d0") as a2,
        UdpLink(port=port2, origin="d1", loss=1.0, seed=7) as b2,
    ):
        for k in range(5):
            a2.send({"id": 0, "k": k})
        time.sleep(0.03)
        assert b2.receive() == []
        assert b2.lost == 5
