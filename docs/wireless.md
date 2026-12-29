# Original Sony ZV-E10 · wireless trial

Hardware support is experimental. The bridge has been tested with a PTP/IP simulator. The original ZV-E10, its pairing screens, its exact property list, Wi-Fi live stream and SD card session still need a physical test. Iris contains no wired camera driver.

## 1. Configure the Raspberry Pi

Keep Iris on loopback. On your laptop, connect over an SSH tunnel to the Pi as described in the README. For imports, the Pi needs a path to the laptop while its Wi-Fi joins the camera hotspot. Ethernet from the Pi to the router is the simplest arrangement. The Sony stays wireless.

Create a private `.env` file beside docker-compose.yml. Supply the actual camera addresses, not the Pi address. Omit unused keys.

```ini
IRIS_CAMERA_IP=192.168.1.55
IRIS_CARD_IP=192.168.122.1
```

These addresses are examples. For home Wi-Fi, find the Sony in your router's client list and reserve its address. For Wi-Fi Direct, check the gateway of the camera network, for example with `ip route show dev wlan0`. The two direct networks may use different credentials. A normal Compose start builds the bridge. Changing .env requires recreating the container.

For a native install, build the additional helper from the repository root with Go 1.26.2 or newer.

```sh
(cd bridge && go build -o ../iris-sony .)
export IRIS_BRIDGE="$PWD/iris-sony"
export IRIS_CAMERA_IP=192.168.1.55
export IRIS_CARD_IP=192.168.122.1
```

Export environment variables before starting Uvicorn. Native installs do not read Compose's .env automatically. Leave all camera variables unset to run the simulator. Once configured, the monitor stays in wireless mode even if the body is offline. The virtual library and virtual REST endpoints remain independent.

## 2. First pairing and control check

1. On the original ZV-E10, disable Smartphone Connection. Enable PC Remote and select Wi-Fi Access Point on the same LAN, or Wi-Fi Direct. Use **Camera Only** for still-image storage so the card retains originals. Close any other remote-control apps.
2. For access-point mode, open Pairing on the camera. Select **Connect Wi-Fi** in Iris. Approve pairing on the body if requested. Keep the hidden .iris-pairing ID in the data directory between restarts. Firmware-dependent pairing may require additional steps. Iris does not implement every vendor pairing dialog.
3. Confirm model, firmware and controls in **Camera**. Export the reported settings for each mode you use. This report omits the camera IP, serial number and stream URL. Show read-only fields to inspect unavailable values. An unfamiliar numeric code is not a verified menu label.
4. In manual exposure, change ISO one step. Verify the camera itself and restore the old value. The server re-reads properties after writes and polls every three seconds. Only supported numeric enumerations and bounded ranges are editable. A physical picture profile appears only if reported. The virtual PP1–PP10, virtual focus plane and local LUT do not write to the Sony.
5. Check framing, then AF and one still. **REC toggle** sends a button press and release. Confirm the recording indicator on the body before pressing it again. Acknowledgement is not confirmation of a saved movie. Do not retry blindly on a network timeout. Whether live view continues during recording depends on the body.
6. If controls work but the preview is missing, Iris first checks property D278, then the camera descriptor at port 64321. If needed, set IRIS_LIVE_URL to the full HTTP liveviewstream URL from the Sony descriptor. Iris only contacts the configured camera IP. The stream may have a different format on your firmware.

## 3. Full-size originals from the card

Finish the take and wait for the SD write light to stop. Disconnect the shooting session. Switch off PC Remote, enable Smartphone Connect on the camera and join its Wi-Fi Direct network from the Pi. Keep the laptop connection alive. This mode switch may require touching the camera.

In **Originals**, choose **Connect to card**, then **Read card**. Pick a short test movie first. On a desktop browser with directory access, select the file and choose **Verify to folder**. Pick a new folder. Iris reads the actual file in chunks, without decoding, resizing or changing the audio. It compares the saved file's SHA-256 with the bytes received by the Pi. This checks the laptop copy against the transfer stream. A normal browser download has no automatic read-back verification.

For all listed originals, use this on the laptop while the card session is connected.

```sh
python3 scripts/transfer.py --originals http://127.0.0.1:8060 "$HOME/Videos/Iris/Take-01"
```

Use a new folder per card. Existing names stop the copy. The Python helper requires a filesystem with hard links. Select a mounted NAS folder as the destination for future exports. Keep the card until you have checked playback, resolution, audio channels and duration and have an independent backup.

Iris requests the card store 0x10001 and full objects, never thumbnails. The bridge supports advertised partial reads 0x101B and large-object reads 0x9211. Firmware requiring another opcode, unsupported metadata, or a file beyond the available offset range can stop an import. Above 4 GiB, large-object support is required. No deletion, automatic mode switching or preview substitution is implemented. An interrupted browser copy may leave an empty or incomplete destination. Check it before retrying.

## 4. Bluetooth remote

Use a previously paired Sony remote-control connection on the Linux host. Enable Bluetooth Rmt Ctrl on the Sony and pair using the host Bluetooth settings. Set IRIS_BLE_ADDRESS to the paired address. If using Docker, enable the optional overlay with `docker compose -f docker-compose.yml -f compose.ble.yml up -d --build`. This shares the host system D-Bus socket. Prefer a native install if you do not want that access. The container user still needs BlueZ permissions.

Bluetooth and Wi-Fi sessions are alternatives. Bluetooth issues AF, shutter, movie, focus-step and zoom pulses. It cannot provide video, file access or the Wi-Fi property list. Focus and power zoom depend on lens and camera mode. Some hosts may not complete Sony BLE pairing.

## 5. DJI Mic Mini and monitoring

With the 3.5 mm receiver cable, use Audio Level Display and Audio Rec Level on the camera. The cable does not transmit transmitter status. **Audio** shows model reference information and can inspect a local MP4 or MOV without uploading it. Codec, reported sample rate, channel count and available bitrate describe the file. The inspector does not infer a source bit depth from AAC.

**Start meters** requests a browser audio input on localhost or HTTPS. Check the displayed device name. Peak, RMS and peak hold reflect that local stream in dBFS. They do not measure the camera input over Wi-Fi. Switching tabs or closing the audio component stops metering. Only the original Sony movie contains its recorded audio.

## Protocol references

- [Sony PC Remote guide](https://helpguide.sony.net/ilc/2070/v1/en/contents/TP0002392805.html)
- [Original ZV-E10 Wi-Fi observations](https://github.com/peiyuanix/zv-e10-creators-app-patcher/blob/main/docs/en/01-how-it-works.md)
- [alpha2go](https://github.com/knallli/alpha2go) provides PTP/IP transport and a property catalog tested upstream on a different model.
- [BLE button mapping](https://github.com/Incipiens/Sony-Camera-ESP32-Bluetooth-Control)
- [DJI Mic Mini](https://www.dji.com/mic-mini/faq) and [Sony audio controls](https://helpguide.sony.net/ilc/2070/v1/en/contents/TP0001117007.html)
