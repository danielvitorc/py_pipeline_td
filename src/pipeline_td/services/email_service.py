"""Serviço de monitoramento e encaminhamento de e-mails por setor."""

import logging
import time

from ..config import Settings
from ..domain import conciliacao
from ..domain.modelos import ResumoEmails
from ..domain.normalizacao import normalizar_matricula
from ..sources import excel
from ..sources.imap_smtp import ClienteEmail
from .merge_service import executar_conciliacao

logger = logging.getLogger(__name__)


def resolver_planilha_verificacao(settings: Settings) -> str | None:
    caminho = excel.localizar_mais_recente(settings.planilha_verificacao)
    if caminho:
        return caminho
    logger.warning("⚠️  Planilha ausente — executando merge para gerá-la")
    executar_conciliacao(settings)
    return excel.localizar_mais_recente(settings.planilha_verificacao)


def buscar_setor(identificador: str | None, df) -> str | None:
    alvo = normalizar_matricula(identificador)
    if not alvo:
        return None
    for coluna in (conciliacao.COLUNA_MATRICULA, conciliacao.COLUNA_CHAPA):
        if coluna not in df.columns:
            continue
        filtro = df.loc[df[coluna].map(normalizar_matricula) == alvo]
        if not filtro.empty and conciliacao.COLUNA_SETOR in filtro.columns:
            return filtro.iloc[0][conciliacao.COLUNA_SETOR]
    return None


def executar_rotina(settings: Settings, cliente_email=None) -> ResumoEmails:
    planilha = resolver_planilha_verificacao(settings)
    if not planilha:
        logger.error("❌  Planilha indisponível — ciclo abortado")
        return ResumoEmails(planilha_usada="<indisponivel>")

    df_setores = excel.carregar_consolidado(planilha)
    resumo = ResumoEmails(planilha_usada=planilha)

    dono_do_cliente = cliente_email is None
    if dono_do_cliente:
        cliente_email = ClienteEmail(settings)

    try:
        if dono_do_cliente:
            cliente_email.__enter__()

        for mensagem in cliente_email.buscar_mensagens():
            resumo.mensagens_analisadas += 1

            if not mensagem.matricula:
                resumo.sem_matricula += 1
                logger.warning("⚠️  Matrícula não encontrada: %s", mensagem.assunto)
                continue

            setor = buscar_setor(mensagem.matricula, df_setores)
            destinatarios = None
            rotulo = None
            if setor:
                destinatarios = settings.mapeamento_setores.get(setor)
                rotulo = setor
                if not destinatarios:
                    resumo.setores_sem_mapeamento.append(setor)
            if not destinatarios and settings.emails_sem_setor:
                # Sem setor resolvido (ou setor sem mapeamento): contingência.
                destinatarios = list(settings.emails_sem_setor)
                rotulo = "sem setor (contingencia)"

            if not destinatarios:
                if setor:
                    logger.warning("⚠️  Setor sem destinatários e sem fallback: %s", setor)
                else:
                    resumo.sem_setor += 1
                    logger.warning(
                        "⚠️  Matrícula %s sem setor e sem fallback: %s",
                        mensagem.matricula,
                        mensagem.assunto,
                    )
                continue

            cliente_email.encaminhar(mensagem, destinatarios)
            cliente_email.marcar_processada(mensagem)
            resumo.encaminhadas += 1
            logger.info("✅  [%s] %s", rotulo, mensagem.assunto)

    finally:
        if dono_do_cliente:
            cliente_email.__exit__(None, None, None)

    logger.info(
        "📊  Ciclo concluído — analisadas: %d | encaminhadas: %d"
        " | sem matrícula: %d | sem setor: %d",
        resumo.mensagens_analisadas,
        resumo.encaminhadas,
        resumo.sem_matricula,
        resumo.sem_setor,
    )
    if resumo.setores_sem_mapeamento:
        logger.warning("⚠️  Setores sem destinatários: %s", ", ".join(resumo.setores_sem_mapeamento))
    return resumo


def monitorar(settings: Settings) -> None:
    logger.info("🚀  Serviço iniciado — intervalo: %ds", settings.intervalo_loop_segundos)
    while True:
        executar_rotina(settings)
        logger.info("⏳  Aguardando %ds até o próximo ciclo", settings.intervalo_loop_segundos)
        time.sleep(settings.intervalo_loop_segundos)
