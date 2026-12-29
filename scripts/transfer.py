"""One-way, verified transfer of finished Iris files or mounted camera originals."""

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def transfer(source, target, expected):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError(f"Refusing a symbolic link: {target}")
    if target.exists():
        if digest(target) == expected:
            return
        raise FileExistsError(
            f"Different content at {target}. Choose a new session folder."
        )
    with tempfile.NamedTemporaryFile(
        dir=target.parent, suffix=".part", delete=False
    ) as out:
        tmp = Path(out.name)
    try:
        with source() as stream, tmp.open("wb") as out:
            shutil.copyfileobj(stream, out, 1024 * 1024)
            out.flush()
            os.fsync(out.fileno())
        if digest(tmp) != expected:
            raise ValueError(f"Verification failed: {target}")
        # Atomic publication without replacing a file created by another process.
        os.link(tmp, target)
        print(f"Verified {target}")
    finally:
        tmp.unlink(missing_ok=True)


def import_card(card, destination):
    card = card.resolve(strict=True)
    dest = destination.resolve()
    if dest.is_relative_to(card):
        raise ValueError("Choose a destination outside the source")
    count = 0
    for path in sorted(card.rglob("*")):
        if path.suffix.lower() not in {
            ".jpg",
            ".jpeg",
            ".arw",
            ".mp4",
            ".mov",
            ".mts",
            ".m4v",
            ".xml",
            ".heic",
            ".hif",
            ".wav",
            ".lrv",
        }:
            continue
        if not path.is_file() or path.resolve() != path:
            continue
        output = dest / path.relative_to(card)
        if not output.parent.resolve().is_relative_to(dest):
            raise ValueError("Destination leaves library")
        transfer(lambda: path.open("rb"), output, digest(path))
        count += 1
    if not count:
        raise ValueError("No supported files found")


def sync(server, destination, seen):
    root = server.rstrip("/") + "/api/v1/library"
    with urlopen(root, timeout=30) as response:
        names = json.load(response)
    for name in names:
        if not re.fullmatch(r"Iris-\d{8}-\d{6}-\d{6}\.(jpg|mp4)", name):
            raise ValueError("Unexpected filename")
        if name in seen and (destination / name).exists():
            continue
        url = root + "/" + name
        with urlopen(url + "/sha256", timeout=300) as response:
            expected = json.load(response)["sha256"]
        transfer(lambda: urlopen(url, timeout=90), destination / name, expected)
        seen.add(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--card", type=Path, help="Mounted camera card or source directory"
    )
    source.add_argument("--server", help="Iris base URL e.g. http://localhost:8060")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--watch", type=int, metavar="SECONDS")
    args = parser.parse_args()
    if args.watch is not None and (args.card or args.watch < 2):
        parser.error("--watch requires --server and a period of at least two seconds")
    try:
        if args.card:
            import_card(args.card, args.destination)
        else:
            seen = set()
            while True:
                sync(args.server, args.destination, seen)
                if not args.watch:
                    break
                time.sleep(args.watch)
    except (OSError, ValueError) as e:
        parser.exit(1, f"Transfer halted: {e}\n")
