# Como publicar no Railyard

Guia passo a passo. Os textos em inglês ficam prontos para copiar e colar no
formulário.

## 1. Subir o código para o GitHub

1. Em https://github.com/new, crie um repositório **público** chamado
   `saopaulo-subway-builder`, sem README, sem .gitignore e sem licença, porque já
   estão aqui.
2. Nesta pasta, rode os dois comandos abaixo, trocando `SEU-USUARIO` pelo seu
   usuário do GitHub:

   ```bash
   git remote add origin https://github.com/SEU-USUARIO/saopaulo-subway-builder.git
   git push -u origin main
   ```

## 2. Criar a Release com o mapa

1. No repositório, vá em **Releases → Draft a new release**.
2. Em **Tag**, escreva `v1.4.0`. Ela tem que ser igual à `VERSION` do `config.py`.
3. Em **Title**, escreva `São Paulo (Macrometrópole) 1.4.0`.
4. Na descrição, cole este texto:

   ```
   Playable map of the São Paulo Macrometropolis (São Paulo, Campinas, Sorocaba,
   São José dos Campos, Santos and Jundiaí) for Subway Builder.
   Install through Railyard, or import this .zip in Railyard → Library → Import Assets.

   Map data © OpenStreetMap contributors (ODbL). Census, CNEFE and CEMPRE data: IBGE.
   ```
5. Arraste para a área de anexos **dois arquivos**, que ficam em `output/`:
   - `manifest.json`: o registro recusa a Release sem ele;
   - `SAO-sao-paulo-1.4.0.zip`, que tem 439 MB.

   Espere o upload terminar antes de publicar.
6. Clique em **Publish release**.

## 3. Screenshots

Tire pelo menos uma captura de tela do mapa dentro do jogo, mas o ideal são de
duas a quatro. Sugestões:

- visão geral da cidade de São Paulo;
- o Centro ou a Paulista com prédios;
- a Baixada Santista com o mar;
- uma linha de metrô montada.

## 4. Formulário "Publish a New Map"

Abra o formulário em
https://github.com/Subway-Builder-Modded/registry/issues/new?template=publish-map.yml

Preencha os campos curtos assim:

| Campo | Valor |
|---|---|
| Map ID | `sao-paulo-macrometropole` (permanente, não dá para mudar depois) |
| City Name | `São Paulo (Macrometrópole)` |
| Additional Cities | `Campinas, Sorocaba, São José dos Campos, Santos, Jundiaí, Guarulhos` |
| City Code | `SAO` |
| Country Code | `BR` |
| Data Source | `IBGE Census 2022 and 2010; CNEFE 2022; RAIS 2025; INEP; OpenStreetMap` |
| Special Demand | marque só **airports** |
| Gallery Images | arraste as screenshots |
| Source URL | `https://github.com/SEU-USUARIO/saopaulo-subway-builder` |
| Update Type | **GitHub Releases** |
| GitHub Repository | `SEU-USUARIO/saopaulo-subway-builder` |

**Description** (copie e cole):

```
São Paulo and its whole Macrometropolis: 29 million people, from the city to Campinas,
Sorocaba, Jundiaí, São José dos Campos and the Santos coast. Commutes built from real data,
plus airports, universities, hospitals and the Tietê and Barra Funda bus terminals.
Can your metro keep up?

Map data © OpenStreetMap contributors (ODbL).
```

**Methodology** (copie e cole):

```
Commuters: in each municipality, the employed people who work away from home
(2022 Census, SIDRA table 10329) are split among its census tracts by each tract's
population aged 15–59 (2022 Census). 11.2 million daily commuters, 38% of residents.
Commuters sit on each tract's CNEFE 2022 dwellings; neighbouring tracts are grouped
into demand points with weighted k-means (no grid).

Jobs: each municipality's total employed persons comes from CEMPRE (IBGE, SIDRA table 6450).
Inside each municipality, jobs are distributed over the 2022 CNEFE non-residential
addresses (IBGE), each linked to the nearest OpenStreetMap building and weighted by
that building's floor area (footprint × floors × share of non-residential addresses).

Commutes: gravity model between 2.5 km zones using car travel times on the OSM road
network with São Paulo peak-hour speeds, balanced (IPF) to commuters per zone, jobs per
zone and the census share of each municipality's workers who work in their own
municipality, and calibrated to a 35-minute mean commute. Not based on an
origin-destination survey.

Airports: one demand point per OSM passenger terminal; demand = 1,700 trips per million
annual passengers, the same ratio used by the official cities.

All code is open source and the map can be rebuilt from scratch with one command.
```

