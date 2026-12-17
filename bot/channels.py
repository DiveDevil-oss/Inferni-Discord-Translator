"""Which channels get automatic translation. Saved in data/channels.json."""
from __future__ import annotations

import json
from pathlib import Path


class Channels:
    def __init__(self, path: Path, everywhere: bool = True):
        self.path = path
        self.everywhere = everywhere  # True: every channel unless switched off. False: only channels switched on.
        data = json.loads(path.read_text("utf-8")) if path.exists() else {}
        self.on: set[int] = set(data.get("on", []))
        self.off: set[int] = set(data.get("off", []))

    def active(self, channel_id: int) -> bool:
        if channel_id in self.off:
            return False
        return self.everywhere or channel_id in self.on

    def set(self, channel_id: int, enabled: bool) -> None:
        (self.on if enabled else self.off).add(channel_id)
        (self.off if enabled else self.on).discard(channel_id)
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps({"on": sorted(self.on), "off": sorted(self.off)}), "utf-8")
