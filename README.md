# hedin-mcp

[![tests](https://github.com/gjoris/hedin-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/gjoris/hedin-mcp/actions/workflows/tests.yml?query=branch%3Amain)
[![live canary](https://github.com/gjoris/hedin-mcp/actions/workflows/canary.yml/badge.svg)](https://github.com/gjoris/hedin-mcp/actions/workflows/canary.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25%20lines%20%2B%20branches-brightgreen)](https://github.com/gjoris/hedin-mcp/blob/main/pyproject.toml)
[![release](https://img.shields.io/github/v/release/gjoris/hedin-mcp)](https://github.com/gjoris/hedin-mcp/releases/latest)
[![python](https://img.shields.io/badge/python-%E2%89%A53.12-blue)](https://github.com/gjoris/hedin-mcp/blob/main/pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/hedin-mcp)](https://github.com/gjoris/hedin-mcp/blob/main/LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the car stock of
**Hedin Automotive Belgium** — <https://www.hedinautomotive.be/nl/tweedehandswagens> and
<https://www.hedinautomotive.be/nl/voorraad>: new and used Mercedes-Benz, smart, Toyota, Lexus,
XPENG, NIO, firefly, Lotus, INEOS, Corvette and traded-in cars at Hedin sites around Antwerp,
Ghent, Aalst and Brussels (about 1,500 cars, 580 of them used).

## How it reads the site

The stock pages fill their car lists from a [Typesense](https://typesense.org) search index. The
page itself carries the index host and a public, **search-only** API key
(`data-typesense-config`); the server reads that config from the used-car overview page (cached
for a day, with a built-in copy as a fallback) and queries the index directly. A car's own page
(`/nl/nl/occasion/p/<id>/…`) adds the site's address and phone, the VIN and the service packages
with their warranty.

The site's `robots.txt` disallows URLs with a query string on `www.hedinautomotive.be`, so the
server never sends one there: it only reads the overview page and car pages (plain paths) and
the search index on its own host. No login, no browser, no JavaScript is executed. Everything
downloaded is parsed as JSON or HTML text only.

## Tools

| Tool | What it does |
| --- | --- |
| `search_cars` | Filters: `condition` (`used` default, `new`, `all`), `brand`, `model`, `fuel` (`elektrisch`, `benzine`, `diesel`, `hybride`, `overig`), `price_min`/`price_max`, `year_min`/`year_max`, `km_max`, `vehicle_type` (`car` default, `commercial`, `van`, `truck`, `all`), `postcode` + `radius_km`, `include_central_stock`, `heat_pump`, `tow_hitch`, `camera_360`, `include_reserved`, `limit`. Returns price, year, km, battery (kWh, state of health, range), equipment flags, availability, the site and `distance_km`. |
| `get_car` | One car by id (`96005594`) or URL: full options list, flags `heat_pump`, `tow_hitch` (`fitted`, `prepared`, `accessory`), `camera_360` with the line that triggered them, battery, warranty from the service packages (e.g. "2 jaar Certified garantie"), reservation status, the site's name, address and phone, VIN. |
| `list_dealers` | The Hedin sites with cars in stock, their place, approximate coordinates and car counts (all / used / new / electric). With `with_contact=true` it reads one car page per site (up to three if a page fails; cached for a week) for the address, phone and coordinates of the address's postcode. |

Condition, brand, fuel, price, year, mileage and vehicle type go to the index as filters; `model` is a text
search in the index, re-checked locally (every word must be in the model or version, so `EQA`
matches "EQA 250+" and `#3` matches "#3 Pro"). Radius and equipment filters are applied
locally. A few cars have no price ("price on request", `price_eur: null`); a price filter leaves
them out.

Example: used EVs within 50 km of 2800 Mechelen (28 Dec 2026): 81 cars, nine of them under
€ 35,000, e.g. a Mercedes-Benz EQC 400 4MATIC AMG Line (2020, 81,869 km, heat pump, 360° camera,
80 kWh usable, "2 jaar Certified garantie") at Hedin Lier for € 32,990.

### Equipment flags

`heat_pump`, `tow_hitch` and `camera_360` come from the dealer's options list, the site's own
feature list and the highlights in the title. Each flag has `present` (`true`, `false` or `null`),
a `status` and the `source` and `text` that decided it. `"not mentioned"` / `null` means
*unknown*, not *absent*: ask the dealer. When the listing says nothing about a heat pump, the
rules in [`models.py`](src/hedin_mcp/models.py) can decide it per model and year: `standard`
(e.g. Mercedes EQA/EQB/EQC, smart Premium/BRABUS, Toyota, XPENG) or `not fitted` (smart Pro/Pro+,
firefly), always with the source URL. `heat_pump=true` in `search_cars` accepts `yes` and
`standard`. A tow hitch can be `fitted`, `prepared` (pre-wiring only),
`accessory` or `no`; a 360° camera can be `prepared` when only the factory preparation
("PREPARATION - SURROUND VIEW SYSTEM") is listed.

### Battery

`battery.capacity_kwh` comes from the title or options ("66 kWh") when the dealer wrote it.
Otherwise a small rules table in [`models.py`](src/hedin_mcp/models.py) fills it per model,
version and year (EQA, EQB, EQC, electric CLA, GLB 250+, GLC 400, EQE SUV, smart #1/#3/#5,
firefly, bZ4X, BYD Seal, Lotus), with `capacity_kind` (`usable` or `gross`) and the source URL
in `capacity_source`. Each rule cites a price list, spec sheet or press release (Belgian where
one was found). `state_of_health_pct` and `wltp_range_km` come from the site and are `null` when
the dealer left them at 0.

### Locations and distance

Each car has a place (`plaatsnaam`) and a site name. The distance is the straight-line distance
between the centroid of your postcode and that of the Hedin site's postcode — an estimate.
About 280 cars (mostly new) are in **central stock** ("Op afroep beschikbaar"): they have no site
and no distance and are delivered to a site of your choice. With a radius they are kept (last)
unless `include_central_stock=false`.

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12.

```bash
git clone https://github.com/gjoris/hedin-mcp.git
cd hedin-mcp
uv sync
claude mcp add -s user hedin -- uv run --quiet --directory "$PWD" hedin-mcp
```

Other MCP clients: run `uv run --directory /path/to/hedin-mcp hedin-mcp` over stdio.

## Politeness and caching

- One request at a time, at least 1 s apart (`HEDIN_MIN_INTERVAL_S`, minimum 1). A network error
  or a 5xx is retried once after 2 s; 4xx answers are not retried.
- Responses are cached in memory and on disk for 15 minutes (`HEDIN_CACHE_TTL_S`); the search
  config for a day. When the site fails, a cached copy up to a day old is used
  (`HEDIN_STALE_MAX_S`). The disk cache lives in `$XDG_CACHE_HOME/hedin-mcp` or
  `~/.cache/hedin-mcp`; `HEDIN_CACHE_DIR=off` disables it.
- A search reads at most `HEDIN_MAX_PAGES` (default 10) pages of 250 cars.

## Development

```bash
uv run pytest                          # unit + BDD tests, 100% line and branch coverage gate
uv run python scripts/smoke_stdio.py   # live: used EVs near a postcode (default 2800) over stdio
uv run python scripts/canary.py        # live: structure check, independent of the stock
```

CI runs the tests on every push and pull request. The canary runs every Monday in GitHub
Actions and opens an issue ("Live canary failed") when the site's structure changed.

## Fragile points

- The search index's field names and the key in `data-typesense-config` are not a public API.
- The car page layout (location block, service-package table) is parsed with regular
  expressions.
- Equipment flags depend on how complete the dealer's options list is.
- The dealer's fuel field is sometimes wrong (e.g. a Sprinter "317 CDI" listed as electric). Such
  cars get a `fuel_warning` and are left out of `fuel=elektrisch` searches
  (`fuel_mismatch_skipped` counts them).

## Contributing and releases

See [CONTRIBUTING.md](CONTRIBUTING.md): TDD/BDD with a 100% coverage gate, Conventional
Commits, one issue per pull request, and releases from version tags (`vX.Y.Z`) that publish a
GitHub release with the wheel and sdist. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Licence

[MIT](LICENSE). Not affiliated with Hedin Automotive. Postcode coordinates come from
[GeoNames](https://www.geonames.org) (CC BY 4.0).
