-- =============================================================================
-- PROJETO: Análise de Crimes em Londres (BigQuery + Python + Power BI)
-- ARQUIVO: 01_criar_estrutura_bigquery.sql
-- OBJETIVO: criar o dataset e as tabelas analíticas no SEU projeto do BigQuery
--
-- COMO USAR
--   1. No console do BigQuery (https://console.cloud.google.com/bigquery),
--      selecione o seu projeto no topo da tela.
--   2. ANTES: carregue os dados brutos com o Python (a tabela pública
--      bigquery-public-data.london_crime foi retirada do catálogo do Google):
--        python conexao_bigquery_london_crime.py --carregar-csv archive.zip
--      Isso cria london_crime_analytics.crime_by_lsoa_m a partir do CSV do Kaggle
--      (https://www.kaggle.com/datasets/jboysen/london-crime).
--      (Ou rode o Python com --carregar-csv ... --criar-estrutura e ele executa
--      este arquivo sozinho.)
--   3. Abra um novo editor de consulta (+), cole TODO este arquivo e clique em
--      "Executar". Os comandos rodam em sequência (script de várias instruções).
--   4. Como o projeto não é escrito nos nomes abaixo, tudo é criado no projeto
--      que estiver selecionado no console.
--
-- FONTE: london_crime_by_lsoa.csv (Metropolitan Police Service / London
--        Datastore, publicado no Kaggle), carregado em
--        london_crime_analytics.crime_by_lsoa_m. É o mesmo conteúdo da antiga
--        tabela pública bigquery-public-data.london_crime.crime_by_lsoa_m:
--        contagem mensal de crimes por LSOA, jan/2008 a dez/2016, ~13,5 mi linhas.
--
-- CUSTO: a cópia lê ~1 GB (bem abaixo do 1 TB gratuito/mês). Funciona no
--        BigQuery Sandbox (sem cartão). No Sandbox as tabelas expiram em 60 dias.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 0) REGIÃO DE EXECUÇÃO
--    Os dados ficam na multirregião US. Se o console estiver configurado
--    para outra região (ex.: EU), o script falha com "Location specified in
--    query US is not consistent with current execution region EU".
--    Esta linha força a execução em US (precisa ser a 1ª instrução do script).
-- -----------------------------------------------------------------------------
SET @@location = 'US';


-- -----------------------------------------------------------------------------
-- 1) DATASET
--    Criado na região "US" (mesma usada pelo script Python na carga do CSV).
-- -----------------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS london_crime_analytics
OPTIONS (
  location    = 'US',
  description = 'Base analítica de crimes em Londres (2008-2016) para análise de tendências e priorização de policiamento'
);


-- -----------------------------------------------------------------------------
-- 2) TABELA PRINCIPAL (camada bruta, fiel à origem)
--    Mantém as colunas originais e acrescenta data_referencia (DATE) para
--    facilitar a análise temporal.
--    Particionada por ano e clusterizada por borough/categoria para reduzir o
--    volume lido nas consultas.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE london_crime_analytics.crimes_londres
PARTITION BY RANGE_BUCKET(year, GENERATE_ARRAY(2008, 2018, 1))
CLUSTER BY borough, major_category
OPTIONS (
  description = 'Crimes de Londres (london_crime_by_lsoa): contagem mensal de crimes por LSOA, borough e categoria (2008-2016)'
)
AS
SELECT
  lsoa_code,                                    -- código da área (LSOA)
  borough,                                      -- bairro/distrito administrativo de Londres
  major_category,                               -- tipo de crime (categoria principal)
  minor_category,                               -- subtipo de crime
  value,                                        -- quantidade de crimes no mês
  year,                                         -- ano
  month,                                        -- mês (1-12)
  DATE(year, month, 1) AS data_referencia       -- 1º dia do mês, para eixo temporal
FROM london_crime_analytics.crime_by_lsoa_m;


-- -----------------------------------------------------------------------------
-- 3) FATO MENSAL (camada analítica consumida pelo Power BI)
--    Agrega LSOA -> borough. Reduz ~13,5 mi de linhas para ~100 mil, mantendo
--    toda a informação necessária para tendência por tempo, tipo e bairro.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE london_crime_analytics.fato_crimes_mensal
CLUSTER BY borough, categoria
OPTIONS (description = 'Crimes por mês x borough x categoria x subcategoria')
AS
SELECT
  data_referencia,
  year                                           AS ano,
  month                                          AS mes,
  borough,
  major_category                                 AS categoria,
  minor_category                                 AS subcategoria,
  CONCAT(major_category, ' | ', minor_category)  AS chave_categoria,
  SUM(value)                                     AS total_crimes,
  COUNTIF(value > 0)                             AS lsoas_com_ocorrencia
