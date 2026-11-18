"""Kontrola spójności dokumentacji i repozytorium.

Uruchomienie:
    python agents/tool/check_docs.py [--only refs|terms|tree]

Sprawdza trzy rzeczy i wypisuje wyłącznie problemy:
1. `refs`  – każde odwołanie `plik.md §n` w CLAUDE.md, agents/project_rules/ i agents/prompts/ wskazuje istniejącą sekcję;
2. `terms` – w repozytorium nie ma pojęć usuniętych ze specyfikacji (cel 1 w agents/prompts/instrukcje.md);
3. `tree`  – każdy plik repozytorium (śledzony lub nieignorowany) mieści się w drzewie z 05_PROJECT_STRUCTURE.md.
Kod wyjścia 0 oznacza brak problemów.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from doc_section import PROJECT_ROOT, PROMPTS_DIR, RULES_DIR, find_section, resolve_document, use_utf8_console_streams  # noqa: E402

STRUCTURE_DOC = RULES_DIR / "05_PROJECT_STRUCTURE.md"
REFERENCE = re.compile(r"`?([\w-]+\.md)`?((?:\s*(?:,|\bi\b|\boraz\b)?\s*§[\w.]*\w)+)")
SECTION_ID = re.compile(r"§([\w.]*\w)")
FORBIDDEN_TERMS = re.compile(r"(?i)fastapi|uvicorn|status\.json|workspace/temp|evidence/|BackgroundTasks|(?<![\w/])api/")
PLACEHOLDER_DOCUMENTS = {"plik.md"}
TERM_SCAN_SUFFIXES ={".py", ".md", ".txt", ".yaml", ".yml", ".toml", ".cfg", ".gitignore"}
TERM_SCAN_EXCLUDED = {"agents/prompts/instrukcje.md", "agents/tool/check_docs.py"}
TREE_ENTRY = re.compile(r"^(?P<prefix>(?:│   |    )*)(?:├── |└── )(?P<name>[^\s#]+)")
ALWAYS_ALLOWED_NAMES = {"__init__.py", ".gitkeep"}
IGNORED_DIR_NAMES = {"__pycache__"}


def documentation_files() -> list[Path]:
    return [PROJECT_ROOT / "CLAUDE.md", *sorted(RULES_DIR.glob("*.md")), *sorted(PROMPTS_DIR.glob("*.md"))]


def broken_references() -> list[str]:
    problems = []
    for document in documentation_files():
        for number, line in enumerate(document.read_text(encoding="utf-8").splitlines(), start=1):
            for match in REFERENCE.finditer(line):
                target_name = match.group(1)
                if target_name in PLACEHOLDER_DOCUMENTS:
                    continue
                try:
                    target = resolve_document(target_name)
                except FileNotFoundError:
                    problems.append(f"{document.name}:{number}  brak pliku {target_name}")
                    continue
                for section_id in SECTION_ID.findall(match.group(2)):
                    if find_section(target, section_id) is None:
                        problems.append(f"{document.name}:{number}  {target_name} §{section_id} nie istnieje")
    return problems


def repository_files() -> list[str]:
    """Pliki śledzone oraz nowe, nieignorowane przez .gitignore (ścieżki względne, separator '/')."""
    completed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return sorted({line.strip() for line in completed.stdout.splitlines() if line.strip()})


def forbidden_term_hits(files: list[str]) -> list[str]:
    problems = []
    for relative in files:
        path = PROJECT_ROOT / relative
        suffix = path.suffix if path.suffix else path.name
        if relative in TERM_SCAN_EXCLUDED or relative.startswith("logs/") or suffix not in TERM_SCAN_SUFFIXES:
            continue
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            found = FORBIDDEN_TERMS.search(line)
            if found:
                problems.append(f"{relative}:{number}  '{found.group(0)}'")
    return problems


def structure_tree() -> tuple[set[str], set[str]]:
    """Zwraca (pliki, katalogi) z drzewa w 05_PROJECT_STRUCTURE.md jako ścieżki względne."""
    files: set[str] = set()
    directories: set[str] = set()
    stack: list[str] = []
    for line in STRUCTURE_DOC.read_text(encoding="utf-8").splitlines():
        match = TREE_ENTRY.match(line)
        if not match:
            continue
        depth = len(match.group("prefix")) // 4
        name = match.group("name")
        del stack[depth:]
        path = "/".join([*stack, name.rstrip("/")])
        if name.endswith("/"):
            directories.add(path)
            stack.append(name.rstrip("/"))
        else:
            files.add(path)
    return files, directories


def open_directories(files: set[str], directories: set[str]) -> set[str]:
    """Katalogi bez wymienionej zawartości dopuszczają dowolne pliki (np. src/, example/)."""
    listed = files | directories
    return {d for d in directories if not any(entry.startswith(d + "/") for entry in listed)}


def is_allowed(relative: str, files: set[str], directories: set[str], open_dirs: set[str]) -> bool:
    parts = relative.split("/")
    if relative in files or IGNORED_DIR_NAMES.intersection(parts):
        return True
    parent = "/".join(parts[:-1])
    if parts[-1] in ALWAYS_ALLOWED_NAMES and (parent in directories or parent == ""):
        return True
    return any(relative.startswith(directory + "/") for directory in open_dirs)


def files_outside_tree(repository: list[str]) -> list[str]:
    files, directories = structure_tree()
    open_dirs = open_directories(files, directories)
    return [f"{relative}  spoza drzewa" for relative in repository if not is_allowed(relative, files, directories, open_dirs)]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Kontrola spójności dokumentacji i repozytorium.")
    parser.add_argument("--only", choices=["refs", "terms", "tree"], help="Wykonaj tylko jedną kontrolę.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    use_utf8_console_streams()
    args = parse_args(argv)
    repository = repository_files() if args.only in (None, "terms", "tree") else []
    checks = {
        "refs": broken_references,
        "terms": lambda: forbidden_term_hits(repository),
        "tree": lambda: files_outside_tree(repository),
    }
    total = 0
    for name, check in checks.items():
        if args.only not in (None, name):
            continue
        problems = check()
        total += len(problems)
        print(f"[{name}] {'OK' if not problems else f'{len(problems)} problem(ów)'}")
        for problem in problems:
            print(f"  {problem}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
