#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


def reachable_event_ids(plan, start_ids, topic):
    events = {ev["event_id"]: ev for ev in plan["events"]}
    reached = set()
    pending = list(start_ids)
    while pending:
        event_id = pending.pop()
        if not event_id or event_id in reached:
            continue
        reached.add(event_id)
        event = events.get(event_id)
        if not event:
            continue
        for seg in event["segments"]:
            if seg["topic"] == topic:
                if seg.get("target_event_id"):
                    pending.append(seg["target_event_id"])
                if seg.get("superseded_by"):
                    pending.append(seg["superseded_by"])
    return reached


def check_plan(plan):
    errors = []
    events = {ev["event_id"]: ev for ev in plan["events"]}

    for query in plan["queries"]:
        topic = query["topic"]
        value_ids = set(query["value_event_ids"])
        # Gold is the contract between final value and constraint. Derive value side
        # separately from the segment chain below, but never trust label-only text.

        for event_id in query["superseded_event_ids"]:
            event = events.get(event_id)
            if event is None:
                errors.append(f"{plan['conversation_id']} {query['query_id']}: missing superseded event {event_id}")
                continue

            matching = [s for s in event["segments"]
                        if s["topic"] == topic and s["status"] == "superseded"]
            if not matching:
                errors.append(f"{plan['conversation_id']} {query['query_id']}: {event_id} is not superseded for {topic}")

            for seg in matching:
                chain = reachable_event_ids(plan, [seg.get("target_event_id")], topic)
                if seg.get("superseded_by"):
                    chain.update(reachable_event_ids(plan, [seg["superseded_by"]], topic))
                if not chain.intersection(value_ids):
                    errors.append(
                        f"{plan['conversation_id']} {query['query_id']}: {event_id} chain does not reach value gold {sorted(value_ids)}"
                    )

    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plans", nargs="?", type=Path, default=Path("training/data_gen/plans.jsonl"))
    args = parser.parse_args()

    errors = []
    count = 0
    with args.plans.open("r", encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            count += 1
            errors.extend(check_plan(json.loads(line)))

    if errors:
        print("\n".join(errors[:100]))
        if len(errors) > 100:
            print(f"... and {len(errors) - 100} more")
        raise SystemExit(f"FAIL: {len(errors)} supersession-chain errors across {count} plans")
    print(f"PASS: supersession chains valid across {count} plans")


if __name__ == "__main__":
    main()
