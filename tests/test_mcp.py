import asyncio

import pytest
from films import HAVE_FFMPEG, plain_film

from film_proofreader.model import Finding, Report

mcp = pytest.importorskip("mcp")

from film_proofreader import mcp_server  # noqa: E402


def test_answers_stay_short():
    report = Report(target="x.mp4")
    for i in range(40):
        report.add(Finding(f"f{i}", "please-check", "Title", "Detail", evidence="e" * 1000, start=i))
    report.add(Finding("n", "note", "Note", "d"))
    answer = mcp_server.brief(report)
    assert len(answer["findings"]) == mcp_server.MAX_FINDINGS
    assert answer["moreFindings"] == 25
    assert all(len(f["evidence"]) <= 220 for f in answer["findings"])


def test_the_server_offers_two_tools():
    tools = asyncio.run(mcp_server.build().list_tools())
    assert sorted(t.name for t in tools) == ["check_file", "check_film"]


@pytest.mark.skipif(not HAVE_FFMPEG, reason="needs ffmpeg and ffprobe")
def test_a_round_trip_over_stdio(tmp_path):
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    film = plain_film(tmp_path / "clean.mp4")

    async def talk():
        params = StdioServerParameters(command=sys.executable, args=["-m", "film_proofreader", "mcp"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.call_tool("check_file", {"film_path": str(film)})

    result = asyncio.run(talk())
    assert not result.isError
    assert "No differences found" in result.content[0].text
