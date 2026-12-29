import hashlib

import pytest
from fastapi.testclient import TestClient
from iris.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("IRIS_DATA", str(tmp_path))
    with TestClient(app) as c:
        yield c


def test_controls(client):
    url = "/api/v1/camera/settings"
    before = client.get(url).json()
    assert client.patch(url, json={"ISO": "100", "Focus": "Oops"}).status_code == 422
    assert client.get(url).json() == before
    assert client.patch(url, json={"ISO": "200"}).json()["settings"]["ISO"] == "200"
    assert client.post("/api/v1/camera/disconnect").status_code == 200
    assert client.post("/api/v1/capture").status_code == 409
    assert client.post("/api/v1/camera/connect").status_code == 200


def test_storage(client, tmp_path):
    assert (
        client.post(
            "/api/v1/capture", headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )
    name = client.post("/api/v1/capture").json()["name"]
    url = "/api/v1/library/" + name
    data = client.get(url).content
    assert data.startswith(b"\xff\xd8")
    assert (
        client.get(url + "/sha256").json()["sha256"] == hashlib.sha256(data).hexdigest()
    )
    (tmp_path / "private.txt").write_text("private")
    assert client.get("/api/v1/library/private.txt").status_code == 404
    assert client.get("/api/v1/library").json() == [name]


def test_local_clip(tmp_path):
    import shutil
    import subprocess

    from iris.camera.drivers.clip import Clip

    if not shutil.which("ffmpeg"):
        pytest.skip("Requires FFmpeg")
    path = tmp_path / "test.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=160x90:r=12:d=0.25",
            str(path),
        ],
        check=True,
    )
    clip = Clip(str(path), 12)
    try:
        for i in range(8):
            assert clip.frame(i).getpixel((480, 270))[0] > 240
    finally:
        clip.close()
