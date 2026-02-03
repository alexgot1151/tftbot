import json
import time
from pathlib import Path


class JsonlLogger:
    def __init__(self, out_dir="runs"):
        self.out = Path(out_dir)
        # Each run gets its own JSONL file for easy replay and analysis.
        self.out.mkdir(parents=True, exist_ok=True)
        self.path = self.out / f"run_{int(time.time())}.jsonl"

    def log(self, obj):
        # Append one JSON object per line so streaming is simple.
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
