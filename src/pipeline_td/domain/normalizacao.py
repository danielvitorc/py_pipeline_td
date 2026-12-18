"""Normalizações e conversões usadas nas associações do pipeline.

Funções puras, sem dependência de pandas ou de rede, o que permite testar
as regras de negocio de forma isolada.
"""

import re
import unicodedata
from datetime import datetime

# Data de corte de demissões: horizonte retroativo, em meses.
MESES_JANELA_DEMISSAO = 2

# Formatos aceitos nas datas de demissão da base RM.
_FORMATOS_ISO = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S")
_FORMATOS_BR = ("%d/%m/%Y", "%d/%m/%Y %H:%M:%S", "%d/%m/%y")


def _vazio(valor) -> bool:
    """Indica valor ausente nas representações comuns do Excel."""
    if valor is None:
        return True
    return str(valor).strip().lower() in ("", "nan", "nat", "none")


def normalizar_nome(nome) -> str:
    """Normaliza um nome para servir de chave de comparação.

    Remove acentos (NFKD), descarta o que não for letra/número/espaço,
    converte para maiúsculas e colapsa espaços repetidos. Assim, diferenças
    de grafia entre as duas planilhas (ex.: "José da Silva" vs "JOSE DA SILVA")
    não impedem a associação.
    """
    if _vazio(nome):
        return ""
    texto = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^A-Z0-9 ]", " ", texto.upper())
    return re.sub(r"\s+", " ", texto).strip()


def normalizar_matricula(valor) -> str:
    """Normaliza uma matrícula/chapa para comparação.

    Remove espaços e sufixos ".0" e descarta zeros à esquerda, para que
    '023800', '23800' e '23800.0' sejam equivalentes.
    """
    if _vazio(valor):
        return ""
    texto = str(valor).strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    return texto.lstrip("0")


def converter_demissao(valor) -> str | None:
    """Converte a data de demissão da base RM para DD/MM/AAAA.

    Aceita datas ISO (com "-") e datas brasileiras (dia primeiro).
    Devolve None para valores vazios ou não reconhecidos.
    """
    if _vazio(valor):
        return None
    texto = str(valor).strip()
    formatos = _FORMATOS_ISO if "-" in texto else _FORMATOS_BR
    for formato in formatos:
        try:
            return datetime.strptime(texto, formato).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return None


def demissao_antes_de(demissao_str, corte) -> bool:
    """Indica se a demissão (DD/MM/AAAA) é anterior à data de corte."""
    if _vazio(demissao_str):
        return False
    try:
        return datetime.strptime(str(demissao_str).strip(), "%d/%m/%Y").date() < corte
    except ValueError:
        return False
