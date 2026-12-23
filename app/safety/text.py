"""Text clean-up shared by the safety checks."""

import re
import unicodedata


def normalise(text: str) -> str:
    """Lower-case, drop punctuation and emoji, and collapse spaces.

    Combining marks are kept: Hindi and Tamil vowel signs are marks, not decoration.
    """
    cleaned = []
    for char in unicodedata.normalize("NFKC", text).casefold():
        category = unicodedata.category(char)
        if category == "Cf" or char in "'’":  # invisible joiners; "don't" becomes "dont"
            continue
        if category == "Nd":  # Hindi and Tamil digits become 0-9
            char = str(unicodedata.digit(char))
        cleaned.append(char if category[0] in "LMN" else " ")
    return " ".join("".join(cleaned).split())


def compile_normalised(pattern: str) -> re.Pattern[str]:
    """Compile a pattern to match normalised text.

    Letters such as Hindi "z" have two encodings that look identical; use the same one as the text.
    """
    return re.compile(unicodedata.normalize("NFKC", pattern))
