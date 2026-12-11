# Pipeline BigQuery → Python (COVID-19)

Extrai dados do dataset público `bigquery-public-data.covid19_jhu_csse.summary` com Python, trata, valida e
salva as bases em CSV e Parquet. Toda a documentação do pipeline está no próprio notebook.

## Conteúdo da entrega

```
entrega_pipeline_bigquery/
├── pipeline_covid_bigquery.ipynb   # pipeline completo, executado e documentado
├── requirements.txt                # bibliotecas e versões
├── README.md
└── output/
    ├── csv/
    │   ├── covid_top20_paises_casos_confirmados.csv
    │   └── covid_brazil_serie_temporal_diaria.csv
    ├── parquet/
    │   ├── covid_top20_paises_casos_confirmados.parquet
    │   └── covid_brazil_serie_temporal_diaria.parquet
    └── validacao/
        ├── relatorio_validacoes.csv   # resultado de cada validação (OK / ALERTA / FALHA)
        └── metadados_execucao.json    # parâmetros, jobs do BigQuery, limpeza, arquivos gerados
```

## Bases geradas

| Arquivo | Linhas | Colunas |
|---|---|---|
| `covid_top20_paises_casos_confirmados` | 20 | posicao, pais, casos_confirmados, obitos, taxa_letalidade_pct, data_referencia |
| `covid_brazil_serie_temporal_diaria` | 1.108 (2020-02-26 a 2023-03-09) | data, pais, casos_confirmados, obitos, novos_casos, novos_obitos, media_movel_7d_novos_casos, flag_revisao_negativa |

## Como executar

```bash
pip install -r requirements.txt
set GCP_PROJECT_ID=seu-projeto-gcp      # Linux/Mac: export GCP_PROJECT_ID=...
jupyter nbconvert --to notebook --execute --inplace pipeline_covid_bigquery.ipynb
```

Autenticação (o notebook detecta sozinho, nesta ordem): `GOOGLE_APPLICATION_CREDENTIALS` (Service Account) →
`gcloud auth application-default login` → login no navegador via `pydata-google-auth`.

Parâmetros reutilizáveis por variável de ambiente: `COUNTRY` (padrão `Brazil`), `TOP_N` (padrão `20`),
`BQ_LOCATION` (padrão `US`) e `OUTPUT_DIR` (padrão `output`).
