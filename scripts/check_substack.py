"""Measure a Substack draft export against a local write-like-me profile.

substack-mcp export 42 | python3 scripts/check_substack.py - --publication default --profile voice.json
"""
import argparse
import json
import sys

from voice_stats import compare, read


def substack_body(path: str, publication: str) -> str:
    """Read only the converted body from an explicitly selected v1 export."""
    # substack-mcp caps compact exports at 4 MiB. Allow space for pretty printing.
    limit = 5 * 1024 * 1024
    try:
        if path == "-":
            raw = sys.stdin.buffer.read(limit + 1)
        else:
            with open(path, "rb") as stream:
                raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        data = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        raise ValueError("expected a UTF-8 Substack JSON export up to 5 MiB") from None
    if (not isinstance(data, dict) or type(data.get("format_version")) is not int
            or data["format_version"] != 1 or type(data.get("draft_id")) is not int or data["draft_id"] <= 0):
        raise ValueError("expected a version 1 Substack draft export")
    if not publication.strip() or data.get("publication") != publication:
        raise ValueError("Substack publication key mismatch")
    if data.get("status") != "converted" or data.get("unsupported_nodes") != []:
        raise ValueError("incomplete draft conversion; review the export and compare a cleaned Markdown file")
    body = data.get("markdown")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("expected a nonempty Markdown body")
    return "\n".join("" if line.strip() == "<!-- paywall -->" else line for line in body.splitlines())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("draft", help="JSON export file or - for stdin")
    parser.add_argument("--publication", required=True, help="expected publication key")
    parser.add_argument("--profile", required=True, help="measured voice.json file")
    args = parser.parse_args()
    if args.profile == "-":
        parser.error("choose a profile file")
    try:
        draft = substack_body(args.draft, args.publication)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        profile = json.loads(read(args.profile))
        result = compare(draft, profile)
        if not result["words"]:
            raise ValueError
        report = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
        print("error: check the measured profile and make sure the draft contains prose", file=sys.stderr)
        return 2
    print(report)
    return 1 if result["drifts"] else 0


if __name__ == "__main__":
    sys.exit(main())
