"""Shared pytest fixtures / path setup for the process-design engine tests.

Adds the consolidated engine package to sys.path so tests can
`from calculations import ...` exactly as the specialist agents do
(via `cd engine && ../.venv/bin/python3`).
"""
import contextlib
import io
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "engine")
if ENGINE not in sys.path:
    sys.path.insert(0, ENGINE)


@pytest.fixture
def sizing():
    """Return the equipment_sizing router with stdout DEBUG noise suppressed.

    The engine functions return JSON strings and print DEBUG lines; this
    fixture calls the router and parses the JSON, swallowing the prints.
    """
    from calculations.interface import equipment_sizing

    def _call(method, **kwargs):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            out = equipment_sizing(method, **kwargs)
        return json.loads(out)

    return _call


@pytest.fixture
def quiet():
    """Run any callable while suppressing its stdout, returning its result."""

    def _run(fn):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            return fn()

    return _run
