import json
import os
import socket
import time
from pathlib import Path

import cv2

from tftbot.capture import ScreenCapture
from tftbot.vision import Vision


WINDOW_NAME = "TFT OCR LIVE"
LOCK_HOST = "127.0.0.1"
LOCK_PORT = 45454  # Change if you want, just keep it consistent.


def acquire_single_instance_lock():
    """
    Prevent multiple instances from running.
    If another instance is running, binding this port will fail.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # On Windows, this makes the port exclusive so only one instance can bind.
    if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((LOCK_HOST, LOCK_PORT))
        s.listen(1)
        return s
    except OSError:
        raise SystemExit(
            f"[ERROR] Another instance is already running (lock port {LOCK_PORT} in use).\n"
            f"Close the other window or kill the other python.exe process, then try again."
        )


def load_rois(rois_path: str):
    # Load ROI definitions and optional capture region.
    with open(rois_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data.get("__meta__", {})
    rois = data.get("rois", {})

    capture_region = meta.get("capture_region", None)
    region_tuple = tuple(capture_region) if capture_region else None

    return region_tuple, rois, meta


def draw_rois(frame, rois, state):
    # Draw ROI rectangles and the most recent OCR value for each one.
    for key, (x, y, w, h) in rois.items():
        x, y, w, h = int(x), int(y), int(w), int(h)

        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)

        val = state.get(key, None)
        label = f"{key}: {val}"
        ty = max(0, y - 8)

        cv2.putText(
            frame,
            label,
            (x, ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )


def main():
    lock_socket = acquire_single_instance_lock()

    print(f"[INFO] PID: {os.getpid()}")
    print(f"[INFO] Single-instance lock acquired on {LOCK_HOST}:{LOCK_PORT}")

    rois_path = "config/rois.json"
    out_dir = Path("runs")
    # Ensure output directory exists for optional screenshots.
    out_dir.mkdir(parents=True, exist_ok=True)

    region_tuple, rois, _ = load_rois(rois_path)

    cap = ScreenCapture(region=region_tuple)
    vis = Vision(rois_path)

    print("OCR Live Test")
    print(f"- ROIs loaded: {len(rois)}")
    print(f"- Capture region: {region_tuple}")
    print("Hotkeys: Q/Esc quit | P pause | S save frame | R reload rois.json\n")

    paused = False
    last_state = {}
    last_ocr_t = 0.0
    ocr_interval_sec = 0.35

    # Create a single window so OpenCV reuses it each frame.
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

    try:
        while True:
            # Exit cleanly if the user closes the window.
            if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break

            if not paused:
                frame = cap.grab()
                if frame is None:
                    time.sleep(0.05)
                    continue

                now = time.time()
                # OCR is slower than capture, so update it on a slower cadence.
                if now - last_ocr_t >= ocr_interval_sec:
                    try:
                        last_state = vis.read_state(frame)
                    except Exception as e:
                        last_state = {"__error__": str(e)}
                    last_ocr_t = now

                view = frame.copy()

                if "__error__" in last_state:
                    cv2.putText(
                        view,
                        f"OCR ERROR: {last_state['__error__']}",
                        (20, 45),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0, 0, 255),
                        2,
                        cv2.LINE_AA,
                    )
                else:
                    draw_rois(view, rois, last_state)

                status = "P pause | S save | R reload | Q quit"
                cv2.putText(
                    view,
                    status,
                    (20, 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )

                # Always render into the same window name.
                cv2.imshow(WINDOW_NAME, view)

            key = cv2.waitKey(20) & 0xFF

            if key in (ord("q"), ord("Q"), 27):  # Q or Esc
                break

            if key in (ord("p"), ord("P")):
                paused = not paused
                print(f"[INFO] paused = {paused}")

            if key in (ord("s"), ord("S")):
                frame = cap.grab()
                if frame is not None:
                    ts = int(time.time())
                    out_path = out_dir / f"ocr_debug_{ts}.png"
                    cv2.imwrite(str(out_path), frame)
                    print(f"[INFO] Saved frame: {out_path}")

            if key in (ord("r"), ord("R")):
                try:
                    region_tuple, rois, _ = load_rois(rois_path)
                    cap = ScreenCapture(region=region_tuple)
                    vis = Vision(rois_path)
                    print(f"[INFO] Reloaded rois.json ({len(rois)} ROIs). Region: {region_tuple}")
                except Exception as e:
                    print(f"[ERROR] Failed to reload rois.json: {e}")

    finally:
        cv2.destroyAllWindows()
        try:
            lock_socket.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
