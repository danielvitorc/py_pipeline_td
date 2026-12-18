"""Regenera config/setores.json a partir do consolidado mais recente.

Mantém os destinatários já preenchidos de um JSON existente e adiciona
chaves novas (setores que apareceram na planilha), garantindo que o arquivo
de roteamento acompanhe a base sem perder e-mails já configurados.

Uso: poetry run python scripts/gerar_setores.py
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import pandas as pd  # noqa: E402

PLANILHA_PADRAO = RAIZ / "exports/sra-merge"
ARQUIVO_SAIDA = RAIZ / "config/setores.json"


def main() -> None:
    # Localiza o consolidado mais recente na pasta padrão.
    candidatos = sorted(PLANILHA_PADRAO.glob("MERGE-*.xlsx"))
    if not candidatos:
        raise SystemExit(f"Nenhum consolidado encontrado em {PLANILHA_PADRAO}")
    planilha = max(candidatos, key=lambda p: p.stat().st_mtime)

    df = pd.read_excel(planilha, dtype=str)
    setores = sorted(df["Desc. Depto"].dropna().str.strip().unique())

    existentes: dict[str, list[str]] = {}
    if ARQUIVO_SAIDA.exists():
        existentes = json.loads(ARQUIVO_SAIDA.read_text(encoding="utf-8"))

    final = {setor: list(existentes.get(setor, [])) for setor in setores}
    removidos = sorted(set(existentes) - set(setores))

    ARQUIVO_SAIDA.parent.mkdir(parents=True, exist_ok=True)
    ARQUIVO_SAIDA.write_text(
        json.dumps(final, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print(f"Planilha base: {planilha}")
    print(f"Setores gravados: {len(final)} em {ARQUIVO_SAIDA}")
    if removidos:
        print("Chaves antigas removidas (sem correspondência na planilha):")
        for setor in removidos:
            print(f"  - {setor}")


if __name__ == "__main__":
    main()
