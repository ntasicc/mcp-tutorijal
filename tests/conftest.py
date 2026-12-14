import pytest
from mcp.client import Client

from ocene_mcp.db import konekcija
from ocene_mcp.seed import popuni
from ocene_mcp.server import mcp


@pytest.fixture
def anyio_backend():
    # Testovi su asinhroni (MCP klijent je async); pokreće ih anyio pytest plugin.
    return "asyncio"


@pytest.fixture(autouse=True)
def test_baza(tmp_path, monkeypatch):
    """Svaki test dobija novu, sveže popunjenu bazu u privremenom folderu.
    Prava baza (data/ocene.db) se nikad ne dira."""
    monkeypatch.setenv("OCENE_DB_PATH", str(tmp_path / "test.db"))
    with konekcija() as conn:
        popuni(conn)


@pytest.fixture
async def klijent():
    """Pravi MCP klijent povezan sa serverom u memoriji (bez podprocesa)."""
    async with Client(mcp) as c:
        yield c
