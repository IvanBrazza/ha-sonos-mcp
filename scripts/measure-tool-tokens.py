# /// script
# requires-python = ">=3.11"
# dependencies = ["tiktoken==0.12.0"]
# ///
"""Count tokens in provider-formatted tool definitions saved as JSON."""

import argparse
import json
from pathlib import Path

import tiktoken


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="JSON tools array or object with a tools key")
    parser.add_argument("--encoding", default="cl100k_base", help="tiktoken encoding")
    parser.add_argument(
        "--tool", action="append", metavar="NAME",
        help="exact tool name; repeat to select multiple",
    )
    args = parser.parse_args()

    payload = json.loads(args.path.read_text(encoding="utf-8"))
    tools = payload.get("tools") if isinstance(payload, dict) else payload
    if not isinstance(tools, list) or any(not isinstance(tool, dict) for tool in tools):
        parser.error("expected a tools array of JSON objects")

    selected = set(args.tool or [])
    entries = []
    for tool in tools:
        definition = tool.get("function", tool)
        name = definition.get("name") if isinstance(definition, dict) else None
        if not isinstance(name, str):
            parser.error("each tool needs a name or function.name")
        if not selected or name in selected:
            entries.append((name, tool))
    if missing := selected - {name for name, _ in entries}:
        parser.error(f"unknown tool names: {', '.join(sorted(missing))}")

    encoding = tiktoken.get_encoding(args.encoding)

    def count(value: object) -> int:
        serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        return len(encoding.encode_ordinary(serialized))

    counts = [(name, count(tool)) for name, tool in entries]
    print(f"Encoding: {args.encoding}")
    for name, tokens in counts:
        print(f"{tokens:>6}  {name}")
    print(f"Sum of individual definitions: {sum(tokens for _, tokens in counts)}")
    print(f"Serialized array ({len(entries)} tools): {count([tool for _, tool in entries])}")


if __name__ == "__main__":
    main()
