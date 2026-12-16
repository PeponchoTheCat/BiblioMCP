import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))

import server


def test_pages_formats_ranges():
    assert server._pages(None, None) is None
    assert server._pages(4, 4) == "4"
    assert server._pages(4, 7) == "4-7"


def test_writing_prompt_requires_source_verification():
    prompt = server.scrivi_con_fonti("metodo scientifico")
    assert "search_library" in prompt
    assert "read_passage" in prompt
    assert "get_reference" in prompt


def test_readme_route_serves_readme_at_root():
    messages = []

    async def downstream(scope, receive, send):
        messages.append(("downstream", scope["path"]))

    async def send(message):
        messages.append(message)

    route = server.ReadmeRoute(downstream, Path(server.__file__).with_name("README.md"))
    asyncio.run(route({"type": "http", "path": "/"}, None, send))

    assert messages[0]["status"] == 200
    assert messages[1]["body"].startswith(b"# Biblioteca personale via MCP")
    assert not any(message[0] == "downstream" for message in messages if isinstance(message, tuple))


def test_readme_route_forwards_other_paths():
    messages = []

    async def downstream(scope, receive, send):
        messages.append(scope["path"])

    route = server.ReadmeRoute(downstream, Path(server.__file__).with_name("README.md"))
    asyncio.run(route({"type": "http", "path": "/mcp"}, None, None))

    assert messages == ["/mcp"]
