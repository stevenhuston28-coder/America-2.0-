"""Gentle nudges toward honesty and grace.

Before a post is sent, we look for a few signs that it may land as an attack
(name-calling, shouting in capitals, assuming the worst about people). If we
find any, we don't block it. We show the writer what we noticed and let them
edit or send it anyway. A human moderator still reads everything.
"""
import re

HEATED_WORDS = [
    "idiot", "idiots", "stupid", "moron", "morons", "liar", "liars", "lying", "corrupt",
    "clown", "clowns", "pathetic", "disgusting", "scum", "trash", "evil", "crook", "crooks",
    "shut up", "brainwashed", "sheep", "dumb",
]
ABSOLUTES = re.compile(r"\b(you people|those people|all of them|these people|they always|they never)\b", re.I)
WORD_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in HEATED_WORDS) + r")\b", re.I)


def check(text):
    """Return a list of plain-language notes. Empty means nothing stood out."""
    notes = []
    words = WORD_RE.findall(text or "")
    if words:
        uniq = sorted({w.lower() for w in words})
        notes.append("It uses words that can feel like a personal attack ("
                     + ", ".join(f"“{w}”" for w in uniq)
                     + "). Could you describe the decision or the problem instead?")
    caps = re.findall(r"\b[A-Z]{4,}\b", text or "")
    if len(caps) >= 3:
        notes.append("Several words are in capital letters, which reads as shouting.")
    if ABSOLUTES.search(text or ""):
        notes.append("It talks about a whole group of people as if they all think alike. "
                     "Most neighbors are more complicated than that.")
    return notes
