# São Paulo para o Subway Builder

*[English](README.md) · Português*

Gera um mapa jogável da Macrometrópole Paulista (São Paulo, Campinas, Sorocaba,
São José dos Campos, Santos e tudo entre elas) no formato que o **Railyard**
importa. O resultado é um `.zip` em `output/`.

## De onde vêm os dados

| No jogo | Fonte |
|---|---|
| Quem viaja de cada ponto | Censo 2022, resultados da amostra por área de ponderação (IBGE, tabela 10.1, publicada em 2026): ocupados que trabalham fora de casa em cada uma das 1.235 áreas do mapa (332 na capital), repartidos entre os setores censitários pela população de 15 a 59 anos de cada setor. Dentro do setor, os viajantes ficam nos domicílios do CNEFE 2022 (uma entrada por moradia, então prédios pesam mais); setores vizinhos são agrupados em pontos por k-means ponderado dentro de cada área de ponderação, então os pontos seguem os bairros, ficam mais juntos onde a cidade é mais densa e não formam grade |
| Empregos de cada ponto | Empregos formais: RAIS 2025 (Ministério do Trabalho), vínculos ativos de cada estabelecimento por CEP e atividade (CNAE). Os empregos de cada CEP vão para os endereços de trabalho do CNEFE 2022 daquele CEP, pesados pela área construída do prédio × a afinidade entre a atividade e o tipo do prédio (escritório, comércio, indústria, depósito, escola, saúde…). Empregos sem registro (informais, terceirizados no cliente, sedes enormes) seguem a área construída dos prédios não residenciais. Na capital, a área construída não residencial e a mistura de atividades de cada quadra vêm do cadastro do IPTU (GeoSampa, uso predominante 2021); em Santo André, o tipo de atividade vem do mapa de uso do solo de 2020 (SIGA). Total de cada município: os trabalhadores que o Censo diz que chegam lá |
| Quem vai de onde para onde | Em duas etapas. De cada área de ponderação para cada município: viajantes e fração que fica no próprio município do Censo 2022 (por área), e a matriz da amostra do Censo 2010 (onde mora × onde trabalha) para dividir quem sai. Dentro de cada bloco: modelo gravitacional com tempo de carro real na malha do OSM (velocidades de pico de SP), calibrado para 35 min de média Na Grande São Paulo (RMSP), a **Pesquisa Origem e Destino 2023 do Metrô** (28 mil trabalhadores entrevistados com a coordenada de casa e do trabalho, 7,6 milhões de pessoas na expansão) corrige as duas etapas: decide como quem sai do município se divide entre os outros municípios da RMSP e, onde a pesquisa mostra mais ou menos viagens casa → trabalho entre duas regiões do que o gravitacional, o modelo segue a pesquisa |
| Universidades | Censo da Educação Superior 2025 (INEP): matrículas presenciais de graduação de cada campus, localizado pelo CEP e número via CNEFE. 0,6 viagem por aluno por dia |
| Escolas técnicas | Censo Escolar 2025 (INEP): matrículas presenciais de educação profissional (ETEC, IF, SENAI, SENAC e outras). O INEP não publica mais o endereço: a escola é achada pelo nome entre os endereços de ensino do CNEFE do distrito, ou fica no centro do distrito. 0,6 viagem por aluno por dia |
| Hospitais | CNES (Cadastro Nacional de Estabelecimentos de Saúde, Ministério da Saúde, outubro de 2026): hospitais gerais e especializados, unidades mistas e hospitais-dia com seus leitos existentes, na coordenada do CNES (ou pelo CEP e número quando a coordenada cai fora do município do hospital). 3 chegadas por leito por dia (ambulatório, pronto-socorro, visitas e acompanhantes; os funcionários já estão nos empregos) |
| Rodoviárias | Tietê, Barra Funda, Jabaquara, Campinas e Sorocaba, na posição do OpenStreetMap, com os números de embarques publicados mais recentes (não há estatística oficial por terminal; cada número e fonte está em `BUS_TERMINALS` no `config.py`). Metade dos embarques é de moradores saindo de casa (o resto são visitantes voltando), como ida e volta diária casa ↔ terminal, vindos da cidade toda. Terminais sem número publicado (Santos, São José dos Campos, Jundiaí…) ficam de fora |
| Aeroportos | GRU, CGH, Viracopos e Campo de Marte: um ponto em cada terminal do OSM. A demanda é proporcional aos passageiros/ano, na mesma escala das cidades oficiais |
| Mapa, ruas, prédios, pistas | OpenStreetMap (Geofabrik, região Sudeste) |
| Mar | Montado a partir da linha de costa do OSM (`natural=coastline`), que no OSM não é um polígono |
| Profundidade da água | **Estimada** pela distância até a margem: rasa na beira e afundando aos poucos até 15 m (mar, rios, represas e lagos pequenos). Não é batimetria real |

