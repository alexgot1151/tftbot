import json
import time

from tftbot.capture import ScreenCapture
from tftbot.vision import Vision
from tftbot.control import Controller
from tftbot.logger import JsonlLogger


def load_capture_region(rois_path: str):
    # Pull the capture region from rois.json so we only grab the game window.
    with open(rois_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    meta = data.get("__meta__", {})
    region = meta.get("capture_region", None)
    if region and len(region) == 4:
        # The region is stored as (left, top, right, bottom) screen coords.
        return tuple(region)
    return None


def main():
    # Paths are centralized here so it's easy to rewire to other configs later.
    rois_path = "config/rois.json"
    clicks_path = "config/clicks.json"

    region = load_capture_region(rois_path)
    cap = ScreenCapture(region=region)
    vis = Vision(rois_path)
    ctl = Controller(clicks_path)
    log = JsonlLogger()

    while True:
        frame = cap.grab()
        if frame is None:
            # If the window is minimized or hidden, just wait and try again.
            time.sleep(0.2)
            continue

        # Turn the current frame into structured game state.
        state = vis.read_state(frame)

        # Pull key fields we care about for quick decisions.
        gold = state.get("gold")
        level = state.get("level")
        xp = state.get("xp")

        # Handle the old "rerol_cost" typo so older configs still work.
        reroll_cost = state.get("reroll_cost")
        if reroll_cost is None:
            reroll_cost = state.get("rerol_cost")

        # Current shop odds by tier.
        common = state.get("common_chance")
        uncommon = state.get("uncommon_chance")
        rare = state.get("rare_chance")
        epic = state.get("epic_chance")
        legendary = state.get("legendary_chance")

        # Shop names and costs are indexed by slot number.
        shop_names = [state.get(f"shop_name_{i}") for i in range(1, 6)]
        shop_costs = [state.get(f"shop_cost_{i}") for i in range(1, 6)]

        print(
            f"gold={gold} level={level} xp={xp} reroll_cost={reroll_cost} | "
            f"odds: C={common}% U={uncommon}% R={rare}% E={epic}% L={legendary}%"
        )
        print("SHOP:", list(zip(shop_names, shop_costs)))

        # Simple baseline policy: if you can afford a 1-cost unit, buy the first one.
        action = None
        if gold is not None and gold >= 1 and 1 in shop_costs:
            idx = shop_costs.index(1) + 1
            ctl.buy_slot(idx)
            action = {"type": "buy", "slot": idx}
        else:
            action = {"type": "noop"}

        # Log state and actions so we can replay or train on this later.
        log.log({"t": time.time(), "state": state, "action": action})
        time.sleep(0.4)


if __name__ == "__main__":
    main()
