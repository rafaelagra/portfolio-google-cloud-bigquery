# Atividade — Consultas SQL Analíticas no BigQuery

Base pública: `bigquery-public-data.thelook_ecommerce` · Projeto de execução: `curso-ebac-480115` (BigQuery Sandbox)

## Arquivos da entrega

| Arquivo | Conteúdo |
|---|---|
| `atividade_sql_analitico_bigquery.ipynb` | Notebook executado: configuração, exploração, 4 queries documentadas, validação, exportação e conclusões |
| `csv/q01_receita_mensal_tendencia.csv` | Receita, pedidos, clientes, ticket médio e crescimento MoM/YoY por mês (2024–2025) |
| `csv/q02_margem_por_categoria.csv` | Receita, custo, lucro bruto, margem e participação por departamento/categoria (2025) |
| `csv/q03_clientes_por_pais_canal.csv` | Clientes, receita por cliente e taxa de recompra por país e canal (2025) |
| `csv/q04_logistica_por_centro_distribuicao.csv` | Prazos de despacho/entrega (média e P90) e taxas de devolução/cancelamento por CD (2025) |
| `csv/dicionario_de_dados.csv` | Tipo e descrição de cada coluna exportada |
| `requirements.txt` | Dependências Python |

## Como reproduzir (VS Code)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GCP_PROJECT_ID = "curso-ebac-480115"
```

Abra o notebook no VS Code, selecione o kernel `.venv` e execute *Run All*. Na primeira execução sem `gcloud`, o navegador abre para login com a conta Google. Cada query processa menos de 11 MB.
