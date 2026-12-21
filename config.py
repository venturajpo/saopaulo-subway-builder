"""Configuração do mapa de São Paulo para o Subway Builder.

Edite os valores aqui e rode `python run.py` de novo para regerar o mapa.
"""
from pathlib import Path

# --- Qual área gerar ------------------------------------------------------------
#   "macrometropole": São Paulo, Campinas, Sorocaba, São José dos Campos, Santos
#                     e tudo entre elas (~190 x 150 km, ~30 milhões de pessoas)
#   "rmsp_jundiai":   Região Metropolitana de São Paulo + Jundiaí (mapa mais leve)
AREA = "macrometropole"

AREAS = {
    "macrometropole": {
        "code": "SAO", "name": "São Paulo (Macrometrópole)",
        "bbox": (-47.62, -24.06, -45.75, -22.70),
        "min_zoom": 8,
        "desc": "São Paulo e toda a Macrometrópole: 29 milhões de pessoas, da capital a Campinas, "
                "Sorocaba, Jundiaí, São José dos Campos e Baixada Santista. Trajetos casa–trabalho "
                "baseados em dados reais, com aeroportos, universidades, hospitais e rodoviárias "
                "como Tietê e Barra Funda. Ligue tudo isso sobre trilhos.",
    },
    "rmsp_jundiai": {
        "code": "SAOJ", "name": "São Paulo + Jundiaí",
        "bbox": (-47.08, -23.85, -46.15, -23.08),
        "min_zoom": 9,
        "desc": "A Grande São Paulo e Jundiaí, com trajetos casa–trabalho baseados em dados reais, "
                "aeroportos, universidades, hospitais e rodoviárias como Tietê e Barra Funda. "
                "Ligue tudo isso sobre trilhos.",
    },
}
_A = AREAS[AREA]

# --- Identidade do mapa -------------------------------------------------------
CODE = _A["code"]       # código da cidade no jogo (2 a 4 letras maiúsculas)
NAME = _A["name"]
COUNTRY = "BR"
CREATOR = "joao"
VERSION = "1.4.0"
REGISTRY_ID = "sao-paulo-macrometropole"  # Map ID no registro do Railyard
GAME_VERSION_RANGE = ">=1.8.0"            # versões do Subway Builder em que o mapa foi testado
DESCRIPTION = _A["desc"]  # texto curto que aparece no jogo; as fontes ficam no README

# --- Área do mapa: [oeste, sul, leste, norte] em graus ------------------------
BBOX = _A["bbox"]
INITIAL_VIEW = {"latitude": -23.5505, "longitude": -46.6340, "zoom": 11, "bearing": 0}
MIN_ZOOM = _A["min_zoom"]

# --- Demanda --------------------------------------------------------------------
# Quem viaja para o trabalho sai do Censo 2022: em cada município, os ocupados que
# trabalham fora de casa (tabela 10329) são repartidos entre os setores pela
# população de 15 a 59 anos de cada setor. Também do Censo vem a fração desses
# trabalhadores que fica no próprio município, que o modelo de viagens respeita.
# COMMUTE_RATE só é usado se faltar o dado de algum município.
COMMUTE_RATE = 0.40
WORKING_AGE_COLS = ("V01034", "V01035", "V01036", "V01037", "V01038", "V01039")  # 15 a 59 anos
POP_SIZE = 200              # pessoas por "pop" (o jogo usa sempre 200)
# Pontos de demanda: os viajantes de cada setor ficam nos domicílios do CNEFE do setor; setores
# (e pedaços de setores grandes) são agrupados por k-means ponderado dentro de cada área de
# ponderação, e os endereços de trabalho dentro de cada município. Os setores seguem as
# quadras, então os pontos não formam grade: ficam mais juntos onde a cidade é mais densa.
POINT_SAMPLE_M = 300          # setores maiores que isso são cortados em pedaços deste tamanho
POINT_JOB_SAMPLE_M = 150      # endereços de trabalho são somados em células deste tamanho
POINT_RES_TARGET = 800        # viajantes por ponto de moradia (em média)
POINT_JOB_TARGET = 1500       # empregos por ponto de emprego (em média)
POINT_MAX_RADIUS_M = 900      # grupo mais espalhado que isso é dividido em dois...
POINT_SPLIT_MIN_PEOPLE = 150  # ...se tiver mais gente que isso (povoados separados)
ZONE_GRID_M = 2500          # células maiores usadas no modelo de viagens
TARGET_MEAN_COMMUTE_MIN = 35  # tempo médio de carro casa→trabalho que o modelo calibra
RANDOM_SEED = 42

