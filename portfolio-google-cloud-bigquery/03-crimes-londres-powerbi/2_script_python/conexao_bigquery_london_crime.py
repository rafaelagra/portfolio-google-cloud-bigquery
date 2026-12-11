"""
conexao_bigquery_london_crime.py
================================

Conexão Python -> BigQuery para a base de crimes de Londres.

O script está dividido em 5 etapas:

    ETAPA 1 - CONFIGURAÇÃO      parâmetros do projeto, dataset e tabelas
    ETAPA 2 - CONEXÃO           autenticação e criação do cliente BigQuery
              + CARGA           (opcional) envia o CSV do Kaggle para o BigQuery
    ETAPA 3 - CONSULTAS         execução das queries SQL (com estimativa de custo)
    ETAPA 4 - VALIDAÇÃO         schema, volume, nulos, inconsistências, completude
    ETAPA 5 - MANIPULAÇÃO       tendências por tipo de crime e por borough,
                                índice de priorização e exportação dos resultados

Uso (no terminal do VS Code, dentro da pasta 2_script_python):

    pip install -r requirements.txt

    # 1ª execução: carrega o CSV do Kaggle, cria as tabelas e valida tudo
    python conexao_bigquery_london_crime.py --carregar-csv "C:/Users/SEU_USUARIO/Downloads/archive.zip" --criar-estrutura

    # execuções seguintes: só conexão, validação e análise
    python conexao_bigquery_london_crime.py

Opções úteis:
    --carregar-csv ARQ  envia london_crime_by_lsoa.csv (ou o .zip baixado do Kaggle)
                        para a tabela london_crime_analytics.crime_by_lsoa_m
    --criar-estrutura   executa o SQL 01_criar_estrutura_bigquery.sql
                        (cria a tabela principal, a fato e as dimensões)
    --projeto ID        projeto do Google Cloud (padrão: curso-ebac-480115)
    --credenciais ARQ   usa uma chave JSON de conta de serviço
    --ano 2016          ano de referência da análise (padrão: último ano da base)

Autenticação (tentada nesta ordem):
    1. Chave de conta de serviço (--credenciais ou variável GOOGLE_APPLICATION_CREDENTIALS)
    2. Application Default Credentials (se você usa o gcloud CLI)
    3. Login no navegador com sua conta Google (pydata-google-auth) - padrão
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from google.cloud import bigquery

# Saída do terminal em UTF-8 (acentos no Windows)
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        _fluxo.reconfigure(encoding="utf-8")

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)
pd.set_option("display.float_format", lambda v: f"{v:,.2f}")

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("london_crime")


# =============================================================================
# ETAPA 1 - CONFIGURAÇÃO
# =============================================================================
@dataclass
class Config:
    projeto: str
    dataset: str = "london_crime_analytics"
    tabela_principal: str = "crimes_londres"
    tabela_fato: str = "fato_crimes_mensal"
    tabela_origem: str = "crime_by_lsoa_m"  # dados brutos carregados do CSV (Kaggle)
    credenciais: str | None = None
    ano_referencia: int | None = None
    pasta_saida: Path = Path("saidas")
    limite_bytes: int = 20 * 1024**3  # trava de segurança: no máx. 20 GB faturados por consulta
    # Schema esperado da tabela principal (coluna -> tipo BigQuery)
    schema_esperado: dict = field(default_factory=lambda: {
        "lsoa_code": "STRING",
        "borough": "STRING",
        "major_category": "STRING",
        "minor_category": "STRING",
        "value": "INTEGER",
        "year": "INTEGER",
        "month": "INTEGER",
        "data_referencia": "DATE",
    })

    @property
    def principal(self) -> str:
        return f"`{self.projeto}.{self.dataset}.{self.tabela_principal}`"

    @property
    def fato(self) -> str:
        return f"`{self.projeto}.{self.dataset}.{self.tabela_fato}`"

    @property
    def origem(self) -> str:
        return f"`{self.projeto}.{self.dataset}.{self.tabela_origem}`"


# =============================================================================
# ETAPA 2 - CONEXÃO
# =============================================================================
ESCOPOS = ["https://www.googleapis.com/auth/bigquery"]


def obter_credenciais(caminho_chave: str | None):
    """Retorna (credenciais, descrição do método) tentando 3 formas de autenticação."""
    # 1) Conta de serviço (arquivo JSON)
    caminho_chave = caminho_chave or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if caminho_chave:
        from google.oauth2 import service_account

        if not Path(caminho_chave).is_file():
            raise FileNotFoundError(f"Arquivo de credenciais não encontrado: {caminho_chave}")
        cred = service_account.Credentials.from_service_account_file(caminho_chave, scopes=ESCOPOS)
        return cred, f"conta de serviço ({cred.service_account_email})"

    # 2) Application Default Credentials (gcloud auth application-default login)
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError

    try:
        cred, _ = google.auth.default(scopes=ESCOPOS)
        return cred, "Application Default Credentials (gcloud)"
    except DefaultCredentialsError:
        pass

    # 3) Login interativo no navegador (as credenciais ficam salvas em cache local)
    import pydata_google_auth

    log.info("Abrindo o navegador para login com sua conta Google...")
    cred = pydata_google_auth.get_user_credentials(ESCOPOS, auth_local_webserver=True)
    return cred, "login de usuário no navegador (pydata-google-auth)"


def conectar_bigquery(cfg: Config) -> bigquery.Client:
    """Cria o cliente BigQuery e testa a conexão com o projeto."""
    credenciais, metodo = obter_credenciais(cfg.credenciais)
    # location="US": todas as tabelas do projeto ficam na multirregião US
    client = bigquery.Client(project=cfg.projeto, credentials=credenciais, location="US")

    teste = client.query("SELECT 1 AS conexao_ok, CURRENT_TIMESTAMP() AS horario_servidor").result()
    linha = next(iter(teste))
    log.info("Conectado ao projeto '%s' via %s (servidor: %s)", client.project, metodo, linha.horario_servidor)

    datasets = [d.dataset_id for d in client.list_datasets()]
    log.info("Datasets no projeto: %s", ", ".join(datasets) if datasets else "(nenhum)")
    if cfg.dataset not in datasets:
        log.warning("Dataset '%s' não encontrado. Use --carregar-csv e --criar-estrutura.", cfg.dataset)
    return client


COLUNAS_CSV = ["lsoa_code", "borough", "major_category", "minor_category", "value", "year", "month"]


def carregar_csv(client: bigquery.Client, cfg: Config, caminho: str) -> None:
    """Carrega london_crime_by_lsoa.csv (ou o .zip do Kaggle) na tabela bruta crime_by_lsoa_m.

    O CSV (~930 MB) é convertido em Parquet (~10x menor) antes do envio, lendo em
    blocos para não estourar a memória. A carga no BigQuery é gratuita.
    """
    import pyarrow as pa
    import pyarrow.csv as pacsv
    import pyarrow.parquet as pq

    origem = Path(caminho)
    if not origem.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {origem}")

    ds = bigquery.Dataset(f"{cfg.projeto}.{cfg.dataset}")
    ds.location = "US"
    client.create_dataset(ds, exists_ok=True)

    tipos = {c: pa.string() for c in COLUNAS_CSV[:4]} | {c: pa.int64() for c in COLUNAS_CSV[4:]}
    convert = pacsv.ConvertOptions(column_types=tipos, include_columns=COLUNAS_CSV)
    leitura = pacsv.ReadOptions(block_size=64 * 1024**2)

    with tempfile.TemporaryDirectory() as tmp:
        parquet = Path(tmp) / "crime_by_lsoa_m.parquet"
        if origem.suffix.lower() == ".zip":
            zf = zipfile.ZipFile(origem)
            membros = [m for m in zf.namelist() if m.lower().endswith(".csv")]
            if not membros:
                raise ValueError(f"Nenhum .csv dentro de {origem.name}")
            log.info("Lendo %s de dentro de %s", membros[0], origem.name)
            arquivo = zf.open(membros[0])
        else:
            arquivo = open(origem, "rb")

        log.info("Convertendo CSV para Parquet (1-2 minutos)...")
        linhas = 0
        with arquivo:
            leitor = pacsv.open_csv(arquivo, read_options=leitura, convert_options=convert)
            faltando = set(COLUNAS_CSV) - set(leitor.schema.names)
            if faltando:
                raise ValueError(f"Colunas ausentes no CSV: {faltando}")
            with pq.ParquetWriter(parquet, leitor.schema, compression="snappy") as escritor:
                for lote in leitor:
                    escritor.write_batch(lote)
                    linhas += lote.num_rows
        log.info("CSV lido: %s linhas | Parquet: %.1f MB", f"{linhas:,}", parquet.stat().st_size / 1024**2)

        destino = f"{cfg.projeto}.{cfg.dataset}.{cfg.tabela_origem}"
        job_config = bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.PARQUET,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        )
        log.info("Enviando para %s ...", destino)
        with open(parquet, "rb") as f:
            job = client.load_table_from_file(f, destino, job_config=job_config)
        job.result()
    tabela = client.get_table(destino)
    log.info("Carga concluída: %s linhas em %s", f"{tabela.num_rows:,}", destino)
    if tabela.num_rows != linhas:
        raise RuntimeError(f"Linhas carregadas ({tabela.num_rows}) diferentes das lidas ({linhas})")


# =============================================================================
# ETAPA 3 - EXECUÇÃO DAS CONSULTAS
# =============================================================================
def executar_consulta(client: bigquery.Client, sql: str, descricao: str, cfg: Config) -> pd.DataFrame:
    """Estima o volume lido (dry run), executa a consulta e devolve um DataFrame."""
    dry = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
    mb = (dry.total_bytes_processed or 0) / 1024**2
    log.info("Consulta: %-45s | volume estimado: %8.1f MB", descricao, mb)

    job_config = bigquery.QueryJobConfig(maximum_bytes_billed=cfg.limite_bytes)
    df = client.query(sql, job_config=job_config).to_dataframe(create_bqstorage_client=False)
    return df


def criar_estrutura(client: bigquery.Client, cfg: Config) -> None:
    """Executa o script SQL de criação do dataset e das tabelas (opcional)."""
    arquivo = Path(__file__).resolve().parent.parent / "4_apoio" / "sql" / "01_criar_estrutura_bigquery.sql"
    sql = arquivo.read_text(encoding="utf-8")
    log.info("Executando %s (pode levar 1-2 minutos)...", arquivo.name)
    job = client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=cfg.limite_bytes))
    resultado = job.result().to_dataframe(create_bqstorage_client=False)
    log.info("Estrutura criada. Validação do script:\n%s", resultado.T.to_string(header=False))


# Consultas SQL usadas nas validações e na análise -----------------------------
def sql_volume(cfg: Config) -> str:
    return f"""
    SELECT
      COUNT(*)                        AS linhas,
      SUM(value)                      AS total_crimes,
      MIN(data_referencia)            AS primeiro_mes,
      MAX(data_referencia)            AS ultimo_mes,
      COUNT(DISTINCT borough)         AS boroughs,
      COUNT(DISTINCT lsoa_code)       AS lsoas,
      COUNT(DISTINCT major_category)  AS categorias,
      COUNT(DISTINCT minor_category)  AS subcategorias
    FROM {cfg.principal}
    """


def sql_nulos(cfg: Config, colunas: dict) -> str:
    partes = [f"COUNTIF({c} IS NULL) AS nulos_{c}" for c in colunas]
    partes += [f"COUNTIF(TRIM({c}) = '') AS vazios_{c}" for c, t in colunas.items() if t == "STRING"]
    return f"SELECT COUNT(*) AS linhas, {', '.join(partes)} FROM {cfg.principal}"


def sql_inconsistencias(cfg: Config) -> str:
    return f"""
    SELECT
      COUNTIF(value < 0)                                AS valores_negativos,
      COUNTIF(month NOT BETWEEN 1 AND 12)               AS meses_invalidos,
      COUNTIF(year NOT BETWEEN 2008 AND 2016)           AS anos_fora_do_periodo,
      COUNTIF(data_referencia IS NULL
              OR EXTRACT(YEAR FROM data_referencia) != year
              OR EXTRACT(MONTH FROM data_referencia) != month) AS datas_inconsistentes,
      COUNTIF(NOT REGEXP_CONTAINS(lsoa_code, r'^E0\\d{{7}}$')) AS codigos_lsoa_fora_padrao,
      COUNTIF(value = 0)                                AS linhas_com_valor_zero,
      MAX(value)                                        AS maior_valor_mensal_lsoa,
      COUNT(*)                                          AS linhas
    FROM {cfg.principal}
    """


def sql_duplicidades(cfg: Config) -> str:
    return f"""
    SELECT
      (SELECT COUNT(*) FROM (
         SELECT lsoa_code, major_category, minor_category, year, month
         FROM {cfg.principal}
         GROUP BY 1, 2, 3, 4, 5 HAVING COUNT(*) > 1)) AS chaves_duplicadas,
      (SELECT COUNT(*) FROM (
         SELECT lsoa_code FROM {cfg.principal}
         GROUP BY lsoa_code HAVING COUNT(DISTINCT borough) > 1)) AS lsoas_em_mais_de_um_borough
    """


def sql_completude(cfg: Config) -> str:
    return f"""
    SELECT year AS ano,
           COUNT(DISTINCT month)      AS meses,
           COUNT(DISTINCT borough)    AS boroughs,
           COUNT(DISTINCT lsoa_code)  AS lsoas,
           COUNT(*)                   AS linhas,
           SUM(value)                 AS crimes
    FROM {cfg.principal}
    GROUP BY ano ORDER BY ano
    """


def sql_reconciliacao(cfg: Config) -> str:
    return f"""
    SELECT
      (SELECT SUM(value)        FROM {cfg.origem})    AS crimes_origem,
      (SELECT SUM(value)        FROM {cfg.principal}) AS crimes_tabela_principal,
      (SELECT SUM(total_crimes) FROM {cfg.fato})      AS crimes_fato_mensal,
      (SELECT COUNT(*)          FROM {cfg.origem})    AS linhas_origem,
      (SELECT COUNT(*)          FROM {cfg.principal}) AS linhas_tabela_principal
    """


def sql_categoria_ano(cfg: Config) -> str:
    return f"""
    SELECT year AS ano, major_category AS categoria, SUM(value) AS crimes
    FROM {cfg.principal}
    GROUP BY ano, categoria
    """


def sql_base_analitica(cfg: Config) -> str:
    """Extrai a base anual por borough x categoria a partir da tabela fato (leve)."""
    return f"""
    SELECT ano, borough, categoria, SUM(total_crimes) AS crimes
    FROM {cfg.fato}
    GROUP BY ano, borough, categoria
    """


# =============================================================================
# ETAPA 4 - VALIDAÇÃO DOS DADOS
# =============================================================================
class RegistroValidacao:
    """Acumula o resultado de cada verificação em uma tabela única."""

    def __init__(self) -> None:
        self.linhas: list[dict] = []

    def add(self, verificacao: str, resultado, esperado, ok: bool, alerta: bool = False) -> None:
        status = "OK" if ok else ("ALERTA" if alerta else "ERRO")
        self.linhas.append({"verificacao": verificacao, "resultado": resultado, "esperado": esperado, "status": status})
        nivel = logging.INFO if ok else logging.WARNING
        log.log(nivel, "[%-6s] %s -> %s (esperado: %s)", status, verificacao, resultado, esperado)

    def df(self) -> pd.DataFrame:
        return pd.DataFrame(self.linhas)


def validar_schema(client: bigquery.Client, cfg: Config, reg: RegistroValidacao) -> pd.DataFrame:
    tabela = client.get_table(f"{cfg.projeto}.{cfg.dataset}.{cfg.tabela_principal}")
    schema = pd.DataFrame(
        [{"coluna": f.name, "tipo": f.field_type, "modo": f.mode, "descricao": f.description} for f in tabela.schema]
    )
    log.info("Tabela %s: %s linhas | %.1f MB | particionamento: %s | cluster: %s",
             tabela.table_id, f"{tabela.num_rows:,}", tabela.num_bytes / 1024**2,
             "ano (range)" if tabela.range_partitioning else "não", tabela.clustering_fields)
    print("\nSchema da tabela principal:\n", schema.to_string(index=False), "\n")

    encontrados = dict(zip(schema["coluna"], schema["tipo"]))
    for coluna, tipo in cfg.schema_esperado.items():
        real = encontrados.get(coluna, "AUSENTE")
        reg.add(f"tipo da coluna {coluna}", real, tipo, real == tipo)
    return schema


def validar_dados(client: bigquery.Client, cfg: Config, reg: RegistroValidacao) -> dict[str, pd.DataFrame]:
    resultados: dict[str, pd.DataFrame] = {}

    # Volume e abrangência
    vol = executar_consulta(client, sql_volume(cfg), "volume e abrangência", cfg)
    resultados["volume"] = vol
    v = vol.iloc[0]
    reg.add("linhas na tabela principal", f"{v.linhas:,}", "> 13 milhões", v.linhas > 13_000_000)
    reg.add("período coberto", f"{v.primeiro_mes} a {v.ultimo_mes}", "2008-01-01 a 2016-12-01",
            str(v.primeiro_mes) == "2008-01-01" and str(v.ultimo_mes) == "2016-12-01")
    reg.add("boroughs distintos", int(v.boroughs), 33, v.boroughs == 33)
    reg.add("categorias principais", int(v.categorias), 9, v.categorias == 9, alerta=True)

    # Nulos e vazios
    nulos = executar_consulta(client, sql_nulos(cfg, cfg.schema_esperado), "valores nulos/vazios", cfg)
    resultados["nulos"] = nulos.T.rename(columns={0: "quantidade"})
    colunas_problema = [c for c in nulos.columns if c != "linhas" and nulos.at[0, c] > 0]
    reg.add("colunas com nulos ou vazios", colunas_problema or "nenhuma", "nenhuma", not colunas_problema)

    # Inconsistências de domínio
    inc = executar_consulta(client, sql_inconsistencias(cfg), "inconsistências de domínio", cfg)
    resultados["inconsistencias"] = inc.T.rename(columns={0: "quantidade"})
    i = inc.iloc[0]
    reg.add("valores negativos", int(i.valores_negativos), 0, i.valores_negativos == 0)
    reg.add("meses fora de 1-12", int(i.meses_invalidos), 0, i.meses_invalidos == 0)
    reg.add("anos fora de 2008-2016", int(i.anos_fora_do_periodo), 0, i.anos_fora_do_periodo == 0)
    reg.add("data_referencia inconsistente", int(i.datas_inconsistentes), 0, i.datas_inconsistentes == 0)
    reg.add("códigos LSOA fora do padrão E0xxxxxxx", int(i.codigos_lsoa_fora_padrao), 0,
            i.codigos_lsoa_fora_padrao == 0, alerta=True)
    pct_zero = 100 * i.linhas_com_valor_zero / i.linhas
    reg.add("linhas com value = 0 (base densa)", f"{pct_zero:.1f}%", "esperado ser alto (não é erro)", True)

    # Duplicidades e integridade LSOA -> borough
    dup = executar_consulta(client, sql_duplicidades(cfg), "duplicidades e integridade", cfg)
    resultados["duplicidades"] = dup
    reg.add("chaves duplicadas (lsoa+categoria+subcategoria+mês)", int(dup.at[0, "chaves_duplicadas"]), 0,
            dup.at[0, "chaves_duplicadas"] == 0)
    reg.add("LSOAs ligadas a mais de um borough", int(dup.at[0, "lsoas_em_mais_de_um_borough"]), 0,
            dup.at[0, "lsoas_em_mais_de_um_borough"] == 0)

    # Completude temporal
    comp = executar_consulta(client, sql_completude(cfg), "completude por ano", cfg)
    resultados["completude_anual"] = comp
    anos_incompletos = comp.loc[(comp.meses != 12) | (comp.boroughs != 33), "ano"].tolist()
    reg.add("anos com 12 meses e 33 boroughs", "todos" if not anos_incompletos else anos_incompletos, "todos",
            not anos_incompletos)

    # Reconciliação origem x cópia x fato
    rec = executar_consulta(client, sql_reconciliacao(cfg), "reconciliação de totais", cfg)
    resultados["reconciliacao"] = rec.T.rename(columns={0: "valor"})
    r = rec.iloc[0]
    reg.add("total de crimes: origem = tabela principal", f"{r.crimes_tabela_principal:,}",
            f"{r.crimes_origem:,}", r.crimes_origem == r.crimes_tabela_principal)
    reg.add("total de crimes: tabela principal = fato mensal", f"{r.crimes_fato_mensal:,}",
            f"{r.crimes_tabela_principal:,}", r.crimes_tabela_principal == r.crimes_fato_mensal)
    reg.add("linhas: origem = tabela principal", f"{r.linhas_tabela_principal:,}",
            f"{r.linhas_origem:,}", r.linhas_origem == r.linhas_tabela_principal)

    # Cobertura de categorias ao longo dos anos (descontinuidades de registro)
    cat = executar_consulta(client, sql_categoria_ano(cfg), "cobertura de categorias por ano", cfg)
    matriz = cat.pivot_table(index="categoria", columns="ano", values="crimes", aggfunc="sum", fill_value=0)
    resultados["categoria_por_ano"] = matriz
    descontinuadas = matriz.index[(matriz == 0).any(axis=1)].tolist()
    reg.add("categorias com anos sem registro", descontinuadas or "nenhuma",
            "nenhuma (se houver, tratar na análise)", not descontinuadas, alerta=True)
    return resultados


# =============================================================================
# ETAPA 5 - MANIPULAÇÃO DOS RESULTADOS (análise de tendência e priorização)
# =============================================================================
LIMIAR_ESTAVEL = 0.02  # variações entre -2% e +2% são consideradas estáveis


def classificar(variacao: float) -> str:
    if pd.isna(variacao):
        return "Sem base de comparação"
    if variacao > LIMIAR_ESTAVEL:
        return "Crescendo"
    if variacao < -LIMIAR_ESTAVEL:
        return "Reduzindo"
    return "Estável"


def tendencia_por(base: pd.DataFrame, dimensao: str, ano: int) -> pd.DataFrame:
    """Calcula volume, variação YoY, variação em 3 anos e inclinação dos últimos 5 anos."""
    pivo = base.pivot_table(index=dimensao, columns="ano", values="crimes", aggfunc="sum", fill_value=0)
    anos_5 = [a for a in range(ano - 4, ano + 1) if a in pivo.columns]

    def inclinacao_pct(linha: pd.Series) -> float:
        y = linha[anos_5].to_numpy(dtype=float)
        if len(y) < 3 or y.mean() == 0:
            return np.nan
        return np.polyfit(range(len(y)), y, 1)[0] / y.mean()  # % ao ano, relativo à média

    vazio = pd.Series(np.nan, index=pivo.index)
    out = pd.DataFrame(index=pivo.index)
    out[f"crimes_{ano}"] = pivo.get(ano, vazio)
    out[f"crimes_{ano - 1}"] = pivo.get(ano - 1, vazio)
    out[f"crimes_{ano - 3}"] = pivo.get(ano - 3, vazio)
    anterior = out[f"crimes_{ano - 1}"].replace(0, np.nan)
    tres_anos = out[f"crimes_{ano - 3}"].replace(0, np.nan)
    out["variacao_abs_yoy"] = out[f"crimes_{ano}"] - out[f"crimes_{ano - 1}"]
    out["variacao_pct_yoy"] = (out[f"crimes_{ano}"] - anterior) / anterior
    out["variacao_pct_3anos"] = (out[f"crimes_{ano}"] - tres_anos) / tres_anos
    out["tendencia_5anos_pct_ao_ano"] = pivo.apply(inclinacao_pct, axis=1)
    out["classificacao_yoy"] = out["variacao_pct_yoy"].apply(classificar)
    return out.sort_values("variacao_abs_yoy", ascending=False).reset_index()


def priorizar_boroughs(base: pd.DataFrame, ano: int) -> pd.DataFrame:
    """Mesma regra usada no Power BI (para validar os números do dashboard).

    Índice de Prioridade (0-100) = 60% volume relativo + 40% crescimento relativo
      - volume relativo   = crimes do borough / maior volume entre os boroughs
      - crescimento rel.  = (var% do borough - menor var%) / (maior var% - menor var%)
    Quadrante = volume vs mediana dos boroughs  x  crescimento vs crescimento de Londres
    """
    t = tendencia_por(base, "borough", ano)
    vol = t[f"crimes_{ano}"]
    cres = t["variacao_pct_yoy"]
    t["volume_relativo"] = vol / vol.max()
    t["crescimento_relativo"] = (cres - cres.min()) / (cres.max() - cres.min())
    t["indice_prioridade"] = 100 * (0.6 * t["volume_relativo"] + 0.4 * t["crescimento_relativo"])

    total_ano = base.loc[base.ano == ano, "crimes"].sum()
    total_ant = base.loc[base.ano == ano - 1, "crimes"].sum()
    cres_londres = (total_ano - total_ant) / total_ant if total_ant else np.nan
    mediana_vol = vol.median()

    def quadrante(linha) -> str:
        alto_volume = linha[f"crimes_{ano}"] >= mediana_vol
        cresce_mais = linha["variacao_pct_yoy"] > cres_londres
        if alto_volume and cresce_mais:
            return "1. Prioridade máxima"
        if cresce_mais:
            return "2. Atenção preventiva"
        if alto_volume:
            return "3. Manter efetivo"
        return "4. Monitorar"

    t["quadrante"] = t.apply(quadrante, axis=1)
    t["participacao_pct"] = vol / vol.sum()
    log.info("Londres %s vs %s: %+.1f%% | mediana de volume por borough: %s",
             ano, ano - 1, 100 * cres_londres, f"{mediana_vol:,.0f}")
    return t.sort_values("indice_prioridade", ascending=False).reset_index(drop=True)


def maiores_aumentos(base: pd.DataFrame, ano: int, n: int = 15) -> pd.DataFrame:
    """Combinações borough x categoria com maior aumento absoluto no ano."""
    p = base.pivot_table(index=["borough", "categoria"], columns="ano", values="crimes", aggfunc="sum", fill_value=0)
    df = pd.DataFrame({
        f"crimes_{ano}": p[ano],
        f"crimes_{ano - 1}": p[ano - 1],
    })
    df["variacao_abs"] = df[f"crimes_{ano}"] - df[f"crimes_{ano - 1}"]
    df["variacao_pct"] = df["variacao_abs"] / df[f"crimes_{ano - 1}"].replace(0, np.nan)
    return df.sort_values("variacao_abs", ascending=False).head(n).reset_index()


def formatar_pct(df: pd.DataFrame) -> pd.DataFrame:
    """Cópia para exibição no terminal com colunas de variação em %."""
    out = df.copy()
    for col in [c for c in out.columns if "pct" in c]:
        out[col] = out[col].map(lambda v: "-" if pd.isna(v) else f"{v:+.1%}")
    return out


def salvar(df: pd.DataFrame, pasta: Path, nome: str, index: bool = False) -> None:
    """CSV com ';' e vírgula decimal (abre direto no Excel em português)."""
    caminho = pasta / f"{nome}.csv"
    df.to_csv(caminho, sep=";", decimal=",", index=index, encoding="utf-8-sig", float_format="%.4f")
    log.info("Arquivo gerado: %s", caminho)


# =============================================================================
# EXECUÇÃO PRINCIPAL
# =============================================================================
def main() -> int:
    parser = argparse.ArgumentParser(description="Conexão e validação da base de crimes de Londres no BigQuery")
    parser.add_argument("--projeto", default=os.environ.get("GCP_PROJECT_ID", "curso-ebac-480115"),
                        help="ID do projeto no Google Cloud (padrão: curso-ebac-480115)")
    parser.add_argument("--dataset", default="london_crime_analytics")
    parser.add_argument("--credenciais", help="caminho de uma chave JSON de conta de serviço (opcional)")
    parser.add_argument("--ano", type=int, help="ano de referência (padrão: último ano disponível)")
    parser.add_argument("--saida", default="saidas", help="pasta para os arquivos de resultado")
    parser.add_argument("--carregar-csv", help="caminho do london_crime_by_lsoa.csv ou do .zip baixado do Kaggle")
    parser.add_argument("--criar-estrutura", action="store_true", help="executa o SQL de criação das tabelas antes")
    args = parser.parse_args()

    if not args.projeto:
        parser.error("informe o projeto: --projeto SEU-PROJECT-ID (ou defina a variável GCP_PROJECT_ID)")

    cfg = Config(projeto=args.projeto, dataset=args.dataset, credenciais=args.credenciais,
                 ano_referencia=args.ano, pasta_saida=Path(args.saida))
    cfg.pasta_saida.mkdir(parents=True, exist_ok=True)

    # ETAPA 2 - conexão
    client = conectar_bigquery(cfg)
    if args.carregar_csv:
        carregar_csv(client, cfg, args.carregar_csv)
    if args.criar_estrutura:
        criar_estrutura(client, cfg)

    # ETAPA 4 - validação (usa a ETAPA 3 para executar as consultas)
    reg = RegistroValidacao()
    validar_schema(client, cfg, reg)
    resultados = validar_dados(client, cfg, reg)

    # ETAPA 5 - manipulação
    base = executar_consulta(client, sql_base_analitica(cfg), "base anual borough x categoria", cfg)
    base["crimes"] = base["crimes"].astype("int64")
    ano = cfg.ano_referencia or int(base["ano"].max())
    if ano - 1 not in set(base["ano"]):
        parser.error(f"o ano {ano} não tem ano anterior na base para comparação (use 2009 a 2016)")
    log.info("Ano de referência da análise: %s (comparado com %s)", ano, ano - 1)

    tend_categoria = tendencia_por(base, "categoria", ano)
    tend_borough = tendencia_por(base, "borough", ano)
    prioridade = priorizar_boroughs(base, ano)
    aumentos = maiores_aumentos(base, ano)

    # Saídas
    validacao = reg.df()
    salvar(validacao, cfg.pasta_saida, "01_resultado_validacao")
    salvar(resultados["completude_anual"], cfg.pasta_saida, "02_completude_por_ano")
    salvar(resultados["categoria_por_ano"], cfg.pasta_saida, "03_crimes_categoria_por_ano", index=True)
    salvar(tend_categoria, cfg.pasta_saida, f"04_tendencia_por_categoria_{ano}")
    salvar(tend_borough, cfg.pasta_saida, f"05_tendencia_por_borough_{ano}")
    salvar(prioridade, cfg.pasta_saida, f"06_priorizacao_boroughs_{ano}")
    salvar(aumentos, cfg.pasta_saida, f"07_maiores_aumentos_borough_categoria_{ano}")

    # Resumo no terminal
    print("\n" + "=" * 90)
    print(f"RESUMO DA VALIDAÇÃO: {(validacao.status == 'OK').sum()} OK | "
          f"{(validacao.status == 'ALERTA').sum()} ALERTA | {(validacao.status == 'ERRO').sum()} ERRO")
    print("=" * 90)
    print(validacao.to_string(index=False))
    print(f"\nCrimes por categoria e ano:\n{resultados['categoria_por_ano'].to_string()}")
    cols_t = ["categoria", f"crimes_{ano}", "variacao_abs_yoy", "variacao_pct_yoy", "variacao_pct_3anos",
              "classificacao_yoy"]
    print(f"\nTENDÊNCIA POR TIPO DE CRIME ({ano} vs {ano - 1}):\n"
          f"{formatar_pct(tend_categoria[cols_t]).to_string(index=False)}")
    cols_p = ["borough", f"crimes_{ano}", "variacao_abs_yoy", "variacao_pct_yoy", "indice_prioridade", "quadrante"]
    print(f"\nTOP 10 BOROUGHS PARA PRIORIZAÇÃO ({ano}):\n"
          f"{formatar_pct(prioridade[cols_p].head(10)).to_string(index=False)}")
    print(f"\nMAIORES AUMENTOS BOROUGH x CATEGORIA ({ano}):\n"
          f"{formatar_pct(aumentos.head(10)).to_string(index=False)}")
    print(f"\nArquivos salvos em: {cfg.pasta_saida.resolve()}")

    return 1 if (validacao.status == "ERRO").any() else 0


if __name__ == "__main__":
    sys.exit(main())
