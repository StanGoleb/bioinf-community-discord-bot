"""Quiz logic without Discord: picking a fragment, hints, checking the guess, points."""

import random
import re
from difflib import SequenceMatcher

MAX_LINES = 10
_EXTRA = re.compile(r"[(\[].*?[)\]]|\b(?:feat|ft|prod)\b.*", re.IGNORECASE)
_LETTERS = str.maketrans("ąćęłńóśźż", "acelnoszz")


def normalize(text):
    return " ".join(re.findall(r"\w+", str(text).lower().translate(_LETTERS)))


def title_of(song):
    """Song title without the featuring/producer part."""
    return _EXTRA.sub("", song).strip() or song


def is_correct(guess, song):
    guess = normalize(guess)
    if not guess:
        return False
    for answer in {normalize(song), normalize(title_of(song))}:
        # short titles ("IRL", "FOMO") have to match exactly
        if guess == answer or (len(answer) > 5 and SequenceMatcher(None, guess, answer).ratio() >= 0.8):
            return True
    return False


class Round:
    """One question: a window of consecutive lines that grows by one line per hint."""

    def __init__(self, songs, count=1, rng=random):
        count = max(1, min(count, MAX_LINES))
        windows = {}
        for song, lines in songs.items():
            title = normalize(title_of(song))
            starts = [i for i in range(len(lines) - count + 1)
                      if not any(title in normalize(line) for line in lines[i:i + count])]
            if starts:
                windows[song] = starts
        self.song = rng.choice(sorted(windows))
        self.all_lines = [str(line) for line in songs[self.song]]
        self.start = rng.choice(windows[self.song])
        self.end = self.start + count
        self.hints = 0

    @property
    def lines(self):
        return self.all_lines[self.start:self.end]

    @property
    def can_hint(self):
        return self.end - self.start < min(MAX_LINES * 2, len(self.all_lines))

    def hint(self):
        """Adds the next line, or the one before once the song has ended."""
        if not self.can_hint:
            return False
        if self.end < len(self.all_lines):
            self.end += 1
        else:
            self.start -= 1
        self.hints += 1
        return True

    @property
    def points(self):
        return max(1, 6 - len(self.lines))
