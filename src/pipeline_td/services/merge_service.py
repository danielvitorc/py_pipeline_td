"""Serviço de conciliação TD x RM.

Orquestra as etapas: leitura das bases -> chaves e pré-processamento ->
filtro da janela de demissões -> montagem do consolidado -> exportação.
Retorna um ResumoMerge estruturado (consumido pela CLI e pelos testes).
"""

import logging

from ..config import Settings
from ..domain import conciliacao
from ..domain.modelos import ResumoMerge
from ..domain.normalizacao import converter_demissao
from ..sources import excel

logger = logging.getLogger(__name__)


def executar_conciliacao(
    settings: Settings,
    caminho_td: str | None = None,
    caminho_rm: str | None = None,
) -> ResumoMerge:
    """Executa o pipeline completo de conciliação e devolve o resumo."""
    caminho_td = caminho_td or settings.arquivo_base_td
    caminho_rm = caminho_rm or settings.arquivo_base_rm

    # 1) Leitura das bases de entrada.
    df_td, df_rm = excel.carregar_planilhas(caminho_td, caminho_rm)

    # 2) Pré-processamento: chaves de associação e data de demissão.
    conciliacao.aplicar_chaves(df_td, df_rm)
    df_rm["DEMISSAO"] = df_rm["DEMISSAO"].map(converter_demissao)

    # 3) Filtro de demissões fora da janela de interesse.
    df_rm, corte, descartados = conciliacao.filtrar_demissoes_antigas(df_rm)

    # 4) Montagem e exportação do consolidado.
    df_final, com_matricula, sem_correspondencia = conciliacao.montar_consolidado(df_td, df_rm)
    caminho_saida = excel.exportar_consolidado(df_final, settings.pasta_saida)

    resumo = ResumoMerge(
        caminho_saida=caminho_saida,
        total_registros=len(df_final),
        com_matricula=com_matricula,
        sem_correspondencia_td=sem_correspondencia,
        descartados_demissao=descartados,
        data_corte=corte.strftime("%d/%m/%Y"),
    )
    logger.info("Merge concluido: %s", resumo)
    return resumo
