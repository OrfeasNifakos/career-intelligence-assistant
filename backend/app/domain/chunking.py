"""Section-aware chunking for resumes and job postings.

These documents are short and strongly sectioned ("Experience", "Requirements"), so a
chunk is one section, or a slice of one when the section is long. Splits fall on line
boundaries because lines are usually self-contained bullets; there is no overlap.
"""

import re

from app.domain.models import Chunk

DEFAULT_MAX_CHARS = 1200
PREAMBLE_SECTION = "Overview"

_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+(?P<title>.+)$")
_BULLET_PREFIX = re.compile(r"^\s*(?:[-*•·▪◦‣]|\d+[.)])\s+")
_SECTION_WORDS = frozenset(
    {
        "summary", "profile", "objective", "experience", "employment", "history",
        "education", "skills", "projects", "certifications", "certificates", "languages",
        "publications", "awards", "interests", "references", "requirements",
        "responsibilities", "qualifications", "benefits", "compensation", "mission",
    }
)  # fmt: skip
_SECTION_PREFIXES = ("what you", "what we", "who you", "who we", "about ", "nice to have")
_MAX_HEADING_WORDS = 6
_MAX_HEADING_CHARS = 60


def _heading_title(line: str) -> str | None:
    """Return the section title if `line` looks like a heading, otherwise None."""
    stripped = line.strip()
    if not stripped or len(stripped) > _MAX_HEADING_CHARS:
        return None

    markdown = _MARKDOWN_HEADING.match(stripped)
    if markdown:
        return markdown.group("title").strip(" #:")

    if _BULLET_PREFIX.match(line) or stripped[-1] in ".,;!?":
        return None

    words = stripped.rstrip(":").split()
    if not words or len(words) > _MAX_HEADING_WORDS:
        return None

    letters = [char for char in stripped if char.isalpha()]
    if not letters:
        return None

    is_upper = all(char.isupper() for char in letters)
    is_labelled = stripped.endswith(":")
    # Capitalisation alone is weak evidence ("Jane Doe", "Acme Corp"), so a mixed-case
    # line only counts as a heading when it uses common section vocabulary.
    lowered = stripped.lower()
    is_known_section = lowered.startswith(_SECTION_PREFIXES) or any(
        word.strip("()/&,") in _SECTION_WORDS for word in lowered.split()
    )
    if is_upper or is_labelled or is_known_section:
        return stripped.rstrip(":").strip()
    return None


def _split_sections(text: str) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = [(PREAMBLE_SECTION, [])]
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        title = _heading_title(line)
        if title is not None:
            sections.append((title, []))
        else:
            sections[-1][1].append(line.strip())
    return [(title, lines) for title, lines in sections if lines]


def _hard_split(line: str, max_chars: int) -> list[str]:
    """Break a single over-long line at word boundaries."""
    pieces: list[str] = []
    current = ""
    for word in line.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) > max_chars and current:
            pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _pack(lines: list[str], max_chars: int) -> list[str]:
    """Greedily pack lines into blocks of at most `max_chars` characters."""
    blocks: list[str] = []
    current: list[str] = []
    size = 0
    for line in lines:
        for piece in _hard_split(line, max_chars) if len(line) > max_chars else [line]:
            if current and size + len(piece) + 1 > max_chars:
                blocks.append("\n".join(current))
                current, size = [], 0
            current.append(piece)
            size += len(piece) + 1
    if current:
        blocks.append("\n".join(current))
    return blocks


def chunk_text(text: str, max_chars: int = DEFAULT_MAX_CHARS) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section, lines in _split_sections(text):
        for block in _pack(lines, max_chars):
            chunks.append(Chunk(index=len(chunks), section=section, text=block))
    return chunks
