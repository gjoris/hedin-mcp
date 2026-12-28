"""Live structure check, independent of which cars are in stock.

Checks: the overview page still carries a usable Typesense config, tools/list,
a filtered search whose results respect the filters, get_car on a used EV
(car page with location, phone and service packages) and list_dealers.
Exit code 1 with a reason on the first failure.
"""

import asyncio
import json
import sys

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from hedin_mcp import parse
from hedin_mcp.fetch import Fetcher


def check(cond: bool, msg: str) -> None:
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        sys.exit(1)


async def call(client: Client, tool: str, args: dict) -> dict:
    res = await client.call_tool(tool, args)
    check(not res.is_error, f"{tool}({args}) returned no error")
    return json.loads(res.content[0].text)


async def main() -> None:
    page = await Fetcher(cache_dir=None).get_text(parse.OVERVIEW_URL)
    check(parse.parse_config(page) is not None, "overview page has a data-typesense-config the server accepts")

    params = StdioServerParameters(command="uv", args=["run", "--quiet", "hedin-mcp"], env={"HEDIN_CACHE_DIR": "off"})
    async with Client(params, read_timeout_seconds=300) as client:
        names = {t.name for t in (await client.list_tools()).tools}
        check({"search_cars", "get_car", "list_dealers"} <= names, f"tools/list ({sorted(names)})")

        everything = await call(client, "search_cars", {"condition": "all", "vehicle_type": "all", "limit": 1})
        check(everything["site_matches"] >= 300, f"stock is plausible ({everything['site_matches']} cars)")

        ev = await call(client, "search_cars", {"fuel": "elektrisch", "price_max": 60000, "postcode": "2800",
                                                 "radius_km": 100, "limit": 500})
        cars = ev["cars"]
        check(len(cars) >= 3, f"used EVs under 60k within 100 km of 2800 ({len(cars)})")
        check(all(c["condition"] == "used" and c["fuel"] == "Elektrisch" for c in cars), "condition and fuel filters applied")
        check(all(c["price_eur"] and c["price_eur"] <= 60000 for c in cars), "price filter applied")
        check(any(c["distance_km"] is not None for c in cars), "places resolve to coordinates")
        check(all(c["vehicle_type"] == "car" for c in cars), "vehicle type filter applied")

        with_site = [c for c in cars if not c["location"]["central_stock"]]
        check(bool(with_site), "some cars are at a site")
        car = await call(client, "get_car", {"car": with_site[0]["id"]})
        check(car["page_read"], "the car page was read")
        check(bool(car["location"].get("address")) and bool(car["location"].get("phone")), "car page has an address and phone")
        check(bool(car["warranty"]["packages"]), "car page has service packages")
        check(bool(car["options"]), "the stock record has an options list")

        dealers = await call(client, "list_dealers", {"condition": "used"})
        check(dealers["count"] >= 5, f"list_dealers finds sites ({dealers['count']})")


asyncio.run(main())
