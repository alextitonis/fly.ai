"""Unit tests for UdpLink without starting the simulator (#209)."""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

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
            # NaN / Infinity parse as floats but are not valid wall-clock stamps (they defeat max_age).
            raw_sock.sendto(b'{"v": 1, "origin": "x", "t": NaN, "msg": {"id": 10}}', (b.group, port))
            raw_sock.sendto(b'{"v": 1, "origin": "x", "t": Infinity, "msg": {"id": 11}}', (b.group, port))
        time.sleep(0.03)
        assert b.receive() == []
        assert b.malformed_dropped >= 4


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


def test_udp_loss_depends_on_seed_but_not_arrival_order(monkeypatch) -> None:
    packets = [
        json.dumps({"v": PROTOCOL_VERSION, "origin": "d0", "t": k, "msg": {"k": k}}).encode()
        for k in range(32)
    ]

    def delivered(seed, packets):
        sock = Mock()
        sock.getsockname.return_value = ("127.0.0.1", 47771)
        sock.recvfrom.side_effect = [(packet, None) for packet in packets] + [BlockingIOError]
        monkeypatch.setattr(socket, "socket", Mock(return_value=sock))
        with UdpLink(origin="d1", clock=lambda: 32.0, max_age=None, loss=0.5, seed=seed) as link:
            return link.receive()

    first = delivered(7, packets)
    assert 0 < len(first) < len(packets)
    assert delivered(7, reversed(packets)) == first
    assert delivered(8, packets) != first


def test_udp_due_time_uses_sender_timestamp() -> None:
    port = pick_free_udp_port()
    tx_clk = [10.0]
    rx_clk = [10.4]
    with (
        UdpLink(port=port, origin="d0", clock=lambda: tx_clk[0]) as a,
        UdpLink(port=port, origin="d1", clock=lambda: rx_clk[0], delay=0.5) as b,
    ):
        a.send({"id": 0, "tag": "sender-ts"})
        time.sleep(0.02)
        # Drained at rx_clk=10.4: due must be sent_at + delay = 10.5 (not 10.4 + 0.5 = 10.9).
        assert b.receive() == []
        rx_clk[0] = 10.5
        assert b.receive() == [{"id": 0, "tag": "sender-ts"}]


def test_udp_delayed_message_past_max_age_is_dropped(monkeypatch) -> None:
    """A delay that pushes delivery past max_age drops the message instead of delivering it stale (#209).

    Verified red on the untouched base: the packet was delivered at t=20.0 even though it was
    10 s old against max_age=5.0 (the age check only ran on receipt, at t=10.0).
    Mocked socket: no multicast traffic is needed.
    """
    packet = json.dumps({"v": PROTOCOL_VERSION, "origin": "d0", "t": 10.0, "msg": {"id": 0}}).encode()
    sock = Mock()
    sock.getsockname.return_value = ("127.0.0.1", 47771)
    sock.recvfrom.side_effect = [(packet, None), BlockingIOError(), BlockingIOError()]
    monkeypatch.setattr(socket, "socket", Mock(return_value=sock))

    clk = [10.0]
    with UdpLink(origin="d1", clock=lambda: clk[0], max_age=5.0, delay=10.0) as link:
        assert link.receive() == []  # queued, not due yet
        clk[0] = 20.0
        assert link.receive() == []
        assert link.age_dropped == 1
        assert link.received == 0


def test_udp_reach_drops_out_of_range_messages() -> None:
    port = pick_free_udp_port()
    pos_a = [0.0, 0.0]
    pos_b = [59.0, 0.0]
    with (
        UdpLink(port=port, origin="d0", where=lambda: pos_a) as a,
        UdpLink(port=port, origin="d1", reach=60.0, where=lambda: pos_b) as b,
    ):
        a.send({"id": 0, "seq": 1})
        assert _poll_until(b, expected=1) == [{"id": 0, "seq": 1}]

        pos_b[0] = 61.0
        a.send({"id": 0, "seq": 2})
        time.sleep(0.03)
        assert b.receive() == []
        assert b.lost == 1


def test_udp_windows_wsaemsgsize_and_connection_reset_keep_draining(monkeypatch) -> None:
    valid = json.dumps({"v": PROTOCOL_VERSION, "origin": "d0", "t": 10.0, "msg": {"ok": True}}).encode()
    wsa_oversize = OSError(10040, "Message too long")
    wsa_oversize.winerror = 10040

    sock = Mock()
    sock.getsockname.return_value = ("127.0.0.1", 47771)
    sock.recvfrom.side_effect = [
        wsa_oversize,
        ConnectionResetError(10054, "ICMP port unreachable"),
        (valid, None),
        BlockingIOError,
    ]
    monkeypatch.setattr(socket, "socket", Mock(return_value=sock))

    with UdpLink(origin="d1", clock=lambda: 10.0) as link:
        got = link.receive()
        assert got == [{"ok": True}]
        assert link.oversize_dropped == 1
        assert link.received == 1


def _crashing_worker(i: int, cfg_dict: dict, port: int, barrier, out_q) -> None:
    if i == 0:
        os._exit(1)
    barrier.wait(timeout=10.0)


def test_run_udp_worker_crash_does_not_hang() -> None:
    from autonomy.run_team import run_udp

    args = argparse.Namespace(
        drones=2,
        minutes=1.0,
        udp_port=0,
        udp_group="239.255.77.1",
        udp_loss=0.0,
        udp_delay=0.5,
        udp_reach=60.0,
        rate=0.0,
        mode="team",
        seed=10001,
        size=28.0,
        fence=8.0,
        height=6.5,
        speed=1.2,
        flight_time=240.0,
        charge_time=120.0,
        down=None,
        name="crash_test",
    )
    t0 = time.monotonic()
    with pytest.raises(RuntimeError, match="exitcode=1"):
        run_udp(args, timeout=5.0, worker=_crashing_worker)
    assert time.monotonic() - t0 < 5.0


def test_udp_future_dated_packet_is_dropped_not_held() -> None:
    # A stamp far ahead of the receiver's clock is as untrustworthy as a stale
    # one: held until sent_at + delay it would sit in the pending queue, then
    # deliver as if fresh. Within max_age of skew still passes.
    port = pick_free_udp_port()
    tx_clock = [100.0]
    rx_clock = [100.0]
    with (
        UdpLink(port=port, origin="d0", clock=lambda: tx_clock[0], max_age=2.0) as a,
        UdpLink(port=port, origin="d1", clock=lambda: rx_clock[0], max_age=2.0) as b,
    ):
        tx_clock[0] = 101.0
        a.send({"id": 0, "seq": 1})
        assert _poll_until(b, expected=1) == [{"id": 0, "seq": 1}]

        tx_clock[0] = 3600.0
        a.send({"id": 0, "seq": 2})
        time.sleep(0.03)
        assert b.receive() == []
        assert b.age_dropped >= 1
        # Not queued for its future due time either.
        rx_clock[0] = 3600.0
        assert b.receive() == []


def test_udp_max_age_must_be_finite_and_non_negative() -> None:
    # NaN would make every age comparison false, silently disabling the guard.
    for bad in (float("nan"), float("inf"), -1.0):
        with pytest.raises(ValueError, match="max_age"):
            UdpLink(origin="d1", max_age=bad)
