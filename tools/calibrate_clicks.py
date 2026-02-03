import json
import time
from pathlib import Path

import cv2
import dxcam


def grab_frame(region):
    # One-shot capture for calibration.
    cam = dxcam.create(output_color="BGR")
    time.sleep(0.2)
    return cam.grab(region=region)


def main():
    rois_path = Path("config/rois.json")
    if not rois_path.exists():
        raise RuntimeError("Missing config/rois.json. Run tools/calibrate_rois.py first.")

    with rois_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data.get("__meta__", {})
    region = meta.get("capture_region", None)
    if region is None:
        print("Warning: rois.json has no capture_region. Will capture full screen (less reliable).")
        region_tuple = None
        offset = (0, 0)
    else:
        l, t, r, b = region
        region_tuple = (l, t, r, b)
        # Offset lets us translate capture-local clicks back to screen coordinates.
        offset = (l, t)

    frame = grab_frame(region_tuple)
    if frame is None:
        raise RuntimeError("Failed to capture a frame. Make sure TFT is visible and not minimized.")

    # Click points are stored relative to the captured image, not the full screen.
    click_names = [
        "roll",
        "level_up",
        "shop_1",
        "shop_2",
        "shop_3",
        "shop_4",
        "shop_5",
    ]

    clicks = {}
    state = {"waiting_for": None, "done": False}

    def redraw(img, waiting_for):
        # Draw current click points and show which one we're waiting for.
        view = img.copy()
        for name, (x, y) in clicks.items():
            cv2.circle(view, (x, y), 7, (0, 0, 255), -1)
            cv2.putText(view, name, (x + 10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

        if waiting_for:
            msg = f"Click point for: {waiting_for} (press U=undo, Q=quit)"
            cv2.putText(view, msg, (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        return view

    def on_mouse(event, x, y, flags, param):
        # Record a click location when the user clicks the image.
        if state["waiting_for"] is None:
            return
        if event == cv2.EVENT_LBUTTONDOWN:
            name = state["waiting_for"]
            clicks[name] = (int(x), int(y))
            print(f"Saved click '{name}' at (x={x}, y={y}) [relative to capture]")
            state["waiting_for"] = None

    cv2.namedWindow("CALIBRATE_CLICKS", cv2.WINDOW_NORMAL)
    cv2.setMouseCallback("CALIBRATE_CLICKS", on_mouse)

    idx = 0
    while idx < len(click_names):
        name = click_names[idx]
        state["waiting_for"] = name

        while state["waiting_for"] is not None:
            view = redraw(frame, state["waiting_for"])
            cv2.imshow("CALIBRATE_CLICKS", view)
            key = cv2.waitKey(30) & 0xFF

            if key in (ord("q"), ord("Q"), 27):  # q or Esc
                cv2.destroyAllWindows()
                raise SystemExit("Quit without saving.")
            if key in (ord("u"), ord("U")):
                # Undo the last saved click and retry that slot.
                if clicks:
                    last = list(clicks.keys())[-1]
                    clicks.pop(last, None)
                    idx = max(idx - 1, 0)
                    print(f"Undid '{last}'.")
                    state["waiting_for"] = None
                    break

        if name in clicks:
            idx += 1

    cv2.destroyAllWindows()

    out = {
        "__meta__": {
            "capture_region": region if region is not None else [0, 0, 0, 0],
            "screen_offset": [offset[0], offset[1]],
        },
        "clicks": {k: [v[0], v[1]] for k, v in clicks.items()},
    }

    out_path = Path("config/clicks.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print(f"\nWrote: {out_path}")
    print("Now patch your Controller to add screen_offset when clicking.")


if __name__ == "__main__":
    main()
