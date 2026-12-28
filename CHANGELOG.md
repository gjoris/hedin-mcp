# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-28

First stable release.

### Added

- `search_cars` over the whole Hedin Automotive Belgium stock: condition (used/new/all), brand,
  model, fuel, price, year, km, vehicle type (#2), postcode + radius with straight-line distance,
  central stock, equipment filters and reserved cars.
- `get_car`: options list, flags for heat pump, tow hitch (fitted, prepared, accessory) and 360°
  camera with evidence, battery, warranty from the service packages, reservation status, the
  site's address and phone, VIN.
- `list_dealers` with car counts, and address and phone on request (#4).
- Battery capacity (#6) and heat pump as standard or not fitted (#7, #17) from sourced model
  rules when the listing is silent.
- A weekly live canary that opens an issue when the site's structure changes (#8).

### Fixed

- Cars without a price are left out of price searches (#1).
- A network error or 5xx is retried once (#3).
- A title highlight cut off by the site is marked with … (#5).
- Combustion cars listed as electric get a `fuel_warning` and are left out of EV searches (#19).

[Unreleased]: https://github.com/gjoris/hedin-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/gjoris/hedin-mcp/releases/tag/v1.0.0
