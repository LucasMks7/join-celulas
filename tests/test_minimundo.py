"""O minimundo de exemplos/minimundo: a tabela do README dele tem de continuar verdadeira.

A localização de verdade usa a internet; aqui cada bairro tem uma
coordenada fixa, aproximada, para o teste não depender da rede.
"""

from datetime import date
from pathlib import Path

import pytest

from join_celulas.banco import Banco
from join_celulas.fluxo import carregar
from join_celulas.localizacao import Coordenada, Local, Precisao
from join_celulas.planilha import ler_acompanhamentos, ler_celulas, ler_convidados
from join_celulas.simulacao import simular

PASTA = Path(__file__).parent.parent / "exemplos" / "minimundo"

BAIRROS = {
    "Freguesia (Jacarepaguá)": (-22.940, -43.340),
    "Pechincha": (-22.930, -43.355),
    "Taquara": (-22.922, -43.373),
    "Anil": (-22.955, -43.335),
    "Tanque": (-22.915, -43.360),
    "Praça Seca": (-22.897, -43.352),
    "Curicica": (-22.955, -43.385),
    "Santa Cruz": (-22.918, -43.685),
}


class LocalizadorDosBairros:
    def localizar(self, *, cidade, bairro, endereco="", cep=None):
        return Local(Coordenada(*BAIRROS[bairro]), Precisao.BAIRRO)


def planilhas():
    return (
        ler_convidados(PASTA / "convidados.csv").itens,
        ler_celulas(PASTA / "celulas.csv").itens,
        ler_acompanhamentos(PASTA / "acompanhamentos.csv").itens,
    )


@pytest.fixture(scope="module")
def primeiras():
    convidados, celulas, acompanhamentos = planilhas()
    simulacao = simular(
        convidados,
        celulas,
        LocalizadorDosBairros(),
        acompanhamentos={a.celula: a for a in acompanhamentos},
        hoje=date(2026, 12, 9),
    )
    return {
        caso.convidado.nome.split()[0]: (caso.resultado.sugestoes[0].celula.codigo if caso.resultado.sugestoes else None)
        for caso in simulacao.casos
    }


def test_planilhas_sem_linha_ignorada():
    leituras = [ler_convidados(PASTA / "convidados.csv"), ler_celulas(PASTA / "celulas.csv")]
    assert all(not leitura.erros for leitura in leituras)


@pytest.mark.parametrize(("nome", "celula"), [
    ("Alice", "B1"),
    ("Bernardo", "B2"),
    ("Clara", "B4"),
    ("Davi", "B6"),
    ("Elisa", "V1"),
    ("Fernando", "V2"),
    ("Gabriela", "V3"),
    ("Heitor", None),  # Longe demais: fila do Join.
    ("Íris", None),  # Criança: nenhuma célula atende.
])
def test_primeira_sugestao_de_cada_convidado(primeiras, nome, celula):
    assert primeiras[nome] == celula


def test_supervisor_que_tambem_lidera(tmp_path):
    convidados, celulas, acompanhamentos = planilhas()
    with Banco(tmp_path / "minimundo.db") as banco:
        carregar(banco, convidados, celulas, LocalizadorDosBairros(), acompanhamentos)
        otavio = next(p for _, p, _, _ in banco.supervisores() if p.nome == "Otávio Supervisor")
        assert [c.codigo for c, e_lider in banco.celulas_da_pessoa(otavio.telefone) if e_lider] == ["V1"]
        # Ele supervisiona a rede inteira, inclusive a célula que lidera.
        assert [d.celula for d in banco.fila_do_supervisor(otavio.telefone)] == ["V1", "V2", "V3"]

        def fila(nome):
            pessoa = next(p for _, p, _, _ in banco.supervisores() if p.nome == nome)
            return banco.fila_do_supervisor(pessoa.telefone)

        # Na mesma rede, todos os supervisores veem a mesma fila.
        assert fila("Hélio Supervisor") == fila("Cecília Supervisora")
        assert fila("Otávio Supervisor") == fila("Joana Supervisora")
        assert len(banco.fila_do_join()) == 2