# Área construída (m²) assumida para um endereço de trabalho do CNEFE que não cai
# dentro de nenhum prédio mapeado no OSM. Espécies do CNEFE: 2=domicílio coletivo,
# 3=agropecuário, 4=ensino, 5=saúde, 6=outras finalidades (comércio, serviços,
# indústria), 8=religioso.
FALLBACK_JOB_AREA_M2 = {2: 300, 3: 300, 4: 1500, 5: 800, 6: 150, 8: 200}
CEMPRE_URL = "https://apisidra.ibge.gov.br/values/t/6450/n6/in%20n3%2035/v/707/p/last"

# --- Aeroportos -----------------------------------------------------------------
# "jobs" = viagens diárias atraídas pelo aeroporto (funcionários + passageiros),
# na mesma escala que o jogo usa: ~1.700 por milhão de passageiros/ano
# (Londres, Dublin e Sapporo no jogo seguem essa proporção).
# Os terminais são lidos do OpenStreetMap (aeroway=terminal).
# Passageiros/ano aproximados (2024). Aeroportos fora da área são ignorados.
AIRPORTS = [
    {"icao": "SBGR", "iata": "GRU", "name": "Guarulhos", "pax_millions": 44.0},
    {"icao": "SBSP", "iata": "CGH", "name": "Congonhas", "pax_millions": 23.0},
    {"icao": "SBKP", "iata": "VCP", "name": "Viracopos", "pax_millions": 12.0},
    {"icao": "SBMT", "iata": "MTE", "name": "Campo de Marte", "pax_millions": 0.5},
]
AIRPORT_JOBS_PER_MILLION_PAX = 1700
AIRPORT_DECAY_MIN = 60       # passageiros vêm de longe: decaimento bem mais fraco

# --- Profundidade da água ----------------------------------------------------------
# Sem batimetria detalhada, a profundidade vem da distância até a margem:
# profundidade = MAX × (1 − e^(−distância/RAMPA)). Vale para mar, rios e represas.
WATER_MAX_DEPTH_M = 15.0
WATER_DEPTH_RAMP_M = 150.0      # maior = afunda mais devagar a partir da margem
# Largura usada para rios que no OSM são só uma linha e não têm `width`.
# (Os rios grandes, como Tietê e Pinheiros, já têm o contorno desenhado no OSM.)
RIVER_DEFAULT_WIDTH_M = 15.0
CANAL_DEFAULT_WIDTH_M = 10.0
# ocean_depth_index.json (só para o jogo saber onde o túnel passa sob a água; o que
# aparece na tela vem das tiles e não muda). O jogo guarda cada polígono na memória:
DEPTH_INDEX_SIMPLIFY_M = 10.0   # tolerância do contorno de cada faixa de profundidade
DEPTH_INDEX_MIN_M2 = 2000.0     # pedaços de faixa menores que isso (lagoas, poças) ficam fora
DEPTH_INDEX_CHUNK = 2           # recorta as faixas em blocos de 2×2 células da grade (era 1×1)

