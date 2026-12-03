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
| Commuters | 2022 Census (IBGE): in each municipality, the employed people who work away from home (SIDRA table 10329), split among its census tracts by each tract's population aged 15–59 |
| Jobs | Within each municipality: CEMPRE (IBGE) employment placed on 2022 CNEFE work addresses (IBGE), weighted by the floor area of the OpenStreetMap building each address belongs to. Municipal totals: the workers the census says arrive there (see Commutes) |
| Commutes | Two steps. Between municipalities: the 2010 Census sample matrix (where people live × where they work), rescaled to 2022 commuters and to the 2022 share of each municipality's workers who stay in it. Inside each pair of municipalities: gravity model with real car travel times on the OSM road network (São Paulo peak-hour speeds), calibrated to a 35-minute mean |
| Airports | GRU, CGH, Viracopos (VCP) and Campo de Marte: one demand point per passenger terminal, scaled by annual passengers like the official cities |
| Universities | INEP Higher Education Census 2025: in-person undergraduate enrolments of every campus, located by its address (CEP and number) through CNEFE. 0.6 trips/day per student |
| Technical schools | INEP School Census 2025: in-person vocational enrolments (ETEC, IF, SENAI, SENAC and others). INEP no longer publishes school addresses, so each school is found by name among the CNEFE education addresses of its district, or placed at the district centre. 0.6 trips/day per student |
| Streets, buildings, runways, parks | OpenStreetMap (Geofabrik, Southeast Brazil extract) |
| Sea | Built from the OSM coastline (`natural=coastline`) |
| Water depth | **Estimated** from the distance to the shore: shallow at the edge, deepening gradually to 15 m (sea, rivers, reservoirs and small lakes). Not real bathymetry |

Buried or culverted streams (`tunnel=*`, negative `layer`, `covered=yes`) are left out.

### Numbers

- 29.3 million residents (2022 Census); the city of São Paulo has 11,451,999, matching IBGE.
- 11.2 million daily commuters (38% of residents). In the city of São Paulo: 4.25 million,
  matching the census count of people who work away from home.
- 81% of commutes stay inside the home municipality, as in the 2022 Census; the others follow
  the 2010 municipal pairs (e.g. 92% of those leaving Guarulhos go to São Paulo).
- 658 thousand student trips to 359 university addresses and 470 technical schools.
- 59,355 pops of 200 people, 15,459 demand points. Mean car trip 37 min, mean distance 17 km.
- 2.38 million buildings and 411 thousand road segments (1.9 million vertices).
- Biggest job centres: Centro (Sé/República), Avenida Paulista, Brás, Faria Lima,
  Berrini, Congonhas, GRU airport and downtown Campinas.

## Limitations

- Municipal job totals are official (CEMPRE), but where the jobs are **inside** each
  municipality is estimated from addresses and building floor area.
- Commuters per tract follow the tract's 15–59 population, not a measured count of
  employed residents per tract (the census publishes employment only per municipality).
- Commutes between municipalities follow the 2010 Census sample (the 2022 Census has not
  published municipal pairs yet); inside each pair of municipalities they come from a gravity
  model, not from an origin–destination survey.
- About 40% of technical schools could not be matched by name and sit at their district centre.
- Building heights exist only where OSM has `height` or `building:levels`; other
  buildings default to 6 m.
- Water depth is synthetic (see above).

## Building the map yourself

Needs Python 3.11+ and about 10 GB of free disk space. The script downloads all
source data (OSM, IBGE census tracts and age groups, CNEFE, CEMPRE, 2022 and 2010 census
commuting, INEP school and higher-education censuses) on its own.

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
map (Greater São Paulo + Jundiaí), and you can change the target commute time,
airport passengers, water depth, default river width and road simplification.

## Changelog

- **1.1.1**:
  - Commutes between municipalities follow the 2010 Census sample matrix, rescaled to 2022
    totals, instead of a pure gravity model.
  - Special demand: university campuses and technical schools (ETEC, IF, SENAI, SENAC…) from
    the INEP censuses.
- **1.1.0**:
  - Water no longer disappears in places: the depth layer, which is what the game draws
    when depth is on, now covers all water at every zoom level, including small lakes.
  - Lighter map: road geometry simplified (vertices within 2 m of the line removed), half the
    points and a roads file the size of Tokyo's.
  - Commuters now come from the census count of people who work away from home, spread by
    each tract's working-age (15–59) population, instead of 50% of everyone. About 24% fewer
    pops, closer to reality.
  - Commutes respect the census share of workers who stay in their own municipality.
  - Airports no longer flicker: grass and woods inside airports are cut out of the parks
    layer, and water is cut out of the airports.
- **1.0.4**: parks and commercial areas no longer overlap water (visual flicker).
- **1.0.3**: buried/culverted streams removed; default river width 15 m; water never covers buildings.
- **1.0.2**: water depth for the sea, rivers and reservoirs.
- **1.0.1**: the sea now shows up (Santos coast and North Coast).
- **1.0.0**: first release.

## Credits and licences

- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
  available under the Open Database License (ODbL).
- Census, CNEFE and CEMPRE data: Instituto Brasileiro de Geografia e Estatística (IBGE).
