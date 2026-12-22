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
| Commuters | 2022 Census sample results by weighting area (IBGE, table 10.1, published 2026): employed people who work away from home in each of the 1,235 weighting areas in the map (332 in the city of São Paulo), split among its census tracts by each tract's population aged 15–59. Inside each tract, commuters sit on its homes (CNEFE 2022 dwellings, one entry per housing unit, so apartment blocks weigh more); neighbouring tracts are grouped into demand points with weighted k-means inside each weighting area, so points follow neighbourhoods and are closer together where the city is denser, with no grid |
| Jobs | Formal jobs: RAIS 2025 (Ministry of Labour), active employment links of every establishment by postcode (CEP) and activity (CNAE). Each CEP's jobs go to the CNEFE 2022 work addresses with that CEP, weighted by building floor area × how well the activity fits the building type (office, shop, factory, warehouse, school, health…). Jobs without a register (informal, outsourced staff working at the client, oversized head offices) follow the floor area of non-residential buildings. In the city of São Paulo the non-residential floor area and activity mix of every block come from the municipal property-tax register (GeoSampa, predominant land use 2021); in Santo André the activity type comes from the city's 2020 land-use map (SIGA). Municipal totals: the workers the census says arrive there (see Commutes) |
| Commutes | Two steps. From each weighting area to each municipality: 2022 commuters and the 2022 share who stay in their own municipality (per weighting area), and the 2010 Census sample matrix (where people live × where they work) to split those who leave. Inside each block: gravity model with real car travel times on the OSM road network (São Paulo peak-hour speeds), calibrated to a 35-minute mean. In Greater São Paulo (RMSP) the Metrô **2023 Origin–Destination Survey** (28 thousand surveyed workers with home and workplace coordinates, 7.6 million people expanded) corrects both steps: it sets how those who leave their municipality split among the other RMSP municipalities, and where the survey shows more or fewer home→work trips between two areas than the gravity model, the model follows the survey |
| Airports | GRU, CGH, Viracopos (VCP) and Campo de Marte: one demand point per passenger terminal, scaled by annual passengers like the official cities |
| Universities | INEP Higher Education Census 2025: in-person undergraduate enrolments of every campus, located by its address (CEP and number) through CNEFE. 0.6 trips/day per student |
| Technical schools | INEP School Census 2025: in-person vocational enrolments (ETEC, IF, SENAI, SENAC and others). INEP no longer publishes school addresses, so each school is found by name among the CNEFE education addresses of its district, or placed at the district centre. 0.6 trips/day per student |
| Hospitals | CNES (Ministry of Health national register of health facilities, October 2026): general and specialised hospitals, mixed units and day hospitals with their existing beds, at the CNES coordinates (or by CEP and number when the coordinates fall outside the hospital's municipality). 3 arrivals per bed per day (outpatients, emergency, visitors and companions; staff are already in the jobs) |
| Bus terminals | Tietê, Barra Funda, Jabaquara, Campinas and Sorocaba, at their OpenStreetMap positions, with the most recent published boarding figures (no official per-terminal statistics are published; see `BUS_TERMINALS` in `config.py` for each figure and source). Half of the boardings are residents leaving from home (the rest are visitors going back), as a daily round trip home ↔ terminal from across the city. Terminals without a published figure (Santos, São José dos Campos, Jundiaí…) are left out |
| Streets, buildings, runways, parks | OpenStreetMap (Geofabrik, Southeast Brazil extract) |
| Sea | Built from the OSM coastline (`natural=coastline`) |
| Water depth | **Estimated** from the distance to the shore: shallow at the edge, deepening gradually to 15 m (sea, rivers, reservoirs and small lakes). Not real bathymetry |

Buried or culverted streams (`tunnel=*`, negative `layer`, `covered=yes`) are left out.

### Numbers

- 29.3 million residents (2022 Census); the city of São Paulo has 11,451,999, matching IBGE.
- 11.2 million daily commuters (38% of residents). In the city of São Paulo: 4.25 million,
  matching the census count of people who work away from home.
- 81% of commutes stay inside the home municipality, as in the 2022 Census; the others follow
  the 2023 OD survey municipal pairs in Greater São Paulo (e.g. 88% of those leaving Guarulhos go
  to São Paulo) and the 2010 Census pairs elsewhere.
- 11.1 million jobs, 94% of them backed by RAIS establishments (11.9 million formal links in 85
  thousand CEPs).
- 658 thousand student trips to 359 university addresses and 470 technical schools; 250 thousand
  trips to 567 hospitals (88 thousand beds); 35 thousand trips to 5 bus terminals.
- 60,787 pops of 200 people, 22,876 demand points (15,063 residential, 8,351 job, plus special demand). Mean car trip 32 min, mean distance 14 km.
- 2.38 million buildings and 292 thousand road lines (1.5 million vertices).
- Biggest job centres: Faria Lima/Itaim, Avenida Paulista, Vila Olímpia, Berrini, Centro
  (Sé/República), Congonhas and GRU airports.

## Limitations

- RAIS counts jobs at the establishment's declared address, not where people physically work;
  inside a CEP, jobs are split by floor area and generic activity/building-type weights. Outside
  São Paulo and Santo André, only the OSM/CNEFE building type is known (19% of work addresses):
  the other city halls do not publish land use as open data.
- Outside the city of São Paulo, OSM has almost no building outlines (e.g. Osasco, Taboão da
  Serra, Diadema, Praia Grande): those cities show streets without buildings, and their jobs are
  placed on census addresses with a standard floor area.
- Commuters per tract follow the tract's 15–59 population inside its weighting area (the census
  publishes employment per weighting area, not per tract).
