"""Finding a security's German listings by ISIN with OpenFIGI (free, no key).

It only finds tickers; prices still come from Yahoo Finance. Nothing but ISINs is sent.
"""

import json
import logging
import urllib.request
from collections.abc import Sequence
from http.client import HTTPException
from itertools import batched
from typing import Any, Protocol

URL = "https://api.openfigi.com/v3/mapping"
TIMEOUT_SECONDS = 10
# Without a key a request may hold at most this many ISINs (safely).
BATCH_SIZE = 5
# OpenFIGI's German exchange codes → Yahoo suffixes, in order of preference.
YAHOO_SUFFIXES = {"GY": "DE", "GF": "F", "GS": "SG", "GD": "DU", "GM": "MU", "GH": "HM"}

logger = logging.getLogger(__name__)


class ListingFinder(Protocol):
    def listings(self, isins: Sequence[str]) -> dict[str, list[str]]:
        """Possible Yahoo symbols of each ISIN, best first; unknown ISINs are left out."""
        ...


def yahoo_symbols(listings: Sequence[dict[str, Any]]) -> list[str]:
    """The Yahoo symbols of OpenFIGI's German listings, in order of preference."""
    found: dict[str, int] = {}
    order = list(YAHOO_SUFFIXES)
    for listing in listings:
        code = listing.get("exchCode")
        ticker = listing.get("ticker")
        if code in YAHOO_SUFFIXES and isinstance(ticker, str) and ticker and " " not in ticker:
            symbol = f"{ticker.replace('/', '-')}.{YAHOO_SUFFIXES[code]}".upper()
            found[symbol] = order.index(code)
    return sorted(found, key=lambda symbol: found[symbol])


class OpenFigi:
    def listings(self, isins: Sequence[str]) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for batch in batched(isins, BATCH_SIZE, strict=False):
            jobs = [{"idType": "ID_ISIN", "idValue": isin} for isin in batch]
            request = urllib.request.Request(
                URL,
                data=json.dumps(jobs).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                    answers: list[dict[str, Any]] = json.load(response)
                for isin, answer in zip(batch, answers, strict=True):
                    if symbols := yahoo_symbols(answer.get("data", [])):
                        result[isin] = symbols
            except (OSError, ValueError, HTTPException) as error:
                # Only a help to find symbols: without it the user can still type one.
                logger.warning("OpenFIGI lookup failed: %s", error)
                break
        return result
