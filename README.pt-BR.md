# São Paulo para o Subway Builder

*[English](README.md) · Português*

Gera um mapa jogável da Macrometrópole Paulista (São Paulo, Campinas, Sorocaba,
São José dos Campos, Santos e tudo entre elas) no formato que o **Railyard**
importa. O resultado é um `.zip` em `output/`.

## De onde vêm os dados

| No jogo | Fonte |
|---|---|
| Quem viaja de cada ponto | Censo 2022 (IBGE): em cada município, os ocupados que trabalham fora de casa (SIDRA, tabela 10329), repartidos entre os setores censitários pela população de 15 a 59 anos de cada setor |
| Empregos de cada ponto | Total de cada município: pessoal ocupado do CEMPRE (IBGE). Dentro do município: endereços de trabalho do CNEFE 2022 (IBGE), pesados pela área construída do prédio do OSM onde estão (projeção × andares × fração de endereços não residenciais no prédio) |
| Quem vai de onde para onde | Modelo gravitacional com tempo de carro real na malha viária do OSM (velocidades de pico de SP), que fecha os viajantes e os empregos de cada zona e a fração de cada município que trabalha no próprio município (Censo 2022), calibrado para 35 min de média |
| Aeroportos | GRU, CGH, Viracopos e Campo de Marte: um ponto em cada terminal do OSM. A demanda é proporcional aos passageiros/ano, na mesma escala das cidades oficiais |
| Mapa, ruas, prédios, pistas | OpenStreetMap (Geofabrik, região Sudeste) |
| Mar | Montado a partir da linha de costa do OSM (`natural=coastline`), que no OSM não é um polígono |
| Profundidade da água | **Estimada** pela distância até a margem: rasa na beira e afundando aos poucos até 15 m (mar, rios, represas e lagos pequenos). Não é batimetria real |

O total de moradores bate com o Censo. Também é gerado um
`output/<CÓDIGO>_populacao_por_distrito.csv` com a população de cada município e
distrito.

## Como gerar

Precisa de Python 3.11+ e de uns 10 GB livres em disco.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
```

Dá para rodar uma etapa de cada vez: `download`, `osm`, `costa`, `profundidade`, `geo`, `tiles`,
`demanda`, `pacote`. Por exemplo: `.venv/bin/python run.py demanda pacote`.

## Como instalar no jogo

1. Abra o **Railyard**.
2. Vá em importar mapa local (*Import*) e escolha o `.zip` de `output/`.
3. Abra o Subway Builder pelo Railyard. A cidade aparece na aba **Brasil**.

## Ajustes (`config.py`)

- `AREA = "rmsp_jundiai"` gera um mapa menor, só com a Grande SP e Jundiaí.
- `ROAD_SIMPLIFY_M`: quanto simplificar o desenho das ruas (padrão 2 m).
- `TARGET_MEAN_COMMUTE_MIN`: tempo médio de carro casa→trabalho.
- `AIRPORTS`: passageiros/ano de cada aeroporto.
- `WATER_MAX_DEPTH_M` / `WATER_DEPTH_RAMP_M`: profundidade máxima da água e quão rápido
  ela afunda a partir da margem.
- `RIVER_DEFAULT_WIDTH_M`: largura dos rios que no OSM são só uma linha.
- `FALLBACK_JOB_AREA_M2`: área assumida para endereço de trabalho sem prédio no OSM.

## Versões

- **1.1.0**:
  - A água não some mais em lugar nenhum: a camada de profundidade, que é o que o jogo
    desenha com a profundidade ligada, agora cobre toda a água em todos os zooms,
    inclusive lagos pequenos.
  - Mapa mais leve: o desenho das ruas foi simplificado (pontos a menos de 2 m da linha
    saíram). Metade dos pontos, e o arquivo de ruas ficou do tamanho do de Tóquio.
  - Quem viaja agora vem do Censo (ocupados que trabalham fora de casa), repartido pela
    população de 15 a 59 anos de cada setor, em vez de 50% de todo mundo. Cerca de 24%
    menos pops, mais perto da realidade.
  - As viagens respeitam a fração de trabalhadores que fica no próprio município (Censo 2022).
  - Os aeroportos não piscam mais: gramados e bosques dentro dos aeroportos saíram da camada
    de parques, e a água saiu de cima dos aeroportos.
- **1.0.4**: parques e áreas comerciais não ficam mais por cima da água (glitch visual).
- **1.0.3**: rios e lagos enterrados/canalizados (`tunnel`, `layer` negativo, `covered`) não
  aparecem mais; rios sem largura no OSM ficam com 15 m; a água nunca cobre prédios.
- **1.0.2**: água com profundidade (mar, rios e represas), visível na visão subterrânea.
- **1.0.1**: o mar agora aparece (Baixada Santista e Litoral Norte).
- **1.0.0**: primeira versão.

## Resultado da versão 1.1.0

- 29,3 milhões de moradores (Censo 2022); a capital tem 11.451.999, igual ao IBGE.
- 11,2 milhões de viagens diárias (38% dos moradores) em 55.996 pops de 200 pessoas,
  14.212 pontos. Na capital são 4,25 milhões, igual ao Censo de quem trabalha fora de casa.
- 77% das viagens ficam no próprio município (Censo 2022: 81%).
- Tempo médio de carro 36 min, distância média 18 km.
- 2,38 milhões de prédios e 411 mil trechos de rua com 1,9 milhão de pontos (próximo de Tóquio no jogo).
- Maiores polos de emprego: Centro (Sé/República), Paulista, Brás, Faria Lima,
  Berrini, Congonhas, GRU e o centro de Campinas.

## Limitações

- O total de empregos de cada município é oficial (CEMPRE), mas a distribuição
  dentro do município é **estimada**. A Pesquisa Origem-Destino do Metrô daria
  as viagens reais da Grande SP, mas o portal do Metrô estava fora do ar quando
  isto foi feito.
- Quem viaja em cada setor segue a população de 15 a 59 anos do setor, não uma contagem
  de ocupados por setor (o Censo só publica ocupação por município).
- As viagens casa→trabalho vêm de um modelo gravitacional, não de pesquisa. O Censo só
  fixa quantos ficam no próprio município, não para onde vão os outros.
- Altura de prédios só existe onde o OSM tem `height` ou `building:levels`. Nos
  outros prédios a altura padrão é 6 m.
