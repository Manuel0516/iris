<p align="center"><img src="frontend/public/planet.png" width="82" alt=""></p>
<h1 align="center">Iris</h1>
<p align="center">A self-hosted camera monitor for ZeroFive</p>

![Iris virtual monitor, neon](docs/monitor.jpg)

**0.2 · Wireless preview release.** [Set up the original ZV-E10 over Wi-Fi or Bluetooth](docs/wireless.md). The wireless drivers are experimental. A physical Sony body has not yet been tested. Without a configured camera, Iris runs the interactive virtual monitor.

Use **Originals** for full-resolution SD-card files over Wi-Fi Direct and **Library** for virtual captures only. The **Audio** panel includes local input meters, a DJI Mic Mini reference and offline MP4/MOV audio inspection. The **Colour** panel supports 3D .cube preview LUTs with strength and bypass. Virtual profiles are illustrative, not calibrated Sony transforms.

## Start with Docker Compose

Run from the repository root with Docker Compose v2 on a Linux host.

```sh
mkdir -p data
IRIS_UID=$(id -u) IRIS_GID=$(id -g) docker compose up --build -d
```

Open [localhost:8060](http://127.0.0.1:8060). On a Pi, forward the port from a laptop with `ssh -N -L 8060:127.0.0.1:8060 USER@PI_HOST`. Keep that connection open while using the app. To stop the service run `docker compose down`. The library stays in `data/`.

**Private access only.** This prototype has no built-in authentication. Compose binds to loopback. Keep that binding and use an SSH tunnel or an authenticated HTTPS reverse proxy for other devices. Forward the original Host and WebSocket upgrade headers and disable buffering on the live view path. Every connected client can change settings, record, stop and download footage.

## Run locally

Requires Python 3.12, Node.js 22.12+ or 24, and FFmpeg with libx264 for video.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
(cd frontend && npm ci && npm run build)
cd backend
python -m uvicorn iris.main:app --port 8060
```

This stores captures in `backend/data` by default. Set `IRIS_DATA` to an absolute writable directory to change it. For a looping video, set `IRIS_VIDEO=/absolute/path/to/clip.mp4` before starting Uvicorn. Use a trusted local file. Playback advances while previewing or recording. Run one worker only. For hot reload run `npm run dev` from frontend in another terminal.

## Use the monitor

- Try **EV +1** and watch the histogram shift. Zebra marks high luma, and peaking highlights sharp edges. Both are preview aids. The virtual exposure and focus model is illustrative.
- **G** toggles the grid, **F** fills the viewport, **C** saves a JPEG and **R** starts or stops recording. Clip length is limited to five minutes. Recording also stops below 100 MB free. Check disk space before shooting.
- Open **Library** to preview or download a completed file. The server records 960×540 silent H.264 MP4 at a target of 12 fps. These files are preview quality. Use the card importer below for camera originals.
- **Appearance** pairs dark, light or system with neon or monochrome. **B&W** separately affects the picture. Appearance and presets are stored in the browser.

<details><summary>Monochrome monitor with grid</summary>

![Iris monochrome monitor](docs/monochrome.jpg)

</details>

## Full-quality footage to your laptop or NAS

Follow the [wireless transfer steps](docs/wireless.md#3-full-size-originals-from-the-card). With the camera in its card session, run this from the laptop with Python 3.11+.

```sh
python3 scripts/transfer.py --originals http://127.0.0.1:8060 "$HOME/Videos/Iris/Take-01"
```

Files are copied byte-for-byte with a size and SHA-256 check. The destination can be a mounted NAS supporting hard links. Keep the card until you verify your backups. The older --server flag is for simulated preview captures only. The --card utility is an offline file copy for a previously mounted directory.

## Development

```sh
# With the virtual environment active and frontend built
pip install pytest httpx
(cd bridge && go test ./...)
(cd backend && python -m pytest -q)
(cd frontend && npm run check && npx playwright install chromium && npm test)
```

The browser tests start an isolated server on port 8063. Set `CHROMIUM` to an existing Chromium executable to use that instead. The live API schema is available at [/docs](http://127.0.0.1:8060/docs).

See the [architecture and roadmap](docs/roadmap.md) for camera integration, recording and transfer boundaries. The visual system and planet assets come from [Taperoll](https://github.com/Manuel0516/taperoll) and [Second Brain](https://github.com/Manuel0516/second-brain). [Third-party notices](frontend/public/licenses/) cover the bundled assets.
