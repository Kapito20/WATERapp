"""Wypisuje wskazane sekcje dokumentów projektu zamiast całych plików.

Uruchomienie:
    python agents/tool/doc_section.py plugin.md 1.4 4.5
    python agents/tool/doc_section.py aplikacja.md D3
    python agents/tool/doc_section.py 02_ARCHITECTURE.md --list

Plik bez ścieżki szukany jest w `agents/project_rules/`, potem w `agents/prompts/`
(`instrukcje.md`), a `CLAUDE.md` w korzeniu repozytorium. Identyfikator sekcji to początek tekstu nagłówka Markdown
(`### 4.5. DWT-SVD` → `4.5`, `### D3. HiDDeN` → `D3`). Sekcja kończy się przed
następnym nagłówkiem tego samego lub wyższego poziomu, więc obejmuje podsekcje.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RULES_DIR = PROJECT_ROOT / "agents" / "project_rules"
PROMPTS_DIR = PROJECT_ROOT / "agents" / "prompts"
HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FENCE = re.compile(r"^\s*```")


@dataclass(frozen=True)
class Heading:
    """Nagłówek Markdown z poziomem, tekstem i numerem wiersza (od 0)."""

    level: int
    text: str
    line_index: int

    def matches(self, section_id: str) -> bool:
        identifier = section_id.lstrip("§").rstrip(".")
        return re.match(rf"{re.escape(identifier)}(\.|\s|$)", self.text) is not None


def resolve_document(name: str) -> Path:
    """Zamienia nazwę dokumentu na ścieżkę: dosłownie, w project_rules, w prompts, w korzeniu."""
    for candidate in (Path(name), RULES_DIR / name, PROMPTS_DIR / name, PROJECT_ROOT / name):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Nie znaleziono dokumentu: {name}")


def parse_headings(lines: list[str]) -> list[Heading]:
    """Zwraca nagłówki z pominięciem bloków kodu."""
    headings: list[Heading] = []
    inside_fence = False
    for index, line in enumerate(lines):
        if FENCE.match(line):
            inside_fence = not inside_fence
            continue
        match = None if inside_fence else HEADING.match(line)
        if match:
            headings.append(Heading(len(match.group(1)), match.group(2), index))
    return headings


def section_bounds(headings: list[Heading], position: int, line_count: int) -> tuple[int, int]:
    """Zakres wierszy sekcji: od nagłówka do następnego nagłówka o poziomie nie niższym."""
    start = headings[position]
    for following in headings[position + 1:]:
        if following.level <= start.level:
            return start.line_index, following.line_index
    return start.line_index, line_count


def find_section(document: Path, section_id: str) -> str | None:
    lines = document.read_text(encoding="utf-8").splitlines()
    headings = parse_headings(lines)
    for position, heading in enumerate(headings):
        if heading.matches(section_id):
            start, stop = section_bounds(headings, position, len(lines))
            return "\n".join(lines[start:stop]).rstrip()
    return None


def list_sections(document: Path) -> list[str]:
    lines = document.read_text(encoding="utf-8").splitlines()
    headings = parse_headings(lines)
    entries = []
    for position, heading in enumerate(headings):
        start, stop = section_bounds(headings, position, len(lines))
        entries.append(f"{'  ' * (heading.level - 1)}{heading.text}  [{stop - start} wierszy]")
    return entries


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Wypisuje wybrane sekcje dokumentacji projektu.")
    parser.add_argument("document", help="Nazwa pliku, np. plugin.md, 02_ARCHITECTURE.md, CLAUDE.md.")
    parser.add_argument("sections", nargs="*", help="Identyfikatory sekcji, np. 1.4 4.5 D3.")
    parser.add_argument("--list", action="store_true", help="Wypisz spis nagłówków z długością sekcji.")
    return parser.parse_args(argv)


def use_utf8_console_streams() -> None:
    """Windows koduje przekierowane wyjście w cp1252, co psuje polskie znaki."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    use_utf8_console_streams()
    args = parse_args(argv)
    document = resolve_document(args.document)
    if args.list or not args.sections:
        print("\n".join(list_sections(document)))
        return 0
    missing = []
    for section_id in args.sections:
        text = find_section(document, section_id)
        if text is None:
            missing.append(section_id)
        else:
            print(text + "\n")
    if missing:
        print(f"Brak sekcji w {document.name}: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
