"""Rich terminal interface for JCT semantic code search."""

import gzip
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from rich import box
from rich.console import Console
from rich.markdown import Markdown
from rich.live import Live
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
)
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

console = Console()

QUERY_COLORS = [
    "bright_green",
    "bright_yellow",
    "bright_magenta",
    "bright_blue",
    "bright_red",
]


def _copy_to_clipboard(code: str) -> bool:
    """Copy text to the system clipboard when a clipboard utility is available."""
    if sys.platform == "win32":
        commands = [["clip"]]
    elif sys.platform == "darwin":
        commands = [["pbcopy"]]
    else:
        commands = [
            ["wl-copy"],
            ["xclip", "-selection", "clipboard"],
            ["xsel", "--clipboard", "--input"],
        ]

    for command in commands:
        try:
            result = subprocess.run(
                command,
                input=code,
                text=True,
                capture_output=True,
                check=False,
            )
        except (FileNotFoundError, OSError):
            continue

        if result.returncode == 0:
            return True

    return False


def display_code(
    code: str,
    title: str = "PYTHON CODE",
    language: str = "python",
    interactive_copy: bool = True,
) -> None:
    """Display syntax-highlighted code and optionally offer clipboard copying."""
    if not code.strip():
        return

    clean_code = code.rstrip()

    syntax = Syntax(
        clean_code,
        language,
        theme="monokai",
        line_numbers=True,
        word_wrap=True,
        indent_guides=True,
    )

    console.print(
        Panel(
            syntax,
            title=f"[bold green]{title}[/bold green]",
            border_style="green",
            padding=(1, 2),
        )
    )

    # Do not prompt when output is redirected or the command is noninteractive.
    if not interactive_copy:
        return

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return

    console.print(
        "[dim]Press C to copy this code, or press Enter to continue.[/dim]"
    )

    try:
        choice = input("> ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        console.print()
        return

    if choice == "c":
        if _copy_to_clipboard(clean_code):
            console.print(
                "[bold bright_green]SUCCESS[/bold bright_green] "
                "Code copied to the clipboard."
            )
        else:
            console.print(
                "[bold yellow]Clipboard unavailable.[/bold yellow] "
                "Select the code above and copy it manually."
            )


def display_markdown_with_code(
    answer: str,
    interactive_copy: bool = True,
) -> None:
    """Render Markdown responses and syntax-highlight fenced code blocks."""
    if not answer.strip():
        console.print("[yellow]The response was empty.[/yellow]")
        return

    # Match Markdown fenced blocks such as ```python ... ```.
    pattern = re.compile(
        r"```([^\n`]*)\n(.*?)```",
        flags=re.DOTALL,
    )

    position = 0

    for match in pattern.finditer(answer):
        preceding_text = answer[position:match.start()]

        if preceding_text.strip():
            console.print(Markdown(preceding_text))

        language = match.group(1).strip() or "python"
        code = match.group(2)

        display_code(
            code,
            title=f"CODE EXAMPLE ({language.upper()})",
            language=language,
            interactive_copy=interactive_copy,
        )

        position = match.end()

    remaining_text = answer[position:]

    if remaining_text.strip():
        console.print(Markdown(remaining_text))


def _command_center_panel(stage: str = "READY") -> Table:
    """Build the JCT command-center header and subsystem overview."""
    logo = Text()
    logo.append("JCT", style="bold bright_cyan")
    logo.append("  /  JOSEPH COOL TOOL\\n", style="bold white")
    logo.append(
        "SEMANTIC PYTHON CODE INTELLIGENCE\\n",
        style="bright_cyan",
    )
    logo.append(
        "Find implementations by what they DO, not just what they say.",
        style="italic white",
    )

    status = Table.grid(expand=True, padding=(0, 2))
    status.add_column(ratio=1)
    status.add_column(ratio=1)
    status.add_column(ratio=1)
    status.add_row(
        "[bold bright_green]● SEARCH ENGINE[/]  [dim]READY[/]",
        "[bold bright_green]● EMBEDDINGS[/]  [dim]ON DEMAND[/]",
        "[bold bright_yellow]● OLLAMA[/]  [dim]ON DEMAND[/]",
    )
    status.add_row(
        "[dim]AST-aware retrieval[/]",
        "[dim]all-MiniLM-L6-v2[/]",
        "[dim]Local AI fallback[/]",
    )
    content = Table.grid(expand=True, padding=(0, 1))
    content.add_column(ratio=1)
    content.add_row(f"[bold bright_magenta]JCT COMMAND CENTER  •  {stage}[/]")
    content.add_row(logo)
    content.add_row(status)
    return content


def _set_command_center_background() -> None:
    """Ask compatible terminals to use JCT's midnight-navy background."""
    if console.is_terminal and sys.stdout.isatty():
        # OSC 11 changes the terminal's session background (supported by
        # Windows Terminal and many modern terminal emulators).
        sys.stdout.write("\x1b]11;#05111a\x07")
        sys.stdout.flush()


def _play_cobra_startup(duration: float = 10.0) -> bool:
    """Play the silent, illustrated cobra startup animation in a real TTY.

    Frames are pre-rendered as ANSI true-color half-blocks, so playback has
    no Pillow or other runtime image dependency.
    """
    if not (console.is_terminal and sys.stdout.isatty()):
        return False

    asset = Path(__file__).parent / "assets" / "cobra_startup_frames.json.gz"
    if not asset.is_file():
        return False
    try:
        with gzip.open(asset, "rt", encoding="utf-8") as stream:
            frames = json.load(stream)
    except (OSError, json.JSONDecodeError):
        return False
    if not frames:
        return False

    # The asset contains 100 pre-rendered frames for a 10-second sequence.
    # Draw the static heading once, then repaint only the animation region.
    # Clearing the entire screen on every frame causes visible flicker in
    # Windows Terminal, especially while streaming true-colour ANSI art.
    frame_count = max(1, min(len(frames), int(round(duration * 10))))
    frame_interval = duration / frame_count
    title = "\x1b[1;38;2;103;231;190m             J C T  /  PYTHON\x1b[0m\n"
    subtitle = "\x1b[38;2;211;229;216m        SEMANTIC PYTHON CODE INTELLIGENCE\x1b[0m\n\n"
    cursor_hidden = False
    try:
        sys.stdout.write("\x1b[?25l\x1b[2J\x1b[H" + title + subtitle)
        sys.stdout.flush()
        cursor_hidden = True
        started = time.monotonic()
        last_index = -1
        while True:
            elapsed = time.monotonic() - started
            if elapsed >= duration:
                break
            # Use wall-clock deadlines rather than sleeping after each write.
            # Slow terminal rendering therefore cannot accumulate timing drift.
            index = min(frame_count - 1, int(elapsed / frame_interval))
            if index != last_index:
                frame = frames[min(index, len(frames) - 1)]
                sys.stdout.write("\x1b[3;1H" + frame + "\x1b[0m")
                if index >= frame_count - 20:
                    sys.stdout.write(
                        "\n\x1b[1;38;2;64;226;165m"
                        "             INITIALIZING JCT COMMAND CENTER"
                        "\x1b[0m\n"
                    )
                sys.stdout.flush()
                last_index = index
            remaining = started + (index + 1) * frame_interval - time.monotonic()
            if remaining > 0:
                time.sleep(min(remaining, 0.02))
        # Hold the final pose for the remainder of the launch sequence.
        sys.stdout.write("\x1b[3;1H" + frames[-1] + "\x1b[0m")
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        return False
    finally:
        if cursor_hidden:
            sys.stdout.write("\x1b[?25h\x1b[0m")
            sys.stdout.flush()
    sys.stdout.write("\x1b[2J\x1b[H")
    sys.stdout.flush()
    return True


def display_banner() -> None:
    """Display the JCT launch animation and Python command-center banner."""
    if console.is_terminal and sys.stdout.isatty():
        _set_command_center_background()
        _play_cobra_startup(duration=10.0)
    console.print()
    console.print(_command_center_panel())
    console.print(
        "[dim]JCT online  •  Search smarter. Discover behavior. Explore code.[/dim]\n"
    )


def _ollama_is_online(timeout: float = 0.25) -> bool:
    """Return whether JCT's private Ollama endpoint is responding."""
    request = urllib.request.Request(
        "http://127.0.0.1:11435/api/version",
        headers={"Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


_CPU_SAMPLE: tuple[int, int] | None = None


def _read_system_metrics() -> tuple[float | None, dict[str, float] | None]:
    """Read CPU and memory metrics using the standard library only."""
    global _CPU_SAMPLE
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class FILETIME(ctypes.Structure):
                _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]

            idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(  # type: ignore[attr-defined]
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return None, None

            def ticks(value: FILETIME) -> int:
                return (value.high << 32) | value.low

            idle_ticks = ticks(idle)
            total_ticks = ticks(kernel) + ticks(user)
            cpu = None
            if _CPU_SAMPLE is not None:
                old_total, old_idle = _CPU_SAMPLE
                total_delta = total_ticks - old_total
                idle_delta = idle_ticks - old_idle
                if total_delta > 0:
                    cpu = max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta))
            _CPU_SAMPLE = (total_ticks, idle_ticks)

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            memory = MEMORYSTATUSEX()
            memory.dwLength = ctypes.sizeof(memory)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):  # type: ignore[attr-defined]
                total = memory.ullTotalPhys / (1024 ** 3)
                used = (memory.ullTotalPhys - memory.ullAvailPhys) / (1024 ** 3)
                return cpu, {"used_gb": used, "total_gb": total, "percent": float(memory.dwMemoryLoad)}
            return cpu, None
        except (AttributeError, OSError, TypeError, ValueError):
            return None, None

    try:
        with open("/proc/stat", encoding="ascii") as stream:
            values = [int(value) for value in stream.readline().split()[1:]]
        idle_ticks = values[3] + (values[4] if len(values) > 4 else 0)
        total_ticks = sum(values)
        cpu = None
        if _CPU_SAMPLE is not None:
            old_total, old_idle = _CPU_SAMPLE
            total_delta, idle_delta = total_ticks - old_total, idle_ticks - old_idle
            if total_delta > 0:
                cpu = max(0.0, min(100.0, 100.0 * (total_delta - idle_delta) / total_delta))
        _CPU_SAMPLE = (total_ticks, idle_ticks)
        memory_values: dict[str, int] = {}
        with open("/proc/meminfo", encoding="ascii") as stream:
            for line in stream:
                key, value, *_ = line.replace(":", "").split()
                if key in {"MemTotal", "MemAvailable"}:
                    memory_values[key] = int(value)
        total = memory_values["MemTotal"] / (1024 ** 2)
        available = memory_values["MemAvailable"] / (1024 ** 2)
        used = total - available
        return cpu, {"used_gb": used, "total_gb": total, "percent": 100.0 * used / total}
    except (OSError, KeyError, ValueError, IndexError):
        return None, None


