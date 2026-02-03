import json
import re
import os
from pathlib import Path
from typing import Dict, List, Optional

import cv2
import pytesseract

# Optional: RapidFuzz.
try:
    from rapidfuzz import process as _rf_process
    from rapidfuzz import fuzz as _rf_fuzz
except Exception:  # pragma: no cover
    _rf_process = None
    _rf_fuzz = None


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


def _norm_key(s: str) -> str:
    # Normalize strings for matching (OCR noise tolerant).
    s = (s or "").lower()
    s = s.replace("’", "'").replace("`", "'")
    s = re.sub(r"[^a-z0-9' ]+", " ", s)  # drop punctuation except apostrophes
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _default_en_gb_path() -> Optional[str]:
    """
    Try to locate en_gb.json automatically:
    1) TFT_EN_GB_JSON env var
    2) ./en_gb.json (cwd)
    3) project root (one level above package): <repo>/en_gb.json
    """
    env = os.environ.get("TFT_EN_GB_JSON", "").strip()
    if env and Path(env).exists():
        return env

    cwd_candidate = Path.cwd() / "en_gb.json"
    if cwd_candidate.exists():
        return str(cwd_candidate)

    pkg_root = Path(__file__).resolve().parents[1]
    repo_candidate = pkg_root / "en_gb.json"
    if repo_candidate.exists():
        return str(repo_candidate)

    return None


def _load_set_champions(en_gb_path: str, set_id: str = "16") -> List[Dict]:
    """
    Load champions for a given set from CommunityDragon-style en_gb.json.

    Returns a list of dicts:
      { "name": <display>, "apiName": <stable id>, "cost": <int>, "key": <normalized> }

    Notes:
    - The 'sets' object contains set-specific pools. For Set 16 it's sets["16"]["champions"].
    - We keep only champions whose apiName starts with "TFT16" (Set 16 content),
      and that have a non-empty display name.
    """
    p = Path(en_gb_path)
    if not p.exists():
        return []

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []

    sets = data.get("sets", {})
    set_obj = sets.get(str(set_id), {})
    champs = set_obj.get("champions", []) or []

    out = []
    for c in champs:
        name = c.get("name")
        api = c.get("apiName")
        cost = c.get("cost")
        if not name or not api:
            continue

        # Filter to Set 16 champion identifiers (avoids legacy props / other sets).
        if str(api).startswith("TFT16"):
            out.append(
                {
                    "name": name,
                    "apiName": api,
                    "cost": cost,
                    "key": _norm_key(name),
                }
            )

    # De-duplicate by apiName (some data dumps can contain repeats).
    seen = set()
    dedup = []
    for c in out:
        if c["apiName"] in seen:
            continue
        seen.add(c["apiName"])
        dedup.append(c)
    return dedup


class _ChampNormalizer:
    def __init__(self, champs: List[Dict], min_score: int = 82):
        self.champs = champs
        self.min_score = int(min_score)
        self._keys = [c["key"] for c in champs]

    def normalize(self, raw: Optional[str]) -> Optional[Dict]:
        """
        Return best match:
          { "raw": raw, "name": <display>, "apiName": <id>, "score": <0-100> }
        If no good match is found, returns {raw, name: raw, apiName: None, score: 0}.
        """
        if not raw:
            return None

        raw_clean = raw.replace("’", "'").replace("`", "'").strip()
        raw_key = _norm_key(raw_clean)

        # RapidFuzz path (preferred)
        if _rf_process and _rf_fuzz:
            match = _rf_process.extractOne(
                raw_key, self._keys, scorer=_rf_fuzz.WRatio
            )
            if match:
                score = match[1]
                idx = match[2]
                if score >= self.min_score:
                    c = self.champs[idx]
                    return {
                        "raw": raw_clean,
                        "name": c["name"],
                        "apiName": c["apiName"],
                        "score": int(score),
                    }

        # Fallback: stdlib difflib
        import difflib

        close = difflib.get_close_matches(raw_key, self._keys, n=1, cutoff=0.8)
        if close:
            best_key = close[0]
            idx = self._keys.index(best_key)
            c = self.champs[idx]
            return {"raw": raw_clean, "name": c["name"], "apiName": c["apiName"], "score": 100}

        return {"raw": raw_clean, "name": raw_clean, "apiName": None, "score": 0}


class Vision:
    def __init__(
        self,
        rois_path: str = "config/rois.json",
        en_gb_path: Optional[str] = None,
        set_id: str = "16",
        name_min_score: int = 82,
    ):
        # Load ROI definitions once so reads are fast.
        with open(rois_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.rois = data["rois"]

        # Optional: load Set champions for OCR normalization.
        if en_gb_path is None:
            en_gb_path = _default_en_gb_path()

        self._champ_normalizer: Optional[_ChampNormalizer] = None
        if en_gb_path:
            champs = _load_set_champions(en_gb_path, set_id=set_id)
            if champs:
                self._champ_normalizer = _ChampNormalizer(champs, min_score=name_min_score)

    def read_state(self, frame_bgr):
        # Slice each ROI and choose the right OCR method based on its key.
        state = {}
        for key, (x, y, w, h) in self.rois.items():
            x, y, w, h = int(x), int(y), int(w), int(h)
            roi = frame_bgr[y:y + h, x:x + w]

            if key.startswith("shop_name_"):
                raw = ocr_text(roi)
                state[key] = raw

                # Add normalized fields without breaking existing code paths.
                if self._champ_normalizer and raw:
                    norm = self._champ_normalizer.normalize(raw)
                    if norm:
                        state[f"{key}_norm"] = norm.get("name")
                        state[f"{key}_api"] = norm.get("apiName")
                        state[f"{key}_score"] = norm.get("score")

            elif key.endswith("_chance"):
                state[key] = ocr_percent(roi)
            else:
                state[key] = ocr_digits(roi)

        return state
