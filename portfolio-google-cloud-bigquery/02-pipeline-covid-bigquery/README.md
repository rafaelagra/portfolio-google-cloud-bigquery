# Pipeline BigQuery → Python: COVID-19

Pipeline em Python que executa consultas no BigQuery de forma programática. Ele extrai, limpa e valida os dados e grava as bases finais em **CSV e Parquet**, com a documentação no próprio notebook.

| | |
|---|---|
| **Fonte** | `bigquery-public-data.covid19_jhu_csse.summary` (Johns Hopkins University – CSSE) |
| **Bases geradas** | Top 20 países por casos confirmados · série temporal diária do Brasil (fev/2020 a mar/2023) |
| **Ferramentas** | Python · `google-cloud-bigquery` · `pandas` · `pyarrow` · Jupyter |

## Fluxo do pipeline

```
BigQuery (dados públicos JHU)
   │  executar_query(): dry run → trava de custo → execução parametrizada → DataFrame
   ▼
Extração ── Top 20 países (@top_n) ── Série diária do país (@country = 'Brazil')
   ▼
Limpeza e padronização ── snake_case em português · tipos (Int64, datas) · colunas derivadas
   ▼
Validações ── schema · tipos · nulos · volume · unicidade · domínio · consistência · reconciliação
   │          (FALHA interrompe o pipeline antes de gravar)
   ▼
output/csv/  +  output/parquet/  +  output/validacao/ (relatório + metadados JSON)
```

## O que o pipeline faz de interessante

- **Consultas parametrizadas** (`@top_n`, `@country`) em vez de concatenar valores no SQL. A mesma consulta serve para qualquer país.
- **Controle de custo:** um *dry run* estima os bytes antes de cada consulta, e `maximum_bytes_billed` bloqueia consultas acima de 2 GB.
- **Funções de janela:** `LAG` calcula os novos casos e óbitos diários a partir dos valores acumulados.
- **Colunas derivadas:** posição no ranking, taxa de letalidade, média móvel de 7 dias e `flag_revisao_negativa`, que marca os dias em que a fonte revisou o acumulado para baixo.
- **Reutilização:** país, tamanho do ranking e pasta de saída mudam por variável de ambiente (`COUNTRY=Argentina TOP_N=10`), sem editar código.
- **Rastreabilidade:** `metadados_execucao.json` registra parâmetros, versões, IDs dos jobs do BigQuery, bytes processados e o resultado das validações.

## Resultados

![Novos casos no Brasil](imagens/brasil_novos_casos.png)

![Top 20 países](imagens/top20_paises.png)

- Em 09/03/2023 (última data publicada pela JHU), o Brasil era o **5º país em casos confirmados**: 37,1 milhões de casos e 699 mil óbitos, com letalidade de 1,89%.
- O pico da média móvel de novos casos foi de **189 mil/dia em janeiro de 2022** (onda Ômicron).

## Validações: 28 OK · 2 ALERTA · 0 FALHA

| Grupo | Exemplos de verificação |
|---|---|
| Schema e tipos | colunas e ordem esperadas, dtype de cada coluna |
| Nulos e volume | 0 nulos; Top 20 com exatamente 20 linhas; série com 1.108 dias contínuos |
| Domínio | contagens ≥ 0; óbitos ≤ casos; letalidade entre 0 e 100 |
| Consistência | soma dos novos casos = acumulado final (37.076.053) |
| Reconciliação entre bases | casos e óbitos do Brasil no Top 20 = último dia da série temporal |

Os 2 alertas são características da fonte e não erros: há 4 dias de revisão para baixo nos casos e 3 nos óbitos. Esses dias foram mantidos e sinalizados na base. O relatório completo está em [`output/validacao/relatorio_validacoes.csv`](output/validacao/relatorio_validacoes.csv).

## Arquivos

```
├── pipeline_covid_bigquery.ipynb      pipeline completo, executado e documentado
├── requirements.txt                   bibliotecas e versões usadas
├── imagens/                           gráficos gerados a partir das bases
└── output/
    ├── csv/                           bases tratadas (UTF-8, datas AAAA-MM-DD)
    ├── parquet/                       mesmas bases em Parquet (snappy, tipos preservados)
    └── validacao/                     relatorio_validacoes.csv + metadados_execucao.json
```

| Base | Linhas | Colunas |
|---|---|---|
| `covid_top20_paises_casos_confirmados` | 20 | posicao, pais, casos_confirmados, obitos, taxa_letalidade_pct, data_referencia |
| `covid_brazil_serie_temporal_diaria` | 1.108 | data, pais, casos_confirmados, obitos, novos_casos, novos_obitos, media_movel_7d_novos_casos, flag_revisao_negativa |

## Como executar

```bash
pip install -r requirements.txt
export GCP_PROJECT_ID=seu-projeto-gcp      # Windows: set GCP_PROJECT_ID=seu-projeto-gcp
jupyter nbconvert --to notebook --execute --inplace pipeline_covid_bigquery.ipynb
```

O notebook detecta a autenticação sozinho, nesta ordem: Service Account (`GOOGLE_APPLICATION_CREDENTIALS`), `gcloud auth application-default login` e, por último, login no navegador.

## Possíveis evoluções

Agendar a execução (Cloud Scheduler ou cron), gravar as bases tratadas de volta no BigQuery, particionar o Parquet por ano e mês e adicionar testes automatizados (pytest) para as funções de limpeza e validação.
