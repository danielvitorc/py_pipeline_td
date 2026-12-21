"""Adaptador de e-mail: leitura via IMAP e envio via SMTP."""

import logging
import re
import smtplib
import unicodedata
from collections.abc import Generator
from dataclasses import dataclass
from datetime import date, timedelta
from email.message import EmailMessage

from imap_tools import AND, MailBox

logger = logging.getLogger(__name__)

PADRAO_MATRICULA = r"Funcionário.*?(\d+)"


@dataclass(frozen=True)
class MensagemEmail:
    uid: str
    assunto: str
    corpo_html: str
    matricula: str | None = None


def extrair_matricula(texto: str | None, html: str | None) -> str | None:
    corpo_bruto = texto if (texto or "").strip() else re.sub(r"<[^>]+>", " ", html or "")
    corpo_limpo = unicodedata.normalize("NFKC", corpo_bruto)
    match = re.search(PADRAO_MATRICULA, corpo_limpo, re.DOTALL | re.IGNORECASE)
    return match.group(1) if match else None


class ClienteEmail:
    def __init__(self, settings) -> None:
        self._settings = settings
        self._smtp: smtplib.SMTP_SSL | None = None

    def __enter__(self) -> "ClienteEmail":
        self._mailbox = MailBox(self._settings.imap_server).login(
            self._settings.email_user, self._settings.email_pass
        )
        self._smtp = smtplib.SMTP_SSL(self._settings.smtp_server, self._settings.smtp_porta)
        self._smtp.login(self._settings.email_user, self._settings.email_pass)
        return self

    def __exit__(self, *exc) -> None:
        if self._smtp:
            try:
                self._smtp.quit()
            except Exception:
                pass
        self._mailbox.logout()

    def buscar_mensagens(self) -> Generator[MensagemEmail]:
        ontem = date.today() - timedelta(days=1)
        uids = self._mailbox.uids(
            AND(seen=False, from_=self._settings.email_remetente_filtro, date_gte=ontem)
        )
        logger.info("📬  %d mensagens não lidas encontradas (últimos 2 dias)", len(uids))
        if not uids:
            return
        for msg in self._mailbox.fetch(uid_list=uids, mark_seen=False, bulk=50):
            yield MensagemEmail(
                uid=msg.uid,
                assunto=msg.subject,
                corpo_html=msg.html or msg.text or "",
                matricula=extrair_matricula(msg.text, msg.html),
            )

    def marcar_processada(self, mensagem: MensagemEmail) -> None:
        self._mailbox.flag(mensagem.uid, [r"\Seen"], True)

    def encaminhar(self, mensagem: MensagemEmail, destinatarios: list[str]) -> None:
        corpo = EmailMessage()
        corpo["Subject"] = f"ENCAMINHADO: {mensagem.assunto}"
        corpo["From"] = self._settings.email_user
        corpo["To"] = ", ".join(destinatarios)
        corpo.set_content(
            "Esta é uma mensagem automática formatada em HTML. "
            "Caso não veja o conteúdo, verifique seu leitor de e-mail."
        )
        corpo.add_alternative(mensagem.corpo_html, subtype="html")
        self._smtp.send_message(corpo)
