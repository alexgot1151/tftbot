import argparse
import json
import time

import cv2
import dxcam

try:
    import win32gui
except ImportError:
    win32gui = None


def find_window_by_title_substring(substr: str):
    """
    Returns (hwnd, title) for the first top-level window whose title contains substr (case-insensitive).
    """
    if win32gui is None:
        raise RuntimeError("pywin32 not installed. Run: pip install pywin32")

    substr_l = substr.lower()
    found = {"hwnd": None, "title": None}

    def enum_cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd)
        if title and substr_l in title.lower():
            found["hwnd"] = hwnd
            found["title"] = title

    win32gui.EnumWindows(enum_cb, None)
    return found["hwnd"], found["title"]


def get_window_rect(hwnd):
    """
    Returns (left, top, right, bottom) in screen coordinates.
    """
    if win32gui is None:
        raise RuntimeError("pywin32 not installed. Run: pip install pywin32")
    rect = win32gui.GetWindowRect(hwnd)
    return rect  # (l, t, r, b)


def grab_frame(region):
    # One-shot capture for ROI selection.
    cam = dxcam.create(output_color="BGR")
    time.sleep(0.2)
    frame = cam.grab(region=region)
    return frame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", type=str, default="League of Legends",
                        help="Substring of the TFT window title to capture (default: 'League of Legends').")
    parser.add_argument("--out", type=str, default="config/rois.json",
                        help="Output path (default: config/rois.json)")
    args = parser.parse_args()

    region = None
    meta = {}

    if args.title:
        if win32gui is None:
            raise RuntimeError("pywin32 not installed. Run: pip install pywin32")
        # Try to locate the TFT window so we can capture just that area.
        hwnd, real_title = find_window_by_title_substring(args.title)
        if hwnd is None:
            raise RuntimeError(
                f"Could not find a visible window containing title substring: '{args.title}'.\n"
                f"Tip: alt-tab to TFT, then re-run with --title something from the window title."
            )
        l, t, r, b = get_window_rect(hwnd)
        region = (l, t, r, b)
        meta = {
            "window_title_query": args.title,
            "window_title_found": real_title,
            "capture_region": [l, t, r, b],
        }
        print(f"Capturing window: {real_title}")
        print(f"Capture region: {region}")

    frame = grab_frame(region=region)
    if frame is None:
        raise RuntimeError("Failed to capture a frame. Make sure TFT is visible and not minimized.")

    print("\nCalibration instructions:")
    print("- A window will pop up with a screenshot.")
    print("- In the terminal, type a ROI name (e.g., gold, level, shop_cost_1...) and press Enter.")
    print("- Then draw a box and press Enter/Space to confirm, or Esc to cancel.")
    print("- Press Enter on an empty ROI name to finish.\n")

    cv2.namedWindow("CALIBRATE_ROIS", cv2.WINDOW_NORMAL)
    cv2.imshow("CALIBRATE_ROIS", frame)
    cv2.waitKey(1)

    rois = {}

    while True:
        name = input("ROI name (empty to finish): ").strip()
        if not name:
            break

        # selectROI returns (x, y, w, h) relative to the shown image.
        x, y, w, h = cv2.selectROI("CALIBRATE_ROIS", frame, fromCenter=False, showCrosshair=True)
        x, y, w, h = int(x), int(y), int(w), int(h)

        if w <= 0 or h <= 0:
            print("  Skipped (empty selection).")
            continue

        rois[name] = [x, y, w, h]
        print(f"  Saved ROI '{name}': {rois[name]}")

        # Quick visual confirmation by drawing rectangles on a copy.
        preview = frame.copy()
        for k, (rx, ry, rw, rh) in rois.items():
            cv2.rectangle(preview, (rx, ry), (rx + rw, ry + rh), (0, 255, 0), 2)
            cv2.putText(preview, k, (rx, max(ry - 6, 0)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        cv2.imshow("CALIBRATE_ROIS", preview)
        cv2.waitKey(1)

    cv2.destroyAllWindows()

    out_obj = {"__meta__": meta, "rois": rois}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, indent=2)

    print(f"\nWrote: {args.out}")
    print("Next: run tools/calibrate_clicks.py")


if __name__ == "__main__":
    main()
