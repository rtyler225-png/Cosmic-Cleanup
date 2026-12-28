"""Asset helper namespace for project layout paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AssetPaths:
    root: Path

    @property
    def assets(self) -> Path:
        return self.images

    @property
    def asset_root(self) -> Path:
        return self.root / "assets"

    @property
    def images(self) -> Path:
        return self.asset_root / "images"

    @property
    def sounds(self) -> Path:
        return self.asset_root / "audio" / "sfx"

    @property
    def music(self) -> Path:
        return self.asset_root / "audio" / "music"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def logs(self) -> Path:
        return self.data / "logs"

    @property
    def profiles(self) -> Path:
        return self.data / "profiles"

    @property
    def settings(self) -> Path:
        return self.data / "settings.json"


def project_paths(root: str | Path | None = None) -> AssetPaths:
    return AssetPaths(Path(root or ".").resolve())
