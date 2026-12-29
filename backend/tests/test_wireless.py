import asyncio
import base64
import hashlib
from unittest.mock import AsyncMock, Mock

from fastapi.testclient import TestClient
import pytest
from iris import main
from iris.camera.sony import BLE_WRITE, Remote, frames


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("IRIS_DATA", str(tmp_path))
    monkeypatch.setenv("IRIS_CAMERA_IP", "192.0.2.1")
    with TestClient(main.app) as c:
        yield c


def test_original_stream(client, monkeypatch):
    # Larger than a single bridge packet and deliberately not a preview JPEG.
    original = b"\x00\x00\x00\x20ftyp" + bytes(range(256)) * 5000
    calls = []

    async def request(op, **args):
        if op == "handles":
            return [55]
        if op == "info":
            return dict(handle=55, name="C0001.MP4", size=len(original))
        assert op == "chunk"
        calls.append(args["Offset"])
        start = args["Offset"]
        return base64.b64encode(original[start : start + args["Count"]])

    remote = main.remote
    monkeypatch.setattr(remote, "request", request)
    assert client.get("/api/v1/originals").status_code == 409
    remote.mode = "card"
    assert client.get("/api/v1/originals").json()[0]["size"] == len(original)
    assert client.get("/api/v1/originals/54").status_code == 404
    response = client.get("/api/v1/originals/55")
    assert calls == [0, 1048576]
    assert response.content == original
    token = response.headers["X-Iris-Transfer"]
    assert (
        client.get("/api/v1/verified/" + token).json()["sha256"]
        == hashlib.sha256(original).hexdigest()
    )
    assert not remote.transferring


def test_mismatched_readback(client, monkeypatch):
    remote = main.remote
    remote.mode = "wifi"
    remote.fields = [{"Code": 0x5007, "Raw": "280", "Values": {"400": "4"}}]
    command = AsyncMock()
    monkeypatch.setattr(remote, "request", command)
    monkeypatch.setattr(remote, "refresh", AsyncMock())
    path = "/api/v1/remote/set"
    assert client.post(path, json={"code": 0x5007, "value": 800}).status_code == 422
    command.assert_not_called()
    assert client.post(path, json={"code": 0x5007, "value": 400}).status_code == 409
    command.assert_called_once_with("set", Code=0x5007, Value=400)


def test_bluetooth_release(tmp_path):
    remote = Remote(tmp_path)
    remote.mode = "ble"
    remote.ble = AsyncMock()
    asyncio.run(remote.command("movie", {}))
    assert [c.args for c in remote.ble.write_gatt_char.call_args_list] == [
        (BLE_WRITE, b"\x01\x0f"),
        (BLE_WRITE, b"\x01\x0e"),
    ]


def test_preview_is_separate(monkeypatch):
    response = Mock(status=200)
    response.read1.side_effect = [b"header\xff", b"\xd8camera", b"\xff\xd9meta", b""]
    conn = Mock()
    conn.getresponse.return_value = response
    factory = Mock(return_value=conn)
    monkeypatch.setattr("iris.camera.sony.http.client.HTTPConnection", factory)
    assert list(frames("192.0.2.1", "http://localhost:60152/liveviewstream?a=1")) == [
        b"\xff\xd8camera\xff\xd9"
    ]
    factory.assert_called_once_with("192.0.2.1", 60152, timeout=6)


def test_unavailable_hardware_does_not_simulate(client, monkeypatch):
    monkeypatch.setenv("IRIS_BRIDGE", "/missing/iris-sony")
    assert client.post("/api/v1/remote/wifi").status_code == 503
    assert client.get("/api/v1/remote").json()["mode"] == "offline"
    assert client.post("/api/v1/remote/photo").status_code == 409
