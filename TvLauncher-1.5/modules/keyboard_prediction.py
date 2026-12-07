"""Local English word completions and next-word suggestions."""

from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from heapq import nlargest
import re


WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
DOMAIN_WORDS = (
    "captions", "Channelroom", "Continue Watching", "controller", "deadzone", "episode",
    "favorites", "fullscreen", "keyboard", "library", "numpad", "playback", "screensaver",
    "season", "streaming", "subtitles", "watchlist", "weather", "website",
)


class EnglishPrediction:
    def __init__(self, folder):
        with (folder / "frequency_dictionary_en_82_765.txt").open(encoding="utf-8") as source:
            self.frequency = dict((word, int(count)) for word, count in map(str.split, source) if WORD.fullmatch(word))
        self.words = sorted(self.frequency)
        followers = defaultdict(list)
        with (folder / "frequency_bigramdictionary_en_243_342.txt").open(encoding="utf-8") as source:
            for first, second, count in map(str.split, source):
                if second in self.frequency:
                    followers[first].append((int(count), second))
        self.followers = {first: nlargest(32, choices) for first, choices in followers.items()}

    @lru_cache(maxsize=256)
    def complete(self, token, previous):
        context = {word: count for count, word in self.followers.get(previous, ())}
        if not token:
            return tuple(context)[:6]
        start = bisect_left(self.words, token)
        end = bisect_left(self.words, token + "\uffff")
        choices = [word for word in self.words[start:end] if word != token]
        return tuple(nlargest(6, choices, key=lambda word: (context.get(word, 0), self.frequency[word])))


@lru_cache(maxsize=1)
def lookup(folder):
    # Opening the keyboard and showing app titles can proceed while the model loads.
    with_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="keyboard-dictionary")
    task = with_executor.submit(EnglishPrediction, folder)
    with_executor.shutdown(wait=False)
    return task


def suggestions(prefix, titles, model, limit=3):
    """Return pairs of visible labels and text to insert at the caret."""
    if not prefix or not prefix.strip() or "@" in prefix.rsplit(maxsplit=1)[-1]:
        return []
    match = re.search(r"[A-Za-z']+$", prefix)
    token = match[0] if match else ""
    if token:
        preceding = prefix[:match.start()]
    elif prefix[-1].isspace():
        preceding = prefix
    else:
        return []
    previous = re.search(r"([A-Za-z']+)\s+$", preceding)
    catalog = []
    for typed in dict.fromkeys((prefix.lstrip(), token)):
        if typed:
            catalog.extend((title, title[len(typed):]) for title in (*titles, *DOMAIN_WORDS)
                           if len(title) > len(typed) and title.casefold().startswith(typed.casefold()))
    general = []
    if model:
        for word in model.complete(token.casefold(), previous[1].casefold() if previous else ""):
            if len(token) == 1 and token.isupper():
                word = word.capitalize()
            general.append((word, word[len(token):]))
    ranking = [*catalog[:1], *general[:2], *catalog[1:], *general[2:]]
    unique = {}
    for word, suffix in ranking:
        unique.setdefault(word.casefold(), (word, suffix))
    return list(unique.values())[:limit]