Marque as duas caixas dos termos e clique em **Create**.

## 5. Depois de enviar

- Um robô valida o formulário e abre um pull request sozinho. Se der erro, corrija
  a issue editando o texto e comente `revalidate`.
- Depois vem o **questionário de qualidade dos dados**, que é obrigatório.
  Responda com sinceridade:
  - as viagens vêm de um modelo, não de pesquisa Origem-Destino;
  - a posição dos empregos dentro de cada município é estimada.
- Um mantenedor confere as respostas e aprova o mapa. Como já existe um mapa do
  Rio, o Brasil tem um "piso de qualidade", e o mantenedor pode pedir ajustes.

## 6. Atualizar o registro e o questionário (versão 1.4.0)

A 1.2.0 mudou empregos, viajantes e viagens, a 1.3.0 mudou a distribuição dos empregos, a 1.3.1 trouxe a Pesquisa OD 2023 do Metrô, a 1.3.2 os hospitais, a 1.3.3 as rodoviárias e a 1.4.0 os pontos de demanda sem grade. Depois de publicar a Release `v1.4.0`:

**Issue de publicação** (https://github.com/Subway-Builder-Modded/registry/issues/16499):
clique em **…** → **Edit**, marque também **schools**, **universities** e **hospitals** em *Special
Demand*, salve e comente `revalidate`.

**Issue do questionário** (https://github.com/Subway-Builder-Modded/registry/issues/16506):
clique em **…** → **Edit** e deixe as respostas assim:

| Campo | Resposta |
|---|---|
| Same methodology | No — new or different methodology |
| Where do your job numbers come from? | **A government business register — jobs counted at each company's registered address** |
| Smallest area for job numbers | **Neighborhoods or districts within a city** |
| How did you place the jobs? | **Building footprints, split by workplace type using standard assumptions** |
| What do your population numbers count? | **Employed residents — people with jobs, counted where they live** |
| Smallest area for population | **Neighborhoods or districts within a city** |
| How did you place the people? | **Nothing to place — the data is already per building or block** |
| Commute data from census? | **Partial — per-area totals plus how far or where trips tend to go** |
| Smallest area for commute data | **Neighborhoods or districts within a city** |

As escolhas de "smallest area" seguem a regra do guia: a área em que o dado é
publicado. Empregos: a RAIS conta por CEP, mas parte cai na região do CEP ou no
município, então o meio-termo é bairro/distrito. Moradores: ocupados por área de
ponderação (bairro/distrito), repartidos nos setores pela população de 15 a 59 anos
medida em cada setor. O texto abaixo explica tudo isso para o avaliador.

**Data Source Links** (substitua tudo):

```
https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/malha_com_atributos/setores/gpkg/UF/SP/SP_setores_CD2022.gpkg
https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/Agregados_por_setores_demografia_BR.zip
https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Microdados_e_Areas_de_Ponderacao/Areas_de_Ponderacao/
https://sidra.ibge.gov.br/tabela/10329
https://ftp.ibge.gov.br/Censos/Censo_Demografico_2010/Resultados_Gerais_da_Amostra/Microdados/
ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/2025/
https://geoserver.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/ows?service=WFS&request=GetCapabilities (layer uso_predominante_solo_2021_simples)
https://siga.santoandre.sp.gov.br/geoserver/ows?service=WFS&request=GetCapabilities (layer SIGA_PLA_USO_SOLO_MZU_2020)
https://transparencia.metrosp.com.br/sites/default/files/Site_190225_PesquisaOD2023.zip (Metrô-SP, Pesquisa Origem e Destino 2023 microdata)
https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/Municipio/35_SP/
https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar
https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-da-educacao-superior
ftp://ftp.datasus.gov.br/cnes/BASE_DE_DADOS_CNES_202610.ZIP (CNES, Ministry of Health)
https://download.geofabrik.de/south-america/brazil/sudeste-latest.osm.pbf
```

**Methodology** (substitua tudo):

```
UPDATE FOR VERSION 1.4.0 — demand points placed on CNEFE dwellings and grouped by weighted k-means instead of a 600 m grid (1.4.0); Metrô 2023 Origin–Destination Survey in Greater São Paulo (1.3.1); municipal land use for jobs (1.3.0); hospitals (1.3.2) and bus terminals (1.3.3) as special demand.

Pipeline: open-source Python generator (https://github.com/venturajpo/saopaulo-subway-builder, release v1.4.0). Map area: São Paulo Macrometropolis bbox (-47.62,-24.06,-45.75,-22.70), 29.3 M residents in 123 municipalities.

RESIDENTS (commuters) — Magnitude: 2022 Census sample results by weighting area (área de ponderação), table 10.1 published by IBGE in 2026: employed persons aged 10+ who work away from home ("Município de residência - fora do domicílio" + "Outro município"), for each of the 1,235 weighting areas covering the map (332 in the city of São Paulo; e.g. the city sums to 4.25 M, matching the municipal table 10329). Fine-scale shape: measured population aged 15–59 of every census tract (2022 Census "Agregados por setores — demografia", V01034–V01039); each tract gets its weighting area's commuters × its share of the area's 15–59 population (area totals include tracts outside the map). Tracts with suppressed age cells (0.7% of the population) use the municipal 15–59 share. Result: 11.2 M commuters, 38% of residents. Placement (1.4.0): inside each tract, commuters are spread over its CNEFE 2022 dwellings (12.6 M housing units, one entry per unit, matched to the final 2022 tract polygons by location; 0.65% of commuters are in tracts with no dwelling and stay at the tract's interior point). Tract pieces (tract × 300 m cell) are grouped into demand points with weighted k-means inside each weighting area (~800 commuters per point; groups with a weighted radius above 900 m are split), and work addresses likewise inside each municipality (~1,500 jobs per point). This only sets where points are drawn: totals per tract and weighting area are unchanged. So: measured employed residents at weighting-area grain, spread to tracts by measured working-age counts — not measured employed residents per tract.

JOBS — Formal jobs: RAIS 2025 establishment microdata (Ministry of Labour), active employment links on 31 Dec by establishment, with CEP (postcode) and CNAE class: 11.9 M links in the map's municipalities, 85 k CEPs. Links are counted at the declared establishment address. Two exceptions go to a municipal pool instead of a single CEP (15% of links): outsourced staff who work at the client (CNAE 78 temporary labour, 80 security, 81 cleaning/facilities) and oversized head-office registrations (public administration above 2,000 links at one address, any establishment above 10,000). Placement: each CEP × activity group goes to the CNEFE 2022 non-residential addresses with that CEP (81% of links), weighted by the OSM building's floor area × non-residential share × a generic affinity between activity group (office, retail, industry, warehouse/logistics, education, health, religious, agriculture; from the CNAE division) and building type (from the OSM building tag, CNEFE species inside the building, OSM industrial/commercial landuse, or size: large low footprints = industry, towers with mostly non-residential addresses = office; 19% of work addresses get a type, the rest are neutral). CEPs with no CNEFE work address go to the CEP centroid (4%) or the 5-digit CEP region (14%). The affinity weights are generic rules of thumb, not calibrated to São Paulo. Municipal totals are reconciled to the census flows below (workers arriving in each municipality: 11.1 M), because RAIS counts at the declared address (São Paulo city: 5.48 M in RAIS → 4.96 M by census flows); RAIS covers 94% of the census total and the remainder (informal work) follows the floor area of non-residential buildings. Municipal land use (1.3.0): in the city of São Paulo, the work addresses of each fiscal block share the block's non-residential built area from the property-tax register (GeoSampa "Uso do Solo Predominante 2021", 53,695 blocks, 274 M m²; Uso H classes: commerce/services horizontal and vertical, industry, warehouses, schools, special uses, collective uses, garages), and the block's activity mix sets the activity–building affinity where the building has no type of its own (152 k work addresses). In Santo André, the 2020 municipal land-use map (SIGA: residential, commerce/services, industrial, institutional, mixed, infrastructure) sets the activity type. No other city hall in the map publishes land use as open data. Each address's informal-job weight is converted to jobs with its own municipality's factor (1.2.x mixed municipalities in border zones, inflating jobs along municipal borders).

FLOWS — Two census stages, then the origin–destination survey in Greater São Paulo (3).
(1) Weighting area → municipality. For each weighting area: its commuters (2022) and the share who work in their own municipality (2022, table 10.1 of that area); the remaining workers are split among destination municipalities by the 2010 Census sample microdata matrix of the area's municipality (V0660 = "em outro município", V6604 = municipality of work, V0010 weights; 3,666 municipal pairs). A gravity seed carries 2% of the out-commuting mass to cover pairs the 2010 sample did not record. Result: 81.4% of trips stay in the home municipality; e.g. 92% of out-commuters from Guarulhos go to São Paulo, as in 2010. The 2010 matrix only sets the split; all totals are 2022. Origin blocks are the weighting area holding most of each 2.5 km zone's commuters (828 blocks in practice, as some central areas are smaller than a zone).
(2) Inside each block: gravity model between 2.5 km zones with OSM car travel times, IPF-balanced to commuters per zone, jobs per zone and block totals (closure error < 0.01%); distance decay calibrated to a 35-minute mean car commute.
Workers commuting to municipalities outside the map are redistributed inside it.
(3) ORIGIN–DESTINATION SURVEY (1.3.1), Greater São Paulo (39 municipalities, ~70% of the map's residents): Metrô-SP Pesquisa Origem e Destino 2023 microdata, 28,128 surveyed workers who leave home to work (excluding work at home, no fixed workplace and full home office), with dwelling and workplace coordinates and person expansion factors (7.6 M people). a) Municipal pairs: for RMSP origins, the split of out-commuters among destination municipalities blends the survey with the 2010 census matrix by sample size (39 origins; e.g. Guarulhos → São Paulo 88%, 92% in 2010). b) Zone pairs: survey and model home→work matrices are smoothed with the same 2.5 km Gaussian kernel (the sample is sparse per zone pair); the model's pair propensity is multiplied by the survey/model ratio (3 iterations, clipped to 0.1–10) and re-balanced to the same census constraints (commuters and jobs per zone, weighting-area × municipality block totals). Validation in the RMSP: trips by straight-line distance 0–5/5–10/10–20/20+ km were 21/23/32/24% in the gravity model, now 39/25/23/13% (survey 43/23/23/11%); correlation of 10 km cell-to-cell flows with the survey 0.82 → 0.97; mean car commute 35 → 30 min. Other regions: no origin–destination survey with public microdata (the state STM/Seade survey started in the Jundiaí region in 2026 with no results yet; Campinas 2011 and Baixada Santista 2012 databases are not published; EMTU and CPTM publish no OD matrices), so they keep the 2010 census pairs + gravity model.

SPECIAL DEMAND (unscored) — Airports GRU, CGH, VCP and Campo de Marte by annual passengers. Universities: INEP Higher Education Census 2025, in-person undergraduate enrolments per campus, located by CEP and number through CNEFE. Technical schools (ETEC, IF, SENAI, SENAC…): INEP School Census 2025, in-person vocational enrolments per school, matched by name to CNEFE education addresses in their district (60%) or placed at the district centre. 0.6 trips per student per day; 658 k student trips. Hospitals (1.3.2): CNES October 2026 (Ministry of Health), hospital unit types 05/07/15/62 with existing beds, at CNES coordinates (CEP and number via CNEFE when the coordinates fall outside the facility's municipality); 567 hospitals, 88 k beds, 3 arrivals per bed per day (outpatients, emergency, visitors; staff are in the jobs), 250 k trips with a 30-minute decay from residents. Bus terminals (1.3.3): Tietê, Barra Funda, Jabaquara, Campinas and Sorocaba at their OSM positions, with the most recent published boarding figures (no official per-terminal statistics exist; figures 2003–2025, sources listed in config.py BUS_TERMINALS); half of the boardings are residents leaving from home, as daily round trips from census homes with a 45-minute decay (35 k trips). No synthetic residents or long-distance flows are added.

Vintages: residents 2022 (dwellings: CNEFE 2022), commuting 2022 (municipal pairs 2010; RMSP pairs and zone flows from the 2023 OD survey), jobs 2025 (RAIS), addresses 2022, students 2025, OSM December 2026.
```

Salve e comente `revalidate` na issue para o robô recalcular a nota.

A 1.3.1 mudou uma resposta do questionário (menor área dos dados de viagens: bairros/distritos,
por causa da Pesquisa OD 2023 na Grande SP) e a Methodology e os Data Source Links acima.

## Para lançar uma atualização

1. Mude `VERSION` em `config.py`, por exemplo para `1.4.1`.
2. Rode `.venv/bin/python run.py pacote`, ou as etapas que mudaram.
3. Faça commit e push.
4. Crie uma Release nova com a tag `v1.4.1` e anexe o zip novo e o `manifest.json`.

O Railyard avisa quem já tem o mapa instalado.
