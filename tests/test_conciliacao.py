"""Testes das regras de conciliação TD x RM sobre DataFrames sintéticos."""

import pandas as pd

from pipeline_td.domain import conciliacao


def _bases():
    df_td = pd.DataFrame(
        [
            {
                "Nome complet": "José da Silva",
                "Matricula": "1001",
                "Desc.Funcao": "Eletricista",
                "Desc. Depto": "Inspeção capital",
            },
            {
                "Nome complet": "José Da Silva",
                "Matricula": "1002",
                "Desc.Funcao": "Motorista",
                "Desc. Depto": "Frota",
            },
        ]
    )
    df_rm = pd.DataFrame(
        [
            {
                "NOME": "JOSE DA SILVA",
                "CHAPA": "01015356",
                "FUNCAO": "Motorista",
                "SECAO": "Frota",
                "CODSIT": "A",
                "FILIAL": "01",
                "DEMISSAO": None,
            },
            {
                "NOME": "Maria Souza",
                "CHAPA": "01019999",
                "FUNCAO": "",
                "SECAO": "Outro",
                "CODSIT": "A",
                "FILIAL": "01",
                "DEMISSAO": None,
            },
        ]
    )
    return df_td, df_rm


def test_associacao_por_nome_e_desempate_por_funcao():
    df_td, df_rm = _bases()
    conciliacao.aplicar_chaves(df_td, df_rm)

    df_final, com_matricula, sem_correspondencia = conciliacao.montar_consolidado(df_td, df_rm)

    # Homônimo: desempate pela função coincide com a linha da matrícula 1002.
    linha = df_final[df_final["Nome completo"] == "JOSE DA SILVA"].iloc[0]
    assert linha["Matricula"] == "1002"
    assert linha["Desc. Depto"] == "Frota"
    assert com_matricula == 1
    assert sem_correspondencia == 1
    assert df_final.iloc[1]["Matricula"] is None or pd.isna(df_final.iloc[1]["Matricula"])


def test_filtro_de_demissao_descarta_fora_da_janela():
    df_rm = pd.DataFrame({"DEMISSAO": ["01/01/2020", None], "NOME": ["A", "B"]})
    df_filtrado, corte, descartados = conciliacao.filtrar_demissoes_antigas(df_rm, meses=2)

    assert descartados == 1
    assert len(df_filtrado) == 1
    assert df_filtrado.iloc[0]["NOME"] == "B"
    assert corte is not None
