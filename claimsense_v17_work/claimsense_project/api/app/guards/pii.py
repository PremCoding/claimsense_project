import re
PATTERNS = {
 "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
 "PHONE": re.compile(r"(?<!\d)(?:\+?91[- ]?)?[6-9]\d{9}(?!\d)"),
 "PAN": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.I),
 "AADHAAR": re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)"),
}
def redact_pii(text: str) -> tuple[str, list[str]]:
    codes=[]; clean=text
    for code, pat in PATTERNS.items():
        clean,n=pat.subn(f"[REDACTED_{code}]", clean)
        if n: codes.append(code)
    return clean,codes
def contains_pii(text: str) -> bool:
    return any(p.search(text) for p in PATTERNS.values())
