"""Authenticated WebSocket endpoint for live violation and camera alerts."""

import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.security import decode_jwt_token
from app.database.session import AsyncSessionLocal
from app.repositories.user_repository import UserRepository
from app.services.websocket_manager import ws_alert_manager

router = APIRouter(prefix="/ws", tags=["WebSockets"])


@router.websocket("/alerts")
async def alerts_websocket(
    websocket: WebSocket,
    token: str = Query(..., min_length=10),
) -> None:
    """Authenticate JWT access token and stream real-time violation/review alerts."""
    try:
        payload = decode_jwt_token(token, expected_type="access")
        user_id = uuid.UUID(str(payload["sub"]))
        jti = str(payload["jti"])
    except (ValueError, KeyError):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    async with AsyncSessionLocal() as db:
        repo = UserRepository(db)
        if await repo.is_token_revoked(jti):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        user = await repo.get_by_id(user_id)
        if user is None or not user.is_active:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

    await ws_alert_manager.connect(websocket)
    try:
        await ws_alert_manager.broadcast(
            "ws.connected",
            {"user_id": str(user_id)},
        )
        while True:
            # Keep connection alive; echo heartbeat pings cleanly
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        await ws_alert_manager.disconnect(websocket)
    except Exception:
        await ws_alert_manager.disconnect(websocket)
