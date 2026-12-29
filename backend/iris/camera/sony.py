"""One private Wi-Fi bridge per session and a separate, optional BLE remote."""

import asyncio
import base64
import hashlib
import http.client
import xml.etree.ElementTree as ET
import json
import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException


class Remote:
    def __init__(self, data: Path):
        self.data = data
        self.host = os.getenv("IRIS_CAMERA_IP")
        self.card_host = os.getenv("IRIS_CARD_IP") or self.host
        self.address = os.getenv("IRIS_BLE_ADDRESS")
        self.mode = "offline"
        self.proc = None
        self.lock = asyncio.Lock()
        self.fields = []
        self.device = {}
        self.files = {}
        self.checks = {}
        self.transferring = False
        self.live = None
        self.ble = None
        self.frame = b""
        self.renders = 0
        self.preview_error = ""
        self.last_error = ""
        self.sequence = 0

    @property
    def enabled(self):
        return bool(self.host or self.card_host or self.address)

    def state(self):
        return dict(
            mode=self.mode,
            device=self.device,
            fields=self.fields,
            previewError=self.preview_error,
            error=self.last_error,
            wifi=bool(self.host),
            card=bool(self.card_host),
            ble=bool(self.address),
            busy=self.transferring,
        )

    async def request(self, op, **params):
        if not self.proc:
            raise HTTPException(409, "Connect the camera first")
        proc = self.proc
        try:
            proc.stdin.write(json.dumps(dict(Op=op, **params)).encode() + b"\n")
            async with asyncio.timeout(22):
                await proc.stdin.drain()
                line = await proc.stdout.readline()
                result = json.loads(line)
        except (OSError, ValueError, asyncio.CancelledError) as err:
            if proc.returncode is None:
                proc.kill()
            self.mode = "offline"
            self.last_error = "Bridge interrupted. Check Wi-Fi and reconnect."
            if isinstance(err, asyncio.CancelledError):
                raise
            raise HTTPException(503, self.last_error) from err
        if "error" in result:
            raise HTTPException(409, result["error"])
        return result["result"]

    async def close(self):
        self.mode = "offline"
        self.sequence += 1
        self.fields = []
        self.files = {}
        self.device = {}
        self.frame = b""
        self.live = None
        self.preview_error = ""
        self.last_error = ""
        if self.proc:
            proc, self.proc = self.proc, None
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except TimeoutError:
                proc.kill()
                await proc.wait()
        if self.ble:
            client, self.ble = self.ble, None
            if client.is_connected:
                await client.disconnect()

    async def connect(self, mode):
        if self.mode != "offline":
            raise HTTPException(409, "Disconnect before changing camera modes")
        await self.close()
        try:
            if mode == "ble":
                if not self.address:
                    raise HTTPException(409, "Set IRIS_BLE_ADDRESS")
                from bleak import BleakClient

                self.ble = BleakClient(self.address, timeout=12)
                await self.ble.connect()
                if not self.ble.services.get_characteristic(BLE_WRITE):
                    raise ValueError("Sony remote service not available")
                self.device = dict(
                    model="Sony BLE remote", controls=[0xD2C1, 0xD2C2, 0xD2C8]
                )
            else:
                host = self.host if mode == "wifi" else self.card_host
                if not host:
                    raise HTTPException(409, "Set the camera IP on the server")
                key = self.data / ".iris-pairing"
                if not key.exists():
                    key.write_text(secrets.token_hex(16))
                self.proc = await asyncio.create_subprocess_exec(
                    os.getenv("IRIS_BRIDGE", "iris-sony"),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    limit=8 * 1024 * 1024,
                )
                self.device = await self.request(
                    "card" if mode == "card" else "connect",
                    Host=host,
                    GUID=key.read_text().strip(),
                )
                if mode == "wifi":
                    await self.refresh()
            self.mode = mode
        except Exception as exc:
            await self.close()
            if isinstance(exc, HTTPException):
                raise
            raise HTTPException(503, str(exc)) from exc

    async def refresh(self):
        report = await self.request("status")
        self.fields = report["fields"]
        self.live = os.getenv("IRIS_LIVE_URL") or report["live"]
        self.last_error = ""

    async def poll(self):
        while True:
            await asyncio.sleep(3)
            if self.lock.locked():
                continue
            async with self.lock:
                if self.mode == "wifi":
                    try:
                        await self.refresh()
                    except HTTPException as e:
                        await self.close()
                        self.last_error = str(e.detail)
                elif self.mode == "ble" and not self.ble.is_connected:
                    await self.close()
                    self.last_error = "Bluetooth disconnected"

    async def command(self, op, body):
        async with self.lock:
            if self.transferring:
                raise HTTPException(409, "Transfer in progress")
            if op == "disconnect":
                await self.close()
            elif op in ("wifi", "ble", "card"):
                await self.connect(op)
            elif self.mode == "ble" and op in BLE_CODES:
                await self.button(op)
            elif self.mode == "wifi" and op in ("photo", "movie", "af"):
                await self.request(op)
            elif self.mode == "wifi" and op == "set":
                code, value = body.get("code"), body.get("value")
                if type(code) != int or type(value) != int:
                    raise HTTPException(422, "Expected integer setting")
                if not any(
                    f["Code"] == code and str(value) in f["Values"] for f in self.fields
                ):
                    raise HTTPException(422, "Unsupported setting")
                await self.request("set", Code=code, Value=value)
                await asyncio.sleep(0.2)
                await self.refresh()
                if not any(
                    f["Code"] == code and f["Raw"] == str(value) for f in self.fields
                ):
                    raise HTTPException(
                        409, "Camera did not confirm the requested value"
                    )
            else:
                raise HTTPException(409, "Unavailable in this mode")
            return self.state()

    async def button(self, op):
        code = BLE_CODES[op]
        client = self.ble

        def packet(key):
            return bytes([2, key, 0x30]) if code >= 0x45 else bytes([1, key])

        try:
            try:
                await client.write_gatt_char(BLE_WRITE, packet(code))
            finally:
                await asyncio.sleep(0.45 if op == "af" else 0.12)
                await client.write_gatt_char(BLE_WRITE, packet(code - 1))
        except Exception as e:
            raise HTTPException(503, str(e)) from e

    async def list_files(self):
        async with self.lock:
            if self.mode != "card" or self.transferring:
                raise HTTPException(409, "Connect in transfer mode first")
            handles = await self.request("handles")
            self.files = {}
            for handle in handles or []:
                info = await self.request("info", Handle=handle)
                if (
                    info
                    and info["size"] > 0
                    and Path(info["name"]).suffix.lower()
                    in {
                        ".mp4",
                        ".mov",
                        ".mts",
                        ".arw",
                        ".jpg",
                        ".jpeg",
                        ".hif",
                        ".xml",
                        ".wav",
                    }
                ):
                    self.files[handle] = info
            return list(self.files.values())

    async def read_original(self, handle, token):
        digest = hashlib.sha256()
        try:
            offset = 0
            size = self.files[handle]["size"]
            while offset < size:
                n = min(size - offset, 1024 * 1024)
                async with self.lock:
                    chunk = base64.b64decode(
                        await self.request(
                            "chunk", Handle=handle, Count=n, Offset=offset
                        ),
                        validate=True,
                    )
                if len(chunk) != n:
                    raise OSError("Truncated original")
                offset += n
                digest.update(chunk)
                if offset == size:
                    if len(self.checks) >= 256:
                        self.checks.pop(next(iter(self.checks)))
                    self.checks[token] = digest.hexdigest()
                yield chunk
        finally:
            self.transferring = False

    async def preview(self):
        while True:
            await asyncio.sleep(0.15)
            if not self.renders or self.mode != "wifi":
                continue
            session = self.sequence
            stream = frames(self.host, self.live)
            try:
                while self.renders and session == self.sequence and self.mode == "wifi":
                    jpg = await asyncio.to_thread(next, stream, None)
                    if jpg is None:
                        raise OSError("Stream ended")
                    if session == self.sequence:
                        self.frame = jpg
                        self.preview_error = ""
            except (OSError, ValueError, http.client.HTTPException) as e:
                if session == self.sequence:
                    self.preview_error = str(e)
                    self.frame = b""
                await asyncio.sleep(2)
            finally:
                if not stream.gi_running:
                    stream.close()

    async def stream(self):
        previous = None
        self.renders += 1
        try:
            while self.mode == "wifi":
                if self.frame and previous is not self.frame:
                    previous = self.frame
                    yield (
                        b"--iris\r\nContent-Type: image/jpeg\r\n\r\n"
                        + previous
                        + b"\r\n"
                    )
                await asyncio.sleep(1 / 30)
        finally:
            self.renders -= 1


