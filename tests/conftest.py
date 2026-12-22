import socket

import pytest

from crashtest import scanner, server

with socket.socket() as s:  # any free port, so test files can run side by side
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]


@pytest.fixture(scope="session", autouse=True)
def temp_reports(tmp_path_factory):
    """Keep test scans out of the real leaderboard."""
    scanner.REPORTS_DIR = tmp_path_factory.mktemp("reports")


@pytest.fixture(scope="session")
def base_url():
    """Run the CrashTest server (which also serves the demo site) for the tests."""
    httpd, _ = server.serve(PORT, windows=2, headless=True)
    yield f"http://localhost:{PORT}"
    httpd.shutdown()
