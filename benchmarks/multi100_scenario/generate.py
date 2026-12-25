"""Generate the six handbook documents with 100 planted cross-document facts.

Same documents, vocabulary and filler style as ``benchmarks.multi_scenario``, but
with 100 planted "Heading: assertion" facts, each in exactly two documents and
spread evenly over the 15 document pairs. Run with
``python -m benchmarks.multi100_scenario.generate [--out DIR]``.
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
from pathlib import Path

from benchmarks.multi_scenario.generate import DOCS, SECTIONS, _sentence

SEED = 4560
C, K, S, V, A = "CONTRADICTION", "CONSISTENT", "SCOPE_DIFFERENCE", "VERSION_DIFFERENCE", "AMBIGUOUS"
LABELS = [C] * 40 + [K] * 25 + [S] * 15 + [V] * 12 + [A] * 8

THINGS = ["pool", "sauna", "gym", "dance studio", "library", "kitchen", "cafe", "car park",
          "garden", "climbing wall", "music room", "sports hall", "tennis court", "spa",
          "locker room", "creche", "art room", "meeting room", "bike store", "roof terrace",
          "squash court", "games room", "reading room", "workshop", "laundry"]
ATTRS = ["capacity", "booking fee", "inspection interval", "opening time"]
VAGUE = [("may feel crowded at busy times", "Crowding", "moderate"),
         ("may feel cold in the morning", "The temperature", "cool"),
         ("may be noisy during events", "Noise", "noticeable"),
         ("may feel dim in the evening", "The lighting", "soft")]


def _value(attr: str, thing: str, n: int, alt: bool = False) -> str:
    if attr == "capacity":
        return f"the {thing} has room for {n} people" if alt else f"the {thing} holds {n} people"
    if attr == "booking fee":
        return f"booking the {thing} costs ${n}" if alt else f"booking the {thing} costs {n} dollars"
    if attr == "inspection interval":
        return f"inspections of the {thing} happen every {n} days" if alt else f"the {thing} is inspected every {n} days"
    if alt:
        hour = n - 12 if n > 12 else n
        return f"the {thing} opens at {hour} {'pm' if n >= 12 else 'am'}"
    return f"the {thing} opens at {n:02d}:00"


def _numbers(attr: str, rng: random.Random) -> tuple[int, int]:
    low, high, step = {"capacity": (10, 80, 5), "booking fee": (4, 40, 2),
                       "inspection interval": (7, 60, 7), "opening time": (6, 20, 1)}[attr]
    a = rng.randrange(low, high, step)
    b = a + step * rng.randint(1, 3)
    return a, b


def _cap(text: str) -> str:
    return text[0].upper() + text[1:]


def facts(rng: random.Random) -> list[tuple[str, str, str, str]]:
    labels = LABELS[:]
    rng.shuffle(labels)
    out = []
    for i, (thing, attr) in enumerate(itertools.product(THINGS, ATTRS)):
        label = labels[i]
        a, b = _numbers(attr, rng)
        if label == A:
            phrase, noun, level = VAGUE[i % len(VAGUE)]
            topic = f"{_cap(thing)} {noun.split()[-1].lower()}"
            left = f"The {thing} {phrase}."
            right = f"{noun} in the {thing} is described as {level}, though the extent is unclear."
        else:
            topic = f"{_cap(thing)} {attr}"
            if label == C:
                left, right = _cap(_value(attr, thing, a)) + ".", _cap(_value(attr, thing, b)) + "."
            elif label == K:
                left, right = _cap(_value(attr, thing, a)) + ".", _cap(_value(attr, thing, a, alt=True)) + "."
            elif label == S:
                left = f"Scope weekdays: {_value(attr, thing, a)}."
                right = f"Scope weekends: {_value(attr, thing, b)}."
            else:
                left = f"Version 1.0: {_value(attr, thing, a)}."
                right = f"Version 2.0: {_value(attr, thing, b)}."
        out.append((topic, left, right, label))
    return out


def generate(out: Path) -> None:
    rng = random.Random(SEED)
    out.mkdir(parents=True, exist_ok=True)
    names = list(DOCS)
    pairs = list(itertools.combinations(names, 2))
    placements: dict[str, dict[int, list[str]]] = {name: {} for name in names}
    positions: dict[str, dict[str, int]] = {}
    truth = []
    for i, (topic, left_text, right_text, label) in enumerate(facts(rng)):
        left, right = pairs[i % len(pairs)]
        if rng.random() < 0.5:
            left, right = right, left
        for doc, text in ((left, left_text), (right, right_text)):
            counts = {s: len(placements[doc].get(s, [])) for s in range(2, SECTIONS)}
            fewest = min(counts.values())
            section = rng.choice([s for s, c in counts.items() if c == fewest])
            placements[doc].setdefault(section, []).append(f"{topic}: {text}")
            positions.setdefault(topic, {})[doc] = section
        truth.append({"left": left, "right": right, "topic": topic, "label": label})
    for name, vocab in DOCS.items():
        lines = [vocab["title"], ""]
        for section in range(1, SECTIONS + 1):
            lines.append(f"Section {section:02d}")
            for _ in range(4):
                lines.append(" ".join(_sentence(rng, vocab) for _ in range(rng.randint(4, 6))))
            lines.extend(placements[name].get(section, []))
            lines.append("")
        (out / name).write_text("\n".join(lines), encoding="utf-8")
    (out / "truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    (out / "positions.json").write_text(json.dumps(positions, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("datasets/multi100"))
    generate(parser.parse_args().out)


if __name__ == "__main__":
    main()
