import json
import re
import os
from pathlib import Path

import cv2
import pytesseract


def _configure_tesseract():
    """
    Configure pytesseract to find the installed Tesseract engine on Windows.
    You must install the official Tesseract (tesseract.exe) AND pytesseract.
    """
    # Use an explicit env var first so users can point to a custom install path.
    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).exists():
        pytesseract.pytesseract.tesseract_cmd = env_cmd
        return

    # Common Windows install locations for Tesseract.
    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        str(Path.home() / r"AppData\Local\Programs\Tesseract-OCR\tesseract.exe"),
    ]
    for c in candidates:
        if Path(c).exists():
            pytesseract.pytesseract.tesseract_cmd = c
            return
    # If nothing matches, fall back to whatever is on PATH.


_configure_tesseract()


def _prep_digits(img_bgr):
    # Clean, high-contrast digits work best for OCR.
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return bw


def ocr_digits(img_bgr):
    # Restrict to digits only to reduce misreads.
    bw = _prep_digits(img_bgr)
    config = "--psm 7 -c tessedit_char_whitelist=0123456789"
    text = pytesseract.image_to_string(bw, config=config).strip()
    return int(text) if text.isdigit() else None


def _prep_text(img_bgr):
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    # Upscale helps small UI fonts come through more clearly.
    gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    # Adaptive threshold is usually friendlier to TFT's soft gradients.
    bw = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 7
    )
    return bw


def ocr_text(img_bgr):
    """
    OCR for champion names. We do NOT whitelist here to avoid the '-' argument bug.
    We'll clean the result using regex.
    """
    bw = _prep_text(img_bgr)

    # preserve_interword_spaces helps keep names like "Miss Fortune".
    config = "--psm 7 -l eng -c preserve_interword_spaces=1"
    text = pytesseract.image_to_string(bw, config=config).strip()

    # Keep letters, spaces, apostrophes, and hyphens only.
    text = re.sub(r"[^A-Za-z'\- ]+", "", text).strip()
    text = re.sub(r"\s{2,}", " ", text)

    return text if text else None


def ocr_percent(img_bgr):
    """
    Reads something like '25%' or '25' and returns int 25 if possible.
    """
    bw = _prep_text(img_bgr)
    config = "--psm 7 -c tessedit_char_whitelist=0123456789%"
    raw = pytesseract.image_to_string(bw, config=config).strip()

    # Pull the first number we can find.
    m = re.search(r"(\d{1,3})", raw)
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


class Vision:
    def __init__(self, rois_path="config/rois.json"):
        # Load ROI definitions once so reads are fast.
        with open(rois_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.rois = data["rois"]

    def read_state(self, frame_bgr):
        # Slice each ROI and choose the right OCR method based on its key.
        state = {}
        for key, (x, y, w, h) in self.rois.items():
            x, y, w, h = int(x), int(y), int(w), int(h)
            roi = frame_bgr[y:y + h, x:x + w]

            if key.startswith("shop_name_"):
                state[key] = ocr_text(roi)
            elif key.endswith("_chance"):
                state[key] = ocr_percent(roi)
            else:
                state[key] = ocr_digits(roi)

        return state
