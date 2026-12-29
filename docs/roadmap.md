# Iris architecture and roadmap

## Wireless trial · 0.2

The [wireless guide](wireless.md) describes the camera-only test path. The Python backend runs one local Go bridge for a Wi-Fi session. The real monitor uses /api/v1/remote, the dedicated Wi-Fi preview and the reported property list. In transfer mode /api/v1/originals reads the camera objects. Bluetooth pulses use Bleak in a separate session. The desktop and virtual-camera tests and protocol simulator do not qualify physical hardware.

## Virtual baseline

One FastAPI process owns one CameraManager. Its producer generates JPEGs only while clients are viewing or recording. MJPEG viewers consume the latest frame without queuing a backlog. One FFmpeg process per active recording encodes a clean feed on the server. An ordinary browser disconnect does not end recording. The server publishes a file after encoding by renaming its temporary file. The checksum endpoint reads completed files on demand.

Svelte consumes REST commands under /api/v1 and state updates on /api/v1/ws. The image canvas and histogram are local to the viewer. Grid, centre mark, zebra, peaking, mirror and B&W do not modify files. The chart uses square-root scaling of bin counts to show smaller peaks. RGB channels retain their colour when the shell is monochrome.

The current driver protocol covers configuration and preview. Connection state and file recording belong to the virtual session. Physical camera capture, on-card recording and media enumeration will need separate driver capabilities. Local presets are per browser. The on-disk library is the index for now.

## Hardware milestones

1. **Original Sony ZV-E10.** Verify Wi-Fi PC Remote discovery, pairing and read-only properties on the Pi. Record body firmware, lens, command support, preview dimensions and timing. Test live view during recording, device sleep, reconnection and interrupted transfers. Keep BLE optional. Do not assume compatibility with the Mark II or an SDK based on the camera family. Reference [original model research](https://github.com/peiyuanix/zv-e10-creators-app-patcher) and [libgphoto2](https://github.com/gphoto/libgphoto2). No vendor code is bundled.
2. **Original footage.** Validate the dedicated wireless transfer session separately from PC Remote on the actual body. Test a file above 4 GiB before trusting long takes. Never change camera mode mid-take. Preserve native files and sidecars. Keep preview recordings clearly separate from originals.
3. **Multiple angles.** Add a registry keyed by stable source ID with one manager per source and an independent connection, capability set and recording state. Namespace commands, state and media by source. Add an authenticated HTTPS phone publisher using WebRTC and short-lived pairing codes. Test front and rear cameras, permissions, background suspension, battery and thermals on both iPhones. Check Open GoPro support for the exact future model before choosing a transport.
4. **Shared takes.** Use a session ID and per-camera folders. Store timestamps for requested start, actual start, dropped frames and stop acknowledgements. Report partial failures. A common start command does not establish frame synchronisation. Include a visible clap or flash to measure drift. Benchmark the Pi before enabling multiple encoders.
5. **Automation and deployment.** Add SQLite for persistent sessions, server-side intervals and presets, authenticated access, diagnostics, optional WebRTC monitoring and NAS queue recovery. Test ARM64 deployment, actual latency, CPU, memory, disk use and three simultaneous viewers. No hardware performance targets have been verified.
