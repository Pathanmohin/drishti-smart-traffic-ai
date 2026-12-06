"""In-process WebSocket broadcast manager for live violation and camera alerts."""

import asyncio
import logging
from typing import Any, Dict, Set

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketAlertManager:
    """Tracks authenticated WebSocket clients and broadcasts JSON events safely."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        """Accept and register an authenticated WebSocket client."""
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        """Remove a disconnected client."""
        async with self._lock:
            self._connections.discard(websocket)

    async def broadcast(self, event_type: str, payload: Dict[str, Any]) -> None:
        """Broadcast a structured event to all connected clients, dropping dead sockets."""
        async with self._lock:
            targets = list(self._connections)
        if not targets:
            return

        message = {"event": event_type, "data": payload}
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)


ws_alert_manager = WebSocketAlertManager()
