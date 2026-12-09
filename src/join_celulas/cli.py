"""Linha de comando.

join-celulas conferir convidados ARQUIVO.csv
join-celulas sugerir CONVIDADOS.csv CELULAS.csv [--html relatorio.html]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from pathlib import Path

from . import relatorio
from .localizacao import Localizador
from .planilha import PlanilhaInvalida, ler_acompanhamentos, ler_celulas, ler_convidados
from .simulacao import Localiza, simular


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


def _ler(ler, arquivo: str):
    """Lê a planilha e avisa das linhas recusadas, sem parar."""
    leitura = ler(arquivo)
    for erro in leitura.erros:
        print(f"  {arquivo}, {erro} (ignorada)", file=sys.stderr)
    return leitura.itens


def _progresso(etapa: str, feito: int, total: int) -> None:
    # \r volta ao começo da linha: o número muda no lugar, sem rolar a tela.
    fim = "\n" if feito == total else ""
    print(f"\rLocalizando {etapa}: {feito}/{total}", end=fim, file=sys.stderr, flush=True)


def sugerir(
    arquivo_de_convidados: str,
    arquivo_de_celulas: str,
    html: str | None = None,
    quantidade: int = 3,
    localizador: Localiza | None = None,
    arquivo_de_acompanhamentos: str | None = None,
    hoje=None,
) -> int:
    """Sugere as melhores células de cada convidado e mostra o motivo."""
    try:
        convidados = _ler(ler_convidados, arquivo_de_convidados)
        celulas = _ler(ler_celulas, arquivo_de_celulas)
        acompanhamentos = None
        if arquivo_de_acompanhamentos:
            # Se a mesma célula aparece mais de uma vez, vale a mais recente.
            acompanhamentos = {}
            for a in sorted(_ler(ler_acompanhamentos, arquivo_de_acompanhamentos), key=lambda a: a.informado_em):
                acompanhamentos[a.celula] = a
    except FileNotFoundError as erro:
        print(f"Arquivo não encontrado: {erro.filename}", file=sys.stderr)
        return 2
    except PlanilhaInvalida as erro:
        print(f"Não deu para ler a planilha: {erro}", file=sys.stderr)
        return 2
    if not convidados or not celulas:
        print("Nada a sugerir: faltam convidados ou células válidos.", file=sys.stderr)
        return 1

    proprio = localizador is None
    localizador = localizador or Localizador()
    try:
        simulacao = simular(
            convidados,
            celulas,
            localizador,
            quantidade=quantidade,
            ao_avancar=_progresso,
            acompanhamentos=acompanhamentos,
            hoje=hoje,
        )
    finally:
        if proprio:
            localizador.fechar()

    print()
    print(relatorio.texto(simulacao))
    if html:
        Path(html).write_text(relatorio.html(simulacao), encoding="utf-8")
        print(f"\nRelatório salvo em {Path(html).resolve()}")
    return 0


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

    p_sugerir = comandos.add_parser(
        "sugerir", help="sugere as melhores células de cada convidado, com o motivo"
    )
    p_sugerir.add_argument("convidados", help="CSV de convidados")
    p_sugerir.add_argument("celulas", help="CSV de células")
    p_sugerir.add_argument("--html", metavar="ARQUIVO", help="também salva um relatório para o navegador")
    p_sugerir.add_argument(
        "--quantidade", type=int, default=3, help="sugestões por convidado (padrão: 3)"
    )
    p_sugerir.add_argument(
        "--acompanhamentos",
        metavar="ARQUIVO",
        help="CSV com membros ativos e de quem cada célula mais precisa",
    )

    args = parser.parse_args(argv)
    if args.comando == "sugerir":
        return sugerir(
            args.convidados,
            args.celulas,
            args.html,
            args.quantidade,
            arquivo_de_acompanhamentos=args.acompanhamentos,
        )
    return conferir(args.tipo, args.arquivo)


if __name__ == "__main__":
    raise SystemExit(main())
