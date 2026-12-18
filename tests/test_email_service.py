"""Testes do roteamento de e-mails com cliente de e-mail dublê (sem rede).

O serviço recebe o cliente por injeção; aqui ele é substituído por um dublê
que registra encaminhamentos e marcações de flag, permitindo verificar as
regras de roteamento sem IMAP/SMTP reais.
"""

from types import SimpleNamespace

import pandas as pd

from pipeline_td.services import email_service
from pipeline_td.sources.imap_smtp import MensagemEmail


class ClienteFalso:
    """Dublê de ClienteEmail: registra chamadas sem tocar em rede."""

    def __init__(self, mensagens):
        self.mensagens = mensagens
        self.encaminhadas = []
        self.marcadas = []

    def buscar_mensagens(self):
        return self.mensagens

    def mensagem_processada(self, mensagem):
        return "PROCESSED_OK" in mensagem.flags

    def marcar_processada(self, mensagem):
        self.marcadas.append(mensagem.uid)

    def encaminhar(self, mensagem, corpo_html, destinatarios):
        self.encaminhadas.append((mensagem.uid, tuple(destinatarios)))


def _settings(mapeamento):
    return SimpleNamespace(
        planilha_verificacao="exports/sra-merge/MERGE-*.xlsx",
        mapeamento_setores=mapeamento,
        imap_flag_processado="PROCESSED_OK",
        dias_janela_busca=2,
    )


def _planilha():
    return pd.DataFrame(
        {
            "Matricula": ["23800", None],
            "Chapa": ["01015356", "999999"],
            "Desc. Depto": ["Inspeção capital", "Frota"],
        }
    )


def _mensagens():
    return [
        MensagemEmail(uid="1", assunto="ja processada", flags=("PROCESSED_OK",), matricula="23800"),
        MensagemEmail(uid="2", assunto="sem matricula", flags=(), matricula=None),
        MensagemEmail(uid="3", assunto="sem setor", flags=(), matricula="424242"),
        MensagemEmail(uid="4", assunto="por matricula", flags=(), matricula="23800"),
        MensagemEmail(uid="5", assunto="por chapa", flags=(), matricula="999999"),
    ]


def test_rotina_roteia_por_matricula_chapa_e_registra_pendencias(monkeypatch):
    monkeypatch.setattr(
        email_service, "resolver_planilha_verificacao", lambda settings: "falso.xlsx"
    )
    monkeypatch.setattr(email_service.excel, "carregar_consolidado", lambda caminho: _planilha())

    settings = _settings(
        {"Inspeção capital": ["gestor@exemplo.com"], "Frota": ["frota@exemplo.com"]}
    )
    cliente = ClienteFalso(_mensagens())

    resumo = email_service.executar_rotina(settings, cliente_email=cliente)

    assert resumo.mensagens_analisadas == 5
    assert resumo.ignoradas_por_flag == 1
    assert resumo.sem_matricula == 1
    assert resumo.sem_setor == 1
    assert resumo.encaminhadas == 2
    assert cliente.encaminhadas == [
        ("4", ("gestor@exemplo.com",)),
        ("5", ("frota@exemplo.com",)),
    ]
    assert cliente.marcadas == ["4", "5"]


def test_rotina_registra_setor_sem_mapeamento(monkeypatch):
    monkeypatch.setattr(
        email_service, "resolver_planilha_verificacao", lambda settings: "falso.xlsx"
    )
    monkeypatch.setattr(email_service.excel, "carregar_consolidado", lambda caminho: _planilha())

    settings = _settings({})  # nenhum setor mapeado
    cliente = ClienteFalso(_mensagens())

    resumo = email_service.executar_rotina(settings, cliente_email=cliente)

    assert resumo.encaminhadas == 0
    assert sorted(resumo.setores_sem_mapeamento) == ["Frota", "Inspeção capital"]
    assert cliente.marcadas == []
