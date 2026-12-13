"""Fail when the shop filters' database is behind the live site (infra/shop/). Read only, no credential.

``python3 tools/check_shop_filters.py``: asks the live site for /shop/tags.json and the Worker for one filter. The
Worker reloads a stale database when asked, so a failure means it cannot: see infra/shop/README.md.
"""

from __future__ import annotations

import json
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SITE = "https://hard-felt.com"


def get(path: str) -> dict:
    with urlopen(Request(SITE + path, headers={"User-Agent": "hard-felt-check"}), timeout=20) as response:
        return json.load(response)


def main() -> int:
    try:
        wanted = get("/shop/tags.json")["version"]
    except HTTPError as error:
        if error.code == 404:
            print("shop filters: the shop is shut, nothing to check")
            return 0
        raise
    for attempt in range(3):  # the edge may hold the old list for a minute
        held = get("/shop/api/find?tag=mug")["v"]
        if held == wanted:
            print(f"shop filters: up to date ({wanted})")
            return 0
        if attempt < 2:
            time.sleep(45)
    print(f"shop filters: STALE, the site has {wanted}, the database {held}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
