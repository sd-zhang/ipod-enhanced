"""Check commit credits without editing messages or filtering ordinary discussion."""

import re
import sys
from pathlib import Path

from check_repository import git

TOOL = re.compile(
    rb"\b(?:claude|codex|chatgpt|copilot|gemini|cursor|devin|aider|openai|anthropic)\b",
    re.I,
)
COAUTHOR = re.compile(rb"^\s*co[- ]?authored[- ]by\s*:\s*", re.I)
BOT_EMAIL = re.compile(
    rb"(?:noreply|no-reply|claude|codex|copilot|cursoragent)@"
    rb"(?:anthropic\.com|openai\.com|cursor\.com|cursor\.sh)|copilot@github\.com"
    rb"|(?:\d+\+)?(?:claude|copilot|codex|cursoragent)(?:\[bot\])?@users\.noreply\.github\.com",
    re.I,
)
GENERATED = re.compile(
    rb"^\s*(?:[\x80-\xff]+\s*)?(?:generated|written|created)\s+(?:with|by)\s+",
    re.I,
)


def automated_identity(identity: bytes) -> bool:
    name, _, address = identity.partition(b"<")
    name = name.strip().lower()
    return bool(
        BOT_EMAIL.fullmatch(address.partition(b">")[0])
        or (not address and TOOL.fullmatch(name))
        or name.startswith((b"claude code", b"claude fable", b"github copilot", b"openai codex"))
    )


def attributed(message: bytes, *identities: bytes) -> bool:
    if any(automated_identity(identity) for identity in identities):
        return True
    for line in message.splitlines():
        credit = COAUTHOR.match(line)
        if credit and automated_identity(line[credit.end() :]):
            return True
        if GENERATED.match(line) and TOOL.search(line):
            return True
    return False


def main() -> int:
    root = Path.cwd()
    try:
        message = Path(sys.argv[1]).read_bytes()
        author = git(root, "var", "GIT_AUTHOR_IDENT")
        committer = git(root, "var", "GIT_COMMITTER_IDENT")
    except (IndexError, OSError, ValueError):
        print("Cannot validate commit attribution.", file=sys.stderr)
        return 1
    if attributed(message, author, committer):
        print("Remove automated attribution or check the Git identity.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
