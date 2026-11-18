"""Interfejs wiersza poleceń WATERapp (Typer + Rich).

Specyfikacja: ``02_ARCHITECTURE.md`` §2 (etapy, składnia ``--attack``) i §4 (równoważność
GUI i CLI). Każda komenda to jedno wywołanie ``core.engine`` lub ``core.storage_mgr``
oraz prezentacja wyniku w tabelach Rich; obliczenia wykonuje wyłącznie ``core``.

Uruchomienie z korzenia repozytorium: ``python -m cli.cli_app <komenda>``.

Składnia opcji:
    ``--plugin dct`` lub ``--plugin dct:quant_scale=1.0,inny=2`` (klucz albo ścieżka
    wtyczki, opcjonalnie nadpisane hiperparametry z ``PLUGIN_CONFIG["params"]``).
    ``--attack jpeg:quality=50`` lub kaskada ``--attack jpeg:quality=50+gaussian_noise:sigma=5``.
"""

import math
from enum import StrEnum
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any

import pandas as pd
import typer
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

from core import attack_mgr, engine, metrics, payload_mgr, storage_mgr

PLUGIN_NAME_SEPARATOR: str = ":"
PLUGIN_PARAM_SEPARATOR: str = ","
PLUGIN_VALUE_SEPARATOR: str = "="

RESULT_DISPLAY_COLUMNS: tuple[str, ...] = (
    "image",
    "plugin",
    "params",
    "attack",
    "attack_params",
    "capacity_bits",
    "psnr",
    "ssim",
    "ber",
    "ncc",
    "passed",
)
SUMMARY_DISPLAY_METRICS: tuple[str, ...] = ("psnr", "ssim", "ber", "ncc", "embed_time_s", "extract_time_s")
METRIC_DECIMALS: dict[str, int] = {
    "psnr": 2,
    "ssim": 4,
    "ber": 4,
    "ncc": 4,
    "bpp": 5,
    "embed_time_s": 4,
    "extract_time_s": 4,
}
MISSING_VALUE: str = "—"

USER_INPUT_ERRORS: tuple[type[Exception], ...] = (
    ValueError,
    KeyError,
    FileNotFoundError,
    FileExistsError,
    TypeError,
)

ProfileName = StrEnum("ProfileName", {name: name for name in sorted(payload_mgr.PROFILES)})
PayloadMode = StrEnum("PayloadMode", {mode: mode for mode in (engine.PAYLOAD_LOGO, engine.PAYLOAD_RANDOM)})
DEFAULT_PROFILE = ProfileName(engine.DEFAULT_PROFILE)

PLUGIN_HELP = "Wtyczka: klucz (dct) lub ścieżka, opcjonalnie z parametrami: dct:quant_scale=1.0. Opcja powtarzalna."
ATTACK_HELP = (
    "Atak lub kaskada: jpeg:quality=50, jpeg:quality=50+gaussian_noise:sigma=5. Opcja powtarzalna. "
    f"Ataki: {', '.join(attack_mgr.attack_names())}."
)
PROFILE_HELP = "Profil ładunku: A = 1024 bity (logo 32x32), B = 4096 bitów (logo 64x64)."
PAYLOAD_HELP = "Źródło ładunku: logo (plik --logo) albo random (ziarno --seed)."
LOGO_HELP = "Plik logo dla trybu logo (domyślnie src/logo.png)."
SEED_HELP = "Ziarno trybu random."

app = typer.Typer(
    name="waterapp",
    help="WMBench-ET: osadzanie, ataki, ekstrakcja i ocena cyfrowych znaków wodnych.",
    no_args_is_help=True,
    add_completion=False,
)
session_app = typer.Typer(help="Sesja robocza workspace/current/ i sesje zapisane w workspace/saved/.", no_args_is_help=True)
app.add_typer(session_app, name="session")

console = Console()


@app.command("plugins")
def list_plugins() -> None:
    """Lista wykrytych wtyczek z deklaracjami PLUGIN_CONFIG."""
    with _user_errors():
        discovered = engine.discover_plugins()
    table = Table(title="Wtyczki", show_lines=True)
    for column in ("klucz", "nazwa", "ścieżka", "domena", "przestrzeń", "profile", "pojemność [bit]", "ślepa", "params"):
        table.add_column(column)
    for key, info in discovered.items():
        config = info.config
        table.add_row(
            key,
            str(config["name"]),
            info.path,
            str(config["domain"]),
            ", ".join(config["supported_colorspaces"]),
            ", ".join(config["supported_profiles"]),
            str(info.max_capacity_bits),
            _yes_no(info.is_blind),
            _format_params(info.default_params()),
        )
    console.print(table)
    if not discovered:
        console.print("[yellow]Nie wykryto żadnej wtyczki; szczegóły w workspace/logs/app_errors.jsonl.[/yellow]")


