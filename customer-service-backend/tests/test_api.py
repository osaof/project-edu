from fastapi.testclient import TestClient

from app.infrastructure.config import Settings
from app.main import create_app


def test_conversation_api_round_trip(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'customer_service.db').as_posix()}",
        planner_provider="rule",
    )
    with TestClient(create_app(settings)) as client:
        created = client.post("/api/v1/conversations", headers={"X-User-Id": "1001"})
        assert created.status_code == 200
        conversation_id = created.json()["data"]["conversationId"]

        message = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            headers={"X-User-Id": "1001"},
            json={"messageType": "text", "text": "你好"},
        )
        assert message.status_code == 200
        assert message.json()["data"]["message"]["content"] == "你好！有什么可以帮你？"

        state = client.get(
            f"/api/v1/conversations/{conversation_id}/state",
            headers={"X-User-Id": "1001"},
        )
        assert state.status_code == 200
        assert state.json()["data"]["version"] == 1