BLE_WRITE = "8000ff01-ff00-ffff-ffff-ffffffffffff"
BLE_CODES = {
    "af": 7,
    "photo": 9,
    "movie": 15,
    "tele": 0x45,
    "wide": 0x47,
    "near": 0x6B,
    "far": 0x6D,
}


def descriptor(host):
    conn = http.client.HTTPConnection(host, 64321, timeout=3)
    try:
        conn.request("GET", "/dd.xml")
        response = conn.getresponse()
        if response.status != 200:
            return None
        for node in ET.fromstring(response.read(256 * 1024)).iter():
            for value in (node.text or "", *node.attrib.values()):
                if "/liveviewstream" in value:
                    return value.strip()
    except ET.ParseError:
        return None
    finally:
        conn.close()


def frames(host, url):
    # The descriptor can advertise localhost. Only connect to the configured camera.
    if not url:
        url = descriptor(host)
    if not url:
        raise OSError(
            "No preview URL reported. Set IRIS_LIVE_URL from the camera descriptor."
        )
    u = urlsplit(url)
    if u.scheme != "http" or not u.path.startswith("/liveviewstream"):
        raise ValueError("Unsupported preview URL")
    conn = http.client.HTTPConnection(host, u.port or 60152, timeout=6)
    try:
        conn.request("GET", u.path + ("?" + u.query if u.query else ""))
        res = conn.getresponse()
        if res.status != 200:
            raise OSError(f"Preview HTTP {res.status}")
        data = bytearray()
        while chunk := res.read1(65536):
            data.extend(chunk)
            while True:
                start = data.find(b"\xff\xd8")
                end = data.find(b"\xff\xd9", start + 2)
                if start < 0 or end < 0:
                    break
                yield bytes(data[start : end + 2])
                del data[: end + 2]
            if len(data) > 8 * 1024 * 1024:
                raise OSError("No JPEG frames in preview")
    finally:
        conn.close()