O total de moradores bate com o Censo. Também é gerado um
`output/<CÓDIGO>_populacao_por_distrito.csv` com a população de cada município e
distrito.

## Como gerar

Precisa de Python 3.11+, do comando `7z` (para ler a RAIS) e de uns 15 GB livres em disco.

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
- `ROAD_DROP_RURAL` / `ROAD_DROP_RURAL_UNNAMED`: ruas que ficam fora na zona rural.
- `BUILDING_INDEX_MIN_M2` / `DEPTH_INDEX_*`: o que entra nos índices de colisão de prédios
  e de água (não muda o desenho do mapa).
- `TARGET_MEAN_COMMUTE_MIN`: tempo médio de carro casa→trabalho.
- `AIRPORTS`: passageiros/ano de cada aeroporto.
- `WATER_MAX_DEPTH_M` / `WATER_DEPTH_RAMP_M`: profundidade máxima da água e quão rápido
  ela afunda a partir da margem.
- `RIVER_DEFAULT_WIDTH_M`: largura dos rios que no OSM são só uma linha.
- `FALLBACK_JOB_AREA_M2`: área assumida para endereço de trabalho sem prédio no OSM.

## Versões

- **1.4.0**: Pontos de demanda sem grade. Até a 1.3.x, setores e endereços de trabalho eram
  juntados numa grade fixa de 600 m, que no jogo parecia um quadriculado uniforme (nas cidades
  menores e na periferia quase todo quadrado tinha 1 pop só). Agora os viajantes de cada setor
  ficam nos seus domicílios (CNEFE 2022, 12,6 milhões de moradias ligadas ao setor pela
  localização), e setores vizinhos são agrupados por k-means ponderado dentro de cada área de
  ponderação (~800 viajantes por ponto; grupos espalhados demais são divididos, então povoados
  separados continuam separados). Os empregos são agrupados do mesmo jeito a partir dos
  endereços de trabalho de cada município (~1.500 empregos por ponto). Os pontos seguem os
  bairros, ficam mais juntos onde a cidade é mais densa, e parques, represas e áreas
  industriais ficam sem moradores. Mesmos totais, fluxos e calibração com a Pesquisa OD.
  Correções no mapa: áreas de proteção ambiental onde mora gente (APAs, como a APA Jundiaí, que
  cobre a cidade inteira de Jundiaí, e a APA Sistema Cantareira) não aparecem mais como parque;
  só as de proteção integral (parques estaduais, estações ecológicas etc.) e as florestas
  nacionais. Universidades e áreas comerciais não se sobrepõem mais aos parques nem umas às
  outras (campus com gramado mapeado como parque piscava).
- **1.3.3**: Rodoviárias como demanda especial: Tietê, Barra Funda, Jabaquara, Campinas e Sorocaba,
  com os números de embarques publicados mais recentes; 35 mil viagens/dia saindo das casas da
  cidade toda (metade dos embarques, como ida e volta diária). Nenhum morador inventado: só
  viagens das casas do Censo até os terminais.
- **1.3.2**: Hospitais como demanda especial: 567 hospitais do CNES com seus leitos (88 mil), 3
  chegadas por leito por dia, vindas principalmente de perto; 250 mil viagens/dia. Os maiores são
  o Hospital das Clínicas, a Santa Casa, o Hospital BP, o Hospital São Paulo e o HC da Unicamp.
- **1.3.1**: Pesquisa Origem e Destino 2023 do Metrô na Grande São Paulo. Os pares de municípios
  de quem mora na RMSP vêm da pesquisa (ex.: 88% de quem sai de Guarulhos vai para a capital;
  92% em 2010), e as viagens casa → trabalho entre regiões seguem a pesquisa: viagens por
  distância na RMSP (0–5 / 5–10 / 10–20 / 20+ km) eram 21/23/32/24% no gravitacional e agora são
  39/25/23/13% (pesquisa: 43/23/23/11%); a correlação dos fluxos entre regiões com a pesquisa
  (células de 10 km) subiu de 0,82 para 0,97. Tempo médio de carro 37 → 32 min.
- **1.3.0**:
  - Correção: nos pontos e zonas que ficam na divisa entre dois municípios, o peso dos empregos
    sem registro de um município era escalado com o fator do vizinho, criando empregos falsos
    ao longo das divisas (ex.: 21 mil empregos nas favelas de Taboão da Serra a oeste do
    Pirajuçara, agora 4 mil; Taboão 189 → 90 mil, Embu das Artes 154 → 39 mil). Agora cada
    endereço usa o fator do próprio município.
  - Uso do solo das prefeituras: na capital, os empregos seguem a área construída não
    residencial e a mistura de atividades de cada quadra do cadastro do IPTU (GeoSampa, uso
    predominante 2021, 53.695 quadras); em Santo André, o tipo de atividade do mapa de uso do
    solo de 2020 (SIGA). As outras prefeituras não publicam o uso do solo em formato aberto.
