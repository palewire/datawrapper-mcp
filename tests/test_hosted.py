"""A server reached over HTTP must not lend out its token or its disk.

Most tests here send real HTTP requests to the server, running on a local port.
Every token is made up and Datawrapper is never called.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import uvicorn
from datawrapper import BarChart
from fastmcp import Client
from fastmcp.client.transports import SSETransport, StreamableHttpTransport
from fastmcp.server.providers.addressing import tool_identity
from mcp.types import CallToolRequestParams, TextContent

from datawrapper_mcp.middleware import BearerTokenMiddleware
from datawrapper_mcp.server import mcp

OPERATOR_TOKEN = "operator-token-synthetic"
HEADER_TOKEN = "header-token-synthetic"
ARGUMENT_TOKEN = "argument-token-synthetic"
SECRET = "secret-cell-on-the-server"
NEEDS_TOKEN = "needs your own Datawrapper token"
ROWS = [{"category": "A", "value": 1}]

(TOKEN_MIDDLEWARE,) = [
    m for m in mcp.middleware if isinstance(m, BearerTokenMiddleware)
]
TOKEN_TOOLS = sorted(TOKEN_MIDDLEWARE._inject_for or ())


@pytest.fixture(autouse=True)
def operator_token(monkeypatch):
    """Give the server a token of its own, as a careless operator might."""
    monkeypatch.setenv("DATAWRAPPER_ACCESS_TOKEN", OPERATOR_TOKEN)


@asynccontextmanager
async def serve(transport: str = "http") -> AsyncIterator[str]:
    """Run the server on a free local port and yield its address."""
    config = uvicorn.Config(
        mcp.http_app(transport=transport),
        host="127.0.0.1",
        port=0,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        await task


async def call(
    tool: str,
    arguments: dict[str, Any] | None = None,
    token: str | None = None,
    transport: str = "http",
) -> Any:
    """Call a tool over HTTP, with the token in the Authorization header."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with serve(transport) as url:
        if transport == "sse":
            connection: Any = SSETransport(f"{url}/sse", headers=headers)
        else:
            connection = StreamableHttpTransport(f"{url}/mcp", headers=headers)
        async with Client(connection) as client:
            return await client.call_tool_mcp(tool, arguments or {})


def text_of(result: Any) -> str:
    """Join the text of a tool result."""
    return "\n".join(c.text for c in result.content if isinstance(c, TextContent))


@pytest.fixture
def handlers() -> Iterator[dict[str, AsyncMock]]:
    """Replace everything that reaches Datawrapper with mocks."""
    replies: dict[str, Any] = {
        "create_chart": ({"chart_id": "abc", "edit_url": "u"}, []),
        "publish_chart": ({"chart_id": "abc"}, []),
        "get_chart_info": [TextContent(type="text", text="{}")],
        "update_chart": ({"chart_id": "abc"}, []),
        "delete_chart": [TextContent(type="text", text="deleted")],
        "export_chart": [TextContent(type="text", text="exported")],
        "download_chart": {"name": "a.png"},
        "publish_for_preview": {"chart_id": "abc"},
        "check_datawrapper_connection": [TextContent(type="text", text="{}")],
        "duplicate_chart": ({"chart_id": "abc"}, []),
        "list_folders": [TextContent(type="text", text="[]")],
        "create_folder": [TextContent(type="text", text="{}")],
        "move_chart": [TextContent(type="text", text="{}")],
        "search_charts": [TextContent(type="text", text="{}")],
    }
    mocks = {name: AsyncMock(return_value=reply) for name, reply in replies.items()}
    modules = {
        "get_chart_info": "retrieve",
        "download_chart": "export",
        "export_chart": "export",
        "publish_for_preview": "publish",
        "publish_chart": "publish",
        "check_datawrapper_connection": "whoami",
        "list_folders": "folders",
        "create_folder": "folders",
        "move_chart": "folders",
        "search_charts": "search",
    }
    patches = [
        patch(
            f"datawrapper_mcp.handlers.{modules.get(name, name.split('_')[0])}.{name}",
            mock,
        )
        for name, mock in mocks.items()
    ]
    for p in patches:
        p.start()
    yield mocks
    for p in patches:
        p.stop()


