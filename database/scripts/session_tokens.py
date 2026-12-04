"""Sum the model tokens of Claude Code sessions from their transcripts.

Usage: python session_tokens.py <transcript jsonl>...
Prints one line per file: input, cache write, cache read and output tokens and their total, which is the accounting
AGENTS.md asks for (cache reads and cache writes included). Each model message is counted once.
"""
import json
import sys

KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
for path in sys.argv[1:]:
    total, seen = dict.fromkeys(KEYS, 0), set()
    with open(path, encoding="utf8") as lines:
        for line in lines:
            try:
                message = json.loads(line).get("message") or {}
            except (ValueError, AttributeError):
                continue
            usage = message.get("usage") if isinstance(message, dict) else None
            if not usage or message.get("id") in seen:
                continue
            seen.add(message.get("id"))
            for key in KEYS:
                total[key] += usage.get(key) or 0
    print(json.dumps({"file": path.replace("\\", "/").rsplit("/", 1)[-1], "messages": len(seen), **total, "total": sum(total.values())}))
