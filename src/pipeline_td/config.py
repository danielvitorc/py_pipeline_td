"""Carregamento e validação da configuração do pipeline.

Todas as variáveis vêm do ambiente via python-decouple (.env na raiz; o
.env.example documenta o contrato). A única responsabilidade deste módulo é
montar e validar um objeto Settings: nenhum outro módulo lê o .env.

O mapeamento setor -> destinatários vive em um JSON versionável
(config/setores.json), cujo caminho é informado por ARQUIVO_SETORES; a
variável MAPEAMENTO_SETORES permanece aceita como alternativa inline.
"""

import json
import os
from dataclasses import dataclass

from decouple import config as env


@dataclass(frozen=True)
class Settings:
    """Configuração imutável consumida pelos serviços do pipeline."""

    # Arquivos e pastas.
    arquivo_base_td: str
    arquivo_base_rm: str
    pasta_exports: str
    pasta_saida: str
    planilha_verificacao: str
    arquivo_setores: str

    # E-mail (IMAP para leitura, SMTP para envio).
    imap_server: str
    smtp_server: str
    smtp_porta: int
    email_user: str
    email_pass: str
    email_remetente_filtro: str
    imap_flag_processado: str
    dias_janela_busca: int
    intervalo_loop_segundos: int

    # Roteamento: setor -> lista de destinatários.
    mapeamento_setores: dict[str, list[str]]

    # Destinatários de contingência quando o setor não é resolvido.
    emails_sem_setor: tuple[str, ...]


def _carregar_mapeamento_setores() -> dict[str, list[str]]:
    """Carrega o mapeamento de setores do JSON configurado.

    Usa MAPEAMENTO_SETORES (JSON inline no .env) como alternativa quando o
    arquivo configurado não existir. Qualquer valor malformado gera erro com
    a variável/envolvida identificada na mensagem.
    """
    caminho = env("ARQUIVO_SETORES", default="config/setores.json")

    if os.path.isfile(caminho):
        try:
            conteudo = json.load(open(caminho, encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise ValueError(f"ARQUIVO_SETORES ({caminho}) contem JSON invalido: {e}") from e
        origem = f"ARQUIVO_SETORES ({caminho})"
    else:
        try:
            conteudo = json.loads(env("MAPEAMENTO_SETORES", default="{}"))
        except json.JSONDecodeError as e:
            raise ValueError(f"MAPEAMENTO_SETORES contem JSON invalido: {e}") from e
        origem = "MAPEAMENTO_SETORES"

    mapeamento: dict[str, list[str]] = {}
    for setor, destinatarios in conteudo.items():
        if not isinstance(setor, str) or not setor.strip():
            raise ValueError(f"{origem}: chave de setor invalida: {setor!r}")
        if not isinstance(destinatarios, list):
            raise ValueError(
                f"{origem}: destinatarios do setor {setor!r} devem ser uma lista"
            )
        for email in destinatarios:
            if not isinstance(email, str) or "@" not in email:
                raise ValueError(
                    f"{origem}: destinatario invalido ({email!r}) no setor {setor!r}"
                )
        mapeamento[setor] = list(destinatarios)
    return mapeamento


def carregar_settings() -> Settings:
    """Monta e valida o Settings a partir do ambiente/.env.

    Levanta ValueError nomeando a variável responsável quando algum caminho
    obrigatório não existe ou algum valor é inválido.
    """
    arquivo_base_td = env("ARQUIVO_BASE_A")
    arquivo_base_rm = env("ARQUIVO_BASE_B")
    pares = (
        ("ARQUIVO_BASE_A", arquivo_base_td),
        ("ARQUIVO_BASE_B", arquivo_base_rm),
    )
    for rotulo, caminho in pares:
        if not os.path.isfile(caminho):
            raise ValueError(f"{rotulo}: arquivo nao encontrado: {caminho}")

    email_user = env("EMAIL_USER", default="")
    email_pass = env("EMAIL_PASS", default="")
    email_filtro = env("EMAIL_REMETENTE_FILTRO", default="")
    for rotulo, valor in (
        ("EMAIL_USER", email_user),
        ("EMAIL_REMETENTE_FILTRO", email_filtro),
    ):
        if valor and "@" not in valor:
            raise ValueError(f"{rotulo}: valor nao parece um e-mail: {valor!r}")
    if bool(email_user) != bool(email_pass):
        raise ValueError("EMAIL_USER e EMAIL_PASS devem ser preenchidos juntos")

    pasta_exports = env("PASTA_EXPORTS")
    pasta_saida = env("PASTA_SAIDA", default=os.path.join(pasta_exports, "sra-merge"))

    emails_sem_setor_bruto = env("EMAILS_SEM_SETOR", default="")
    emails_sem_setor = tuple(
        destino.strip() for destino in emails_sem_setor_bruto.split(",") if destino.strip()
    )
    for destino in emails_sem_setor:
        if "@" not in destino:
            raise ValueError(f"EMAILS_SEM_SETOR: valor nao parece um e-mail: {destino!r}")

    return Settings(
        arquivo_base_td=arquivo_base_td,
        arquivo_base_rm=arquivo_base_rm,
        pasta_exports=pasta_exports,
        pasta_saida=pasta_saida,
        planilha_verificacao=env(
            "PLANILHA_VERIFICACAO", default=os.path.join(pasta_saida, "MERGE-*.xlsx")
        ),
        arquivo_setores=env("ARQUIVO_SETORES", default="config/setores.json"),
        imap_server=env("IMAP_SERVER", default=""),
        smtp_server=env("SMTP_SERVER", default=""),
        smtp_porta=env("SMTP_PORTA", cast=int, default=465),
        email_user=email_user,
        email_pass=email_pass,
        email_remetente_filtro=email_filtro,
        imap_flag_processado=env("IMAP_FLAG_PROCESSADO", default="PROCESSED_OK"),
        dias_janela_busca=env("DIAS_JANELA_BUSCA", cast=int, default=2),
        intervalo_loop_segundos=env("INTERVALO_LOOP_SEGUNDOS", cast=int, default=300),
        mapeamento_setores=_carregar_mapeamento_setores(),
        emails_sem_setor=emails_sem_setor,
    )