def _system_snapshot() -> dict[str, Any]:
    """Collect real, best-effort process and local-runtime metrics."""
    cpu, memory = _read_system_metrics()
    return {
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "ollama": _ollama_is_online(),
        "cpu": cpu,
        "memory": memory,
    }


def _metric_bar(percent: float | None, width: int = 12) -> str:
    """Render a compact text progress bar for measured system metrics."""
    if percent is None:
        return "[dim]not available[/]"
    filled = max(0, min(width, round(width * percent / 100)))
    return f"[bright_green]{'▰' * filled}[/][dim]{'▱' * (width - filled)}[/] [white]{percent:.0f}%[/]"


def _live_system_panel(snapshot: dict[str, Any]) -> Table:
    """Render a borderless live system summary from measured values."""
    table = Table.grid(expand=True, padding=(0, 1))
    table.add_column(style="bold bright_cyan", width=12)
    table.add_column(ratio=1)
    memory = snapshot.get("memory")
    memory_text = (
        f"{memory['used_gb']:.1f} / {memory['total_gb']:.1f} GB  "
        f"({_metric_bar(memory['percent'], 8)})"
        if memory else "Unavailable"
    )
    ollama_text = (
        "[bold bright_green]● ONLINE[/]"
        if snapshot["ollama"] else "[bold yellow]● ON DEMAND / OFFLINE[/]"
    )
    table.add_row("LIVE SYSTEM", f"[bold bright_cyan]●[/]  [bold]SYSTEM MONITOR[/]  [dim]{snapshot['timestamp']}[/]")
    table.add_row("CPU", _metric_bar(snapshot.get("cpu")))
    table.add_row("MEMORY", memory_text)
    table.add_row("OLLAMA", ollama_text)
    return table


