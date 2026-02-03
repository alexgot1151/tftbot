import time
import json
import random
import pydirectinput


def _jitter():
    # Small random delay to keep input timing from looking robotic.
    time.sleep(random.uniform(0.06, 0.14))


class Controller:
    def __init__(self, clicks_path="config/clicks.json"):
        # Load click targets and optional screen offset from the calibration file.
        with open(clicks_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.clicks = data["clicks"]
        meta = data.get("__meta__", {})
        off = meta.get("screen_offset", [0, 0])
        self.offx, self.offy = int(off[0]), int(off[1])

        # Enables the failsafe by moving the mouse to a corner to abort.
        pydirectinput.FAILSAFE = True

    def click(self, name):
        x, y = self.clicks[name]
        # Convert ROI-local coordinates to absolute screen coordinates.
        ax, ay = x + self.offx, y + self.offy

        pydirectinput.moveTo(ax, ay)
        _jitter()
        pydirectinput.click()
        _jitter()

    def buy_slot(self, i: int):
        self.click(f"shop_{i}")
