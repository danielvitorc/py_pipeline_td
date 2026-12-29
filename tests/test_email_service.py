"""Testes do roteamento de e-mails com cliente de e-mail dublê (sem rede)."""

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

    def marcar_processada(self, mensagem):
        self.marcadas.append(mensagem.uid)

    def encaminhar(self, mensagem, destinatarios):
        self.encaminhadas.append((mensagem.uid, tuple(destinatarios)))


def _settings(mapeamento, emails_sem_setor=()):
    return SimpleNamespace(
        planilha_verificacao="exports/sra-merge/MERGE-*.xlsx",
        mapeamento_setores=mapeamento,
        emails_sem_setor=tuple(emails_sem_setor),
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
        MensagemEmail(uid="1", assunto="sem matricula", corpo_html="", matricula=None),
        MensagemEmail(uid="2", assunto="sem setor", corpo_html="", matricula="424242"),
        MensagemEmail(uid="3", assunto="por matricula", corpo_html="", matricula="23800"),
        MensagemEmail(uid="4", assunto="por chapa", corpo_html="", matricula="999999"),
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

    assert resumo.mensagens_analisadas == 4
    assert resumo.sem_matricula == 1
    assert resumo.sem_setor == 1
    assert resumo.encaminhadas == 2
    assert cliente.encaminhadas == [
        ("3", ("gestor@exemplo.com",)),
        ("4", ("frota@exemplo.com",)),
    ]
    assert cliente.marcadas == ["3", "4"]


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


def test_rotina_encaminha_para_fallback_sem_setor(monkeypatch):
    monkeypatch.setattr(
        email_service, "resolver_planilha_verificacao", lambda settings: "falso.xlsx"
    )
    monkeypatch.setattr(email_service.excel, "carregar_consolidado", lambda caminho: _planilha())

    settings = _settings(
        {"Inspeção capital": ["gestor@exemplo.com"], "Frota": ["frota@exemplo.com"]},
        emails_sem_setor=["contingencia@exemplo.com"],
    )
    cliente = ClienteFalso(_mensagens())

    resumo = email_service.executar_rotina(settings, cliente_email=cliente)

    # A mensagem sem setor foi pela contingência; as demais seguiram normal.
    assert resumo.encaminhadas == 3
    assert resumo.sem_setor == 0
    assert cliente.encaminhadas == [
        ("2", ("contingencia@exemplo.com",)),
        ("3", ("gestor@exemplo.com",)),
        ("4", ("frota@exemplo.com",)),
    ]
    assert cliente.marcadas == ["2", "3", "4"]
