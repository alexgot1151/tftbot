from rapidfuzz import process, fuzz

# Placeholder list for now; replace with the current TFT champion pool.
VALID_CHAMPS = ["Kai'Sa", "Cho'Gath", "Jinx"]

def normalize_champ_name(raw):
    # Fuzzy-match OCR output to the closest known champion name.
    if not raw:
        return None
    match = process.extractOne(raw, VALID_CHAMPS, scorer=fuzz.WRatio)
    if match and match[1] >= 80:
        return match[0]
    return raw
