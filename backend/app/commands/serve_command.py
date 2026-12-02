"""`text-2-shorts serve`: the web view (frontend/ and its FastAPI backend, app/web/) on this machine only."""

from __future__ import annotations

import logging
import secrets
import threading
import webbrowser

import uvicorn

from app.sandbox import jail_self_check
from app.utilities import cli_quote
from app.web.app import create_app


def handle_serve_command(arguments) -> None:
    token = secrets.token_urlsafe(18)  # only whoever runs serve can sign in (F1/H6); valid until serve stops
    link = f"http://127.0.0.1:{arguments.port}/#/signin?token={token}"
    print(cli_quote("serve") + "\n")
    if problem := jail_self_check():  # every console turn would fail its hooks silently (F9): say so once, loudly
        logging.getLogger("app.serve").error("run jail self-check failed: %s", problem)
        print(f"WARNING: console turns will not work: the run jail failed its self-check:\n  {problem}\n")
    print(f"Text-2-Shorts: {link}")
    print("  opening it in your browser; sign in there with Claude Code's account (Ctrl+C to stop)")
    threading.Timer(1.5, webbrowser.open, [link]).start()  # once uvicorn is listening
    uvicorn.run(
        create_app(sign_in_token=token),
        host="127.0.0.1",
        port=arguments.port,
        log_level="warning",
        timeout_graceful_shutdown=5,  # a console stream stays open while its turn runs: don't wait for it (F31)
    )