@app.command("embed")
def embed_command(
    source: Annotated[Path, typer.Argument(help="Obraz albo folder obrazów.")],
    plugins: Annotated[list[str], typer.Option("--plugin", "-p", help=PLUGIN_HELP)],
    profile: Annotated[ProfileName, typer.Option("--profile", help=PROFILE_HELP)] = DEFAULT_PROFILE,
    payload: Annotated[PayloadMode, typer.Option("--payload", help=PAYLOAD_HELP)] = PayloadMode(engine.PAYLOAD_LOGO),
    logo: Annotated[Path | None, typer.Option("--logo", help=LOGO_HELP)] = None,
    seed: Annotated[int, typer.Option("--seed", help=SEED_HELP)] = payload_mgr.DEFAULT_RANDOM_SEED,
) -> None:
    """Etap embed: nowa analiza w workspace/current/ (0_cover/, 1_embedded/, manifest.json)."""
    with _user_errors(), _progress_bar("embed") as on_progress:
        report = engine.embed(
            source,
            _parse_plugin_options(plugins),
            profile=profile.value,
            payload_mode=payload.value,
            logo=logo,
            seed=seed,
            on_progress=on_progress,
        )
    _print_stage_outputs(report)
    _finish(report.errors)


@app.command("attack")
def attack_command(
    attacks: Annotated[list[str], typer.Option("--attack", "-a", help=ATTACK_HELP)],
    file: Annotated[Path | None, typer.Option("--file", help="Pojedynczy plik zamiast całego 1_embedded/.")] = None,
) -> None:
    """Etap attack: każdy obraz z 1_embedded/ (lub --file) × każdy atak → 2_attacked/."""
    with _user_errors(), _progress_bar("attack") as on_progress:
        report = engine.attack(attacks, source=file, on_progress=on_progress)
    _print_stage_outputs(report)
    _finish(report.errors)


@app.command("extract")
def extract_command(
    file: Annotated[Path | None, typer.Option("--file", help="Plik spoza sesji; wymaga --plugin, --profile i --logo.")] = None,
    plugin: Annotated[str | None, typer.Option("--plugin", "-p", help="Wtyczka dla --file (składnia jak w embed).")] = None,
    profile: Annotated[ProfileName, typer.Option("--profile", help=PROFILE_HELP)] = DEFAULT_PROFILE,
    logo: Annotated[Path | None, typer.Option("--logo", help="Logo osadzone w pliku --file (ładunek odniesienia).")] = None,
    cover: Annotated[Path | None, typer.Option("--cover", help="Oryginalny nośnik dla wtyczki nieślepej (--file).")] = None,
) -> None:
    """Etap extract z oceną: 1_embedded/ (none) i 2_attacked/ → 3_extracted/ i results.csv.

    Z opcją --file: ekstrakcja ze wskazanego pliku spoza sesji bez zmiany workspace/current/.
    """
    if file is None:
        if plugin is not None or logo is not None or cover is not None:
            raise typer.BadParameter("Opcje --plugin, --logo i --cover dotyczą wyłącznie ekstrakcji z --file.")
        with _user_errors(), _progress_bar("extract") as on_progress:
            report = engine.extract(on_progress=on_progress)
        _print_results(report.results)
        _print_results_location()
        _finish(report.errors)
        return

    if plugin is None or logo is None:
        raise typer.BadParameter("Ekstrakcja z --file wymaga opcji --plugin i --logo.")
    with _user_errors():
        extraction = engine.extract_file(file, _parse_plugin_option(plugin), profile.value, logo, cover)
    _print_file_extraction(file, extraction)


