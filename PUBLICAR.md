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
2. Em **Tag**, escreva `v1.1.0`. Ela tem que ser igual à `VERSION` do `config.py`.
3. Em **Title**, escreva `São Paulo (Macrometrópole) 1.1.0`.
4. Na descrição, cole este texto:

   ```
   Playable map of the São Paulo Macrometropolis (São Paulo, Campinas, Sorocaba,
   São José dos Campos, Santos and Jundiaí) for Subway Builder.
   Install through Railyard, or import this .zip in Railyard → Library → Import Assets.

   Map data © OpenStreetMap contributors (ODbL). Census, CNEFE and CEMPRE data: IBGE.
   ```
5. Arraste para a área de anexos **dois arquivos**, que ficam em `output/`:
   - `manifest.json`: o registro recusa a Release sem ele;
   - `SAO-sao-paulo-1.1.0.zip`, que tem 486 MB.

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
| Data Source | `IBGE Census 2022; CNEFE 2022; CEMPRE (IBGE); OpenStreetMap` |
| Special Demand | marque só **airports** |
| Gallery Images | arraste as screenshots |
| Source URL | `https://github.com/SEU-USUARIO/saopaulo-subway-builder` |
| Update Type | **GitHub Releases** |
| GitHub Repository | `SEU-USUARIO/saopaulo-subway-builder` |

**Description** (copie e cole):

```
The São Paulo Macrometropolis: São Paulo, Campinas, Sorocaba, São José dos Campos,
the Santos coast (Baixada Santista) and Jundiaí, about 190 × 150 km and 29 million people.

- Commuters from the 2022 Brazilian Census (IBGE): municipal counts of people who work
  away from home, spread over every census tract by its working-age population
- Jobs from official municipal totals (CEMPRE/IBGE), placed using 2022 CNEFE work
  addresses and building floor area
- Airports: GRU, Congonhas, Viracopos and Campo de Marte, with demand scaled by annual passengers
- Sea, rivers, reservoirs and lakes with gradual water depth; buried streams removed

Map data © OpenStreetMap contributors (ODbL). Census, CNEFE and CEMPRE data: IBGE.
```

**Methodology** (copie e cole):

```
Commuters: in each municipality, the employed people who work away from home
(2022 Census, SIDRA table 10329) are split among its census tracts by each tract's
population aged 15–59 (2022 Census). 11.2 million daily commuters, 38% of residents.
Tracts are aggregated into a 600 m grid of demand points.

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

## 6. Atualizar o questionário de qualidade (versão 1.1.0)

A versão 1.1.0 mudou a origem dos viajantes e das viagens. Depois de publicar a
Release `v1.1.0`, abra a issue do questionário
(https://github.com/Subway-Builder-Modded/registry/issues/16506), clique em **…** →
**Edit** e troque estes campos:

| Campo | Resposta nova |
|---|---|
| What do your population numbers count? | **Everyone of working age (roughly 15–64)** |
| Commute data from census? | **Partial — per-area totals plus how far or where trips tend to go** |
| Smallest area for commute data | **Whole cities or municipalities** |

Os outros campos continuam iguais. Troque também o campo **Methodology** pelo texto
abaixo e acrescente as duas fontes novas em **Data Source Links**:

```
https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/Agregados_por_setores_demografia_BR.zip
https://sidra.ibge.gov.br/tabela/10329
```

Methodology:

```
UPDATE FOR VERSION 1.1.0 — residents and flows changed; jobs unchanged.

Pipeline: open-source Python generator (https://github.com/venturajpo/saopaulo-subway-builder, release v1.1.0). Map area: São Paulo Macrometropolis bbox (-47.62,-24.06,-45.75,-22.70), 29.3 M residents in 123 municipalities.

RESIDENTS (commuters) — Municipal magnitude: 2022 Census, SIDRA table 10329, employed persons who work away from home, per municipality ("Município de residência - fora do domicílio" + "Outro município"; people working at home are excluded). Fine-scale shape: 2022 Census "Agregados por setores — demografia", measured population aged 15–59 (V01034–V01039) of every census tract. Each tract gets its municipality's commuters × its share of the municipality's 15–59 population (the share is computed over the whole municipality, including tracts outside the map). Tracts with suppressed age cells (0.7% of the population) use the municipal 15–59 share × the tract population. Result: 11.2 M commuters, 38% of residents; the city of São Paulo gets 4.25 M, matching the census count. Tracts are then merged into a 600 m grid of demand points (rendering density only). So the shape is a working-age proxy anchored to measured municipal employed-resident counts, not measured employed residents per tract.

JOBS — unchanged: CEMPRE 2021 municipal "pessoal ocupado total" (SIDRA 6450), placed on CNEFE 2022 non-residential addresses weighted by OSM building floor area × non-residential share. Destination totals are rescaled to the commuter total.

FLOWS — No origin-destination survey and no pairwise OD prior. Gravity model between 2.5 km zones (3,817 zones) with OSM car travel times, balanced by IPF to three sets of constraints: (1) commuters per zone (from the census-anchored resident step), (2) jobs per zone (CEMPRE-anchored), (3) for each municipality, the census share of its away-from-home workers who work in their own municipality (table 10329: "Município de residência - fora do domicílio" / (that + "Outro município")). Each zone is assigned to the municipality with most of its weight. The decay parameter is calibrated to a 35-minute mean car commute. Achieved: 76.8% of flows stay in the home municipality vs 80.8% in the census (some small municipalities cannot reach their share with the jobs available). Where the other trips go is modeled, not observed. Workers commuting to municipalities outside the map are redistributed inside it.

SPECIAL DEMAND (unscored) — unchanged: airports GRU, CGH, VCP and Campo de Marte by annual passengers.

Vintages: residents 2022, commuting 2022, addresses 2022, jobs 2021, OSM December 2026.
```

Salve e comente `revalidate` na issue para o robô recalcular a nota.

## Para lançar uma atualização

1. Mude `VERSION` em `config.py`, por exemplo para `1.1.1`.
2. Rode `.venv/bin/python run.py pacote`, ou as etapas que mudaram.
3. Faça commit e push.
4. Crie uma Release nova com a tag `v1.1.1` e anexe o zip novo e o `manifest.json`.

O Railyard avisa quem já tem o mapa instalado.