class _LiveMonitorRenderable:
    """Rich renderable that samples real system state on each refresh."""
    def __rich_console__(self, render_console, options):
        snapshot = _system_snapshot()
        yield _live_system_panel(snapshot)
        yield Panel(
            "[bright_cyan]JCT[/] is monitoring this computer and its private Ollama endpoint.\n"
            "Press [bold bright_yellow]Enter[/] to return to the Command Center.",
            title="[bold bright_cyan]JCT LIVE MONITOR[/]",
            border_style="bright_blue",
        )


def display_live_system_status() -> None:
    """Show a live, periodically refreshed system monitor."""
    if not (console.is_terminal and sys.stdin.isatty() and sys.stdout.isatty()):
        console.print(_live_system_panel(_system_snapshot()))
        return
    try:
        with Live(
            _LiveMonitorRenderable(),
            console=console,
            refresh_per_second=1,
            transient=True,
        ):
            console.input("\n[bold bright_cyan]Press Enter to return...[/]")
    except (EOFError, KeyboardInterrupt):
        return


def display_main_menu() -> None:
    """Display JCT's borderless, icon-led Command Center workspace."""
    console.print()
    brand = Text()
    brand.append("  ◉  ", style="bold bright_green")
    brand.append("JCT", style="bold bright_cyan")
    brand.append("  /  PYTHON", style="bold white")
    brand.append("                         JCT COMMAND CENTER  ", style="dim")
    brand.append("● LIVE", style="bold bright_green")
    console.print(brand)
    console.print("[dim]  SEMANTIC PYTHON CODE INTELLIGENCE     Search  ·  Understand  ·  Generate  ·  Explore[/]")
    rule = "[bright_cyan]  " + "─" * max(24, min(110, console.width - 4)) + "[/]"
    console.print(rule)

    status = Table.grid(expand=True, padding=(0, 3))
    for _ in range(3):
        status.add_column(ratio=1)
    status.add_row(
        "[bold bright_green]⌘  SEARCH ENGINE[/]  [white]Ready[/]\n[dim]AST-aware retrieval[/]",
        "[bold bright_cyan]◈  EMBEDDINGS[/]  [white]On demand[/]\n[dim]all-MiniLM-L6-v2[/]",
        "[bold yellow]◉  OLLAMA[/]  [white]On demand[/]\n[dim]Local AI fallback[/]",
    )
    console.print(status)
    console.print(rule)

    console.print("\n  [bold bright_green]01 / SEMANTIC CODE SEARCH[/]")
    console.print("  [bold white]What are you looking for?[/]")
    console.print("  [dim]Describe the behavior, implementation, or algorithm you want to find in your Python code.[/]")
    console.print("\n  [bold bright_green]❯[/]  [white]Ask a coding question or describe the behavior you want to find...[/]")
    console.print("  [dim]⌘ Python project     ◫ ZIP archive     ◇ Natural language     ⌁ Behavioral search[/]")

    console.print("\n  [bold bright_cyan]02 / WORKSPACE & FEATURES[/]")
    menu = Table.grid(expand=True, padding=(0, 2))
    for _ in range(3):
        menu.add_column(ratio=1)
    menu.add_row(
        "[bright_green]▰[/]  [bold white]PROJECTS[/]\n[dim] [1] Search a Python project\n [2] Search a ZIP archive\n [3] Choose another source[/]",
        "[bright_cyan]⌕[/]  [bold white]INTELLIGENCE[/]\n[dim]Semantic search\nAST-aware understanding\nVector embeddings[/]",
        "[yellow]◉[/]  [bold white]AI & MONITORING[/]\n[dim]Local Ollama fallback\n[6] System status (live)\n[4] Help and search tips[/]",
    )
    console.print(menu)

    snapshot = _system_snapshot()
    activity = Table.grid(expand=True, padding=(0, 2))
    activity.add_column(ratio=1)
    activity.add_column(ratio=1)
    activity.add_row(
        "[bold bright_cyan]◷  RECENT ACTIVITY[/]\n[bright_green]✓[/] Search engine initialized\n[bright_green]✓[/] Embeddings available on demand\n" + ("[bright_green]✓[/] Ollama API responding" if snapshot["ollama"] else "[yellow]●[/] Ollama starts when fallback is needed"),
        "[bold bright_cyan]⌁  LIVE SYSTEM[/]\n" + _metric_bar(snapshot.get("cpu")) + "  [dim]CPU[/]\n" + (
            _metric_bar(snapshot["memory"]["percent"]) + "  [dim]Memory[/]"
            if snapshot.get("memory") else "[dim]Memory metrics unavailable[/]"
        ) + "\n[dim]Updated " + snapshot["timestamp"] + "[/]",
    )
    console.print("\n" + rule)
    console.print(activity)

    footer = Text()
    footer.append("\n  PROJECT  ", style="bold bright_green")
    footer.append("No project loaded     ")
    footer.append("INDEX  ", style="bold bright_green")
    footer.append("Idle     ")
    footer.append("MODE  ", style="bold bright_green")
    footer.append("Semantic Search     ")
    footer.append("[Q] Quit  ·  [5] Settings", style="dim")
    console.print(footer)


