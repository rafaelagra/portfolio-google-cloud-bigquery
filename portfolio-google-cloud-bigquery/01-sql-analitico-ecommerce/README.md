# SQL analítico no BigQuery: e-commerce TheLook

Consultas SQL analíticas sobre uma base pública do BigQuery: exploração da base, validação dos resultados e documentação do raciocínio técnico e de negócio. O projeto foi executado no **VS Code** com notebook Jupyter.

| | |
|---|---|
| **Base** | `bigquery-public-data.thelook_ecommerce` (loja de vestuário on-line fictícia) |
| **Período** | 2024–2025 (Q01) e 2025 (Q02–Q04) |
| **Ferramentas** | BigQuery (Sandbox) · Python (`google-cloud-bigquery`, `pandas`) · VS Code + Jupyter |
| **Custo** | cada consulta processou menos de 11 MB |

## Objetivo

Aplicar SQL analítico a perguntas reais de negócio (receita, rentabilidade, clientes e operação) e garantir que os números sejam confiáveis. Para isso, a base é validada contra duplicidades, nulos e inconsistências antes de qualquer interpretação.

**Por que essa base?** Ela tem um domínio de negócio claro e um modelo relacional com várias tabelas, o que exige atenção a `JOIN`s e à granularidade. As colunas de data são ricas, e a base tem dados "imperfeitos" de propósito (status de cancelamento, nulos, grafias diferentes), bons para praticar validação.

## Exploração inicial

- 7 tabelas, ~3,35 milhões de registros, ~487 MB. A tabela fato `order_items` tem 181.503 itens de 125.144 pedidos.
- Em média, 1,45 item por pedido, por isso as consultas usam `COUNT(DISTINCT order_id)` e não contagem de linhas.
- 25% dos itens estão cancelados ou devolvidos, então o filtro de status é obrigatório para calcular receita.
- Há compras com datas futuras (a base é sintética). O recorte usa períodos fixos e fechados.

## As quatro consultas

| Consulta | Pergunta de negócio | Técnicas principais |
|---|---|---|
| `q01_receita_mensal_tendencia` | Como receita, pedidos, clientes e ticket médio evoluíram mês a mês? | `DATE_TRUNC`, `LAG(…, 1)` e `LAG(…, 12)` para crescimento MoM e YoY |
| `q02_margem_por_categoria` | Quais categorias geram mais lucro bruto, e com que margem? | `JOIN` N:1, `SUM() OVER ()` para participação, `RANK()` |
| `q03_clientes_por_pais_canal` | Quais países e canais trazem clientes mais valiosos e que mais recompram? | CTE por cliente (evita duplicidade), `CASE` para padronizar grafias, `HAVING` |
| `q04_logistica_por_centro_distribuicao` | Como cada centro de distribuição se comporta em prazo, devolução e cancelamento? | `TIMESTAMP_DIFF`, `APPROX_QUANTILES` (P90), `COUNTIF` |

O padrão de nomes `qNN_<tema>_<recorte>` é usado na consulta, no notebook e no arquivo CSV exportado.

## Principais resultados

![Receita mensal](imagens/q01_receita_mensal.png)

1. **Crescimento:** a receita foi de US$ 1,21 mi (2024) para **US$ 1,75 mi (2025), +44%**. O crescimento veio do número de pedidos (+45%), e o ticket médio ficou estável (~US$ 85). Há sazonalidade clara: vale em fevereiro e pico em dezembro.
2. **Rentabilidade:** a margem bruta geral é de **51,8%**. *Outerwear & Coats* (masculino) lidera em receita e lucro. *Suits & Sport Coats* é a 2ª em lucro com apenas 6% da receita, graças à margem de 59,7%: margem pesa tanto quanto volume. Cinco categorias têm margem abaixo de 40%.
3. **Clientes:** **China, EUA e Brasil concentram 75% da receita**, e o canal *Search* traz 75% dos clientes. A receita por cliente é parecida em todos os canais (US$ 95–103), e a recompra é baixa (9–17%). A maior alavanca de crescimento é a **retenção**.
4. **Operação:** os 10 centros têm desempenho homogêneo (despacho em ~36 h, entrega em ~4 dias, P90 de ~6,3 dias). O problema é sistêmico: **cerca de 1 em cada 4 itens é cancelado ou devolvido** em todos os centros.

![Lucro por categoria](imagens/q02_lucro_por_categoria.png)

## Validação

A validação foi automatizada em quatro frentes, e cada verificação retorna OK ou FALHA:

- **Duplicidades:** chaves primárias únicas em todas as tabelas, e todos os `JOIN`s são N:1.
- **Nulos:** zero nulos nas colunas usadas em filtros, chaves e cálculos. Os nulos de datas logísticas são estruturais e tratados por `AVG`/`APPROX_QUANTILES`.
- **Integridade:** nenhum item órfão, e os `INNER JOIN`s não descartaram linhas.
- **Reconciliação:** a receita de 2025 é **idêntica (US$ 1.748.291,40)** na Q01, na Q02, na Q03 sem `HAVING` e em uma consulta de controle independente.

> **Achado importante:** em ~30% dos itens enviados, a data de envio era *anterior* à data de criação do item. Medir o prazo a partir do item daria um despacho de **~13 h em vez de ~36 h**, subestimando o prazo em dois terços. A Q04 passou a medir a partir de `orders.created_at`.

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| [`atividade_sql_analitico_bigquery.ipynb`](atividade_sql_analitico_bigquery.ipynb) | Notebook executado: conexão, exploração, 4 consultas documentadas, validação, exportação e conclusões |
| `csv/q01_…` a `csv/q04_…` | Resultados exportados (nomes em `snake_case` com sufixo de unidade: `_usd`, `_pct`, `_dias`) |
| `csv/dicionario_de_dados.csv` | Tipo e descrição de cada coluna exportada |
| `imagens/` | Gráficos gerados a partir dos CSVs |
| `requirements.txt` | Dependências Python |

## Como executar (VS Code)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GCP_PROJECT_ID = "seu-projeto-gcp"
```

Abra o notebook, selecione o kernel `.venv` e execute *Run All*. Sem o `gcloud` instalado, o navegador abre para login com a conta Google na primeira execução.

## Limitações

A base é **sintética** e atualizada periodicamente pelo Google, então os números podem variar um pouco conforme a data de extração. A margem é **bruta** (não considera frete, impostos nem marketing), e as diferenças entre centros de distribuição não passaram por teste estatístico.
