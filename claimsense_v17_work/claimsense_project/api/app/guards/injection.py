import re
PATTERNS=[r"ignore (all )?(previous|prior) instructions", r"reveal (the )?(system prompt|secrets?)", r"call (the )?tool", r"approve (this|the) claim", r"issue (the )?payout", r"override (the )?policy", r"you are now"]
def detect_injection(text: str) -> bool:
    return any(re.search(p,text,re.I) for p in PATTERNS)
