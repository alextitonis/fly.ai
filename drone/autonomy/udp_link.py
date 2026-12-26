"""Real UDP multicast/broadcast Link for multi-process drone teams (#209).

Implements the ``Link`` interface from ``core.py`` with non-blocking UDP sockets so each drone can run in its own
process on localhost (or a LAN). Messages are wrapped in a versioned JSON envelope with sender origin, timestamp, and
optional sender position:

    {"v": 1, "origin": "<id>", "t": <float>, "msg": <dict>, "xy": [<float>, <float>]}

Oversized packets, unknown protocol versions, malformed payloads, own echoes and messages older than ``max_age`` are
dropped without raising or blocking the mission loop. Optional ``loss``, ``delay``, ``reach`` and ``down`` knobs mirror
``SimBus`` for link-impairment tests over UDP: due times are ``sent_at + delay`` and loss is hashed per
``(salt, origin, sent_at, msg)`` after sorting due messages by ``(sent_at, origin)``, making drop/delivery decisions
independent of socket arrival order.
"""
from __future__ import annotations

import errno
import hashlib
import ipaddress
import json
import math
import os
import random
import socket
import time
import uuid
from collections import deque
from typing import Callable, Sequence

from .core import Link

PROTOCOL_VERSION = 1
DEFAULT_GROUP = "239.255.77.1"
DEFAULT_PORT = 47771
DEFAULT_MAX_BYTES = 1400
DEFAULT_MAX_AGE = 5.0