def display_source_menu() -> None:
    """Display source-selection options."""
    table = Table(
        title="[bold bright_cyan]CHOOSE YOUR SOURCE[/bold bright_cyan]",
        box=box.ROUNDED,
        border_style="cyan",
        show_header=False,
        expand=True,
    )

    table.add_column("Choice", style="bold bright_yellow", width=10)
    table.add_column("Source", style="white")

    table.add_row("[1]", "Use the current directory")
    table.add_row("[2]", "Enter a project folder path")
    table.add_row("[3]", "Enter a ZIP archive path")
    table.add_row("[B]", "Go back")

    console.print(table)


def display_original_query(query: str) -> None:
    """Display the original query in a cyan panel."""
    console.print(
        Panel(
            Text(query, style="bold white"),
            title="[bold bright_cyan]YOUR SEARCH[/bold bright_cyan]",
            border_style="bright_cyan",
            padding=(1, 2),
        )
    )


def display_reformulated_queries(
    queries: Sequence[str],
) -> None:
    """Display alternative queries with consistent colors."""
    console.print(
        "\n[bold bright_cyan]SMART QUERY SUGGESTIONS[/bold bright_cyan]"
    )

    if not queries:
        console.print(
            "[yellow]No alternative queries were generated.[/yellow]"
        )
        return

    for index, query in enumerate(queries, start=1):
        color = QUERY_COLORS[(index - 1) % len(QUERY_COLORS)]

        line = Text()
        line.append(f"  [{index}] ", style=f"bold {color}")
        line.append(query, style=color)

        console.print(line)


