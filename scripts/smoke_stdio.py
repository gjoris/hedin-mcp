"""Live smoke test over stdio: tools/list, then used EVs within 50 km of a postcode (default 2800)."""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


POSTCODE = sys.argv[1] if len(sys.argv) > 1 else "2800"


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "hedin-mcp"])
    async with Client(params, read_timeout_seconds=180) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool("search_cars", {"fuel": "elektrisch", "postcode": POSTCODE, "radius_km": 50, "limit": 500})
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} used EVs within 50 km of {POSTCODE} "
              f"({data['site_matches']} matches, {data['pages_fetched']} pages, {time.time() - t0:.1f}s)")
        for c in data["cars"]:
            if (c["price_eur"] or 0) > 35000:
                continue
            dist = "  -   " if c["distance_km"] is None else f"{c['distance_km']:5.1f}"
            print(f"  {dist} km  EUR {c['price_eur']:>6}  {c['year']}  {c['km']:>6} km  {c['title'][:38]:38}  "
                  f"hp={c['heat_pump']:13} {c['location']['city'] or 'central'}  {c['id']}")
        if not data["cars"]:
            sys.exit(1)
        hp = [c for c in data["cars"] if c["heat_pump"] == "yes" and (c["price_eur"] or 0) <= 35000]
        det = await client.call_tool("get_car", {"car": (hp or data["cars"])[0]["id"]})
        d = json.loads(det.content[0].text)
        print("get_car:", d["title"], d["price_eur"], {k: d[k]["status"] for k in ("heat_pump", "tow_hitch", "camera_360")})
        print("  battery:", d["battery"], "\n  warranty:", d["warranty"]["included"], "\n  location:", d["location"])
        dl = await client.call_tool("list_dealers", {"fuel": "elektrisch"})
        dd = json.loads(dl.content[0].text)
        print("list_dealers:", dd["count"], "sites,", dd["cars"], "EVs")


asyncio.run(main())
