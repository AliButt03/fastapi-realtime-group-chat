from collections import defaultdict
from collections.abc import Mapping

from fastapi import WebSocket, WebSocketDisconnect


class ConnectionManager:
    """Maintain in-process group rooms for this API instance."""

    def __init__(self) -> None:
        self._rooms: dict[int, set[WebSocket]] = defaultdict(set)

    def join(self, group_id: int, websocket: WebSocket) -> None:
        # Authentication and membership checks happen before this method. Room
        # membership therefore means the socket may receive future broadcasts.
        self._rooms[group_id].add(websocket)

    def leave(self, group_id: int, websocket: WebSocket) -> None:
        room = self._rooms.get(group_id)
        if room is None:
            return
        room.discard(websocket)
        if not room:
            self._rooms.pop(group_id, None)

    async def broadcast(
        self,
        group_id: int,
        event: Mapping[str, object],
        *,
        exclude: WebSocket | None = None,
    ) -> None:
        stale_connections: list[WebSocket] = []
        for connection in tuple(self._rooms.get(group_id, ())):
            if connection is exclude:
                continue
            try:
                await connection.send_json(dict(event))
            except (OSError, RuntimeError, WebSocketDisconnect):
                stale_connections.append(connection)

        for connection in stale_connections:
            self.leave(group_id, connection)

    def connection_count(self, group_id: int) -> int:
        return len(self._rooms.get(group_id, ()))
