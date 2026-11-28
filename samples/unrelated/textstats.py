"""A small text-statistics tool that shares no code with the other samples."""
import re
from collections import Counter

WORD = re.compile(r"[a-z']+")


def tokenize(text):
    words = WORD.findall(text.lower())
    return [word.strip("'") for word in words if word.strip("'")]


def top_words(text, limit=10, stopwords=frozenset()):
    counts = Counter(word for word in tokenize(text) if word not in stopwords)
    return counts.most_common(limit)


def sentence_lengths(text):
    sentences = [part.strip() for part in re.split(r"[.!?]+", text)]
    return [len(tokenize(sentence)) for sentence in sentences if sentence]


def readability(text):
    lengths = sentence_lengths(text)
    if not lengths:
        return 0.0
    words = tokenize(text)
    average_sentence = sum(lengths) / len(lengths)
    average_word = sum(map(len, words)) / max(len(words), 1)
    return round(4.71 * average_word + 0.5 * average_sentence - 21.43, 2)


def longest_common_prefix(words):
    if not words:
        return ""
    first, last = min(words), max(words)
    index = 0
    while index < min(len(first), len(last)) and first[index] == last[index]:
        index += 1
    return first[:index]
