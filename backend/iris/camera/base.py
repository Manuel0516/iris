from typing import Protocol


class CameraDriver(Protocol):
    name: str
    settings: dict[str, str]
    choices: dict[str, list[str]]

    def configure(self, changes: dict[str, str]) -> None: ...
    def frame(self, t: float) -> bytes: ...
