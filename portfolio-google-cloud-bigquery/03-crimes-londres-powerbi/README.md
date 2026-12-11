# Crimes em Londres: BigQuery + Python + Power BI

Solução de ponta a ponta que integra **BigQuery, Python e Power BI** para estruturar uma base analítica de crimes em Londres e montar um **dashboard executivo** de apoio à priorização de ações de segurança pública.

> **Pergunta de negócio:** quais tipos de crime estão crescendo ou diminuindo ao longo do tempo em Londres, em quais bairros (*boroughs*), e onde devem ser priorizadas as ações de prevenção e a alocação de recursos policiais?

![Dashboard: Visão Executiva](imagens/dashboard_visao_executiva.png)

## Resposta em números (2016 vs 2015)

| 736.121 crimes em 2016 | +3,4% vs 2015 | 30 de 33 boroughs em alta | Violência contra a Pessoa: +59% em 3 anos |
|:---:|:---:|:---:|:---:|

- **Crescendo:** Violência contra a Pessoa é o principal vetor de alta (de 146 mil para 232 mil em três anos). Furto e Receptação, o maior volume da cidade, voltou a crescer em 2016.
- **Diminuindo:** Arrombamento e Drogas caem de forma consistente, cerca de −22% em três anos.
- **Onde priorizar:** **Haringey** (+10,3% no ano, +31% em três anos), Tower Hamlets, Southwark, Brent, Greenwich, Hackney, Wandsworth e Hillingdon combinam volume acima da mediana com crescimento acima da média de Londres.
- **Manter efetivo:** Westminster tem o maior volume (48 mil crimes), mas está estável (−10% em três anos). Reduzir o efetivo ali deixaria a demanda descoberta.

## Arquitetura

```
london_crime_by_lsoa.csv (Metropolitan Police / Kaggle, 13.490.604 linhas)
        │  Python: CSV → Parquet → BigQuery
        ▼
london_crime_analytics (BigQuery)
   ├── crime_by_lsoa_m      dados brutos
   ├── crimes_londres       tabela principal, particionada por ano e clusterizada por borough e tipo
   ├── fato_crimes_mensal   mês × borough × tipo × subtipo (112.968 linhas) ─┐
   ├── dim_calendario       108 meses                                         ├─► Power BI (Import)
   ├── dim_borough          33 boroughs com zona e sub-região                 │   modelo estrela
   └── dim_categoria        9 tipos e 32 subtipos, com tradução PT            ─┘
        │
        └─► Python: conexão, validação de qualidade e cálculo independente das tendências
```

> A tabela pública `bigquery-public-data.london_crime` foi retirada do catálogo do Google. Por isso, a mesma base ([Kaggle: London Crime](https://www.kaggle.com/datasets/jboysen/london-crime)) foi carregada no projeto via Python, com o mesmo volume da tabela original.

## Etapas

### 1. BigQuery
Dataset `london_crime_analytics` com a tabela principal `crimes_londres` (13,5 mi de linhas, 1,23 GB), **particionada por ano e clusterizada** por `borough` e `major_category` para reduzir custo de consulta. A camada analítica (fato + 3 dimensões) é criada por [`4_apoio/sql/01_criar_estrutura_bigquery.sql`](4_apoio/sql/01_criar_estrutura_bigquery.sql).

![Projeto no BigQuery](1_print_bigquery/print_bigquery_crimes_londres.png)

### 2. Python
[`2_script_python/conexao_bigquery_london_crime.py`](2_script_python/conexao_bigquery_london_crime.py), organizado em 5 etapas:

| Etapa | O que faz |
|---|---|
| Configuração | projeto, dataset, schema esperado e trava de custo |
| Conexão e carga | autenticação (conta de serviço, ADC ou navegador), teste com `SELECT 1` e carga do CSV |
| Consultas | *dry run* para estimar o volume e execução das consultas SQL |
| Validação | tipos, volume, nulos, domínios, duplicidades, completude e reconciliação |
| Manipulação | variação anual e em 3 anos, Índice de Prioridade e quadrantes; exporta 7 CSVs |

**Validação: 25 OK · 1 ALERTA · 0 ERRO.** O alerta é um achado de qualidade: *Fraud or Forgery* e *Sexual Offences* só têm registros em 2008, por isso ficaram fora da leitura de tendência.

### 3. Power BI
- Conector BigQuery em modo Import, **parametrizado** (`ProjetoGCP`, `DatasetBQ`).
- **Modelo estrela:** `fCrimes` → `dCalendario`, `dBorough` e `dCategoria` (1:N).
- **21 medidas DAX** em pastas: volume (ano, ano anterior, média móvel de 12 meses), tendência (variação YoY e em 3 anos, ▲▼●) e priorização.
- **4 páginas:** Visão Executiva · Tipos de Crime · Boroughs e Priorização · Metodologia e Qualidade.

### Índice de Prioridade
```
Índice (0–100) = 60% × volume relativo (crimes ÷ maior borough)
               + 40% × crescimento relativo (posição min-max da variação % entre os 33 boroughs)
```
O índice foi calculado **de forma independente em Python (pandas) e em DAX**, e os resultados coincidem (ex.: Westminster 68,5, Haringey 58,8), o que confirma a coerência do dashboard.

## Arquivos

| Pasta / arquivo | Conteúdo |
|---|---|
| `1_print_bigquery/` | Print do projeto no BigQuery com a tabela e o schema |
| `2_script_python/` | Script de conexão, validação e análise + `requirements.txt` |
| `3_powerbi/Crimes_Londres_Dashboard.pbix` | Dashboard (abrir no Power BI Desktop) |
| `4_apoio/sql/` | Scripts SQL de criação da estrutura e exploração do schema |
| `4_apoio/saidas_python/` | 7 CSVs gerados pelo Python (validação, tendências, priorização) |
| `RELATORIO_ENTREGA.pdf` | Relatório completo com metodologia, resultados e recomendações |
| `imagens/` | Recorte do dashboard usado neste README |

## Como executar

```bash
pip install -r 2_script_python/requirements.txt

# 1ª execução: baixe o .zip do Kaggle, carregue no BigQuery e crie as tabelas
python 2_script_python/conexao_bigquery_london_crime.py --projeto SEU-PROJETO --carregar-csv archive.zip --criar-estrutura

# execuções seguintes: conexão, validação e análise
python 2_script_python/conexao_bigquery_london_crime.py --projeto SEU-PROJETO
```

Para o dashboard, abra o `.pbix` e altere o parâmetro `ProjetoGCP` para o seu projeto.

## Limitações

Os números são absolutos, sem ajuste por população (Westminster concentra turistas e trabalhadores). Parte da alta da violência a partir de 2014 pode refletir mudanças na forma de registro policial. A base termina em dezembro de 2016.
