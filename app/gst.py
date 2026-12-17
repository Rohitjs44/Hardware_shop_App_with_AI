import re

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def clean_gstin(v: str) -> str:
    """GST number optional hai. Diya ho to 15 character ka sahi format hona chahiye. Hamesha capital mein."""
    v = (v or "").strip().upper()
    if v and not GSTIN_RE.match(v):
        raise ValueError("GST number galat format mein hai (15 character, jaise 27AAPFU0939F1ZV)")
    return v