@app.command("run")
def run_command(
    image: Annotated[Path, typer.Argument(help="Pojedynczy obraz.")],
    plugins: Annotated[list[str], typer.Option("--plugin", "-p", help=PLUGIN_HELP)],
    attacks: Annotated[list[str] | None, typer.Option("--attack", "-a", help=ATTACK_HELP)] = None,
    profile: Annotated[ProfileName, typer.Option("--profile", help=PROFILE_HELP)] = DEFAULT_PROFILE,
    payload: Annotated[PayloadMode, typer.Option("--payload", help=PAYLOAD_HELP)] = PayloadMode(engine.PAYLOAD_LOGO),
    logo: Annotated[Path | None, typer.Option("--logo", help=LOGO_HELP)] = None,
    seed: Annotated[int, typer.Option("--seed", help=SEED_HELP)] = payload_mgr.DEFAULT_RANDOM_SEED,
) -> None:
    """Analiza pojedyncza: embed → attack → extract (z oceną) dla jednego obrazu."""
    with _user_errors(), console.status("Potok embed → attack → extract…"):
        report = engine.run(
            image,
            _parse_plugin_options(plugins),
            attacks or [],
            profile=profile.value,
            payload_mode=payload.value,
            logo=logo,
            seed=seed,
        )
    _print_results(report.results)
    _print_results_location()
    _finish(report.errors)


@app.command("benchmark")
def benchmark_command(
    folder: Annotated[Path, typer.Argument(help="Folder obrazów.")],
    plugins: Annotated[list[str], typer.Option("--plugin", "-p", help=PLUGIN_HELP)],
    attacks: Annotated[list[str] | None, typer.Option("--attack", "-a", help=ATTACK_HELP)] = None,
    profile: Annotated[ProfileName, typer.Option("--profile", help=PROFILE_HELP)] = DEFAULT_PROFILE,
    payload: Annotated[PayloadMode, typer.Option("--payload", help=PAYLOAD_HELP)] = PayloadMode(engine.PAYLOAD_RANDOM),
    logo: Annotated[Path | None, typer.Option("--logo", help=LOGO_HELP)] = None,
    seed: Annotated[int, typer.Option("--seed", help=SEED_HELP)] = payload_mgr.DEFAULT_RANDOM_SEED,
) -> None:
    """Analiza statystyczna: folder obrazów × wtyczki × ataki, z raportem zbiorczym."""
    with _user_errors(), _progress_bar("benchmark") as on_progress:
        report = engine.benchmark(
            folder,
            _parse_plugin_options(plugins),
            attacks or [],
            profile=profile.value,
            payload_mode=payload.value,
            logo=logo,
            seed=seed,
            on_progress=on_progress,
        )
    if not report.results.empty:
        _print_summary(metrics.summarize_results(report.results), "Raport zbiorczy (benchmark)")
    _print_results_location()
    _finish(report.errors)


@app.command("report")
def report_command(
    session: Annotated[
        str | None, typer.Option("--session", "-s", help="Nazwa sesji z workspace/saved/ (domyślnie bieżąca).")
    ] = None,
) -> None:
    """Raport zbiorczy z results.csv: średnia, odchylenie standardowe i n w grupach."""
    with _user_errors():
        session_dir = storage_mgr.current_dir() if session is None else _existing_saved_session(session)
        summary = metrics.summarize_results(storage_mgr.read_results(session_dir))
    _print_summary(summary, f"Raport zbiorczy: {session or storage_mgr.CURRENT_DIR_NAME}")


@session_app.command("status")
def session_status() -> None:
    """Stan bieżącej sesji: manifest, liczba obrazów w etapach, liczba wierszy wyników."""
    with _user_errors():
        status = storage_mgr.current_status()
    manifest = status["manifest"]
    if manifest is None:
        console.print("Bieżąca sesja jest pusta (brak manifest.json).")
    else:
        _print_manifest(manifest)
    stages = Table(title="Katalogi etapów")
    stages.add_column("etap")
    stages.add_column("pliki", justify="right")
    for stage, count in status["stages"].items():
        stages.add_row(stage, str(count))
    stages.add_row(storage_mgr.RESULTS_NAME, f"{status['result_rows']} wierszy")
    console.print(stages)


@session_app.command("save")
def session_save(
    name: Annotated[str, typer.Argument(help="Nazwa sesji w workspace/saved/.")],
    overwrite: Annotated[bool, typer.Option("--overwrite", help="Nadpisz istniejącą sesję o tej nazwie.")] = False,
) -> None:
    """Zapisuje bieżącą sesję jako workspace/saved/<nazwa>/."""
    with _user_errors():
        target = storage_mgr.save_session(name, overwrite=overwrite)
    console.print(f"[green]Zapisano sesję:[/green] {target}")