- **1.2.1**: mapa mais leve para o jogo, sem mudar o que aparece na tela nem a demanda.
  - Ruas: trechos seguidos da mesma rua viram uma linha só, e estradas vicinais e ruas sem
    nome da zona rural saem (411 mil → 292 mil linhas; 317 → 231 MB de memória).
  - Índice de profundidade da água: contorno mais simples, sem lagoas pequenas e recortado em
    blocos maiores (234 mil → 99 mil polígonos; 235 → 126 MB de memória).
  - Índice de prédios: sem edículas e guaritas abaixo de 15 m² e com contornos simplificados
    (480 → 352 MB).
  - Pacote: 486 → 439 MB.
- **1.2.0**:
  - Empregos da RAIS 2025 por CEP e atividade, distribuídos nos prédios pela área construída e
    pelo tipo de atividade/prédio; o total de cada município continua vindo do Censo.
  - Quem viaja e a fração que fica no próprio município agora vêm do Censo 2022 por área de
    ponderação (1.235 áreas), e não mais por município.
- **1.1.1**:
  - As viagens entre municípios seguem a matriz da amostra do Censo 2010, reescalada para os
    totais de 2022, em vez de só o modelo gravitacional.
  - Demanda especial: campi universitários e escolas técnicas (ETEC, IF, SENAI, SENAC…) dos
    censos do INEP.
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

## Resultado da versão 1.4.0

- 29,3 milhões de moradores (Censo 2022); a capital tem 11.451.999, igual ao IBGE.
- 11,2 milhões de viagens diárias ao trabalho (38% dos moradores). Na capital são 4,25 milhões,
  igual ao Censo de quem trabalha fora de casa.
- 81% das viagens ficam no próprio município, como no Censo 2022; as outras seguem os pares de
  municípios da Pesquisa OD 2023 na Grande SP (ex.: 88% de quem sai de Guarulhos vai para a
  capital) e os do Censo 2010 no resto do mapa.
- 11,1 milhões de empregos, 94% deles com base em estabelecimentos da RAIS (11,9 milhões de
  vínculos formais em 85 mil CEPs).
- 658 mil viagens de alunos para 359 endereços de universidades e 470 escolas técnicas; 250 mil
  viagens para 567 hospitais (88 mil leitos); 35 mil viagens para 5 rodoviárias.
- 60.787 pops de 200 pessoas, 22.876 pontos (15.063 de moradia, 8.351 de emprego, mais a demanda especial). Tempo médio de carro 32 min, distância média 14 km.
- 2,38 milhões de prédios e 292 mil linhas de rua com 1,5 milhão de pontos.
- Maiores polos de emprego: Faria Lima/Itaim, Paulista, Vila Olímpia, Berrini, Centro
  (Sé/República) e os aeroportos de Congonhas e GRU.

## Limitações

- A RAIS conta o emprego no endereço declarado do estabelecimento, não onde a pessoa trabalha
  de fato; dentro de cada CEP, os empregos são divididos pela área construída e por pesos
  genéricos de atividade × tipo de prédio. Fora da capital e de Santo André, só se conhece o tipo
  de prédio do OSM/CNEFE (19% dos endereços de trabalho): as outras prefeituras não publicam o
  uso do solo em formato aberto.
- Fora da capital, o OSM quase não tem contorno de prédios (ex.: Osasco, Taboão da Serra,
  Diadema, Praia Grande): essas cidades aparecem com ruas e sem construções, e os empregos ficam
  nos endereços do Censo com uma área construída padrão.
- Quem viaja em cada setor segue a população de 15 a 59 anos do setor dentro da área de
  ponderação (o Censo publica ocupação por área de ponderação, não por setor).
- Fora da Grande SP, as viagens entre municípios seguem a amostra do Censo 2010 (o Censo 2022
  ainda não publicou os pares de municípios) e, dentro de cada par, um modelo gravitacional: a
  única pesquisa origem-destino com microdados públicos no mapa é a do Metrô (RMSP). A nova
  pesquisa do Estado começou pela região de Jundiaí em 2026 e ainda não tem resultados; as de
  Campinas (2011) e da Baixada Santista (2012) não têm banco de dados publicado; a EMTU e a CPTM
  não publicam matrizes origem-destino.
- A amostra da pesquisa de 2023 é esparsa por par de zonas, então ela é suavizada em ~2,5 km:
  corrige o modelo na escala de distritos, não de quadras.
- Cerca de 40% das escolas técnicas não foram achadas pelo nome e ficam no centro do distrito.
- As viagens por leito de hospital são uma taxa genérica, não medida em cada hospital; hospitais e
  clínicas sem leito (AMEs, UBSs, ambulatórios) ficam de fora.
- O movimento das rodoviárias vem de números publicados antigos ou sem data (2003–2025), não de
  estatística oficial atual; quem chega de fora do mapa não é modelado.
- Altura de prédios só existe onde o OSM tem `height` ou `building:levels`. Nos
  outros prédios a altura padrão é 6 m.
