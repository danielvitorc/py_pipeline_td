"""Interface de linha de comando do pipeline.

Comandos:
- merge:   executa a conciliação TD x RM e exporta o consolidado.
- emails:  executa um ciclo (ou monitora continuamente) do roteamento.
- setores: lista os setores distintos do consolidado mais recente.
"""

import argparse
import logging
import sys

from .config import carregar_settings
from .services import email_service, merge_service
from .sources import excel

logger = logging.getLogger(__name__)


def _configurar_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def comando_merge(args: argparse.Namespace) -> int:
    settings = carregar_settings()
    resumo = merge_service.executar_conciliacao(
        settings, caminho_td=args.base_td, caminho_rm=args.base_rm
    )
    print(f"Arquivo gerado: {resumo.caminho_saida}")
    print(f"Total de registros: {resumo.total_registros}")
    print(f"Com matricula associada: {resumo.com_matricula}")
    print(f"Sem correspondencia no TD: {resumo.sem_correspondencia_td}")
    print(f"Descartados (demissao antes de {resumo.data_corte}): {resumo.descartados_demissao}")
    return 0


def comando_emails(args: argparse.Namespace) -> int:
    settings = carregar_settings()
    if args.monitorar:
        email_service.monitorar(settings)
        return 0
    resumo = email_service.executar_rotina(settings)
    print(f"Planilha usada: {resumo.planilha_usada}")
    print(f"Mensagens analisadas: {resumo.mensagens_analisadas}")
    print(f"Ignoradas por flag: {resumo.ignoradas_por_flag}")
    print(f"Encaminhadas: {resumo.encaminhadas}")
    print(f"Sem matricula: {resumo.sem_matricula}")
    print(f"Sem setor na planilha: {resumo.sem_setor}")
    if resumo.setores_sem_mapeamento:
        print("Setores sem destinatarios:", ", ".join(resumo.setores_sem_mapeamento))
    return 0


def comando_setores(args: argparse.Namespace) -> int:
    settings = carregar_settings()
    caminho = excel.localizar_mais_recente(settings.planilha_verificacao)
    if not caminho:
        print("Nenhum consolidado encontrado; rode 'td-merge' antes.", file=sys.stderr)
        return 1
    df = excel.carregar_consolidado(caminho)
    coluna = "Desc. Depto"
    contagem = df[coluna].dropna().str.strip().value_counts().sort_index()
    print(f"Planilha: {caminho}")
    print(f"Setores distintos em '{coluna}': {len(contagem)}")
    for setor, total in contagem.items():
        print(f"{setor}\t{total}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="td", description="Pipeline TD x RM")
    parser.add_argument("-v", "--verbose", action="store_true", help="logs em nivel DEBUG")
    subparsers = parser.add_subparsers(dest="comando", required=True)

    p_merge = subparsers.add_parser("merge", help="concilia as bases e exporta o consolidado")
    p_merge.add_argument("--base-td", default=None, help="caminho alternativo da base TD")
    p_merge.add_argument("--base-rm", default=None, help="caminho alternativo da base RM")
    p_merge.set_defaults(funcao=comando_merge)

    p_emails = subparsers.add_parser("emails", help="roteia e-mails do sistema de gestão por setor")
    p_emails.add_argument("--monitorar", action="store_true", help="executa em loop continuo")
    p_emails.set_defaults(funcao=comando_emails)

    p_setores = subparsers.add_parser("setores", help="lista setores distintos do consolidado")
    p_setores.set_defaults(funcao=comando_setores)

    args = parser.parse_args(argv)
    _configurar_logging(args.verbose)
    try:
        return args.funcao(args)
    except Exception as e:
        logger.exception("Falha na execucao do comando %s", args.comando)
        print(f"Erro: {e}", file=sys.stderr)
        return 1


def main_merge() -> int:
    """Entry point de console: td-merge."""
    return main(["merge"])


def main_emails() -> int:
    """Entry point de console: td-emails."""
    return main(["emails"])


def main_setores() -> int:
    """Entry point de console: td-setores."""
    return main(["setores"])


if __name__ == "__main__":
    raise SystemExit(main())