@session_app.command("clear")
def session_clear() -> None:
    """Czyści bieżącą sesję workspace/current/."""
    with _user_errors():
        storage_mgr.clear_current()
    console.print(f"[green]Wyczyszczono:[/green] {storage_mgr.current_dir()}")


@session_app.command("list")
def session_list() -> None:
    """Lista sesji zapisanych w workspace/saved/."""
    with _user_errors():
        names = storage_mgr.list_saved_sessions()
    if not names:
        console.print("Brak zapisanych sesji.")
        return
    table = Table(title="Zapisane sesje")
    table.add_column("nazwa")
    for name in names:
        table.add_row(name)
    console.print(table)


def _parse_plugin_options(options: Sequence[str]) -> list[tuple[str, dict[str, str]]]:
    return [_parse_plugin_option(option) for option in options]


def _parse_plugin_option(option: str) -> tuple[str, dict[str, str]]:
    """Rozdziela ``klucz:param=wartość,param=wartość`` na identyfikator wtyczki i nadpisania.

    Separatorem jest ostatni dwukropek, po którym występuje ``=``, aby ścieżka
    z literą dysku (``D:/…/dct_plugin.py``) nie była mylona z listą parametrów.
    """
    identifier, separator, raw_params = option.rpartition(PLUGIN_NAME_SEPARATOR)
    if not separator or PLUGIN_VALUE_SEPARATOR not in raw_params:
        return option.strip(), {}
    overrides: dict[str, str] = {}
    for assignment in filter(None, (part.strip() for part in raw_params.split(PLUGIN_PARAM_SEPARATOR))):
        name, has_value, value = assignment.partition(PLUGIN_VALUE_SEPARATOR)
        if not has_value or not name.strip():
            raise typer.BadParameter(f"Parametr wtyczki musi mieć postać nazwa=wartość, otrzymano: {assignment!r}.")
        overrides[name.strip()] = value.strip()
    return identifier.strip(), overrides


def _existing_saved_session(name: str) -> Path:
    session_dir = storage_mgr.saved_session_dir(name)
    if not session_dir.is_dir():
        raise FileNotFoundError(f"Zapisana sesja {name!r} nie istnieje; dostępne: {storage_mgr.list_saved_sessions()}.")
    return session_dir


@contextmanager
def _user_errors() -> Iterator[None]:
    """Zamienia wyjątek błędnych danych wejściowych na komunikat i kod wyjścia 1."""
    try:
        yield
    except USER_INPUT_ERRORS as error:
        message = error.args[0] if isinstance(error, KeyError) and error.args else error
        console.print(f"[bold red]Błąd ({type(error).__name__}):[/bold red] {message}")
        raise typer.Exit(code=1) from error


@contextmanager
def _progress_bar(description: str) -> Iterator[Callable[[int, int], None]]:
    """Pasek postępu Rich zasilany funkcją zwrotną ``on_progress(done, total)`` silnika."""
    columns = (TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn(), TimeElapsedColumn())
    with Progress(*columns, console=console, transient=True) as progress:
        task = progress.add_task(description, total=None)

        def on_progress(done: int, total: int) -> None:
            progress.update(task, completed=done, total=total)

        yield on_progress


def _finish(errors: Sequence[str]) -> None:
    """Wypisuje błędy kombinacji zarejestrowane w ``app_errors.jsonl``; kod wyjścia 1, gdy wystąpiły."""
    if not errors:
        return
    console.print(f"[bold yellow]Błędy ({len(errors)}), szczegóły w {storage_mgr.errors_log_path()}:[/bold yellow]")
    for error in errors:
        console.print(f"  [yellow]{error}[/yellow]", markup=False, highlight=False)
    raise typer.Exit(code=1)


def _print_stage_outputs(report: engine.StageReport) -> None:
    directory = report.outputs[0].parent if report.outputs else storage_mgr.current_dir()
    console.print(f"[green]Etap {report.stage}:[/green] {directory} (zapisane pliki: {len(report.outputs)})")


def _print_results_location() -> None:
    console.print(f"Wyniki: {storage_mgr.results_path(storage_mgr.current_dir())}")


