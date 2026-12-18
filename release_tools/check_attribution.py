"""Check commit and Markdown credits without editing the original text."""

import re
import subprocess
import sys
from pathlib import Path

TOOL = re.compile(
    rb"\b(?:claude(?:\s+code)?|codex|chatgpt|(?:github\s+)?copilot|gemini|cursor|devin|"
    rb"aider|openai(?:\s+codex)?|anthropic)\b",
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
# Require a direct credit. A first name followed by a surname can be a human credit.
PROSE_CREDIT = re.compile(
    rb"\b(?:(?:generated|written|created|built|developed)\s+(?:with|by)"
    rb"|with\s+(?:help|assistance)\s+from)\s+"
    rb"[\[*`]*" + TOOL.pattern + rb"(?=\s*(?:$|[^\w\s]|and\b))",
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


def has_credit(text: bytes) -> bool:
    if PROSE_CREDIT.search(text):
        return True
    for line in text.splitlines():
        credit = COAUTHOR.match(line)
        if credit and automated_identity(line[credit.end() :]):
            return True
    return False


def attributed(message: bytes, *identities: bytes) -> bool:
    if any(automated_identity(identity) for identity in identities):
        return True
    return has_credit(message) or any(
        GENERATED.match(line) and TOOL.search(line) for line in message.splitlines()
    )


def main() -> int:
    try:
        message = Path(sys.argv[1]).read_bytes()
        author = subprocess.check_output(["git", "var", "GIT_AUTHOR_IDENT"], stderr=subprocess.PIPE)
        committer = subprocess.check_output(
            ["git", "var", "GIT_COMMITTER_IDENT"], stderr=subprocess.PIPE
        )
    except (IndexError, OSError, subprocess.CalledProcessError):
        print("Cannot validate commit attribution.", file=sys.stderr)
        return 1
    if attributed(message, author, committer):
        print("Remove automated attribution or check the Git identity.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
