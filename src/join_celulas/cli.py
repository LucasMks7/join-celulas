"""Linha de comando: join-celulas conferir convidados ARQUIVO.csv"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .planilha import PlanilhaInvalida, ler_celulas, ler_convidados


def conferir(tipo: str, arquivo: str) -> int:
    """Mostra quantas linhas foram aceitas e o problema de cada recusada.

    Devolve 0 se tudo foi aceito, 1 se alguma linha foi recusada e 2 se
    o arquivo não pôde ser lido: assim dá para usar em scripts.
    """
    ler = ler_convidados if tipo == "convidados" else ler_celulas
    try:
        leitura = ler(arquivo)
    except FileNotFoundError:
        print(f"Arquivo não encontrado: {arquivo}", file=sys.stderr)
        return 2
    except PlanilhaInvalida as erro:
        print(f"Não deu para ler {arquivo}: {erro}", file=sys.stderr)
        return 2

    if tipo == "convidados":
        resumo = f"{len(leitura.itens)} convidados aceitos, {len(leitura.erros)} recusados."
    else:
        resumo = f"{len(leitura.itens)} células aceitas, {len(leitura.erros)} recusadas."
    print(resumo)
    for erro in leitura.erros:
        print(f"  {erro}")
    return 1 if leitura.erros else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="join-celulas",
        description="Direciona os convidados de uma igreja para a célula certa.",
    )
    comandos = parser.add_subparsers(dest="comando", required=True)
    p_conferir = comandos.add_parser(
        "conferir", help="confere uma planilha e lista as linhas com problema"
    )
    p_conferir.add_argument("tipo", choices=["convidados", "celulas"])
    p_conferir.add_argument("arquivo", help="arquivo CSV")

    args = parser.parse_args(argv)
    return conferir(args.tipo, args.arquivo)


if __name__ == "__main__":
    raise SystemExit(main())
