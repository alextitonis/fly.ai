"""Real UDP multicast/broadcast Link for multi-process drone teams (#209).

Implements the ``Link`` interface from ``core.py`` with non-blocking UDP sockets so each drone can run in its own
process on localhost (or a LAN). Messages are wrapped in a versioned JSON envelope with sender origin and timestamp:

    {"v": 1, "origin": "<id>", "t": <float>, "msg": <dict>}

Oversized packets, unknown protocol versions, malformed payloads, own echoes and messages older than ``max_age`` are
dropped without raising or blocking the mission loop. Optional ``loss``, ``delay`` and ``down`` knobs mirror ``SimBus``
for deterministic link-impairment tests over UDP.
"""
from __future__ import annotations

import ipaddress
import json
import os
import random
import socket
import time
import uuid
from collections import deque
from typing import Callable

from .core import Link

PROTOCOL_VERSION = 1
DEFAULT_GROUP = "239.255.77.1"
DEFAULT_PORT = 47771
DEFAULT_MAX_BYTES = 1400
DEFAULT_MAX_AGE = 5.0


def pick_free_udp_port(host: str = "127.0.0.1") -> int:
    """Ask the OS for an unused UDP port (best-effort for local multi-process runs and tests)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


class UdpLink(Link):
    """Non-blocking UDP multicast (or unicast/broadcast) implementation of ``Link``."""

    def __init__(
        self,
        group: str = DEFAULT_GROUP,
        port: int = DEFAULT_PORT,
        *,
        iface: str = "127.0.0.1",
        origin: str | None = None,
        clock: Callable[[], float] = time.time,
        max_bytes: int = DEFAULT_MAX_BYTES,
        max_age: float | None = DEFAULT_MAX_AGE,
        loss: float = 0.0,
        delay: float = 0.0,
        down: tuple[float, float] | None = None,
        seed: int | None = None,
        version: int = PROTOCOL_VERSION,
        ttl: int = 1,
    ) -> None:
        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, not {max_bytes}")
        if not (0.0 <= loss <= 1.0):
            raise ValueError(f"loss must be in [0, 1], not {loss}")
        if delay < 0.0:
            raise ValueError(f"delay must be non-negative, not {delay}")

        self.group = group
        self.iface = iface
        self.origin = origin if origin is not None else f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
        self.clock = clock
        self.max_bytes = int(max_bytes)
        self.max_age = max_age
        self.loss = float(loss)
        self.delay = float(delay)
        self.down = tuple(down) if down is not None else None
        self.version = int(version)
        self._rng = random.Random(seed)
        self._pending: deque[tuple[float, dict]] = deque()
        self._closed = False

        # Counters for diagnostics and run reporting.
        self.sent = 0
        self.received = 0
        self.lost = 0
        self.echo_dropped = 0
        self.age_dropped = 0
        self.oversize_dropped = 0
        self.malformed_dropped = 0

        addr = ipaddress.ip_address(group)
        self._is_multicast = addr.is_multicast

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass

        if self._is_multicast:
            sock.bind(("", port))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, ttl)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface))
            mreq = socket.inet_aton(group) + socket.inet_aton(iface)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        else:
            if group == "255.255.255.255" or group.endswith(".255"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            bind_host = iface if group.startswith("127.") else ""
            sock.bind((bind_host, port))

        sock.setblocking(False)
        self._sock = sock
        self.port = int(sock.getsockname()[1])

    def _encode(self, message: dict) -> bytes | None:
        env = {
            "v": self.version,
            "origin": self.origin,
            "t": float(self.clock()),
            "msg": message,
        }
        try:
            raw = json.dumps(env, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError):
            self.malformed_dropped += 1
            return None
        if len(raw) > self.max_bytes:
            self.oversize_dropped += 1
            return None
        return raw

    def send(self, message: dict) -> None:
        if self._closed:
            return
        raw = self._encode(message)
        if raw is None:
            return
        try:
            self._sock.sendto(raw, (self.group, self.port))
            self.sent += 1
        except (BlockingIOError, OSError):
            self.lost += 1

    def _decode(self, raw: bytes, now: float) -> dict | None:
        if len(raw) > self.max_bytes:
            self.oversize_dropped += 1
            return None
        try:
            env = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.malformed_dropped += 1
            return None
        if not isinstance(env, dict) or env.get("v") != self.version:
            self.malformed_dropped += 1
            return None
        origin = env.get("origin")
        if not isinstance(origin, str):
            self.malformed_dropped += 1
            return None
        if origin == self.origin:
            self.echo_dropped += 1
            return None
        sent_at = env.get("t")
        if not isinstance(sent_at, (int, float)) or isinstance(sent_at, bool):
            self.malformed_dropped += 1
            return None
        if self.max_age is not None and (now - float(sent_at)) > self.max_age:
            self.age_dropped += 1
            return None
        msg = env.get("msg")
        if not isinstance(msg, dict):
            self.malformed_dropped += 1
            return None
        return msg

    def _should_drop(self, due: float) -> bool:
        if self.down is not None and self.down[0] <= due < self.down[1]:
            return True
        if self.loss > 0.0 and self._rng.random() < self.loss:
            return True
        return False

    def receive(self) -> list[dict]:
        if self._closed:
            return []
        now = float(self.clock())
        # Drain all currently buffered datagrams without blocking.
        while True:
            try:
                raw, _ = self._sock.recvfrom(self.max_bytes + 1)
            except BlockingIOError:
                break
            except OSError:
                break
            msg = self._decode(raw, now)
            if msg is not None:
                self._pending.append((now + self.delay, msg))

        out: list[dict] = []
        still_pending: deque[tuple[float, dict]] = deque()
        while self._pending:
            due, msg = self._pending.popleft()
            if due > now:
                still_pending.append((due, msg))
                continue
            if self._should_drop(due):
                self.lost += 1
            else:
                self.received += 1
                out.append(msg)
        self._pending = still_pending
        return out

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._sock.close()
            except OSError:
                pass

    def __enter__(self) -> "UdpLink":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
