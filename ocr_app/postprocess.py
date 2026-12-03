"""Optional review-only dictionary suggestions. Never applies automatic corrections."""
import unicodedata
from rapidfuzz.distance import Levenshtein


def suggest(words, dictionary, threshold=60, max_distance=1):
    dictionary = {unicodedata.normalize('NFC', word) for word in dictionary}
    changes = []
    for index, word in enumerate(words):
        text = word.text
        # Conservative exclusions, not a complete named entity detector.
        if text in dictionary or not text.isalpha() or not text.islower() or word.confidence is None or word.confidence >= threshold:
            continue
        candidates = sorted(candidate for candidate in dictionary if candidate.islower() and Levenshtein.distance(text, candidate) <= max_distance)
        if candidates:
            changes.append({'word_index': index, 'before':text, 'suggestions':candidates[:5], 'reason':'dictionary_edit_distance', 'status':'unconfirmed', 'applied':False})
    return changes