FROM london_crime_analytics.crimes_londres
GROUP BY data_referencia, ano, mes, borough, categoria, subcategoria, chave_categoria;


-- -----------------------------------------------------------------------------
-- 4) DIMENSÃO CALENDÁRIO (mensal, jan/2008 a dez/2016)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE london_crime_analytics.dim_calendario
OPTIONS (description = 'Calendário mensal para análise temporal')
AS
WITH limites AS (
  SELECT MIN(data_referencia) AS inicio, MAX(data_referencia) AS fim
  FROM london_crime_analytics.fato_crimes_mensal
),
meses AS (
  SELECT d AS data_referencia
  FROM limites, UNNEST(GENERATE_DATE_ARRAY(inicio, fim, INTERVAL 1 MONTH)) AS d
)
SELECT
  data_referencia,
  EXTRACT(YEAR    FROM data_referencia) AS ano,
  EXTRACT(MONTH   FROM data_referencia) AS mes,
  EXTRACT(QUARTER FROM data_referencia) AS trimestre,
  CONCAT('T', CAST(EXTRACT(QUARTER FROM data_referencia) AS STRING)) AS trimestre_nome,
  CASE EXTRACT(MONTH FROM data_referencia)
    WHEN 1 THEN 'Janeiro'  WHEN 2 THEN 'Fevereiro' WHEN 3 THEN 'Março'
    WHEN 4 THEN 'Abril'    WHEN 5 THEN 'Maio'      WHEN 6 THEN 'Junho'
    WHEN 7 THEN 'Julho'    WHEN 8 THEN 'Agosto'    WHEN 9 THEN 'Setembro'
    WHEN 10 THEN 'Outubro' WHEN 11 THEN 'Novembro' ELSE 'Dezembro'
  END AS nome_mes,
  CONCAT(
    CASE EXTRACT(MONTH FROM data_referencia)
      WHEN 1 THEN 'jan' WHEN 2 THEN 'fev' WHEN 3 THEN 'mar' WHEN 4 THEN 'abr'
      WHEN 5 THEN 'mai' WHEN 6 THEN 'jun' WHEN 7 THEN 'jul' WHEN 8 THEN 'ago'
      WHEN 9 THEN 'set' WHEN 10 THEN 'out' WHEN 11 THEN 'nov' ELSE 'dez'
    END, '/', CAST(EXTRACT(YEAR FROM data_referencia) AS STRING)) AS mes_ano
FROM meses;


-- -----------------------------------------------------------------------------
-- 5) DIMENSÃO BOROUGH (geografia)
--    Os 33 boroughs de Londres com código ONS, zona (Inner/Outer London,
--    definição estatística do ONS) e sub-região (London Plan 2011).
--    Partimos dos boroughs que EXISTEM nos dados (LEFT JOIN) para que um nome
--    divergente apareça como "Não mapeado" em vez de sumir.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE london_crime_analytics.dim_borough
OPTIONS (description = 'Boroughs de Londres com zona e sub-região')
AS
WITH referencia AS (
  SELECT * FROM UNNEST([
    STRUCT('City of London' AS borough, 'E09000001' AS codigo_ons, 'Inner London' AS zona, 'Central' AS sub_regiao),
    ('Barking and Dagenham',   'E09000002', 'Outer London', 'East'),
    ('Barnet',                 'E09000003', 'Outer London', 'North'),
    ('Bexley',                 'E09000004', 'Outer London', 'East'),
    ('Brent',                  'E09000005', 'Outer London', 'West'),
    ('Bromley',                'E09000006', 'Outer London', 'South'),
    ('Camden',                 'E09000007', 'Inner London', 'Central'),
    ('Croydon',                'E09000008', 'Outer London', 'South'),
    ('Ealing',                 'E09000009', 'Outer London', 'West'),
    ('Enfield',                'E09000010', 'Outer London', 'North'),
    ('Greenwich',              'E09000011', 'Outer London', 'East'),
    ('Hackney',                'E09000012', 'Inner London', 'East'),
    ('Hammersmith and Fulham', 'E09000013', 'Inner London', 'West'),
    ('Haringey',               'E09000014', 'Inner London', 'North'),
    ('Harrow',                 'E09000015', 'Outer London', 'West'),
    ('Havering',               'E09000016', 'Outer London', 'East'),
    ('Hillingdon',             'E09000017', 'Outer London', 'West'),
    ('Hounslow',               'E09000018', 'Outer London', 'West'),
    ('Islington',              'E09000019', 'Inner London', 'Central'),
    ('Kensington and Chelsea', 'E09000020', 'Inner London', 'Central'),
    ('Kingston upon Thames',   'E09000021', 'Outer London', 'South'),
    ('Lambeth',                'E09000022', 'Inner London', 'Central'),
    ('Lewisham',               'E09000023', 'Inner London', 'East'),
    ('Merton',                 'E09000024', 'Outer London', 'South'),
    ('Newham',                 'E09000025', 'Inner London', 'East'),
    ('Redbridge',              'E09000026', 'Outer London', 'East'),
    ('Richmond upon Thames',   'E09000027', 'Outer London', 'West'),
    ('Southwark',              'E09000028', 'Inner London', 'Central'),
    ('Sutton',                 'E09000029', 'Outer London', 'South'),
    ('Tower Hamlets',          'E09000030', 'Inner London', 'East'),
    ('Waltham Forest',         'E09000031', 'Outer London', 'East'),
    ('Wandsworth',             'E09000032', 'Inner London', 'South'),
    ('Westminster',            'E09000033', 'Inner London', 'Central')
  ])
),
boroughs_dados AS (
  SELECT DISTINCT borough FROM london_crime_analytics.fato_crimes_mensal
)
SELECT
  d.borough,
  COALESCE(r.codigo_ons, 'N/D')                                AS codigo_ons,
  COALESCE(r.zona, 'Não mapeado')                              AS zona,
  CASE r.zona WHEN 'Inner London' THEN 'Londres Interior'
              WHEN 'Outer London' THEN 'Londres Exterior'
              ELSE 'Não mapeado' END                           AS zona_pt,
  COALESCE(r.sub_regiao, 'Não mapeado')                        AS sub_regiao,
  CASE r.sub_regiao WHEN 'Central' THEN 'Centro' WHEN 'East' THEN 'Leste'
                    WHEN 'North' THEN 'Norte'    WHEN 'South' THEN 'Sul'
                    WHEN 'West' THEN 'Oeste'     ELSE 'Não mapeado' END AS sub_regiao_pt,
  'London, United Kingdom'                                      AS cidade_pais
