"""Adaptador de e-mail: leitura via IMAP e envio via SMTP.

Isole aqui (e somente aqui) as bibliotecas imap_tools e smtplib, expondo
estruturas simples (MensagemEmail) para que os serviços e os testes não
dependam de detalhes de protocolo.
"""

import logging
import re
import smtplib
import time
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from email.message import EmailMessage

from imap_tools import AND, MailBox

logger = logging.getLogger(__name__)

# Padrão de extração da matrícula no corpo da mensagem do sistema de gestão
# (o número vem logo após o rótulo "Funcionário").
PADRAO_MATRICULA = r"Funcionário.*?(\d+)"


@dataclass(frozen=True)
class MensagemEmail:
    """Trecho relevante de uma mensagem do sistema de gestão para a rotina."""

    uid: str
    assunto: str
    flags: tuple[str, ...] = ()
    matricula: str | None = None


def extrair_matricula(texto: str | None, html: str | None) -> str | None:
    """Extrai a matrícula do corpo da mensagem, tratando HTML quando preciso."""
    corpo_bruto = texto if (texto or "").strip() else re.sub(r"<[^>]+>", " ", html or "")
    corpo_limpo = unicodedata.normalize("NFKC", corpo_bruto)
    match = re.search(PADRAO_MATRICULA, corpo_limpo, re.DOTALL | re.IGNORECASE)
    return match.group(1) if match else None


class ClienteEmail:
    """Encapsula as operações de IMAP/SMTP usadas pela rotina.

    A classe concentra conexão, busca, marcação de flag e envio; os serviços
    consomem apenas estes métodos, o que permite substituí-la por dublês em
    testes.
    """

    def __init__(self, settings) -> None:
        self._settings = settings

    # -- ciclo de vida -----------------------------------------------------

    def __enter__(self) -> "ClienteEmail":
        self._mailbox = MailBox(self._settings.imap_server).login(
            self._settings.email_user, self._settings.email_pass
        )
        return self

    def __exit__(self, *exc) -> None:
        self._mailbox.logout()

    # -- operações ---------------------------------------------------------

    def buscar_mensagens(self) -> list[MensagemEmail]:
        """Busca mensagens do remetente filtro na janela configurada."""
        limite = date.today() - timedelta(days=self._settings.dias_janela_busca)
        mensagens: list[MensagemEmail] = []
        for msg in self._mailbox.fetch(
            AND(date_gte=limite, from_=self._settings.email_remetente_filtro)
        ):
            mensagens.append(
                MensagemEmail(
                    uid=msg.uid,
                    assunto=msg.subject,
                    flags=tuple(msg.flags),
                    matricula=extrair_matricula(msg.text, msg.html),
                )
            )
        logger.info("Mensagens do remetente filtro na janela: %d", len(mensagens))
        return mensagens

    def mensagem_processada(self, mensagem: MensagemEmail) -> bool:
        """Indica se a mensagem já carrega a flag de processado."""
        return self._settings.imap_flag_processado in mensagem.flags

    def marcar_processada(self, mensagem: MensagemEmail) -> None:
        """Aplica a flag de processado para evitar retrabalho no próximo ciclo."""
        self._mailbox.flag(mensagem.uid, self._settings.imap_flag_processado, True)

    def encaminhar(
        self,
        mensagem: MensagemEmail,
        corpo_html: str,
        destinatarios: list[str],
    ) -> None:
        """Encaminha a mensagem original (HTML preservado) por SMTP."""
        corpo = EmailMessage()
        corpo["Subject"] = f"ENCAMINHADO: {mensagem.assunto}"
        corpo["From"] = self._settings.email_user
        corpo["To"] = ", ".join(destinatarios)
        corpo.set_content(
            "Esta é uma mensagem automática formatada em HTML. "
            "Caso não veja o conteúdo, verifique seu leitor de e-mail."
        )
        corpo.add_alternative(corpo_html, subtype="html")

        with smtplib.SMTP_SSL(
            self._settings.smtp_server, self._settings.smtp_porta
        ) as smtp:
            smtp.login(self._settings.email_user, self._settings.email_pass)
            smtp.send_message(corpo)
        logger.info("Mensagem encaminhada para %s", corpo["To"])


def agora_log() -> str:
    """Horário atual formatado para prefixos de log."""
    return time.strftime("%H:%M:%S")
