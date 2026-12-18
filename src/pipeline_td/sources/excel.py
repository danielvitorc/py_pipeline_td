"""Leitura e escrita de planilhas (pandas confinado aqui e no domínio).

As funções deste módulo traduzem arquivos .xlsx em DataFrames prontos para
as regras de conciliação, e persistem o consolidado resultante.
"""

import glob
import logging
import os
from datetime import datetime

import pandas as pd

logger = logging.getLogger(__name__)


def carregar_planilhas(caminho_td: str, caminho_rm: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lê as duas bases como texto (dtype=str) e devolve os DataFrames.

    dtype=str evita que o pandas converta matrículas e chapas numéricas em
    float (ex.: 12345 -> 12345.0), preservando o valor na exportação.
    """
    try:
        df_td = pd.read_excel(caminho_td, dtype=str)
        df_rm = pd.read_excel(caminho_rm, dtype=str)
    except Exception as e:
        raise RuntimeError(f"Erro ao ler arquivos Excel: {e}") from e
    logger.info("Bases carregadas: TD=%s linhas, RM=%s linhas", len(df_td), len(df_rm))
    return df_td, df_rm


def carregar_consolidado(caminho: str) -> pd.DataFrame:
    """Lê a planilha consolidada usada na verificação de setor por matrícula."""
    try:
        df = pd.read_excel(caminho, dtype=str)
    except Exception as e:
        raise RuntimeError(f"Erro ao carregar planilha {caminho}: {e}") from e
    df.columns = df.columns.str.strip()
    logger.info("Consolidado carregado: %s linhas (%s)", len(df), caminho)
    return df


def localizar_mais_recente(padrao: str) -> str | None:
    """Resolve um caminho exato ou padrão glob no arquivo mais recente.

    No caso de glob (ex.: exports/sra-merge/MERGE-*.xlsx), vence o arquivo
    com a maior data de modificação. Devolve None quando nada é encontrado.
    """
    try:
        if os.path.isfile(padrao):
            return padrao
        arquivos = glob.glob(padrao)
        if arquivos:
            return max(arquivos, key=os.path.getmtime)
    except OSError as e:
        logger.error("Falha ao localizar planilha com padrao %s: %s", padrao, e)
    return None


def exportar_consolidado(df: pd.DataFrame, pasta_saida: str) -> str:
    """Grava o consolidado em Excel com nome datado e retorna o caminho."""
    data_hoje = datetime.now().strftime("%Y-%m-%d")
    os.makedirs(pasta_saida, exist_ok=True)
    caminho = os.path.join(pasta_saida, f"MERGE-{data_hoje}.xlsx")
    df.to_excel(caminho, index=False)
    logger.info("Consolidado gravado: %s", caminho)
    return caminho
