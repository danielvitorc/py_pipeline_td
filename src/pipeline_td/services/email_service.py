"""Serviço de monitoramento e encaminhamento de e-mails do sistema de gestão.

Cada ciclo: localiza (ou gera) a planilha de verificação, busca mensagens
pendentes do remetente filtro, resolve o setor por matrícula/chapa e
encaminha ao destino mapeado, marcando a mensagem como processada.
"""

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
    """Localiza a planilha de verificação; gera o merge se não houver.

    Garante que a rotina nunca processe mensagens sem a base de setores:
    sem arquivo, executa a conciliação e tenta localizar novamente.
    """
    caminho = excel.localizar_mais_recente(settings.planilha_verificacao)
    if caminho:
        return caminho

    logger.warning("Planilha de verificacao ausente; executando o merge para gera-la")
    executar_conciliacao(settings)
    return excel.localizar_mais_recentes(settings.planilha_verificacao)


def buscar_setor(identificador: str | None, df) -> str | None:
    """Busca o setor pelo identificador, tentando matrícula e depois chapa.

    O número extraído do e-mail pode referenciar a matrícula da base TD ou a
    chapa da base RM; a comparação normaliza os dois lados.
    """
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
    """Executa um ciclo completo de verificação e encaminhamento."""
    planilha = resolver_planilha_verificacao(settings)
    if not planilha:
        logger.error("Planilha de verificacao indisponivel; ciclo abortado")
        return ResumoEmails(planilha_usada="<indisponivel>")

    df_setores = excel.carregar_consolidado(planilha)
    resumo = ResumoEmails(planilha_usada=planilha)

    # O cliente é injetável: em produção é o ClienteEmail real; nos testes,
    # um dublê que evita rede.
    dono_do_cliente = cliente_email is None
    if dono_do_cliente:
        cliente_email = ClienteEmail(settings)

    try:
        if dono_do_cliente:
            cliente_email.__enter__()

        for mensagem in cliente_email.buscar_mensagens():
            resumo.mensagens_analisadas += 1

            if cliente_email.mensagem_processada(mensagem):
                resumo.ignoradas_por_flag += 1
                continue
            if not mensagem.matricula:
                resumo.sem_matricula += 1
                logger.warning("Padrao de matricula nao encontrado: %s", mensagem.assunto)
                continue

            setor = buscar_setor(mensagem.matricula, df_setores)
            if not setor:
                resumo.sem_setor += 1
                logger.warning(
                    "Matricula %s sem setor na planilha (%s)",
                    mensagem.matricula,
                    mensagem.assunto,
                )
                continue

            destinatarios = settings.mapeamento_setores.get(setor)
            if not destinatarios:
                resumo.setores_sem_mapeamento.append(setor)
                logger.warning("Setor %r sem destinatarios no mapeamento", setor)
                continue

            cliente_email.encaminhar(mensagem, mensagem.assunto, destinatarios)
            cliente_email.marcar_processada(mensagem)
            resumo.encaminhadas += 1
            logger.info("Encaminhada para o setor %r (%s)", setor, mensagem.assunto)
    finally:
        if dono_do_cliente:
            cliente_email.__exit__(None, None, None)

    logger.info("Ciclo finalizado: %s", resumo)
    return resumo


def monitorar(settings: Settings) -> None:
    """Loop de execução periódica da rotina de e-mails."""
    logger.info(
        "Servico iniciado. Planilha de verificacao: %s | intervalo: %ss",
        settings.planilha_verificacao,
        settings.intervalo_loop_segundos,
    )
    while True:
        executar_rotina(settings)
        time.sleep(settings.intervalo_loop_segundos)
