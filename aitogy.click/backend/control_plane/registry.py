import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class AgentConnection:
    device_id: str
    outbox: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(maxsize=256))
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    async def send(self, message: dict[str, Any]) -> None:
        self.outbox.put_nowait(message)

    async def close(self, reason: str) -> None:
        # A disconnect supersedes buffered traffic and must not wait behind it.
        while not self.outbox.empty():
            self.outbox.get_nowait()
        await self.send({"type": "disconnect", "reason": reason})

    def touch(self) -> None:
        self.last_seen = datetime.now(timezone.utc)


class AgentRegistry:
    """Process-local WSS fallback registry; use Redis when horizontally scaling."""

    # ponytail: keep the fallback in-process until a second API replica exists.

    def __init__(self) -> None:
        self._connections: dict[str, AgentConnection] = {}
        self._lock = asyncio.Lock()

    async def register(self, connection: AgentConnection) -> None:
        async with self._lock:
            previous = self._connections.get(connection.device_id)
            self._connections[connection.device_id] = connection
        if previous is not None and previous is not connection:
            await previous.close("replaced")

    async def unregister(self, connection: AgentConnection) -> bool:
        async with self._lock:
            if self._connections.get(connection.device_id) is connection:
                self._connections.pop(connection.device_id, None)
                return True
            return False

    async def get(self, device_id: str) -> AgentConnection | None:
        async with self._lock:
            return self._connections.get(device_id)

    async def send(self, device_id: str, message: dict[str, Any]) -> bool:
        connection = await self.get(device_id)
        if connection is None:
            return False
        try:
            await connection.send(message)
        except asyncio.QueueFull:
            return False
        return True

    async def disconnect(self, device_id: str, reason: str = "revoked") -> bool:
        """Ask the connected agent to drop its WSS credentials and session."""
        connection = await self.get(device_id)
        if connection is None:
            return False
        await connection.close(reason)
        return True

    async def snapshot(self) -> list[dict[str, Any]]:
        async with self._lock:
            return [
                {
                    "device_id": item.device_id,
                    "connected_at": item.connected_at.isoformat(),
                    "last_seen": item.last_seen.isoformat(),
                }
                for item in self._connections.values()
            ]
