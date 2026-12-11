# Projetos de Análise de Dados com Google BigQuery

Este repositório reúne 3 atividades práticas feitas no **curso de Análise de Dados da EBAC**.
Em todas elas usei o **Google BigQuery** (banco de dados do Google Cloud) para consultar bases públicas e transformar os dados em respostas para perguntas de negócio.

**Ferramentas usadas:** BigQuery (SQL) · Python · Power BI · VS Code

---

## 1. Consultas SQL em uma loja virtual

📁 Pasta: [`01-sql-analitico-ecommerce`](01-sql-analitico-ecommerce/)

**O que fiz:** escrevi 4 consultas SQL sobre os dados de uma loja de roupas on-line (base pública `thelook_ecommerce`) para responder:

- Como as vendas evoluíram mês a mês?
- Quais categorias de produto dão mais lucro?
- De quais países e canais vêm os melhores clientes?
- Como está o prazo de entrega de cada centro de distribuição?

Depois conferi se os números estavam corretos e salvei os resultados em arquivos CSV.

**Principal resultado:** as vendas cresceram **44%** de 2024 para 2025.

![Receita mensal](01-sql-analitico-ecommerce/imagens/q01_receita_mensal.png)

---

## 2. Pipeline de dados da COVID-19 com Python

📁 Pasta: [`02-pipeline-covid-bigquery`](02-pipeline-covid-bigquery/)

**O que fiz:** criei um código em Python que, automaticamente:

1. busca os dados de COVID-19 no BigQuery;
2. organiza e limpa os dados;
3. verifica se há erros (30 verificações);
4. salva o resultado em arquivos **CSV** e **Parquet**.

Foram geradas duas bases: os 20 países com mais casos e a evolução diária dos casos no Brasil.

![Casos no Brasil](02-pipeline-covid-bigquery/imagens/brasil_novos_casos.png)

---

## 3. Crimes em Londres: BigQuery + Python + Power BI

📁 Pasta: [`03-crimes-londres-powerbi`](03-crimes-londres-powerbi/)

**O que fiz:** carreguei 13,5 milhões de registros de crimes no BigQuery, validei os dados com Python e criei um painel no Power BI para responder:

> Quais crimes estão aumentando, em quais bairros, e onde a polícia deve concentrar esforços?

**Principal resultado:** os crimes subiram **3,4%** em 2016, puxados por violência contra a pessoa. Haringey é o bairro mais crítico.

![Dashboard Power BI](03-crimes-londres-powerbi/imagens/dashboard_visao_executiva.png)

---

## Contato

[LinkedIn](https://www.linkedin.com/in/rafael-agra-201005355) · [GitHub](https://github.com/rafaelagra)
