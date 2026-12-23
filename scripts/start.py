"""Start BiblioMCP services with a Rich console."""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

ROOT = Path(__file__).resolve().parents[1]
console = Console()
processes: list[subprocess.Popen[bytes]] = []


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip("'\"")
        os.environ.setdefault(key.strip(), value)


def command(*args: str, capture: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=capture,
    )


def probe(*args: str) -> tuple[bool, str]:
    result = subprocess.run(
        args,
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    detail = (result.stdout or result.stderr).strip().splitlines()
    return result.returncode == 0, detail[-1] if detail else ""


def report_check(name: str, ok: bool, detail: str) -> None:
    symbol = "[green]✓[/green]" if ok else "[red]✗[/red]"
    console.print(f"{symbol} [bold]{name}[/bold] {detail}")


def wait_for(check, description: str, attempts: int = 30) -> None:
    with Progress(
        SpinnerColumn(),
        TextColumn("{task.description}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(description)
        for _ in range(attempts):
            if check():
                progress.update(task, description=f"[green]✓[/green] {description}")
                return
            time.sleep(2)
    raise RuntimeError(f"Timed out while waiting for {description.lower()}")


def ollama_ready() -> bool:
    try:
        with urlopen(f"{os.environ['BIBLIO_EMBED_URL']}/api/tags", timeout=2):
            return True
    except (OSError, URLError):
        return False


def stop_processes() -> None:
    for process in reversed(processes):
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


def main() -> int:
    load_env_file(ROOT / ".env")
    os.environ.setdefault("POSTGRES_PASSWORD", "biblio-local-test")
    os.environ.setdefault("BIBLIO_DB_PORT", "55432")
    os.environ.setdefault("BIBLIO_OLLAMA_PORT", "11434")
    os.environ.setdefault("BIBLIO_EMBED_MODEL", "bge-m3")
    os.environ.setdefault("BIBLIO_EMBED_URL", f"http://127.0.0.1:{os.environ['BIBLIO_OLLAMA_PORT']}")
    os.environ.setdefault("BIBLIO_MCP_HOST", "127.0.0.1")
    os.environ.setdefault("BIBLIO_MCP_PORT", "8765")
    if not os.environ.get("BIBLIO_MCP_DSN"):
        report_check("MCP configuration", False, "BIBLIO_MCP_DSN is missing")
        return 1
    os.environ.setdefault("BIBLIO_TOKEN", secrets.token_hex(32))

    try:
        console.rule("[bold cyan]BiblioMCP startup checks[/bold cyan]")
        if not shutil.which("docker"):
            report_check("Docker", False, "docker command is not installed")
            return 1
        docker_ok, docker_detail = probe("docker", "info", "--format", "{{.ServerVersion}}")
        report_check(
            "Docker",
            docker_ok,
            f"daemon reachable ({docker_detail})" if docker_ok else "daemon is not reachable",
        )
        if not docker_ok:
            return 1

        with console.status("[bold cyan]Starting PostgreSQL/pgvector...[/bold cyan]"):
            command("docker", "compose", "up", "-d", "db")
        report_check("Docker Compose", True, "PostgreSQL container started")
        wait_for(
            lambda: subprocess.run(
                ("docker", "compose", "exec", "-T", "db", "pg_isready", "-U", "postgres", "-d", "biblio"),
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0,
            "Waiting for PostgreSQL",
        )
        report_check("PostgreSQL", True, "database is reachable")

        ollama_cli = shutil.which("ollama")
        if not ollama_cli:
            report_check("Ollama CLI", False, "ollama command is not installed")
            return 1
        report_check("Ollama CLI", True, f"installed at {ollama_cli}")
        if not ollama_ready():
            console.print("[cyan]Starting Ollama server...[/cyan]")
            processes.append(subprocess.Popen(("ollama", "serve"), cwd=ROOT))
            wait_for(ollama_ready, "Waiting for Ollama")
        report_check("Ollama", True, f"server reachable at {os.environ['BIBLIO_EMBED_URL']}")

        model = os.environ["BIBLIO_EMBED_MODEL"]
        installed_models = command("ollama", "list", capture=True).stdout
        if f"{model}:latest" not in installed_models:
            with console.status(f"[cyan]Downloading embedding model {model}...[/cyan]"):
                command("ollama", "pull", model)
            report_check("Embedding model", True, f"{model} downloaded")
        else:
            report_check("Embedding model", True, f"{model} already available")

        server_url = f"http://{os.environ['BIBLIO_MCP_HOST']}:{os.environ['BIBLIO_MCP_PORT']}/mcp"
        table = Table(title="BiblioMCP is ready", show_header=False, box=None)
        table.add_row("Server", server_url)
        table.add_row("Token", os.environ["BIBLIO_TOKEN"])
        table.add_row("Stop", "Ctrl+C")
        console.print(Panel(table, border_style="green"))

        return subprocess.call(
            (
                sys.executable,
                "app/server.py",
                "--http",
                "--host",
                os.environ["BIBLIO_MCP_HOST"],
                "--port",
                os.environ["BIBLIO_MCP_PORT"],
                "--allowed-host",
                f"{os.environ['BIBLIO_MCP_HOST']}:{os.environ['BIBLIO_MCP_PORT']}",
            ),
            cwd=ROOT,
        )
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        console.print(f"[red]Startup failed:[/red] {error}")
        return 1
    finally:
        stop_processes()


if __name__ == "__main__":
    raise SystemExit(main())