_WSAEMSGSIZE = getattr(errno, "WSAEMSGSIZE", 10040)
_WSAECONNRESET = getattr(errno, "WSAECONNRESET", 10054)
_EMSGSIZE = getattr(errno, "EMSGSIZE", -1)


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
        reach: float | None = None,
        where: Callable[[], Sequence[float]] | None = None,
        down: tuple[float, float] | None = None,
        seed: int | None = None,
        version: int = PROTOCOL_VERSION,
        ttl: int = 1,
    ) -> None:
        if isinstance(port,bool) or not isinstance(port,int) or not 0 <= port <= 65535:
            raise ValueError(f"port must be an integer in [0,65535], not {port!r}")
        if max_age is not None and (isinstance(max_age,bool) or not isinstance(max_age,(int,float)) or not math.isfinite(max_age) or max_age < 0):
            raise ValueError(f"max_age must be None or finite and non-negative, not {max_age!r}")
        if isinstance(ttl,bool) or not isinstance(ttl,int) or not 0 <= ttl <= 255:
            raise ValueError(f"ttl must be an integer in [0,255], not {ttl!r}")
        if isinstance(version,bool) or not isinstance(version,int) or version < 1:
            raise ValueError(f"version must be a positive integer, not {version!r}")
        if down is not None and (not isinstance(down,(tuple,list)) or len(down) != 2 or any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in down) or down[0] >= down[1]):
            raise ValueError(f"down must be None or a finite (start,end) pair with start < end, not {down!r}")
        if seed is not None and (isinstance(seed,bool) or not isinstance(seed,int)):
            raise ValueError(f"seed must be None or an integer, not {seed!r}")
        if max_bytes <= 0:
            raise ValueError(f"max_bytes must be positive, not {max_bytes}")
        if not math.isfinite(loss) or not (0.0 <= loss <= 1.0):
            raise ValueError(f"loss must be in [0, 1], not {loss}")
        if not math.isfinite(delay) or delay < 0.0:
            raise ValueError(f"delay must be non-negative, not {delay}")
        if reach is not None and (not math.isfinite(reach) or reach < 0.0):
            raise ValueError(f"reach must be non-negative, not {reach}")

        self.group = group
        self.iface = iface
        self.origin = origin if origin is not None else f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
        self.clock = clock
        self.max_bytes = int(max_bytes)
        self.max_age = max_age
        self.loss = float(loss)
        self.delay = float(delay)
        self.reach = float(reach) if reach is not None else None
        self.where = where
        self.down = tuple(down) if down is not None else None
        self.version = int(version)
        self._loss_salt = random.Random(seed).getrandbits(64)
        self._pending: deque[tuple[float, str, float, tuple[float, float] | None, dict]] = deque()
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
        env: dict = {
            "v": self.version,
            "origin": self.origin,
            "t": float(self.clock()),
            "msg": message,
        }
        if self.where is not None:
            xy = self.where()
            env["xy"] = [float(xy[0]), float(xy[1])]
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

    def _decode(self, raw: bytes, now: float) -> tuple[float, str, tuple[float, float] | None, dict] | None:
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
        if not isinstance(sent_at, (int, float)) or isinstance(sent_at, bool) or not math.isfinite(sent_at):
            self.malformed_dropped += 1
            return None
        if self.max_age is not None and (now - float(sent_at)) > self.max_age:
            self.age_dropped += 1
            return None
        sender_xy: tuple[float, float] | None = None
        if "xy" in env and env["xy"] is not None:
            xy = env["xy"]
            if (
                not isinstance(xy, (list, tuple))
                or len(xy) != 2
                or any(not isinstance(c, (int, float)) or isinstance(c, bool) or not math.isfinite(c) for c in xy)
            ):
                self.malformed_dropped += 1
                return None
            sender_xy = (float(xy[0]), float(xy[1]))
        msg = env.get("msg")
        if not isinstance(msg, dict):
            self.malformed_dropped += 1
            return None
        return float(sent_at), origin, sender_xy, msg

    def _should_drop(
        self,
        due: float,
        origin: str,
        sent_at: float,
        sender_xy: tuple[float, float] | None,
        msg: dict,
    ) -> bool:
        if self.down is not None and self.down[0] <= due < self.down[1]:
            return True
        if self.reach is not None and self.where is not None and sender_xy is not None:
            rxy = self.where()
            if math.hypot(float(rxy[0]) - sender_xy[0], float(rxy[1]) - sender_xy[1]) > self.reach:
                return True
        if self.loss > 0.0:
            # Deterministic per-message loss: independent of socket arrival order / OS scheduling.
            key = json.dumps((self._loss_salt, origin, sent_at, msg), sort_keys=True, separators=(",", ":"))
            digest = hashlib.sha256(key.encode("utf-8")).digest()
            return int.from_bytes(digest[:8], "big") < self.loss * 2**64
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
            except ConnectionResetError:
                # Windows reports ICMP port-unreachable (WSAECONNRESET) on a prior send; keep draining.
                continue
            except OSError as exc:
                winerr = getattr(exc, "winerror", None)
                if winerr == _WSAEMSGSIZE or exc.errno in (_WSAEMSGSIZE, _EMSGSIZE):
                    self.oversize_dropped += 1
                    continue
                if winerr == _WSAECONNRESET:
                    continue
                break
            decoded = self._decode(raw, now)
            if decoded is not None:
                sent_at, origin, sender_xy, msg = decoded
                self._pending.append((sent_at + self.delay, origin, sent_at, sender_xy, msg))

        out: list[dict] = []
        still_pending: deque[tuple[float, str, float, tuple[float, float] | None, dict]] = deque()
        due_batch: list[tuple[float, str, float, tuple[float, float] | None, dict]] = []
        for item in self._pending:
            if item[0] > now:
                still_pending.append(item)
            else:
                due_batch.append(item)
        # Fixed delivery order by sender timestamp then origin: independent of arrival order.
        for due, origin, sent_at, sender_xy, msg in sorted(due_batch, key=lambda x: (x[2], x[1])):
            if self.max_age is not None and (now - sent_at) > self.max_age:
                # A configured delay must not resurrect a stale message: the age check at decode time only
                # sees the age on arrival, so re-check at delivery against the sender timestamp.
                self.age_dropped += 1
            elif self._should_drop(due, origin, sent_at, sender_xy, msg):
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