def assert_never_called(handlers: dict[str, AsyncMock]) -> None:
    """Check that no tool got as far as Datawrapper."""
    called = [name for name, mock in handlers.items() if mock.await_count]
    assert called == []


async def test_every_tool_that_takes_a_token_is_protected():
    """A new tool with an access_token argument can't be forgotten."""
    tools = await mcp.list_tools(run_middleware=False)
    takes_token = {
        t.name for t in tools if "access_token" in t.parameters.get("properties", {})
    }

    assert {"download_chart", "publish_for_preview"} <= takes_token
    assert takes_token == set(TOKEN_TOOLS)
    # FastMCP can call app-class tools by a second, hashed name, which the
    # middleware's list of names would miss.
    assert [t.name for t in tools if tool_identity(t)] == []


@pytest.mark.parametrize("tool", TOKEN_TOOLS)
async def test_http_call_without_a_token_is_refused(tool, handlers, caplog):
    result = await call(tool)

    assert result.is_error
    assert NEEDS_TOKEN in text_of(result)
    assert "Authorization: Bearer <token>" in text_of(result)
    assert OPERATOR_TOKEN not in text_of(result) + caplog.text
    assert_never_called(handlers)


@pytest.mark.parametrize("blank", ["", "   ", None])
async def test_blank_token_argument_is_refused(blank, handlers):
    result = await call("delete_chart", {"chart_id": "abc", "access_token": blank})

    assert result.is_error
    assert NEEDS_TOKEN in text_of(result)
    assert_never_called(handlers)


async def test_sse_call_without_a_token_is_refused(handlers):
    result = await call("list_folders", transport="sse")

    assert result.is_error
    assert NEEDS_TOKEN in text_of(result)
    assert_never_called(handlers)


async def test_missing_arguments_do_not_skip_the_check():
    context = MagicMock()
    context.message = CallToolRequestParams(name="list_folders", arguments=None)
    call_next = AsyncMock()

    with (
        patch("datawrapper_mcp.middleware.is_hosted", return_value=True),
        pytest.raises(Exception, match=NEEDS_TOKEN),
    ):
        await TOKEN_MIDDLEWARE.on_call_tool(context, call_next)

    call_next.assert_not_awaited()


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({}, HEADER_TOKEN),
        ({"access_token": ARGUMENT_TOKEN}, ARGUMENT_TOKEN),
        ({"access_token": ""}, HEADER_TOKEN),
        ({"access_token": "  "}, HEADER_TOKEN),
        ({"access_token": None}, HEADER_TOKEN),
    ],
)
async def test_the_callers_token_reaches_the_handler(arguments, expected, handlers):
    result = await call(
        "delete_chart", {"chart_id": "abc"} | arguments, token=HEADER_TOKEN
    )

    assert not result.is_error
    (sent,), _ = handlers["delete_chart"].await_args
    assert sent["access_token"] == expected


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("list_chart_types", {}),
        ("get_chart_schema", {"chart_type": "bar"}),
    ],
)
async def test_tools_that_skip_datawrapper_need_no_token(tool, arguments):
    result = await call(tool, arguments)

    assert not result.is_error
    assert "bar" in text_of(result).lower()


@pytest.fixture
def fake_datawrapper() -> Iterator[dict[str, Any]]:
    """Run the real handlers, but keep the library from calling Datawrapper."""

    def create(chart: BarChart, **kwargs: Any) -> BarChart:
        chart.chart_id = "abc"
        return chart

    existing = BarChart(title="Old")
    existing.chart_id = "abc"
    with (
        patch.object(BarChart, "create", autospec=True, side_effect=create) as made,
        patch.object(BarChart, "update", autospec=True) as saved,
        patch("datawrapper_mcp.handlers.update.get_chart", return_value=existing),
        patch(
            "datawrapper_mcp.handlers.create.try_export_preview",
            AsyncMock(return_value=None),
        ),
        patch(
            "datawrapper_mcp.handlers.update.try_export_preview",
            AsyncMock(return_value=None),
        ),
    ):
        yield {"create": made, "update": saved}