def _print_results(results: pd.DataFrame) -> None:
    if results.empty:
        console.print("[yellow]Brak wierszy wyników.[/yellow]")
        return
    table = Table(title=f"Wyniki ({len(results)} wierszy)")
    for column in RESULT_DISPLAY_COLUMNS:
        table.add_column(column, justify="right" if column in METRIC_DECIMALS or column == "capacity_bits" else "left")
    for row in results.itertuples(index=False):
        values = row._asdict()
        table.add_row(*(_format_cell(column, values[column]) for column in RESULT_DISPLAY_COLUMNS))
    console.print(table)


def _print_summary(summary: pd.DataFrame, title: str) -> None:
    if summary.empty:
        console.print("[yellow]Brak wierszy wyników do podsumowania.[/yellow]")
        return
    table = Table(title=f"{title}: średnia ± odchylenie standardowe (n)")
    for column in metrics.SUMMARY_GROUP_COLUMNS:
        table.add_column(column)
    table.add_column(metrics.SUMMARY_COUNT_COLUMN, justify="right")
    for metric in SUMMARY_DISPLAY_METRICS:
        table.add_column(metric, justify="right")
    for row in summary.to_dict(orient="records"):
        cells = [str(row[column]) for column in metrics.SUMMARY_GROUP_COLUMNS]
        cells.append(str(row[metrics.SUMMARY_COUNT_COLUMN]))
        cells.extend(_format_mean_std(metric, row[f"{metric}_mean"], row[f"{metric}_std"]) for metric in SUMMARY_DISPLAY_METRICS)
        table.add_row(*cells)
    console.print(table)


def _print_file_extraction(file: Path, extraction: engine.FileExtraction) -> None:
    table = Table(title=f"Ekstrakcja z pliku: {file}")
    table.add_column("pole")
    table.add_column("wartość", justify="right")
    table.add_row("plugin", extraction.plugin)
    table.add_row("params", _format_params(extraction.params))
    table.add_row("profile", extraction.profile)
    table.add_row("capacity_bits", str(extraction.capacity_bits))
    table.add_row("ber", _format_cell("ber", extraction.ber))
    table.add_row("ncc", _format_cell("ncc", extraction.ncc))
    table.add_row("extract_time_s", _format_cell("extract_time_s", extraction.extract_time_s))
    console.print(table)


def _print_manifest(manifest: dict[str, Any]) -> None:
    table = Table(title=storage_mgr.MANIFEST_NAME, show_header=False)
    table.add_column("pole")
    table.add_column("wartość")
    table.add_row("created", str(manifest.get("created", "")))
    table.add_row("mode", str(manifest.get("mode", "")))
    table.add_row("profile", str(manifest.get("profile", "")))
    table.add_row("payload", _format_params(manifest.get("payload", {})))
    table.add_row("images", "\n".join(manifest.get("images", [])))
    table.add_row(
        "plugins",
        "\n".join(f"{plugin['path']} {_format_params(plugin['params'])}" for plugin in manifest.get("plugins", [])),
    )
    table.add_row("attacks", "\n".join(_format_cascade(cascade) for cascade in manifest.get("attacks", [])) or "none")
    table.add_row("stages_done", ", ".join(manifest.get("stages_done", [])))
    console.print(table)


def _format_cascade(cascade: Sequence[dict[str, Any]]) -> str:
    return "+".join(f"{step['name']}:{_format_params(step['params'])}" for step in cascade)


def _format_params(params: dict[str, Any]) -> str:
    return ",".join(f"{name}={value}" for name, value in params.items())


def _format_cell(column: str, value: Any) -> str:
    if column == "passed":
        return _yes_no(_as_bool(value))
    if column in METRIC_DECIMALS:
        return _format_number(value, METRIC_DECIMALS[column])
    return str(value)


def _format_mean_std(metric: str, mean: Any, std: Any) -> str:
    decimals = METRIC_DECIMALS[metric]
    return f"{_format_number(mean, decimals)} ± {_format_number(std, decimals)}"


def _format_number(value: Any, decimals: int) -> str:
    number = float(value)
    if math.isnan(number):
        return MISSING_VALUE
    if math.isinf(number):
        return "∞" if number > 0 else "-∞"
    return f"{number:.{decimals}f}"


def _as_bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def _yes_no(value: bool) -> str:
    return "tak" if value else "nie"


if __name__ == "__main__":
    app()
