"""Estruturas de dominio compartilhadas entre os modulos.

RegistroSaida documenta o contrato de uma linha do consolidado exportado;
os resumos são objetos estruturados retornados pelos serviços, consumidos
pela CLI para exibição e pelos testes para asserção.
"""

from dataclasses import dataclass, field
from typing import TypedDict

# Cabeçalhos com ponto exigem a forma funcional do TypedDict.
RegistroSaida = TypedDict(
    "RegistroSaida",
    {
        "Filial": str | None,
        "Matricula": str | None,
        "Chapa": str | None,
        "Nome completo": str | None,
        "Desc.Funcao": str | None,
        "Desc. Depto": str | None,
        "Sit. Folha": str | None,
        "Dt. Demissao": str | None,
    },
)


@dataclass(frozen=True)
class ResumoMerge:
    """Resultado quantitativo de uma execução da conciliação."""

    caminho_saida: str
    total_registros: int
    com_matricula: int
    sem_correspondencia_td: int
    descartados_demissao: int
    data_corte: str


@dataclass
class ResumoEmails:
    """Resultado quantitativo de um ciclo da rotina de e-mails."""

    planilha_usada: str
    mensagens_analisadas: int = 0
    ignoradas_por_flag: int = 0
    encaminhadas: int = 0
    sem_matricula: int = 0
    sem_setor: int = 0
    setores_sem_mapeamento: list[str] = field(default_factory=list)
