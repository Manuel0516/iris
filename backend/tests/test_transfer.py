import sys
from io import BytesIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from transfer import import_card, transfer


def test_card_import(tmp_path):
    card = tmp_path / "card"
    clip = card / "PRIVATE/M4ROOT/CLIP/C0001.MP4"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"sample")
    dest = tmp_path / "shoot"
    import_card(card, dest)
    import_card(card, dest)
    target = dest / clip.relative_to(card)
    assert target.read_bytes() == clip.read_bytes()
    clip.write_bytes(b"second take")
    with pytest.raises(FileExistsError):
        import_card(card, dest)
    assert target.read_bytes() == b"sample"
    with pytest.raises(ValueError):
        import_card(card, card / "backup")


def test_failed_checksum(tmp_path):
    with pytest.raises(ValueError):
        transfer(lambda: BytesIO(b"bad"), tmp_path / "lost", "invalid")
    assert not list(tmp_path.iterdir())


def test_wireless_to_laptop(monkeypatch, tmp_path):
    import hashlib, json
    import transfer as tool

    raw = bytes(range(256)) * 200
    token = "0" * 32

    def load(url, timeout):
        if url.endswith("/originals"):
            return BytesIO(
                json.dumps(
                    [{"name": "C0001.MP4", "handle": 1, "size": len(raw)}]
                ).encode()
            )
        if url.endswith("/originals/1"):
            data = BytesIO(raw)
            data.headers = {"X-Iris-Transfer": token}
            return data
        assert url.endswith("/verified/" + token)
        return BytesIO(json.dumps({"sha256": hashlib.sha256(raw).hexdigest()}).encode())

    monkeypatch.setattr(tool, "urlopen", load)
    tool.wireless("http://localhost", tmp_path)
    assert (tmp_path / "C0001.MP4").read_bytes() == raw
    with pytest.raises(FileExistsError):
        tool.wireless("http://localhost", tmp_path)
