import io
import json
from typing import Any

import pytest

from rubit.market import openfigi
from rubit.market.openfigi import OpenFigi


def test_german_listings_become_yahoo_symbols() -> None:
    assert openfigi.yahoo_symbols(
        [
            {"ticker": "ARM", "exchCode": "US"},
            {"ticker": "O9T", "exchCode": "GS"},
            {"ticker": "O9T", "exchCode": "GF"},
            {"ticker": "BRK/B", "exchCode": "GY"},
            {"ticker": "HAS SPACE", "exchCode": "GY"},
        ]
    ) == ["BRK-B.DE", "O9T.F", "O9T.SG"]


def test_isins_are_sent_in_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[list[str]] = []

    def urlopen(request: Any, timeout: float) -> io.BytesIO:
        jobs = json.loads(request.data)
        sent.append([job["idValue"] for job in jobs])
        answers = [
            {"data": [{"ticker": "AAA", "exchCode": "GY"}]}
            if job["idValue"] == "I0"
            else {"warning": "No identifier found."}
            for job in jobs
        ]
        return io.BytesIO(json.dumps(answers).encode())

    monkeypatch.setattr(openfigi.urllib.request, "urlopen", urlopen)
    isins = [f"I{n}" for n in range(openfigi.BATCH_SIZE + 1)]
    assert OpenFigi().listings(isins) == {"I0": ["AAA.DE"]}
    assert sent == [isins[:-1], isins[-1:]]


def test_an_unreachable_service_finds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(request: Any, timeout: float) -> io.BytesIO:
        raise OSError("offline")

    monkeypatch.setattr(openfigi.urllib.request, "urlopen", urlopen)
    assert OpenFigi().listings(["I1"]) == {}
