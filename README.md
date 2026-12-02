# São Paulo (Macrometrópole) for Subway Builder

*English · [Português](README.pt-BR.md)*

A playable map of the São Paulo Macrometropolis for
[Subway Builder](https://store.steampowered.com/app/4039140/), installable through
the **Railyard** mod manager. It covers São Paulo, Campinas, Sorocaba, São José dos
Campos, the Santos coast (Baixada Santista), Jundiaí and everything in between: about
190 × 150 km and 29 million people.

**Download:** get the `.zip` from the [latest release](../../releases/latest), or
install "São Paulo (Macrometrópole)" directly from the Railyard map browser.

## What's in the map

| In the game | Source |
|---|---|
| Residents | 2022 Census (IBGE): population of every census tract (`V0001`) |
| Jobs | Municipal totals: employed persons from CEMPRE (IBGE). Within each municipality: 2022 CNEFE work addresses (IBGE), weighted by the floor area of the OpenStreetMap building each address belongs to |
| Commutes | Doubly-constrained gravity model using real car travel times on the OSM road network (São Paulo peak-hour speeds), calibrated to a 35-minute mean |
| Airports | GRU, CGH, Viracopos (VCP) and Campo de Marte: one demand point per passenger terminal, scaled by annual passengers like the official cities |
| Streets, buildings, runways, parks | OpenStreetMap (Geofabrik, Southeast Brazil extract) |
| Sea | Built from the OSM coastline (`natural=coastline`) |
| Water depth | **Estimated** from the distance to the shore: shallow at the edge, deepening gradually to 15 m (sea, rivers and reservoirs). Not real bathymetry |

Buried or culverted streams (`tunnel=*`, negative `layer`, `covered=yes`) are left out.

### Numbers

- 29.3 million residents (2022 Census); the city of São Paulo has 11,451,999, matching IBGE.
- 14.7 million daily commuters in 73,416 pops of 200 people, 15,060 demand points.
- Mean car commute 36 min, mean distance 17 km.
- 2.38 million buildings and 411 thousand road segments.
- Biggest job centres: Centro (Sé/República), Avenida Paulista, Brás, Faria Lima,
  Berrini, Congonhas, GRU airport and downtown Campinas.

## Limitations

- Municipal job totals are official (CEMPRE), but where the jobs are **inside** each
  municipality is estimated from addresses and building floor area.
- Commutes come from a gravity model, not from an origin–destination survey.
- Building heights exist only where OSM has `height` or `building:levels`; other
  buildings default to 6 m.
- Water depth is synthetic (see above).

## Building the map yourself

Needs Python 3.11+ and about 10 GB of free disk space. The script downloads all
source data (OSM, IBGE census tracts, CNEFE, CEMPRE) on its own.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
```

The result is `output/SAO-sao-paulo-<version>.zip`. Steps can be run one at a time:
`download`, `osm`, `costa` (coastline/sea), `profundidade` (water depth), `geo`,
`tiles`, `demanda` (demand), `pacote` (package). For example:
`.venv/bin/python run.py demanda pacote`.

Settings are in [`config.py`](config.py): `AREA = "rmsp_jundiai"` builds a smaller
map (Greater São Paulo + Jundiaí), and you can change the commute rate, target
commute time, airport passengers, water depth and default river width.

## Changelog

- **1.0.4**: parks and commercial areas no longer overlap water (visual flicker).
- **1.0.3**: buried/culverted streams removed; default river width 15 m; water never covers buildings.
- **1.0.2**: water depth for the sea, rivers and reservoirs.
- **1.0.1**: the sea now shows up (Santos coast and North Coast).
- **1.0.0**: first release.

## Credits and licences

- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
  available under the Open Database License (ODbL).
- Census, CNEFE and CEMPRE data: Instituto Brasileiro de Geografia e Estatística (IBGE).
