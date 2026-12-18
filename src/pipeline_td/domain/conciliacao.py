"""Regras de conciliação entre a base TD e a base RM.

Este módulo recebe DataFrames já carregados (pandas fica confinado aqui e em
sources/excel.py) e devolve o consolidado e os contadores; nenhum arquivo é
lido ou gravado por estas funções.
"""

import pandas as pd

from .modelos import RegistroSaida
from .normalizacao import (
    MESES_JANELA_DEMISSAO,
    demissao_antes_de,
    normalizar_nome,
)

# Colunas usadas como chave de associação (nome completo) em cada base.
COLUNA_NOME_TD = "Nome complet"
COLUNA_NOME_RM = "NOME"

# Rótulo final das colunas provenientes da base RM.
COLUNAS_RM_PARA_SAIDA = {
    "CHAPA": "Chapa",
    "NOME": "Nome completo",
    "FUNCAO": "Desc.Funcao",
    "SECAO": "Desc. Depto",
}

# Ordem das colunas do arquivo final.
COLUNAS_SAIDA = list(RegistroSaida.__annotations__)

# Colunas da planilha de verificação usadas pelo roteamento de e-mails.
COLUNA_MATRICULA = "Matricula"
COLUNA_CHAPA = "Chapa"
COLUNA_SETOR = "Desc. Depto"


def aplicar_chaves(df_td: pd.DataFrame, df_rm: pd.DataFrame) -> None:
    """Adiciona a coluna _chave (nome normalizado) nas duas bases."""
    df_td["_chave"] = df_td[COLUNA_NOME_TD].map(normalizar_nome)
    df_rm["_chave"] = df_rm[COLUNA_NOME_RM].map(normalizar_nome)


def filtrar_demissoes_antigas(
    df_rm: pd.DataFrame, meses: int = MESES_JANELA_DEMISSAO
) -> tuple[pd.DataFrame, pd.Timestamp, int]:
    """Remove demissões anteriores ao horizonte de corte.

    Retorna o DataFrame filtrado, a data de corte aplicada e a quantidade de
    registros descartados.
    """
    corte = pd.Timestamp.now().normalize() - pd.DateOffset(months=meses)
    mask_validos = ~df_rm["DEMISSAO"].map(lambda d: demissao_antes_de(d, corte.date()))
    descartados = int((~mask_validos).sum())
    return df_rm[mask_validos].copy(), corte, descartados


def escolher_linha_td(linhas_td: pd.DataFrame, linha_rm: pd.Series) -> pd.Series:
    """Escolhe a linha da base TD que melhor corresponde à linha da RM.

    Com homônimos, tenta desempatar por função (FUNCAO/Desc.Funcao) ou
    departamento (SECAO/Desc. Depto); sem critério aplicável, mantém a
    primeira ocorrência.
    """
    if len(linhas_td) == 1:
        return linhas_td.iloc[0]

    funcao_rm = normalizar_nome(linha_rm.get("FUNCAO", ""))
    depto_rm = normalizar_nome(linha_rm.get("SECAO", ""))
    for _, linha_td in linhas_td.iterrows():
        funcao_td = normalizar_nome(linha_td.get("Desc.Funcao", ""))
        depto_td = normalizar_nome(linha_td.get("Desc. Depto", ""))
        if funcao_td == funcao_rm or depto_td == depto_rm:
            return linha_td

    return linhas_td.iloc[0]


def montar_consolidado(
    df_td: pd.DataFrame, df_rm: pd.DataFrame
) -> tuple[pd.DataFrame, int, int]:
    """Monta o consolidado final a partir das duas bases já preparadas.

    Cada linha da RM vira um registro de saída; a matrícula vem da base TD
    quando há correspondência pelo nome normalizado. Retorna o DataFrame
    final, o total com matrícula associada e o total sem correspondência.
    """
    grupos_td = {chave: grupo for chave, grupo in df_td.groupby("_chave")}

    registros: list[dict] = []
    com_matricula = 0
    sem_correspondencia = 0

    for _, linha_rm in df_rm.iterrows():
        linhas_td = grupos_td.get(linha_rm["_chave"])
        matricula = None
        if linhas_td is not None and len(linhas_td) > 0:
            matricula = escolher_linha_td(linhas_td, linha_rm).get("Matricula")
            com_matricula += 1
        else:
            sem_correspondencia += 1

        registro: RegistroSaida = {
            "Filial": linha_rm.get("FILIAL"),
            "Matricula": matricula,
            "Chapa": linha_rm.get("CHAPA"),
            "Nome completo": linha_rm.get("NOME"),
            "Desc.Funcao": linha_rm.get("FUNCAO"),
            "Desc. Depto": linha_rm.get("SECAO"),
            "Sit. Folha": linha_rm.get("CODSIT"),
            "Dt. Demissao": linha_rm.get("DEMISSAO"),
        }
        registros.append(dict(registro))

    df_final = pd.DataFrame(registros, columns=COLUNAS_SAIDA)
    return df_final, com_matricula, sem_correspondencia
