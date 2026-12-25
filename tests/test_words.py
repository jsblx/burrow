import ast
import inspect
import re
from pathlib import Path

import pytest

from burrow import words

BANNED = ("IP", "SSH", "token", "exit node", "tunnel", "daemon", "tailscale",
          "nordvpn", "meshnet", "DNS", "NAT")
# The words of a two-word term may be split by spaces, a line break or a hyphen.
BANNED_RE = re.compile(
    r"\b(?:%s)\b" % "|".join(w.replace(" ", r"[\s-]+") for w in BANNED),
    re.IGNORECASE)
SHAPE = re.compile(r"Didn't work: [^\s.][^\n]*?[^\s.]\. [^\s.][^\n]*[^\s.]\.")
SOUNDS_FAILED = re.compile(
    r"didn.t|\bfail|\bcould not\b|\bcannot\b|\bcan't\b|\berror\b",
    re.IGNORECASE)


def banned_in(source):
    """Banned words in any string written in the source, docstrings included."""
    return [found
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            for found in BANNED_RE.findall(node.value)]


def messages():
    """Every public sentence by name; functions are called with stand-ins."""
    found = {}
    for name, value in vars(words).items():
        if name.startswith("_"):
            continue
        if inspect.isfunction(value):
            needed = [p for p in inspect.signature(value).parameters.values()
                      if p.default is p.empty]
            value = value(*["1"] * len(needed))
        assert isinstance(value, str), f"{name} is not a sentence"
        found[name] = value
    return found


def is_failure_name(name):
    return name.lower().startswith("failed_")


def test_words_file_has_no_banned_words():
    assert banned_in(Path(words.__file__).read_text(encoding="utf-8")) == []


def test_built_sentences_have_no_banned_words():
    # Catches a word assembled from pieces, which the source scan cannot see.
    bad = {n: t for n, t in messages().items() if BANNED_RE.search(t)}
    assert bad == {}


@pytest.mark.parametrize("word", BANNED)
def test_each_banned_word_is_caught_in_any_case(word):
    for text in (word.upper(), word.lower(), f"Check the {word}."):
        assert banned_in(f"X = {text!r}")


@pytest.mark.parametrize("source", [
    'def f(x):\n    return f"{x} lost the tunnel"',
    '"""About the daemon."""',
    'X = "Pick an Exit\\nNode"',
    'X = "Pick an exit-node"',
    'X = "Your IP-address"',
])
def test_banned_word_is_caught_wherever_it_is_written(source):
    assert banned_in(source)


@pytest.mark.parametrize("text", [
    "Zip the bag", "A natural choice", "Tokens", "Leave by the exit",
    "Home internet",
])
def test_only_whole_words_are_banned(text):
    assert banned_in(f"X = {text!r}") == []


def test_every_failure_message_has_the_shape():
    failures = {n: t for n, t in messages().items() if is_failure_name(n)}
    assert failures
    bad = {n: t for n, t in failures.items() if not SHAPE.fullmatch(t)}
    assert bad == {}


def test_failure_messages_are_named_as_failures():
    hidden = {n: t for n, t in messages().items()
              if SOUNDS_FAILED.search(t) and not is_failure_name(n)}
    assert hidden == {}


@pytest.mark.parametrize("text", [
    "Didn't work: the card is full.",
    "Didn't work: the card is full. Try another",
    "Didn't work: . Try another card.",
    "Didn't work: the card is full. .",
    "Failed: the card is full. Try another card.",
    "Didn't work: the card is full.\nTry another card.",
])
def test_shape_check_rejects_wrong_messages(text):
    assert not SHAPE.fullmatch(text)


def test_shape_check_accepts_a_right_message():
    assert SHAPE.fullmatch("Didn't work: the card is full. Try another card.")
