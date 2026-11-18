"""Konwersja artykułu PDF na zwarty tekst do czytania przez agenta.

Uruchomienie:
    python agents/tool/pdf2txt.py <plik.pdf> [--pages 3-7] [--toc] [--keep-refs] [--stdout]

Domyślnie zapisuje `agents/scratchpad/<nazwa>.txt` i wypisuje tylko podsumowanie
(liczba stron, znaków i szacunkowa liczba tokenów), aby agent czytał wynik
wybiórczo. Tekst jest czyszczony: usuwa powtarzalne nagłówki i stopki stron,
numery stron, łamanie wyrazów i łamanie wierszy w akapitach; bibliografia jest
domyślnie pomijana. Każda strona zaczyna się znacznikiem `## Strona N`, aby
można było cytować źródło.

Silnik ekstrakcji: biblioteka `pypdf`, a gdy jej brak, program `pdftotext` (Poppler).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "agents" / "scratchpad"
CHARS_PER_TOKEN = 4
REPEATED_LINE_PAGE_SHARE = 0.5
REFERENCES_HEADING = re.compile(r"^\s*(references|bibliography|bibliografia|literatura)\s*$", re.IGNORECASE)
PAGE_NUMBER_LINE = re.compile(r"^\s*(\d{1,4}|page \d+( of \d+)?|\d+\s*/\s*\d+)\s*$", re.IGNORECASE)
HEADING_LINE = re.compile(
    r"^\s*((\d+(\.\d+)*\.?|[IVX]+\.|[A-H]\.)\s+[A-ZĄ-Ż][^.]{2,80}|[A-Z][A-Z \-:]{4,60})\s*$"
)
SENTENCE_END = re.compile(r"[.:;!?)\]]$")


def extract_pages_pypdf(pdf_path: Path) -> list[str]:
    """Zwraca tekst kolejnych stron przy użyciu biblioteki pypdf."""
    from pypdf import PdfReader

    return [page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages]


def extract_pages_pdftotext(pdf_path: Path) -> list[str]:
    """Zwraca tekst kolejnych stron przy użyciu programu pdftotext (strony rozdziela znak \\f)."""
    completed = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", str(pdf_path), "-"],
        check=True,
        capture_output=True,
    )
    pages = completed.stdout.decode("utf-8", errors="replace").split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def extract_pages(pdf_path: Path) -> list[str]:
    """Wybiera dostępny silnik ekstrakcji."""
    try:
        return extract_pages_pypdf(pdf_path)
    except ImportError:
        pass
    if shutil.which("pdftotext") is None:
        raise RuntimeError("Brak silnika PDF: zainstaluj pypdf (requirements.txt) albo Poppler (pdftotext).")
    return extract_pages_pdftotext(pdf_path)


def parse_page_range(raw: str | None, page_count: int) -> range:
    """Zamienia zapis '3-7' lub '5' (numeracja od 1) na zakres indeksów stron."""
    if raw is None:
        return range(page_count)
    first, _, last = raw.partition("-")
    start = max(int(first), 1)
    stop = min(int(last) if last else start, page_count)
    if start > stop:
        raise ValueError(f"Pusty zakres stron: {raw}")
    return range(start - 1, stop)


def normalize_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def repeated_lines(pages: list[list[str]]) -> set[str]:
    """Wiersze obecne na co najmniej połowie stron to nagłówki, stopki lub znaki wodne wydawcy."""
    if len(pages) < 3:
        return set()
    counts = Counter(line for page in pages for line in set(page) if line)
    threshold = max(2, int(len(pages) * REPEATED_LINE_PAGE_SHARE))
    return {line for line, count in counts.items() if count >= threshold}


def join_wrapped_lines(lines: list[str]) -> list[str]:
    """Skleja wiersze akapitu i wyrazy przeniesione dywizem; zostawia nagłówki w osobnych wierszach."""
    paragraphs: list[str] = []
    for line in lines:
        if not line:
            if paragraphs and paragraphs[-1]:
                paragraphs.append("")
            continue
        previous = paragraphs[-1] if paragraphs else ""
        if previous and not HEADING_LINE.match(previous) and not HEADING_LINE.match(line):
            if previous.endswith("-") and line[:1].islower():
                paragraphs[-1] = previous[:-1] + line
                continue
            if not SENTENCE_END.search(previous):
                paragraphs[-1] = f"{previous} {line}"
                continue
        paragraphs.append(line)
    return paragraphs


def drop_references(pages: list[list[str]]) -> list[list[str]]:
    """Ucina tekst od nagłówka bibliografii do końca dokumentu."""
    kept: list[list[str]] = []
    for page in pages:
        for index, line in enumerate(page):
            if REFERENCES_HEADING.match(line):
                kept.append(page[:index])
                return kept
        kept.append(page)
    return kept


def clean_pages(raw_pages: list[str], keep_references: bool) -> list[list[str]]:
    pages = [[normalize_line(line) for line in page.splitlines()] for page in raw_pages]
    noise = repeated_lines(pages)
    pages = [[line for line in page if line not in noise and not PAGE_NUMBER_LINE.match(line)] for page in pages]
    if not keep_references:
        pages = drop_references(pages)
    return [join_wrapped_lines(page) for page in pages]


def table_of_contents(pages: list[list[str]], first_page_number: int) -> list[str]:
    """Wypisuje kandydatów na nagłówki sekcji z numerami stron."""
    entries: list[str] = []
    for offset, page in enumerate(pages):
        for line in page:
            if HEADING_LINE.match(line) and len(line) <= 90:
                entries.append(f"s.{first_page_number + offset:>3}  {line}")
    return entries


def render(pages: list[list[str]], first_page_number: int) -> str:
    blocks = []
    for offset, page in enumerate(pages):
        body = "\n".join(page).strip()
        blocks.append(f"## Strona {first_page_number + offset}\n\n{body}")
    return "\n\n".join(blocks) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Konwersja PDF na zwarty tekst dla agenta.")
    parser.add_argument("pdf", type=Path, help="Ścieżka do pliku PDF.")
    parser.add_argument("--pages", help="Zakres stron, np. 3-7 lub 5 (numeracja od 1).")
    parser.add_argument("--toc", action="store_true", help="Wypisz tylko kandydatów na nagłówki sekcji z numerami stron.")
    parser.add_argument("--keep-refs", action="store_true", help="Nie pomijaj bibliografii.")
    parser.add_argument("--stdout", action="store_true", help="Wypisz tekst zamiast zapisu do pliku.")
    parser.add_argument("--out", type=Path, help="Plik wynikowy (domyślnie agents/scratchpad/<nazwa>.txt).")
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
    raw_pages = extract_pages(args.pdf)
    selected = parse_page_range(args.pages, len(raw_pages))
    pages = clean_pages([raw_pages[i] for i in selected], keep_references=args.keep_refs)
    first_page_number = selected.start + 1

    if args.toc:
        print("\n".join(table_of_contents(pages, first_page_number)))
        return 0

    text = render(pages, first_page_number)
    if args.stdout:
        print(text)
        return 0

    output = args.out or DEFAULT_OUTPUT_DIR / f"{args.pdf.stem}.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")
    raw_chars = sum(len(raw_pages[i]) for i in selected)
    print(
        f"Zapisano: {output}\n"
        f"Strony: {first_page_number}-{selected.stop} z {len(raw_pages)}, "
        f"znaki: {len(text)} (surowe: {raw_chars}), szacunkowo tokenów: {len(text) // CHARS_PER_TOKEN}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
