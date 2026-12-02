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
2. Em **Tag**, escreva `v1.0.4`. Ela tem que ser igual à `VERSION` do `config.py`.
3. Em **Title**, escreva `São Paulo (Macrometrópole) 1.0.4`.
4. Na descrição, cole este texto:

   ```
   Playable map of the São Paulo Macrometropolis (São Paulo, Campinas, Sorocaba,
   São José dos Campos, Santos and Jundiaí) for Subway Builder.
   Install through Railyard, or import this .zip in Railyard → Library → Import Assets.

   Map data © OpenStreetMap contributors (ODbL). Census, CNEFE and CEMPRE data: IBGE.
   ```
5. Arraste para a área de anexos **dois arquivos**, que ficam em `output/`:
   - `manifest.json`: o registro recusa a Release sem ele;
   - `SAO-sao-paulo-1.0.4.zip`, que tem 491 MB.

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

- Residents from every census tract of the 2022 Brazilian Census (IBGE)
- Jobs from official municipal totals (CEMPRE/IBGE), placed using 2022 CNEFE work
  addresses and building floor area
- Airports: GRU, Congonhas, Viracopos and Campo de Marte, with demand scaled by annual passengers
- Sea, rivers and reservoirs with gradual water depth; buried streams removed

Map data © OpenStreetMap contributors (ODbL). Census, CNEFE and CEMPRE data: IBGE.
```

**Methodology** (copie e cole):

```
Residents: population (V0001) of each 2022 Census tract, aggregated into a 600 m grid
of demand points. Totals match IBGE exactly (city of São Paulo: 11,451,999).
50% of residents commute daily.

Jobs: each municipality's total employed persons comes from CEMPRE (IBGE, SIDRA table 6450).
Inside each municipality, jobs are distributed over the 2022 CNEFE non-residential
addresses (IBGE), each linked to the nearest OpenStreetMap building and weighted by
that building's floor area (footprint × floors × share of non-residential addresses).

Commutes: doubly-constrained gravity model (Furness balancing) between 2.5 km zones,
using car travel times computed on the OSM road network with São Paulo peak-hour
speeds, calibrated to a 35-minute mean commute. Not based on an origin-destination survey.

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

## Para lançar uma atualização

1. Mude `VERSION` em `config.py`, por exemplo para `1.0.5`.
2. Rode `.venv/bin/python run.py pacote`, ou as etapas que mudaram.
3. Faça commit e push.
4. Crie uma Release nova com a tag `v1.0.5` e anexe o zip novo e o `manifest.json`.

O Railyard avisa quem já tem o mapa instalado.
