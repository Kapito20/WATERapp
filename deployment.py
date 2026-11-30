"""Budowa wydań aplikacji obok repozytorium: wersja czysta ``WMBench`` i zestaw ``WATERapp_SDK``.

Uruchomienie z korzenia repozytorium; wydania powstają w katalogu nadrzędnym (``..``)::

    python deployment.py                  # oba wydania
    python deployment.py wmbench          # tylko ../WMBench
    python deployment.py sdk --force      # ../WATERapp_SDK, istniejący folder zostaje zastąpiony
    python deployment.py --dry-run        # lista plików i rozmiarów bez kopiowania

``WMBench`` zawiera README, licencję, zależności bez narzędzi deweloperskich, silnik ``core/``, CLI,
GUI, ``test.py`` i ``test_plugin.py`` (bramka wczytania wtyczki użytkownika), wyłącznie algorytmy zestawu
projektowego (wtyczki klasyczne i ``PROJECT_USER_PLUGINS``, bez HiDDeN) oraz ``workspace/`` z datasetami,
logo ładunku, presetami i zapisanymi sesjami o prefiksie ``PROJECT_PREFIX``; ``current/``, ``previous/``,
``uploads/`` i dziennik błędów są puste. Pełny zestaw wtyczek i sesji ma tylko repozytorium.
``WATERapp_SDK`` zawiera kontrakt i szablon wtyczki, wtyczki wzorcowe (klasyczne i HiDDeN),
moduły ``core`` wymagane przez ``test.py`` i ``test_plugin.py`` oraz obrazy testowe – bez GUI, CLI
i ataków DL. Oba wydania mają ``docs/`` z opisami algorytmów, kopiowanymi bez końcowej sekcji odwołań
wewnętrznych repozytorium (``INTERNAL_SECTION``): ``WATERapp_SDK`` wszystkie, a ``WMBench`` tylko opisy
zestawu projektowego z własnym spisem (``docs_readme``) i uzasadnienie zmian w rodzinie DWT (``DWT_DESIGN_DOC``).

Pliki są wybierane z listy dozwolonych wzorców (nic spoza listy nie trafia do wydania), a README
wydania pochodzi z katalogu ``deploy/``. Wydanie powstaje w folderze tymczasowym ``../.<nazwa>.build``
i zastępuje folder docelowy dopiero po kontroli śladów pracy w plikach tekstowych: odwołań do
dokumentacji projektowej, katalogów agenta, dziennika oraz numerów celów, dodatków i etapów planu.
Niezaliczona kontrola usuwa folder tymczasowy i kończy skrypt kodem 1.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parent
OUTPUT_ROOT: Path = REPO_ROOT.parent
TEMPLATES_DIR: Path = REPO_ROOT / "deploy"
REQUIREMENTS_FILE: Path = REPO_ROOT / "requirements.txt"
BUILD_SUFFIX: str = ".build"
ALL_RELEASES: str = "all"

IGNORED_PATTERNS: tuple[str, ...] = ("__pycache__", "*.pyc", "*.pyo", ".gitkeep")
"""Pliki pomijane w każdym wzorcu i drzewie: pamięć podręczna Pythona i znaczniki pustych katalogów Git."""
DEVELOPMENT_REQUIREMENTS: frozenset[str] = frozenset({"pytest", "pypdf", "pre-commit"})
"""Pakiety wyłącznie deweloperskie: testy jednostkowe, ekstrakcja tekstu artykułów, hooki Git."""
SDK_REQUIREMENTS: frozenset[str] = frozenset(
    {"numpy", "opencv-python", "PyWavelets", "scipy", "scikit-image", "Pillow", "pandas", "torch"}
)
"""Pakiety ``core`` (bez raportu PDF, GUI i CLI) i wtyczek wzorcowych; ``torch`` dla HiDDeN."""

TEXT_SUFFIXES: frozenset[str] = frozenset({".py", ".md", ".txt", ".toml", ".css", ".json", ".yaml", ".yml"})
TRACE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"agents/|CLAUDE|AGENTS|dev_journal|scratchpad"),
    re.compile(r"\b[Dd]odat(?:ek|ku|kiem) D\d"),
    re.compile(r"\b[Cc]el(?:u|em)? (?:\d{1,2}|E)\b"),
    re.compile(r"\bD[1-4]\.\d\b|\bE\.[1-4]\b"),
    re.compile(r"\b(?:[Ee]tap(?:u|ie)?|[Zz]adani(?:e|a|u)) `?\d(?! —|:)"),
)
"""Ślady pracy: katalogi agenta, dziennik oraz cele, dodatki i etapy planu (kroki „Etap 1 —” opisów algorytmów to nie ślad)."""
DOCUMENT_REFERENCE: re.Pattern[str] = re.compile(r"\b[\w-]+\.md\b")
"""Odwołanie do dokumentu ``.md``; śladem jest dokument, którego nie ma w wydaniu."""
INTERNAL_SECTION: str = "\n---\n\n## 6. Odwołania wewnętrzne repozytorium\n"
"""Początek końcowej sekcji opisu algorytmu (dziennik, plan, dokumenty projektowe) pomijanej w wydaniach."""


class BuildError(RuntimeError):
    """Wydanie nie może powstać: brak wymaganego pliku, kolizja folderu albo ślad pracy w pliku."""


@dataclass(frozen=True)
class Release:
    """Skład wydania: wzorce plików względem korzenia repozytorium i puste katalogi robocze.

    ``required`` – każdy wzorzec musi dopasować co najmniej jeden plik; ``optional`` – pliki pobierane
    lub dane lokalne (brak daje ostrzeżenie); ``trees`` – wzorce katalogów kopiowanych rekurencyjnie, gdy istnieją;
    ``requirements`` – pakiety wydania (``None``: wszystkie poza deweloperskimi); ``docs_readme`` – szablon
    z ``deploy/`` zastępujący ``docs/README.md``.
    """

    name: str
    readme: str
    required: tuple[str, ...]
    optional: tuple[str, ...]
    trees: tuple[str, ...]
    empty_dirs: tuple[str, ...]
    requirements: frozenset[str] | None
    docs_readme: str | None = None

    @property
    def target(self) -> Path:
        """Folder docelowy wydania w katalogu nadrzędnym repozytorium."""
        return OUTPUT_ROOT / self.name

    @property
    def build_dir(self) -> Path:
        """Folder tymczasowy składania wydania."""
        return OUTPUT_ROOT / f".{self.name}{BUILD_SUFFIX}"


CLASSIC_PLUGIN_SOURCES: tuple[str, ...] = ("plugins/*.py", "plugins/classic/*.py")
PLUGIN_SOURCES: tuple[str, ...] = (
    *CLASSIC_PLUGIN_SOURCES,
    "plugins/deep_learning/*.py",
    "plugins/deep_learning/checkpoints/hidden64.pt",
)
PLUGIN_TEST_SOURCES: tuple[str, ...] = ("LICENSE", "test.py", "test_plugin.py", "src/example.png", "src/logo.png")
ALGORITHM_DOCS: tuple[str, ...] = ("docs/README.md", "docs/[0-9][0-9]_*.md")
PROJECT_DOCS: tuple[str, ...] = ("docs/0[1-5]_*.md", "docs/07_*.md", "docs/08_*.md", "docs/10_*.md")
"""Opisy zestawu projektowego; pozostałe (HiDDeN, DWT-Haar-SVD) dotyczą wtyczek spoza ``WMBench``."""
PROJECT_USER_PLUGINS: tuple[str, ...] = ("cocoa", "dct_stdm", "nblind_dwt_svd")
PROJECT_PREFIX: str = "proj_"
"""Początek nazw presetów i zapisanych sesji zestawu projektowego."""
DWT_DESIGN_DOC: str = "docs/Opracowanie_autorskiego_algorytmu.md"
DOWNLOADED_HIDDEN_WEIGHTS: str = "plugins/deep_learning/checkpoints/hidden_replicate.pth"

RELEASES: dict[str, Release] = {
    "wmbench": Release(
        name="WMBench",
        readme="README_WMBench.md",
        required=(
            *PLUGIN_TEST_SOURCES,
            "cli/*.py",
            "core/*.py",
            "core/checkpoints/dl_adv_generator.pt",
            "gui/*.py",
            "gui/theme.css",
            "gui/.streamlit/config.toml",
            "gui/views/*.py",
            *CLASSIC_PLUGIN_SOURCES,
            *(f"workspace/plugins/{key}_plugin.py" for key in PROJECT_USER_PLUGINS),
            f"workspace/presets/{PROJECT_PREFIX}*.json",
            *PROJECT_DOCS,
            DWT_DESIGN_DOC,
        ),
        optional=("core/checkpoints/bmshj2018-factorized-prior-*.pth.tar", "workspace/payloads/*"),
        trees=("workspace/datasets", f"workspace/saved/{PROJECT_PREFIX}*"),
        empty_dirs=(
            "workspace/datasets",
            "workspace/payloads",
            "workspace/plugins",
            "workspace/presets",
            "workspace/uploads",
            "workspace/current",
            "workspace/previous",
            "workspace/saved",
            "workspace/logs",
        ),
        requirements=None,
        docs_readme="README_WMBench_docs.md",
    ),
    "sdk": Release(
        name="WATERapp_SDK",
        readme="README_SDK.md",
        required=(
            *PLUGIN_TEST_SOURCES,
            "core/__init__.py",
            "core/attack_mgr.py",
            "core/engine.py",
            "core/image_mgr.py",
            "core/metrics.py",
            "core/payload_mgr.py",
            "core/storage_mgr.py",
            *PLUGIN_SOURCES,
            *ALGORITHM_DOCS,
        ),
        optional=(DOWNLOADED_HIDDEN_WEIGHTS,),
        trees=(),
        empty_dirs=("workspace/plugins", "workspace/logs"),
        requirements=SDK_REQUIREMENTS,
    ),
}


@dataclass
class Manifest:
    """Pliki wydania (ścieżka względna → źródło) i ostrzeżenia o brakujących danych opcjonalnych."""

    files: dict[str, Path]
    warnings: list[str]


def collect_manifest(release: Release) -> Manifest:
    """Lista plików wydania z wzorców ``required``, ``optional`` i drzew ``trees``.

    Raises:
        BuildError: Wymagany wzorzec nie dopasował żadnego pliku albo brak szablonu README z ``deploy/``.
    """
    files: dict[str, Path] = {}
    warnings: list[str] = []
    for pattern in release.required:
        matches = _matching_files(pattern)
        if not matches:
            raise BuildError(f"{release.name}: brak wymaganego pliku dla wzorca {pattern}.")
        files.update(matches)
    for pattern in release.optional:
        matches = _matching_files(pattern)
        if not matches:
            warnings.append(f"brak pliku opcjonalnego {pattern} – wydanie powstaje bez niego")
        files.update(matches)
    for tree in release.trees:
        matches = _tree_files(tree)
        if not matches:
            warnings.append(f"brak danych w {tree}/ – wydanie ma pusty katalog")
        files.update(matches)
    templates = {"README.md": release.readme}
    if release.docs_readme is not None:
        templates["docs/README.md"] = release.docs_readme
    for relative, template in templates.items():
        source = TEMPLATES_DIR / template
        if not source.is_file():
            raise BuildError(f"{release.name}: brak README wydania {source.relative_to(REPO_ROOT).as_posix()}.")
        files[relative] = source
    return Manifest(files, warnings)


def _matching_files(pattern: str) -> dict[str, Path]:
    return {
        path.relative_to(REPO_ROOT).as_posix(): path
        for path in sorted(REPO_ROOT.glob(pattern))
        if path.is_file() and not _is_ignored(path)
    }


def _tree_roots(tree: str) -> list[Path]:
    return [path for path in sorted(REPO_ROOT.glob(tree)) if path.is_dir()]


def _tree_files(tree: str) -> dict[str, Path]:
    return {
        path.relative_to(REPO_ROOT).as_posix(): path
        for root in _tree_roots(tree)
        for path in sorted(root.rglob("*"))
        if path.is_file() and not _is_ignored(path)
    }


def _is_ignored(path: Path) -> bool:
    parts = path.relative_to(REPO_ROOT).parts
    return any(Path(part).match(pattern) for part in parts for pattern in IGNORED_PATTERNS)


def release_requirements(selected: frozenset[str] | None) -> str:
    """Treść ``requirements.txt`` wydania: wiersze pakietów z ``requirements.txt`` repozytorium bez komentarzy.

    Raises:
        BuildError: Pakiet z ``selected`` nie występuje w ``requirements.txt`` repozytorium.
    """
    lines: list[str] = []
    found: set[str] = set()
    for raw_line in REQUIREMENTS_FILE.read_text(encoding="utf-8").splitlines():
        requirement = raw_line.split("#", 1)[0].strip()
        if not requirement:
            continue
        package = re.split(r"[<>=!~\[;\s]", requirement, maxsplit=1)[0]
        if package in DEVELOPMENT_REQUIREMENTS or (selected is not None and package not in selected):
            continue
        found.add(package)
        lines.append(requirement)
    missing = sorted((selected or frozenset()) - found)
    if missing:
        raise BuildError(f"Pakiety wydania spoza requirements.txt: {', '.join(missing)}.")
    header = "# Zależności wydania (Python 3.12): pip install -r requirements.txt"
    return "\n".join([header, *lines]) + "\n"


def find_traces(root: Path) -> list[str]:
    """Wiersze plików tekstowych wydania z dokumentem spoza wydania albo dopasowaniem któregoś z ``TRACE_PATTERNS``."""
    documents = tuple(path.name for path in root.rglob("*.md"))
    findings: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), start=1):
            if _has_unknown_document(line, documents) or any(pattern.search(line) for pattern in TRACE_PATTERNS):
                findings.append(f"{path.relative_to(root).as_posix()}:{number}: {line.strip()[:160]}")
    return findings


def _has_unknown_document(line: str, documents: tuple[str, ...]) -> bool:
    # Nazwa dokumentu ze spacją daje dopasowanie tylko końcówki, stąd porównanie przyrostka.
    references = DOCUMENT_REFERENCE.findall(line)
    return any(not any(document.endswith(reference) for document in documents) for reference in references)


def build(release: Release, force: bool) -> Manifest:
    """Składa wydanie w folderze tymczasowym, sprawdza ślady pracy i przenosi je do folderu docelowego.

    Raises:
        BuildError: Folder docelowy istnieje bez ``force``, brak wymaganego pliku albo ślad pracy.
    """
    _require_outside_repository(release.target)
    if release.target.exists() and not force:
        raise BuildError(f"{release.target} już istnieje; użyj --force, aby go zastąpić.")
    manifest = collect_manifest(release)
    print(f"{release.name}: składanie w {release.build_dir}", flush=True)
    if release.build_dir.exists():
        _remove_tree(release.build_dir)
    try:
        _copy_files(manifest, release.build_dir)
        for directory in release.empty_dirs:
            (release.build_dir / directory).mkdir(parents=True, exist_ok=True)
        requirements = release_requirements(release.requirements)
        (release.build_dir / "requirements.txt").write_text(requirements, encoding="utf-8")
        traces = find_traces(release.build_dir)
        if traces:
            raise BuildError(f"{release.name}: ślady pracy w plikach wydania:\n  " + "\n  ".join(traces))
    except BaseException:
        _remove_tree(release.build_dir)
        raise
    if release.target.exists():
        _remove_tree(release.target)
    release.build_dir.rename(release.target)
    return manifest


def _require_outside_repository(target: Path) -> None:
    resolved = target.resolve()
    if resolved == REPO_ROOT or REPO_ROOT in resolved.parents:
        raise BuildError(f"Folder wydania {resolved} leży w repozytorium {REPO_ROOT}.")


def _copy_files(manifest: Manifest, destination: Path) -> None:
    total = len(manifest.files)
    for index, (relative, source) in enumerate(manifest.files.items(), start=1):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if relative.startswith("docs/"):
            _copy_document(source, target)
        else:
            shutil.copy2(source, target)
        if index % 1000 == 0 or index == total:
            print(f"  skopiowano {index}/{total} plików", flush=True)


def _copy_document(source: Path, target: Path) -> None:
    """Kopiuje opis algorytmu bez końcowej sekcji ``INTERNAL_SECTION``."""
    text = source.read_text(encoding="utf-8")
    target.write_text(text.partition(INTERNAL_SECTION)[0].rstrip() + "\n", encoding="utf-8", newline="\n")


def _remove_tree(path: Path) -> None:
    # Pliki tylko do odczytu (np. kopie z atrybutem Windows) blokują rmtree; zdjęcie atrybutu i ponowna próba.
    def make_writable_and_retry(function: Callable[[str], object], failed_path: str, _error: BaseException) -> None:
        Path(failed_path).chmod(0o700)
        function(failed_path)

    shutil.rmtree(path, onexc=make_writable_and_retry)


def describe(release: Release, manifest: Manifest) -> str:
    """Jednowierszowe podsumowanie wydania: liczba plików, rozmiar i folder docelowy."""
    return f"{release.name}: {len(manifest.files)} plików, {_gigabytes(manifest.files.values())} → {release.target}"


def summary_lines(release: Release, manifest: Manifest) -> list[str]:
    """Skład wydania do ``--dry-run``: każdy plik osobno, a drzewa ``trees`` jako liczba plików i rozmiar.

    Plik w podkatalogu drzewa liczony jest w grupie tego podkatalogu, plik leżący wprost w drzewie – w grupie drzewa.
    """
    lines: list[str] = []
    grouped: dict[str, list[Path]] = {}
    roots = [root.relative_to(REPO_ROOT).as_posix() for tree in release.trees for root in _tree_roots(tree)]
    for relative, source in manifest.files.items():
        tree = next((root for root in roots if relative.startswith(f"{root}/")), None)
        if tree is None:
            lines.append(f"  {relative}")
            continue
        parts = relative.split("/")
        depth = tree.count("/") + 1
        group = "/".join(parts[: depth + 1]) if len(parts) > depth + 1 else tree
        grouped.setdefault(group, []).append(source)
    for subfolder, sources in grouped.items():
        lines.append(f"  {subfolder}/ ({len(sources)} plików, {_gigabytes(sources)})")
    return lines


def _gigabytes(paths: Iterable[Path]) -> str:
    return f"{sum(path.stat().st_size for path in paths) / 1024**3:.2f} GB"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Budowa wydań WMBench i WATERapp_SDK w katalogu nadrzędnym.")
    parser.add_argument(
        "releases",
        nargs="*",
        metavar="{wmbench,sdk,all}",
        help="Wydania do zbudowania (domyślnie all).",
    )
    parser.add_argument("--force", action="store_true", help="Zastąp istniejący folder wydania.")
    parser.add_argument("--dry-run", action="store_true", help="Wypisz skład wydań bez kopiowania.")
    args = parser.parse_args(argv)
    unknown = sorted(set(args.releases) - {*RELEASES, ALL_RELEASES})
    if unknown:
        parser.error(f"nieznane wydanie: {', '.join(unknown)} (dostępne: {', '.join([*RELEASES, ALL_RELEASES])})")
    return args


def selected_releases(names: Iterable[str]) -> list[Release]:
    """Wydania w kolejności ``RELEASES``; brak nazw albo ``all`` wybiera wszystkie."""
    chosen = set(names) or {ALL_RELEASES}
    return [release for key, release in RELEASES.items() if ALL_RELEASES in chosen or key in chosen]


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    args = parse_args(argv)
    try:
        for release in selected_releases(args.releases):
            if args.dry_run:
                manifest = collect_manifest(release)
                print("\n".join(summary_lines(release, manifest)))
            else:
                manifest = build(release, args.force)
            for warning in manifest.warnings:
                print(f"  UWAGA: {warning}")
            print(describe(release, manifest), flush=True)
    except BuildError as error:
        print(f"BŁĄD: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