def display_search_strategy_menu() -> None:
    """Display available query-selection strategies."""
    console.print()
    console.print("[bold white]HOW WOULD YOU LIKE TO SEARCH?[/bold white]")
    console.print("  [bold bright_yellow]0[/bold bright_yellow]  Use my original query")
    console.print("  [bold bright_yellow]A[/bold bright_yellow]  Automatically combine suggestions")
    console.print("  [bold bright_yellow]M[/bold bright_yellow]  Manually select multiple suggestions")
    console.print("  [bold bright_yellow]B[/bold bright_yellow]  Go back")


def display_source_info(source: str | Path) -> None:
    """Display the selected project or archive."""
    console.print(
        Panel(
            str(Path(source).expanduser().resolve()),
            title="[bold green]ACTIVE SOURCE[/bold green]",
            border_style="green",
        )
    )


def display_search_progress(
    message: str = "Searching Python code...",
) -> Progress:
    """Create a Rich progress display for longer operations."""
    return Progress(
        SpinnerColumn(style="bright_cyan"),
        TextColumn("[bold bright_cyan]{task.description}"),
        BarColumn(),
        TextColumn("[dim]{task.completed}/{task.total}"),
        console=console,
        transient=True,
    )


def display_search_status(message: str) -> None:
    """Display an informational status message."""
    console.print(f"[bold bright_cyan]JCT[/bold bright_cyan]  {message}")


def display_success(message: str) -> None:
    """Display a success message."""
    console.print(
        f"[bold bright_green]SUCCESS[/bold bright_green]  {message}"
    )


def display_warning(message: str) -> None:
    """Display a warning message."""
    console.print(
        f"[bold bright_yellow]WARNING[/bold bright_yellow]  {message}"
    )


def display_error(message: str) -> None:
    """Display an error message."""
    console.print(
        f"[bold bright_red]ERROR[/bold bright_red]  {message}"
    )


def display_no_results(query: str, min_score: float) -> None:
    """Explain why a search returned no results."""
    message = Text()

    message.append("No code matched your query above the threshold.\n\n")
    message.append("Query: ", style="bold")
    message.append(f"{query}\n")
    message.append("Minimum score: ", style="bold")
    message.append(f"{min_score:.3f}\n\n")
    message.append(
        "Try a different query, lower the threshold, "
        "or consider the AI fallback."
    )

    console.print(
        Panel(
            message,
            title="[bold yellow]NO MATCHES FOUND[/bold yellow]",
            border_style="yellow",
            padding=(1, 2),
        )
    )


