import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

import start


def test_load_env_file_sets_missing_values(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("BIBLIO_TEST_VALUE='from-file'\n# ignored\n", encoding="utf-8")
    monkeypatch.delenv("BIBLIO_TEST_VALUE", raising=False)

    start.load_env_file(env_file)

    assert start.os.environ["BIBLIO_TEST_VALUE"] == "from-file"


def test_wait_for_returns_when_check_succeeds():
    calls = 0

    def check():
        nonlocal calls
        calls += 1
        return True

    start.wait_for(check, "Test service")

    assert calls == 1


def test_ollama_ready_returns_false_on_connection_error(monkeypatch):
    monkeypatch.setenv("BIBLIO_EMBED_URL", "http://localhost:11434")

    def fail(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(start, "urlopen", fail)

    assert start.ollama_ready() is False


def test_command_forwards_options(monkeypatch):
    completed = SimpleNamespace(stdout="output")
    calls = []

    def fake_run(*args, **kwargs):
        calls.append((args, kwargs))
        return completed

    monkeypatch.setattr(start.subprocess, "run", fake_run)

    assert start.command("echo", "hello", capture=True) is completed
    assert calls == [
        (
            (("echo", "hello"),),
            {"cwd": start.ROOT, "check": True, "text": True, "capture_output": True},
        )
    ]


def test_stop_processes_terminates_running_children():
    class FakeProcess:
        def __init__(self):
            self.terminated = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout):
            assert timeout == 5

    process = FakeProcess()
    start.processes.append(process)
    try:
        start.stop_processes()
    finally:
        start.processes.clear()

    assert process.terminated is True


def test_main_reports_missing_database_dsn(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.delenv("BIBLIO_MCP_DSN", raising=False)

    assert start.main() == 1