FROM boroughs_dados AS d
LEFT JOIN referencia AS r USING (borough);


-- -----------------------------------------------------------------------------
-- 6) DIMENSÃO CATEGORIA (tipo e subtipo de crime, com tradução)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE london_crime_analytics.dim_categoria
OPTIONS (description = 'Tipos (categoria) e subtipos (subcategoria) de crime')
AS
SELECT DISTINCT
  chave_categoria,
  categoria,
  subcategoria,
  CASE categoria
    WHEN 'Burglary'                    THEN 'Arrombamento (Burglary)'
    WHEN 'Criminal Damage'             THEN 'Dano/Vandalismo'
    WHEN 'Drugs'                       THEN 'Drogas'
    WHEN 'Fraud or Forgery'            THEN 'Fraude ou Falsificação'
    WHEN 'Other Notifiable Offences'   THEN 'Outras Ofensas Notificáveis'
    WHEN 'Robbery'                     THEN 'Roubo'
    WHEN 'Sexual Offences'             THEN 'Crimes Sexuais'
    WHEN 'Theft and Handling'          THEN 'Furto e Receptação'
    WHEN 'Violence Against the Person' THEN 'Violência contra a Pessoa'
    ELSE categoria
  END AS categoria_pt
FROM london_crime_analytics.fato_crimes_mensal;


-- -----------------------------------------------------------------------------
-- 7) VALIDAÇÃO RÁPIDA (o resultado desta última consulta aparece na tela)
--    Esperado: totais iguais entre origem, tabela copiada e fato; 33 boroughs;
--    108 meses; nenhum borough "Não mapeado".
-- -----------------------------------------------------------------------------
SELECT
  (SELECT COUNT(*)   FROM london_crime_analytics.crime_by_lsoa_m)            AS linhas_origem,
  (SELECT COUNT(*)   FROM london_crime_analytics.crimes_londres)               AS linhas_copiadas,
  (SELECT SUM(value) FROM london_crime_analytics.crimes_londres)               AS crimes_tabela_principal,
  (SELECT SUM(total_crimes) FROM london_crime_analytics.fato_crimes_mensal)    AS crimes_fato_mensal,
  (SELECT COUNT(*)   FROM london_crime_analytics.fato_crimes_mensal)           AS linhas_fato_mensal,
  (SELECT COUNT(*)   FROM london_crime_analytics.dim_calendario)               AS meses_calendario,
  (SELECT COUNT(*)   FROM london_crime_analytics.dim_borough)                  AS boroughs,
  (SELECT COUNTIF(zona = 'Não mapeado') FROM london_crime_analytics.dim_borough) AS boroughs_nao_mapeados,
  (SELECT COUNT(DISTINCT categoria) FROM london_crime_analytics.dim_categoria) AS categorias,
  (SELECT COUNT(*)   FROM london_crime_analytics.dim_categoria)                AS subcategorias;