def display_results_table(
    results: list[dict[str, Any]],
    query: str | None = None,
) -> None:
    """Display ranked search results in a readable table."""
    if query:
        console.print()
        display_original_query(query)

    if not results:
        display_warning("No results to display.")
        return

    table = Table(
        title="[bold bright_green]SEARCH RESULTS[/bold bright_green]",
        box=box.ROUNDED,
        border_style="bright_green",
        header_style="bold bright_cyan",
        show_lines=True,
        expand=True,
    )

    table.add_column("#", justify="right", width=4)
    table.add_column("Score", justify="right", width=8)
    table.add_column("Symbol", style="bright_white", min_width=16)
    table.add_column("Location", style="cyan", min_width=20)

    for rank, result in enumerate(results, start=1):
        score = float(result.get("score", 0.0))
        name = str(result.get("name", "<unnamed>"))
        kind = str(result.get("type", "code")).capitalize()
        filename = str(result.get("file", "<unknown>"))
        line = result.get("start_line", "?")

        if score >= 0.80:
            score_style = "bold bright_green"
        elif score >= 0.65:
            score_style = "bright_yellow"
        else:
            score_style = "white"

        table.add_row(
            str(rank),
            f"[{score_style}]{score:.3f}[/{score_style}]",
            f"{kind} {name}",
            f"{filename}:{line}",
        )

    console.print(table)
    console.print(
        f"[dim]Showing {len(results)} ranked result(s).[/dim]"
    )


def display_result_details(
    result: dict[str, Any],
    rank: int | None = None,
) -> None:
    """Display the complete details of a selected result."""
    heading = "RESULT DETAILS"

    if rank is not None:
        heading = f"RESULT #{rank} DETAILS"

    name = str(result.get("name", "<unnamed>"))
    kind = str(result.get("type", "code")).capitalize()
    filename = str(result.get("file", "<unknown>"))
    line = result.get("start_line", "?")
    score = float(result.get("score", 0.0))
    code = str(result.get("code", ""))
    docstring = str(result.get("docstring", ""))

    details = Table.grid(padding=(0, 1))
    details.add_column(style="bold bright_cyan", width=12)
    details.add_column(style="white")

    details.add_row("Name", f"{kind} {name}")
    details.add_row("Location", f"{filename}:{line}")
    details.add_row("Score", f"{score:.3f}")

    console.print(
        Panel(
            details,
            title=f"[bold bright_cyan]{heading}[/bold bright_cyan]",
            border_style="bright_cyan",
        )
    )

    if docstring:
        console.print(
            Panel(
                docstring,
                title="[bold magenta]DESCRIPTION[/bold magenta]",
                border_style="magenta",
            )
        )

    if code:
        display_code(
            code,
            title="PYTHON CODE",
            language="python",
        )


def display_results_menu() -> None:
    """Display actions available after searching."""
    console.print()
    console.print("[bold white]WHAT NEXT?[/bold white]")
    console.print("  [bold bright_yellow]1[/bold bright_yellow]  View a result")
    console.print("  [bold bright_yellow]2[/bold bright_yellow]  Search again")
    console.print("  [bold bright_yellow]3[/bold bright_yellow]  Change the similarity threshold")
    console.print("  [bold bright_yellow]4[/bold bright_yellow]  Choose another project")
    console.print("  [bold bright_yellow]5[/bold bright_yellow]  Return to the main menu")
    console.print("  [bold bright_yellow]Q[/bold bright_yellow]  Quit")


def display_help() -> None:
    """Display user-friendly search instructions."""
    help_text = (
        "[bold bright_cyan]HOW TO SEARCH WITH JCT[/bold bright_cyan]\n\n"
        "Describe the behavior you want to find, not just a "
        "specific function name.\n\n"
        "[bold green]Good examples[/bold green]\n"
        "  - Find code that safely reads a file.\n"
        "  - Find functions that validate user input.\n"
        "  - Find code that catches exceptions.\n"
        "  - Find a function that sorts a list.\n"
        "  - Find code that saves data to a JSON file.\n\n"
        "[bold yellow]Tips[/bold yellow]\n"
        "  - Describe the desired behavior clearly.\n"
        "  - Try suggested queries when results are weak.\n"
        "  - A lower threshold may return more matches.\n"
        "  - AI-generated fallback responses are not retrieved code "
        "and must be verified."
    )

    console.print(
        Panel(
            Markdown(help_text),
            title="[bold bright_cyan]JCT HELP[/bold bright_cyan]",
            border_style="bright_blue",
            padding=(1, 2),
        )
    )


def display_original_and_alternatives(
    original_query: str,
    alternatives: Sequence[str],
) -> None:
    """Display the original query and its alternatives."""
    display_original_query(original_query)
    display_reformulated_queries(alternatives)


if __name__ == "__main__":
    display_banner()
    display_main_menu()
