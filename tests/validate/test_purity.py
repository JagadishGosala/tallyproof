"""validate() is pure and deterministic (REQ-23). Gate: AC-20."""

import builtins
import datetime
import io
import os
import socket
import sys
import time
from datetime import date

import pytest

from builders import CASES, PATCHED_MARKERS, case, evidence_with
from tallyproof import config
from tallyproof.validate import validate


def _forbidden(*args, **kwargs):
    raise AssertionError("validate() touched the clock, a file or the network")


class _NoClockDate(datetime.date):
    today = classmethod(_forbidden)
    fromtimestamp = classmethod(_forbidden)


class _NoClockDatetime(datetime.datetime):
    today = classmethod(_forbidden)
    now = classmethod(_forbidden)
    utcnow = classmethod(_forbidden)
    fromtimestamp = classmethod(_forbidden)


def _block_clock_and_io(patch):
    replacements = {datetime.date: _NoClockDate, datetime.datetime: _NoClockDatetime}
    modules = [m for name, m in sys.modules.items() if name == "tallyproof" or name.startswith("tallyproof.")]
    for module in [*modules, datetime]:
        for attribute, value in list(vars(module).items()):
            if isinstance(value, type) and value in replacements:
                patch.setattr(module, attribute, replacements[value])
    for name in ("time", "time_ns", "localtime", "gmtime", "monotonic"):
        patch.setattr(time, name, _forbidden)
    patch.setattr(builtins, "open", _forbidden)
    patch.setattr(io, "open", _forbidden)
    patch.setattr(os, "open", _forbidden)
    patch.setattr(os, "stat", _forbidden)
    patch.setattr(socket, "socket", _forbidden)


def test_the_guard_bites(monkeypatch):
    """The patches below really do stop clock and file access."""
    with monkeypatch.context() as patch:
        _block_clock_and_io(patch)
        for call in (datetime.datetime.now, datetime.date.today, time.time, lambda: open("x")):
            with pytest.raises(AssertionError):
                call()


@pytest.mark.parametrize("name", list(CASES))
def test_same_input_gives_equal_result_without_clock_or_files(name, monkeypatch):
    """AC-20."""
    for marker, iso in PATCHED_MARKERS.get(name, {}).items():
        monkeypatch.setitem(config.CURRENCY_MARKERS, marker, iso)
    evidence = case(name)
    before = evidence.model_dump()
    with monkeypatch.context() as patch:
        _block_clock_and_io(patch)
        first = validate(evidence)
        second = validate(evidence)
    assert first == second
    assert sorted(f.code for f in first) == sorted(CASES[name].codes)
    assert evidence.model_dump() == before


def test_future_check_follows_the_reference_date_not_today():
    """REQ-23: only evidence.reference_date decides what is in the future (receipt date 2018-03-05)."""
    old = evidence_with(reference_date=date(2018, 1, 1))(case("clean_exclusive"))
    assert [f.code for f in validate(old)] == ["DATE_IN_FUTURE"]
    late = evidence_with(reference_date=date(2030, 1, 1))(case("date_future"))
    assert validate(late) == []
