"""Ch7 governance layer. Owner: open, claim it on GitHub.
Every model call goes through redact() first. The $1,000 license rule lives here."""
import re

LICENSE_LIMIT = 1000  # A.R.S. 32-1121: labor plus materials

def redact(text: str) -> str:
    text = re.sub(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b", "[PHONE]", text)
    text = re.sub(r"\S+@\S+\.\S+", "[EMAIL]", text)
    text = re.sub(r"\b\d{2,5}\s+\w+\s+(St|Ave|Rd|Dr|Blvd|Ln|Way)\b", "[ADDRESS]", text, flags=re.I)
    return text

def license_check(price: float, licensed_roc: bool) -> tuple[bool, str]:
    if price >= LICENSE_LIMIT and not licensed_roc:
        return False, f"Blocked: ${price:,.0f} is at or over ${LICENSE_LIMIT:,} and this pro has no ROC license."
    return True, "Passes the Arizona license rule."
