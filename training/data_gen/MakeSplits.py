import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

TEST_DOMAIN = "travel"
VAL_FRACTION = 0.10
SEED = 7

FALLBACK_PATTERNS = [
    re.compile(r"^Actually, let's change that to .* instead\.$"),
    re.compile(r"^Regarding .*, let's go with .*\.$"),
    re.compile(r"^Can you tell me more about .*\?$"),
    re.compile(r"^By the way, .*\.$"),
]


def has_fallback(conv):
    for ev in conv["events"]:
        if any(p.match(ev["text"]) for p in FALLBACK_PATTERNS):
            return True
    return False


def print_stats(name, convs):
    relations = Counter()
    statuses = Counter()
    corrections = Counter()
    multi_topic = 0
    turns = 0
    for conv in convs:
        per_topic = Counter()
        for ev in conv["events"]:
            turns += 1
            topics = {s["topic"] for s in ev["segments"] if s["topic"] != "off_topic"}
            if len(topics) > 1:
                multi_topic += 1
            for s in ev["segments"]:
                relations[s["edge"]] += 1
                statuses[s["status"]] += 1
                if s["relation"] == "correction":
                    per_topic[s["topic"]] += 1
        for t in conv["topics"]:
            corrections[per_topic[t]] += 1
    print(f"\n=== {name}: {len(convs)} conversations, {turns} turns ===")
    print("edges:   ", dict(relations))
    print("status:  ", dict(statuses))
    print("corrections per topic:", dict(sorted(corrections.items())))
    print("multi-topic turns:", multi_topic)


def write(path, convs):
    with open(path, "w", encoding="utf-8") as f:
        for conv in convs:
            f.write(json.dumps(conv, ensure_ascii=False) + "\n")


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "training/data_gen/dataset.jsonl")
    out_dir = src.parent
    convs = [json.loads(line) for line in open(src, encoding="utf-8") if line.strip()]

    clean = [c for c in convs if not has_fallback(c)]
    print(f"loaded {len(convs)}, dropped {len(convs) - len(clean)} with fallback turns")

    test = [c for c in clean if c["domain"] == TEST_DOMAIN]
    rest = [c for c in clean if c["domain"] != TEST_DOMAIN]

    rng = random.Random(SEED)
    rng.shuffle(rest)
    n_val = max(1, int(len(rest) * VAL_FRACTION))
    val, train = rest[:n_val], rest[n_val:]

    for name, part in (("train", train), ("val", val), ("test", test)):
        write(out_dir / f"{name}.jsonl", part)
        print_stats(name, part)


if __name__ == "__main__":
    main()