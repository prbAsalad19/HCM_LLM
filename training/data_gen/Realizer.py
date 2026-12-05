import sys
import json
import re
import time
import argparse
import threading
import urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Any, Optional, Tuple, Callable
from wordfreq import zipf_frequency


# --- VALIDATION CONFIGURATION ---
ALLOWED_NON_ASCII = set("°€–—’“”")


def strip_thinking_tags(text: str) -> str:
    """Rimuove eventuali blocchi <think>...</think> emessi da Qwen3.5."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = text.replace("**", "")
    return text.strip().strip('"').strip()


def call_ollama(
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    num_ctx: int = 4096,
    timeout: int = 120
) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "think": False,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_ctx": num_ctx,
            "num_predict": 180
        }
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        raw_content = data.get("message", {}).get("content", "")
        return strip_thinking_tags(raw_content)


def validate_turn_text(
    text: str,
    event: Dict[str, Any],
    previous_texts: List[str],
    vocab: set
) -> Tuple[bool, str]:
    """Deterministic check for verbatim facts, language, length, and duplicates."""
    if not text:
        return False, "empty output"

    text_lower = text.lower()
    if "typo" in text_lower or "style" in text_lower:
        return False, "instruction leakage"

    words = text.split()
    is_short_hint = any(s.get("fixed_text_hint") for s in event["segments"])
    min_words = 1 if is_short_hint else 3
    max_words = 110

    if len(words) < min_words:
        return False, f"too short ({len(words)} words)"
    if len(words) > max_words:
        return False, f"too long ({len(words)} words)"

    for ch in text:
        if ord(ch) > 127 and ch not in ALLOWED_NON_ASCII:
            return False, f"non-English character detected: {repr(ch)}"

    for seg in event["segments"]:
        for req_phrase in seg.get("must_include", []):
            if not contains_phrase(text_lower, req_phrase):
                return False, f"missing required phrase verbatim: '{req_phrase}'"
        for bad in seg.get("must_not_include", []):
            if contains_phrase(text_lower, bad):
                return False, f"forbidden phrase present: '{bad}'"
        for phrase in seg.get("must_include", []):
            if f"'{phrase.lower()}'" in text_lower or f'"{phrase.lower()}"' in text_lower:
                return False, "quoted required phrase"

    if re.search(r"[a-z][,;!?][A-Za-z]", text):
        return False, "missing space after punctuation"

    for tok in re.findall(r"[A-Za-z]{4,}", text):
        if tok.lower() not in vocab and zipf_frequency(tok.lower(), "en") == 0:
            return False, f"unknown word (glued?): {tok}"

    norm_text = re.sub(r"\W+", " ", text_lower).strip()
    tokens = set(norm_text.split())
    for prev in previous_texts[-4:]:
        prev_tokens = set(re.sub(r"\W+", " ", prev.lower()).split())
        if tokens and prev_tokens and len(tokens & prev_tokens) / len(tokens | prev_tokens) > 0.6:
            return False, "near duplicate of recent turn"
    return True, "ok"


def build_turn_prompts(
    plan: Dict[str, Any],
    event: Dict[str, Any],
    history: List[Dict[str, str]]
) -> Tuple[str, str]:
    speaker = event["speaker"]
    style = event["style"]
    segments = event["segments"]

    system_prompt = (
        "You are generating realistic synthetic dialogue turns for a training dataset. "
        "Write ONLY the message text for the requested speaker in English. "
        "Do NOT include speaker labels (like 'User:' or 'Assistant:'), quotes, or explanations. "
        "Never repeat a question or argument already made in the recent conversation. "
        "Never mention typos, tone instructions, or these instructions. "
        "Never put required phrases in quotation marks. "
        "Keep it natural, concise (1 to 3 short sentences), and strictly follow all required phrases."
    )

    recent_history = history[-4:]
    if recent_history:
        history_block = "\n".join(
            f"- {h['speaker'].upper()}: {h['text']}" for h in recent_history
        )
    else:
        history_block = "(Start of conversation)"

    seg_instructions = []
    all_required = []

    for idx, seg in enumerate(segments):
        topic = seg["topic"]
        rel = seg["relation"]
        must_inc = seg.get("must_include", [])
        all_required.extend(must_inc)

        if seg.get("fixed_text_hint"):
            seg_instructions.append(
                f"Part {idx + 1}: Write a very brief contextual follow-up similar to \"{seg['fixed_text_hint']}\" "
                f"referring to '{topic}'."
            )
        elif topic == "off_topic" and seg.get("topic_hint"):
            seg_instructions.append(
                f"Part {idx + 1}: Add a brief casual off-topic remark mentioning: \"{seg['topic_hint']}\"."
            )
        elif rel == "correction":
            old_v = seg.get("old_value", "the previous option")
            seg_instructions.append(
                f"Part {idx + 1}: Correct/change the previous choice ('{old_v}') for '{topic}' to the new requirement. "
                f"Must explicitly include: {must_inc}."
            )
        elif rel == "constraint":
            seg_instructions.append(
                f"Part {idx + 1}: State a hard requirement/constraint about '{topic}'. "
                f"Must explicitly include: {must_inc}."
            )
        elif rel == "comparison":
            seg_instructions.append(
                f"Part {idx + 1}: Ask to compare or weigh options involving: {must_inc}."
            )
        elif rel == "dependency":
            seg_instructions.append(
                f"Part {idx + 1}: Check how the current plan for '{topic}' fits with the earlier constraint: {must_inc}."
            )
        else:
            req_str = f" Must explicitly include: {must_inc}." if must_inc else ""
            seg_instructions.append(
                f"Part {idx + 1}: Continue the discussion on '{topic}' (intent: {rel}).{req_str}"
            )

    user_prompt = (
        f"Domain: {plan['domain']}\n"
        f"Recent conversation:\n{history_block}\n\n"
        f"Task: Write the next message as {speaker.upper()}.\n"
        f"Tone/Style: {style}\n"
        f"Instructions:\n" + "\n".join(seg_instructions)
    )

    if all_required:
        user_prompt += (
            f"\n\nCRITICAL RULE: Your response MUST contain these exact substrings verbatim: "
            f"{json.dumps(all_required)}"
        )

    all_forbidden = [b for s in segments for b in s.get("must_not_include", [])]
    if all_forbidden:
        user_prompt += f"\n\nDo NOT mention any of these: {json.dumps(all_forbidden)}"

    return system_prompt, user_prompt


def build_fallback_text(event: Dict[str, Any]) -> str:
    parts = []
    for seg in event["segments"]:
        if seg.get("fixed_text_hint"):
            parts.append(seg["fixed_text_hint"])
        elif seg.get("topic_hint"):
            parts.append(f"By the way, {seg['topic_hint']}.")
        elif seg["relation"] == "correction":
            inc = ", ".join(seg.get("must_include", []))
            parts.append(f"Actually, let's change that to {inc} instead.")
        else:
            inc = ", ".join(seg.get("must_include", []))
            if inc:
                parts.append(f"Regarding {seg['topic']}, let's go with {inc}.")
            else:
                parts.append(f"Can you tell me more about {seg['topic']}?")
    return " ".join(parts)


def realize_query_text(
    base_url: str,
    model: str,
    query: Dict[str, Any]
) -> str:
    sys_p = (
        "Write a single natural user question in English based on the requested intent. "
        "Output ONLY the question text, no quotes or prefixes."
    )
    usr_p = (
        f"Topic: {query['topic']}\n"
        f"Intent: {query['query_intent']}\n"
        f"Write ONE short question asking only for the current constraint and the current "
        f"decision on {query['topic']}. Do not add other questions or topics."
    )
    try:
        q_text = call_ollama(base_url, model, sys_p, usr_p, temperature=0.6)
        if q_text and len(q_text.split()) <= 40:
            return q_text
    except Exception:
        pass
    return f"So what is our final setup and constraint for {query['topic']}?"


class LiveProgressBar:
    """Barra di progresso thread-safe che si aggiorna in tempo reale ad ogni turno."""

    def __init__(self, total_convs: int, total_turns: int):
        self.total_convs = total_convs
        self.total_turns = max(1, total_turns)
        self.done_convs = 0
        self.done_turns = 0
        self.retries = 0
        self.fallbacks = 0
        self.start_time = time.time()
        self.lock = threading.Lock()
        self._last_len = 0

    def update_turn(self, retry_delta: int = 0, fallback_delta: int = 0):
        with self.lock:
            self.done_turns += 1
            self.retries += retry_delta
            self.fallbacks += fallback_delta
            self._render()

    def complete_conv(self):
        with self.lock:
            self.done_convs += 1
            self._render()

    def _format_eta(self, seconds: float) -> str:
        if seconds < 60:
            return f"{int(seconds)}s"
        mins, secs = divmod(int(seconds), 60)
        if mins < 60:
            return f"{mins}m {secs:02d}s"
        hours, mins = divmod(mins, 60)
        return f"{hours}h {mins:02d}m"

    def _render(self):
        elapsed = max(0.001, time.time() - self.start_time)
        frac = min(1.0, self.done_turns / self.total_turns)
        pct = frac * 100.0

        bar_width = 28
        filled = int(bar_width * frac)
        bar = "█" * filled + "░" * (bar_width - filled)

        speed = self.done_turns / elapsed
        rem_turns = max(0, self.total_turns - self.done_turns)
        eta_str = self._format_eta(rem_turns / speed) if speed > 0 else "--:--"

        line = (
            f"\r[{bar}] {pct:5.1f}% | "
            f"Chat: {self.done_convs}/{self.total_convs} | "
            f"Turni: {self.done_turns}/{self.total_turns} ({speed:.1f} t/s) | "
            f"Retry: {self.retries} | Fallb: {self.fallbacks} | "
            f"ETA: {eta_str}"
        )

        # Pulisce eventuali caratteri residui della riga precedente
        pad = max(0, self._last_len - len(line))
        sys.stdout.write(line + (" " * pad))
        sys.stdout.flush()
        self._last_len = len(line)

    def finish(self):
        with self.lock:
            self._render()
            sys.stdout.write("\n")
            sys.stdout.flush()


def process_conversation(
    plan: Dict[str, Any],
    base_url: str,
    model: str,
    max_retries: int = 4,
    on_turn_done: Optional[Callable[[int, int], None]] = None
) -> Dict[str, Any]:
    history: List[Dict[str, str]] = []
    realized_events: List[Dict[str, Any]] = []
    vocab = build_vocab(plan)

    for event in plan["events"]:
        sys_p, usr_p = build_turn_prompts(plan, event, history)
        prev_texts = [h["text"] for h in history]

        chosen_text: Optional[str] = None
        turn_retries = 0
        turn_fallback = 0

        for attempt in range(max_retries):
            temp = 0.65 + (attempt * 0.1)
            try:
                candidate = call_ollama(base_url, model, sys_p, usr_p, temperature=temp)
                is_valid, _reason = validate_turn_text(candidate, event, prev_texts, vocab)
                if is_valid:
                    chosen_text = candidate
                    break
                else:
                    turn_retries += 1
            except Exception:
                turn_retries += 1
                time.sleep(0.5)

        if chosen_text is None:
            chosen_text = build_fallback_text(event)
            turn_fallback = 1

        event_copy = dict(event)
        event_copy["text"] = chosen_text
        realized_events.append(event_copy)
        history.append({"speaker": event["speaker"], "text": chosen_text})

        if on_turn_done:
            on_turn_done(turn_retries, turn_fallback)

    realized_queries = []
    for q in plan.get("queries", []):
        q_copy = dict(q)
        q_copy["query_text"] = realize_query_text(base_url, model, q)
        realized_queries.append(q_copy)

    result = dict(plan)
    result["model"] = model
    result["events"] = realized_events
    result["queries"] = realized_queries
    return result


def load_completed_ids(output_path: Path) -> set:
    completed = set()
    if not output_path.exists():
        return completed
    with open(output_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if "conversation_id" in obj:
                    completed.add(obj["conversation_id"])
            except json.JSONDecodeError:
                continue
    return completed


def build_vocab(plan: Dict[str, Any]) -> set:
    """Words that are legitimate even if not in the English dictionary."""
    strings = list(plan["topics"])
    for ev in plan["events"]:
        for seg in ev["segments"]:
            strings += seg.get("must_include", []) + [seg.get("topic_hint", "")]
    return {w.lower() for s in strings for w in re.findall(r"[A-Za-z]+", s)}


def contains_phrase(text_lower: str, phrase: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(phrase.lower()) + r"(?!\w)", text_lower) is not None


def main():
    parser = argparse.ArgumentParser(description="Realize conversation plans using Ollama.")
    parser.add_argument("--plans", type=Path, default=Path("training/data_gen/plans.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("training/data_gen/dataset.jsonl"))
    parser.add_argument("--model", type=str, default="qwen3.5:9b-16kFast", help="Ollama model name")
    parser.add_argument("--url", type=str, default="http://localhost:11434", help="Ollama base URL")
    parser.add_argument("--workers", type=int, default=4, help="Parallel conversations (match OLLAMA_NUM_PARALLEL)")
    parser.add_argument("--limit", type=int, default=0, help="Max conversations to process in this run (0 = all)")
    parser.add_argument("--max-retries", type=int, default=4, help="Max retries per turn on validation failure")
    args = parser.parse_args()

    if not args.plans.exists():
        raise FileNotFoundError(f"Plans file not found: {args.plans}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    completed_ids = load_completed_ids(args.output)

    pending_plans = []
    with open(args.plans, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            plan = json.loads(line)
            if plan["conversation_id"] not in completed_ids:
                pending_plans.append(plan)

    if args.limit > 0:
        pending_plans = pending_plans[:args.limit]

    total_pending = len(pending_plans)
    print(f"Già completate: {len(completed_ids)} | Da generare ora: {total_pending} | Modello: {args.model} | Workers: {args.workers}")

    if total_pending == 0:
        print("Nulla da fare!")
        return

    total_turns = sum(len(p.get("events", [])) for p in pending_plans)
    progress = LiveProgressBar(total_convs=total_pending, total_turns=total_turns)
    write_lock = threading.Lock()

    with open(args.output, "a", encoding="utf-8") as out_f:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            futures = {
                executor.submit(
                    process_conversation,
                    p,
                    args.url,
                    args.model,
                    args.max_retries,
                    progress.update_turn
                ): p["conversation_id"]
                for p in pending_plans
            }

            for future in as_completed(futures):
                conv_id = futures[future]
                try:
                    realized_conv = future.result()
                    with write_lock:
                        out_f.write(json.dumps(realized_conv, ensure_ascii=False) + "\n")
                        out_f.flush()
                    progress.complete_conv()
                except Exception as e:
                    sys.stdout.write(f"\n[ERRORE] {conv_id}: {e}\n")
                    sys.stdout.flush()

    progress.finish()
    print(f"Fatto! Output salvato in {args.output}")


if __name__ == "__main__":
    main()