# --- Velocidades de carro (km/h, horário de pico em SP) -------------------------
ROAD_SPEEDS_KMH = {
    "motorway": 55, "motorway_link": 35, "trunk": 42, "trunk_link": 30,
    "primary": 28, "primary_link": 25, "secondary": 25, "secondary_link": 22,
    "tertiary": 22, "tertiary_link": 20, "unclassified": 20, "residential": 18,
    "living_street": 10, "service": 12,
}
# Ruas do roads.geojson: vértices que desviam menos que isso da linha são removidos.
# O jogo guarda todas as ruas na memória; com 2 m o arquivo cai à metade sem mudar o desenho.
ROAD_SIMPLIFY_M = 2.0
# Trechos seguidos com o mesmo nome, classe e estrutura viram uma linha só (até esse
# comprimento): menos objetos na memória do jogo, mesmo desenho.
ROAD_MERGE_MAX_M = 1000.0
# Ruas tiradas fora da área urbana (setores rurais do Censo 2022): estradas vicinais
# (`unclassified`) e ruas residenciais sem nome. Ninguém traça metrô por elas.
ROAD_DROP_RURAL = {"unclassified"}
ROAD_DROP_RURAL_UNNAMED = {"residential"}
PARKING_OVERHEAD_S = 180    # tempo fixo para estacionar/sair da garagem

# --- Mapa (tiles) ---------------------------------------------------------------
TILE_MIN_ZOOM = 5
TILE_MAX_ZOOM = 15
BUILDING_MIN_ZOOM = 12
DEFAULT_BUILDING_HEIGHT = 6.0
# buildings_index.bin (colisão de vias com fundações; os prédios desenhados vêm das tiles):
BUILDING_INDEX_MIN_M2 = 15.0     # edículas, guaritas e quiosques menores que isso ficam fora
BUILDING_INDEX_SIMPLIFY_M = 1.0  # tolerância do contorno de cada prédio
WORKERS = 6                  # processos em paralelo ao gerar tiles

# --- Pastas ---------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
WORK = ROOT / "data" / "work" / CODE
OUT = ROOT / "output" / CODE

OSM_URL = "https://download.geofabrik.de/south-america/brazil/sudeste-latest.osm.pbf"
SETORES_URL = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/"
               "Agregados_por_Setores_Censitarios/malha_com_atributos/setores/gpkg/UF/SP/"
               "SP_setores_CD2022.gpkg")
CNEFE_DIR_URL = ("https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/"
                 "Censo_Demografico_2022/Arquivos_CNEFE/CSV/Municipio/35_SP/")
# Moradores por idade em cada setor (Censo 2022, Agregados por setores: demografia)
DEMOGRAFIA_URL = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/"
                  "Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/"
                  "Agregados_por_setores_demografia_BR.zip")
# Amostra do Censo 2010: município de residência × município de trabalho
CENSO2010_MICRODADOS_URL = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2010/"
                            "Resultados_Gerais_da_Amostra/Microdados/")
# Ocupados por local de trabalho, por município (Censo 2022, SIDRA tabela 10329):
# total, no próprio domicílio, no município fora de casa, em outro município
TRABALHO_URL = ("https://apisidra.ibge.gov.br/values/t/10329/n6/in%20n3%2035/v/13373/p/all/"
                "c469/79176,12168,12169,12188/c2/6794/c386/9680/c2087/79177")

# --- Demanda especial: escolas técnicas e universidades (INEP) ----------------------
INEP_ESCOLAR_ZIP = "microdados_censo_escolar_2025.zip"
INEP_SUPERIOR_ZIP = "microdados_censo_educacao_superior_2025.zip"
INEP_ESCOLAR_URL = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2025_.zip"
INEP_SUPERIOR_URL = "https://download.inep.gov.br/microdados/microdados_censo_educacao_superior_2025.zip"
# Viagens por dia por matrícula presencial (nem todo aluno vai todo dia; Nova York no
# jogo usa ~0,64 viagem por aluno de universidade).
UNIVERSITY_DAILY_SHARE = 0.6
TECH_SCHOOL_DAILY_SHARE = 0.6
SPECIAL_MIN_TRIPS = 100         # lugares menores que isso ficam de fora
STUDENT_DECAY_MIN = 30          # alunos vêm de mais perto que passageiros de aeroporto

# --- Demanda especial: hospitais (CNES, Ministério da Saúde) ------------------------------
CNES_FILE = "BASE_DE_DADOS_CNES_202610.ZIP"
CNES_URL = "ftp://ftp.datasus.gov.br/cnes/" + CNES_FILE
# chegadas por leito por dia de pacientes de ambulatório e pronto-socorro, visitas e
# acompanhantes (o ITE conta ~5 chegadas de veículos por leito, metade delas de funcionários)
HOSPITAL_TRIPS_PER_BED = 3.0
HOSPITAL_DECAY_MIN = 30         # quem vai ao hospital vem de perto, como os alunos

