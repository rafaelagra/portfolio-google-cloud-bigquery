-- =============================================================================
-- ARQUIVO: 02_explorar_schema.sql
-- OBJETIVO: explorar schema, tipos, volume e qualidade da tabela no console.
-- Rode cada bloco separadamente (selecione o trecho e clique em "Executar").
-- Se der erro de região (EU x US): Mais > Configurações de consulta >
-- Local dos dados = "Várias regiões: Estados Unidos (US)" > Salvar.
-- =============================================================================

-- 1) Schema e tipos de dados da tabela principal
SELECT column_name, data_type, is_nullable, ordinal_position
FROM london_crime_analytics.INFORMATION_SCHEMA.COLUMNS
WHERE table_name = 'crimes_londres'
ORDER BY ordinal_position;

-- 2) Tabelas do dataset, linhas e tamanho
SELECT table_id, row_count, ROUND(size_bytes / POW(1024, 2), 1) AS tamanho_mb
FROM london_crime_analytics.__TABLES__
ORDER BY table_id;

-- 3) Volume e abrangência
SELECT
  COUNT(*)                    AS linhas,
  SUM(value)                  AS total_crimes,
  MIN(data_referencia)        AS primeiro_mes,
  MAX(data_referencia)        AS ultimo_mes,
  COUNT(DISTINCT borough)     AS boroughs,
  COUNT(DISTINCT lsoa_code)   AS lsoas,
  COUNT(DISTINCT major_category) AS categorias,
  COUNT(DISTINCT minor_category) AS subcategorias,
  ROUND(100 * COUNTIF(value = 0) / COUNT(*), 1) AS pct_linhas_com_zero
FROM london_crime_analytics.crimes_londres;

-- 4) Nulos e valores inválidos
SELECT
  COUNTIF(lsoa_code IS NULL)      AS nulos_lsoa,
  COUNTIF(borough IS NULL)        AS nulos_borough,
  COUNTIF(major_category IS NULL) AS nulos_categoria,
  COUNTIF(minor_category IS NULL) AS nulos_subcategoria,
  COUNTIF(value IS NULL)          AS nulos_value,
  COUNTIF(year IS NULL)           AS nulos_year,
  COUNTIF(month IS NULL)          AS nulos_month,
  COUNTIF(value < 0)              AS valores_negativos,
  COUNTIF(month NOT BETWEEN 1 AND 12) AS meses_invalidos
FROM london_crime_analytics.crimes_londres;

-- 5) Crimes por ano e categoria (visão geral da tendência)
SELECT year, major_category, SUM(value) AS crimes
FROM london_crime_analytics.crimes_londres
GROUP BY year, major_category
ORDER BY major_category, year;