- Outside Greater São Paulo, commutes between municipalities follow the 2010 Census sample (the
  2022 Census has not published municipal pairs yet) and, inside each pair, a gravity model: the
  only origin–destination survey with public microdata in the map is the Metrô's (RMSP). The
  state's new survey started in the Jundiaí region in 2026 and has no results yet; the Campinas
  (2011) and Baixada Santista (2012) surveys have no published database; EMTU and CPTM publish no
  origin–destination matrices.
- The 2023 survey sample is sparse per pair of zones, so it is smoothed over ~2.5 km; it
  corrects the model at the scale of districts, not of single blocks.
- About 40% of technical schools could not be matched by name and sit at their district centre.
- Hospital trips per bed are a generic rate, not measured per hospital; hospitals and clinics
  without beds (outpatient centres such as AMEs and UBSs) are left out.
- Bus terminal volumes are old or undated published figures (2003–2025), not official current
  statistics; visitors arriving from outside the map are not modelled.
- Building heights exist only where OSM has `height` or `building:levels`; other
  buildings default to 6 m.
- Water depth is synthetic (see above).

## Building the map yourself

Needs Python 3.11+ and about 10 GB of free disk space. The script downloads all
source data (OSM, IBGE census tracts and age groups, CNEFE, RAIS, 2022 census results by
weighting area, 2010 census sample, INEP school and higher-education censuses) on its own.
Needs the `7z` command to read the RAIS file.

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
airport passengers, water depth, default river width, road simplification and what
goes into the building and water collision indexes.

## Changelog

- **1.4.0**: Demand points without a grid. Until 1.3.x, tracts and work addresses were merged
  into a fixed 600 m grid, which looked like a uniform checkerboard (in towns and the outskirts
  almost every square had a single pop). Now each tract's commuters sit on its homes (CNEFE 2022
  dwellings, 12.6 million housing units matched to their tract by location), and neighbouring
  tracts are grouped with weighted k-means inside each weighting area (~800 commuters per
  point; spread-out groups are split, so separate villages stay separate). Jobs are grouped the
  same way from the work addresses of each municipality (~1,500 jobs per point). Points follow
  neighbourhoods, are closer together where the city is denser, and parks, reservoirs and
  industrial areas stay empty of homes. Same totals, flows and OD calibration.
  Map fixes: environmental protection areas where people live (APAs, such as the APA Jundiaí,
  which covers the whole city of Jundiaí, and the APA Sistema Cantareira) are no longer drawn as
  parks; only fully protected areas (state parks, ecological stations and the like) and national
  forests are. Universities and commercial areas no longer overlap parks or each other (campuses
  with lawns mapped as parks flickered).
- **1.3.3**: Bus terminals as special demand: Tietê, Barra Funda, Jabaquara, Campinas and Sorocaba,
  with the most recent published boarding figures; 35 thousand trips/day from homes across the
  city (half of the boardings, as daily round trips). No fake residents: only trips from census
  homes to the terminals.
- **1.3.2**: Hospitals as special demand: 567 hospitals from the CNES with their beds (88 thousand),
  3 daily arrivals per bed, coming mostly from nearby; 250 thousand trips/day. The biggest are
  Hospital das Clínicas, Santa Casa, Hospital BP, Hospital São Paulo and the Unicamp hospital.
- **1.3.1**: Metrô 2023 Origin–Destination Survey in Greater São Paulo. Municipal pairs for RMSP
  residents come from the survey (e.g. 88% of those leaving Guarulhos go to São Paulo, 92% in
  2010), and home→work trips between areas follow the survey: trips by distance in the RMSP
  (0–5 / 5–10 / 10–20 / 20+ km) were 21/23/32/24% in the gravity model and are now 39/25/23/13%
  (survey: 43/23/23/11%); correlation of area-to-area flows with the survey (10 km cells) went
  from 0.82 to 0.97. Mean car trip 37 → 32 min.
- **1.3.0**:
  - Fix: in demand points and zones on a municipal border, the informal-job weights of one
    municipality were scaled with the neighbour's factor, piling fake jobs along borders
    (e.g. 21 thousand jobs in the favelas of Taboão da Serra west of the Pirajuçara, now 4
    thousand; Taboão 189 → 90 thousand, Embu das Artes 154 → 39 thousand). Each address now
    uses its own municipality's factor.
  - Municipal land use: in the city of São Paulo, jobs follow the non-residential floor area
    and activity mix of each block from the property-tax register (GeoSampa 2021, 53,695
    blocks); in Santo André, the activity type of the 2020 land-use map (SIGA).
- **1.2.1**: lighter map for the game, with the same look and demand.
  - Roads: consecutive pieces of the same street are merged into one line, and rural dirt
    roads and unnamed rural streets are dropped (411 k → 292 k lines; 317 → 231 MB of memory).
  - Water depth index: simpler outlines, no small ponds, cut into larger blocks
    (234 k → 99 k polygons; 235 → 126 MB of memory).
  - Building index: sheds and kiosks under 15 m² left out, outlines simplified (480 → 352 MB).
  - Package: 486 → 439 MB.
- **1.2.0**:
  - Jobs from RAIS 2025 by CEP and activity, placed on buildings by floor area and activity/
    building type; municipal totals still come from census flows.
  - Commuters and the share staying in their municipality now come from the 2022 Census per
    weighting area (1,235 areas) instead of per municipality.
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
- Census and CNEFE data: Instituto Brasileiro de Geografia e Estatística (IBGE).
- RAIS: Ministério do Trabalho e Emprego. School and higher-education censuses: INEP.
- Land use: Prefeitura de São Paulo, [GeoSampa](https://geosampa.prefeitura.sp.gov.br) (CC BY-SA 4.0);
  Prefeitura de Santo André, SIGA.
