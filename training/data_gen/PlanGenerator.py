import json
import random
import argparse
from pathlib import Path
from typing import Dict, List, Any, Tuple

# Plan relation -> C++ RelationType (edge towards target_event_id)
RELATION_TO_EDGE = {
    "constraint": "NewBranch",
    "decision": "Answers",
    "confirmation": "Answers",
    "summary": "Answers",
    "question": "Continues",
    "elaboration": "Elaborates",
    "comparison": "References",
    "dependency": "DependsOn",
    "correction": "Corrects",
    "None": "None",
}

# Minimum turns between two uses of the same action on the same topic
COOLDOWNS = {"dependency": 10, "comparison": 8, "correction": 4, "multi_segment": 3}

ACTIONS = ["correction", "short_question", "comparison", "dependency", "elaboration_pair", "multi_segment"]
WEIGHTS = [0.20, 0.20, 0.15, 0.15, 0.15, 0.15]

def load_seeds(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def pick_spec(rng: random.Random, specs_dict: Dict[str, List[str]], exclude_cat: str = None) -> Tuple[str, str]:
    """Pick a (category, value) pair, optionally avoiding one category."""
    categories = [c for c in specs_dict if c != exclude_cat] or list(specs_dict)
    cat = rng.choice(categories)
    return cat, rng.choice(specs_dict[cat])


def generate_conversation_plan(conv_id: int, seed: int, seeds_data: Dict[str, Any], target_turns: int = 36) -> Dict[str, Any]:
    rng = random.Random(seed)

    domain_name = rng.choice(list(seeds_data["domains"].keys()))
    domain_entities = seeds_data["domains"][domain_name]["entities"]
    num_topics = rng.randint(2, min(3, len(domain_entities)))
    topics = rng.sample(list(domain_entities.keys()), num_topics)
    user_style = rng.choice(seeds_data["styles"])

    events: List[Dict[str, Any]] = []
    topic_states: Dict[str, Dict[str, Any]] = {
        t: {
            "constraint": None,
            "constraint_event_id": None,
            "category": None,
            "value": None,
            "value_event_ids": [],      # events asserting the current value; [0] is the setter
            "superseded_values": set(),
        }
        for t in topics
    }
    turn_idx = 0
    last_used: Dict[Tuple[str, str], int] = {}
    last_action = None

    # =========================================
    # Helpers
    # =========================================
    def add_turn(speaker: str, style: str, segments_data: List[Dict[str, Any]]) -> str:
        nonlocal turn_idx
        ev_id = f"e_{turn_idx}"
        segments = []
        for s_idx, seg in enumerate(segments_data):
            segments.append({
                "segment_id": f"{ev_id}_s{s_idx}",
                **seg,
                "must_not_include": seg.get("must_not_include", []),
                "status": "active",
                "edge": RELATION_TO_EDGE[seg["relation"]],
            })
        events.append({
            "event_id": ev_id,
            "turn_index": turn_idx,
            "speaker": speaker,
            "style": style,
            "segments": segments,
        })
        turn_idx += 1
        return ev_id

    def supersede(topic: str, event_ids: List[str], by_event_id: str) -> None:
        for ev in events:
            if ev["event_id"] not in event_ids:
                continue
            for seg in ev["segments"]:
                if seg["topic"] == topic:
                    seg["status"] = "superseded"
                    seg["superseded_by"] = by_event_id
                    seg["value_event_ids_at_supersession"] = event_ids.copy()
                    seg["importance"] = "useful"

    def bind_if_value(topic: str, target_id: str, new_ids: List[str]) -> None:
        # A pair belongs to the current value only if it follows a turn that asserts it.
        if target_id in topic_states[topic]["value_event_ids"]:
            topic_states[topic]["value_event_ids"] += new_ids

    def last_event_of(topic: str) -> str:
        for ev in reversed(events):
            if any(s["topic"] == topic for s in ev["segments"]):
                return ev["event_id"]
        return None

    def forbidden(topic: str) -> List[str]:
        return sorted(topic_states[topic]["superseded_values"])

    # =========================================
    # Phase 1: introduce topics (constraint + first decision)
    # =========================================
    for t in topics:
        ent = domain_entities[t]
        state = topic_states[t]
        constraint = rng.choice(ent["constraints"])
        state["constraint"] = constraint
        state["constraint_event_id"] = add_turn("user", user_style, [{
            "topic": t, "relation": "constraint", "importance": "critical",
            "must_include": [t, constraint], "old_value": None, "target_event_id": None,
        }])
        cat, val = pick_spec(rng, ent["specs"])
        state["category"], state["value"] = cat, val
        a_ev = add_turn("assistant", "helpful and concise", [{
            "topic": t, "relation": "decision", "importance": "important",
            "must_include": [val], "old_value": None,
            "target_event_id": state["constraint_event_id"],
        }])
        state["value_event_ids"] = [a_ev]

    off_pool = rng.sample(seeds_data["off_topic"], len(seeds_data["off_topic"]))

    # =========================================
    # Phase 2: user -> assistant pairs
    # =========================================
    while turn_idx < target_turns:
        active_topic = rng.choice(topics)
        def has_fresh_value(t: str) -> bool:
            st = topic_states[t]
            specs = domain_entities[t]["specs"][st["category"]]
            return any(v != st["value"] and v not in st["superseded_values"] for v in specs)

        options = [
            (a, w) for a, w in zip(ACTIONS, WEIGHTS)
            if a != last_action
            and turn_idx - last_used.get((a, active_topic), -999) >= COOLDOWNS.get(a, 0)
            and (a != "comparison" or len(topics) >= 2)
            and (a != "correction" or has_fresh_value(active_topic))
            and (a != "multi_segment" or off_pool)
        ]
        action = rng.choices([a for a, _ in options], weights=[w for _, w in options], k=1)[0]

        if action == "short_question":
            # Stay on the topic of the previous turn so the follow-up is truly contextual
            last_ev = events[-1]
            active_topic = last_ev["segments"][0]["topic"]
            u_ev = add_turn("user", "very short, context-dependent", [{
                "topic": active_topic, "relation": "question", "importance": "useful",
                "must_include": [], "must_not_include": [active_topic],
                "fixed_text_hint": rng.choice(seeds_data["short_contextual_prompts"]),
                "old_value": None, "target_event_id": last_ev["event_id"],
            }])
            a_ev = add_turn("assistant", "helpful and clear", [{
                "topic": active_topic, "relation": "elaboration", "importance": "useful",
                "must_include": [active_topic], "must_not_include": forbidden(active_topic),
                "old_value": None, "target_event_id": u_ev,
            }])
            bind_if_value(active_topic, last_ev["event_id"], [u_ev, a_ev])

        ent = domain_entities[active_topic]
        state = topic_states[active_topic]

        if action == "correction":
            cat, old_val = state["category"], state["value"]
            new_val = rng.choice([v for v in ent["specs"][cat]
                                  if v != old_val and v not in state["superseded_values"]])
            u_ev = add_turn("user", user_style, [{
                "topic": active_topic, "relation": "correction", "importance": "critical",
                "must_include": [active_topic, new_val], "old_value": old_val,
                "target_event_id": state["value_event_ids"][0],
            }])
            supersede(active_topic, state["value_event_ids"], u_ev)
            state["superseded_values"].add(old_val)
            state["value"] = new_val
            a_ev = add_turn("assistant", "helpful and concise", [{
                "topic": active_topic, "relation": "confirmation", "importance": "important",
                "must_include": [new_val], "old_value": None, "target_event_id": u_ev,
            }])
            state["value_event_ids"] = [u_ev, a_ev]

        elif action == "comparison":
            other = rng.choice([t for t in topics if t != active_topic])
            last_ev = last_event_of(active_topic)
            u_ev = add_turn("user", user_style, [
                {"topic": t, "relation": "comparison", "importance": "important",
                 "must_include": [active_topic, other], "must_not_include": forbidden(t),
                 "old_value": None, "target_event_id": last_ev}
                for t in (active_topic, other)
            ])
            add_turn("assistant", "analytical and clear", [
                {"topic": t, "relation": "summary", "importance": "important",
                 "must_include": [topic_states[t]["value"]], "must_not_include": forbidden(t),
                 "old_value": None, "target_event_id": u_ev}
                for t in (active_topic, other)
            ])

        elif action == "dependency":
            u_ev = add_turn("user", user_style, [{
                "topic": active_topic, "relation": "dependency", "importance": "important",
                "must_include": [state["constraint"]], "must_not_include": forbidden(active_topic),
                "old_value": None, "target_event_id": state["constraint_event_id"],
            }])
            a_ev = add_turn("assistant", "helpful and precise", [{
                "topic": active_topic, "relation": "decision", "importance": "important",
                "must_include": [active_topic, state["value"]], "must_not_include": forbidden(active_topic),
                "old_value": None, "target_event_id": u_ev,
            }])
            state["value_event_ids"].append(a_ev)

        elif action == "multi_segment":
            _, fact = pick_spec(rng, ent["specs"], exclude_cat=state["category"])
            tgt = last_event_of(active_topic)
            u_ev = add_turn("user", user_style, [
                {
                    "topic": active_topic, "relation": "elaboration", "importance": "useful",
                    "must_include": [active_topic, fact], "must_not_include": forbidden(active_topic),
                    "old_value": None, "target_event_id": tgt,
                },
                {
                    "topic": "off_topic", "relation": "None", "importance": "trivial",
                    "must_include": [], "topic_hint": off_pool.pop(),
                    "old_value": None, "target_event_id": None,
                },
            ])
            a_ev = add_turn("assistant", "helpful and polite", [{
                "topic": active_topic, "relation": "confirmation", "importance": "useful",
                "must_include": [fact], "must_not_include": forbidden(active_topic),
                "old_value": None, "target_event_id": u_ev,
            }])
            bind_if_value(active_topic, tgt, [u_ev, a_ev])

        elif action == "elaboration_pair":
            _, fact = pick_spec(rng, ent["specs"], exclude_cat=state["category"])
            tgt = last_event_of(active_topic)
            u_ev = add_turn("user", user_style, [{
                "topic": active_topic, "relation": "question", "importance": "useful",
                "must_include": [active_topic], "must_not_include": forbidden(active_topic),
                "old_value": None, "target_event_id": tgt,
            }])
            a_ev = add_turn("assistant", "helpful and precise", [{
                "topic": active_topic, "relation": "elaboration", "importance": "useful",
                "must_include": [fact], "must_not_include": forbidden(active_topic),
                "old_value": None, "target_event_id": u_ev,
            }])
            bind_if_value(active_topic, tgt, [u_ev, a_ev])

        last_action = action
        last_used[(action, active_topic)] = turn_idx

    # =========================================
    # Phase 3: queries with gold computed from the plan
    # =========================================
    queries = []
    for q_idx, t in enumerate(topics):
        st = topic_states[t]
        gold = sorted({st["constraint_event_id"], st["value_event_ids"][0]}, key=lambda e: int(e[2:]))
        superseded = [
            ev["event_id"] for ev in events
            if any(s["topic"] == t and s["status"] == "superseded" for s in ev["segments"])
        ]
        queries.append({
            "query_id": f"q_{q_idx}",
            "topic": t,
            "query_intent": f"Ask about the final constraint and current {st['category']} spec for {t}",
            "expected_facts": [st["constraint"], st["value"]],
            "gold_event_ids": gold,
            "value_event_ids": st["value_event_ids"].copy(),
            "superseded_event_ids": superseded,
        })

    return {
        "conversation_id": f"conv_{conv_id:05d}",
        "seed": seed,
        "domain": domain_name,
        "topics": topics,
        "events": events,
        "queries": queries,
    }


def main():
    parser = argparse.ArgumentParser(description="Generate deterministic conversation plans.")
    parser.add_argument("--seeds", type=Path, default=Path("training/data_gen/seeds.json"))
    parser.add_argument("--output", type=Path, default=Path("training/data_gen/plans.jsonl"))
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--turns", type=int, default=36)
    parser.add_argument("--base-seed", type=int, default=42)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    seeds_data = load_seeds(args.seeds)

    with open(args.output, "w", encoding="utf-8") as out_f:
        for i in range(args.count):
            conv_seed = args.base_seed + i
            plan = generate_conversation_plan(i, conv_seed, seeds_data, target_turns=args.turns)
            out_f.write(json.dumps(plan, ensure_ascii=False) + "\n")

    print(f"Generated {args.count} plans in {args.output}")


if __name__ == "__main__":
    main()