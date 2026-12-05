import json, sys

def check(conv):
    errors = []
    events = {e["event_id"]: e for e in conv["events"]}
    for q in conv["queries"]:
        gold = q["gold_event_ids"]
        if len(gold) != 2:
            errors.append(f"{q['query_id']}: gold size {len(gold)}")
        for g in gold:
            for s in events[g]["segments"]:
                if s["topic"] == q["topic"] and s["status"] == "superseded":
                    errors.append(f"{q['query_id']}: gold {g} is superseded")
        overlap = set(gold) & set(q["superseded_event_ids"])
        if overlap:
            errors.append(f"{q['query_id']}: gold/superseded overlap {overlap}")
    for e in conv["events"]:
        for s in e["segments"]:
            t = s.get("target_event_id")
            if t is not None and int(t[2:]) >= e["turn_index"]:
                errors.append(f"{e['event_id']}: target {t} is not in the past")
    return errors

bad = 0
n = 0
for line in open(sys.argv[1], encoding="utf-8"):
    conv = json.loads(line)
    n += 1
    errs = check(conv)
    if errs:
        bad += 1
        print(conv["conversation_id"], errs)
print(f"{n} conversations, {bad} with errors")