# --- Demanda especial: rodoviárias --------------------------------------------------------
# Embarques por dia em cada terminal. Não há estatística oficial atual publicada (a Socicam
# e a ARTESP não divulgam por terminal); os números abaixo são os mais recentes encontrados.
# Ficam de fora os terminais sem número publicado (Santos, São José dos Campos, Jundiaí…).
# (id, nome, lon, lat, embarques/dia, fonte) — posições do OpenStreetMap
BUS_TERMINALS = [
    ("TIE", "Terminal Rodoviário Tietê", -46.6245, -23.5163, 30100,
     "11 milhões de embarques/ano (São Paulo para Curiosos, 2014, via Wikipédia)"),
    ("BFU", "Terminal Rodoviário Barra Funda", -46.6674, -23.5249, 19400,
     "7,09 milhões de embarques em 2003 (Wikipédia, Terminal Intermodal Palmeiras-Barra Funda)"),
    ("JAB", "Terminal Rodoviário Jabaquara", -46.6420, -23.6460, 7500,
     "cerca de 15 mil usuários/dia, metade embarques (site do terminal)"),
    ("CPS", "Terminal Rodoviário de Campinas - Ramos de Azevedo", -47.0725, -22.9058, 10000,
     "11 milhões de passageiros nos 3 primeiros anos, 2008–2011 (Prefeitura de Campinas, via Wikipédia)"),
    ("SOR", "Terminal Rodoviário Sorocaba", -47.4567, -23.5067, 2300,
     "cerca de 2.300 passageiros/dia (imprensa local, 2025)"),
]
# metade de quem embarca mora no mapa e sai de casa (a outra metade é visitante voltando);
# cada um vira uma ida e volta diária casa ↔ terminal, como nos aeroportos
BUS_TERMINAL_RESIDENT_SHARE = 0.5
BUS_TERMINAL_DECAY_MIN = 45     # a rodoviária atrai gente da cidade toda (mais longe que o hospital)

# --- Empregos formais por CEP: RAIS (Ministério do Trabalho) ---------------------------
RAIS_ESTAB_FILE = "RAIS_ESTAB_PUB_2025.7z"
RAIS_ESTAB_URL = "ftp://ftp.mtps.gov.br/pdet/microdados/RAIS/2025/RAIS_ESTAB_PUB.7z"

# --- Pesquisa Origem e Destino 2023 do Metrô (RMSP) -----------------------------------
OD_METRO_FILE = "Site_190225_PesquisaOD2023.zip"
OD_METRO_URL = "https://transparencia.metrosp.com.br/sites/default/files/" + OD_METRO_FILE
# cópia do Internet Archive, usada quando o portal do Metrô está fora do ar
OD_METRO_ARCHIVE_URL = ("https://web.archive.org/web/20260802141604id_/"
                        "https://transparencia.metrosp.com.br/sites/default/files/" + OD_METRO_FILE)
OD_METRO_SHA256 = "1844d38ad83c86cbb679f24c04e317aa49704c5009f8e5a0d0246f026f06bd9d"
OD_SMOOTH_KM = 2.5      # suavização da matriz da pesquisa (a amostra é esparsa por par de zonas)
OD_RATIO_CLIP = (0.1, 10.0)   # quanto a pesquisa pode mudar o gravitacional em cada par de zonas
OD_ITERATIONS = 3

# --- Censo 2022, resultados da amostra por área de ponderação ----------------------
_AMOSTRA = "https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Microdados_e_Areas_de_Ponderacao/"
AREAS_COMPOSICAO_URL = (_AMOSTRA + "Documentacao/%c3%81reas%20de%20pondera%c3%a7%c3%a3o/"
                        "Composi%c3%a7%c3%a3o%20das%20%c3%81reas%20de%20Pondera%c3%a7%c3%a3o.xlsx")
AREAS_TABELAS_URL = _AMOSTRA + "Areas_de_Ponderacao/tabelas_xlsx_20261123.zip"