def tool_arguments(tool: str, data: Any) -> dict[str, Any]:
    """Arguments that send ``data`` to create_chart or update_chart."""
    if tool == "create_chart":
        return {"data": data, "chart_type": "bar", "chart_config": {"title": "T"}}
    return {"chart_id": "abc", "data": data}


@pytest.mark.parametrize("tool", ["create_chart", "update_chart"])
@pytest.mark.parametrize("nested", [False, True], ids=["path", "path in JSON"])
@pytest.mark.parametrize("suffix", [".csv", ".json", ".txt"])
async def test_http_call_cannot_read_or_probe_server_files(
    tool, nested, suffix, tmp_path, fake_datawrapper
):
    real = tmp_path / f"real{suffix}"
    real.write_text(
        json.dumps([{"a": SECRET}]) if suffix == ".json" else f"a,b\n{SECRET},1\n"
    )
    missing = tmp_path / f"gone{suffix}"

    errors = []
    for path in (real, missing):
        data = json.dumps(str(path)) if nested else str(path)
        result = await call(tool, tool_arguments(tool, data), token=HEADER_TOKEN)
        assert result.is_error
        errors.append(text_of(result))

    assert errors[0] == errors[1]
    assert "can't open files" in errors[0]
    assert SECRET not in errors[0]
    assert str(tmp_path) not in errors[0]
    fake_datawrapper["create"].assert_not_called()
    fake_datawrapper["update"].assert_not_called()


async def test_http_csv_text_error_does_not_suggest_a_file(fake_datawrapper):
    result = await call(
        "create_chart", tool_arguments("create_chart", "a,b\n1,2"), token=HEADER_TOKEN
    )

    assert result.is_error
    assert "can't open files" in text_of(result)
    assert "path" not in text_of(result).lower()


@pytest.mark.parametrize("tool", ["create_chart", "update_chart"])
@pytest.mark.parametrize(
    "data", [ROWS, {"category": ["A"], "value": [1]}, json.dumps(ROWS)]
)
async def test_http_inline_rows_still_work(tool, data, fake_datawrapper):
    result = await call(tool, tool_arguments(tool, data), token=HEADER_TOKEN)

    assert not result.is_error, text_of(result)
    saved = fake_datawrapper["create" if tool == "create_chart" else "update"]
    assert saved.call_args.kwargs["access_token"] == HEADER_TOKEN
    assert saved.call_args.args[0].data.to_dict("records") == ROWS


@pytest.mark.parametrize("nested", [False, True], ids=["path", "path in JSON"])
@pytest.mark.parametrize("tool", ["create_chart", "update_chart"])
async def test_local_server_still_reads_files(tool, nested, tmp_path, fake_datawrapper):
    path = tmp_path / "rows.csv"
    path.write_text("category,value\nA,1\n")
    data = json.dumps(str(path)) if nested else str(path)

    async with Client(mcp) as client:
        result = await client.call_tool_mcp(tool, tool_arguments(tool, data))

    assert not result.is_error, text_of(result)
    saved = fake_datawrapper["create" if tool == "create_chart" else "update"]
    assert saved.call_args.args[0].data.to_dict("records") == ROWS


async def test_local_server_still_uses_its_own_token():
    with patch("datawrapper_mcp.handlers.whoami.Datawrapper") as client_class:
        client_class.return_value.get_my_account.return_value = {"id": 1}
        async with Client(mcp) as client:
            result = await client.call_tool_mcp("check_datawrapper_connection", {})

    assert not result.is_error, text_of(result)
    client_class.assert_called_once_with(access_token=OPERATOR_TOKEN)
