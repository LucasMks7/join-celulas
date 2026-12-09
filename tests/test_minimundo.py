"""O minimundo de exemplos/minimundo: a tabela do README dele tem de continuar verdadeira.

A localização de verdade usa a internet; aqui cada bairro tem uma
coordenada fixa, aproximada, para o teste não depender da rede.
"""

from datetime import date, datetime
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
    "Campo Grande": (-22.902, -43.560),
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


def test_celulas_sem_linha_ignorada():
    assert not ler_celulas(PASTA / "celulas.csv").erros


@pytest.mark.parametrize(("nome", "celula"), [
    ("Alice", "B1"),
    ("Bruno", "B2"),  # Cidade escrita "Rio", telefone sem parênteses.
    ("Clara", "B4"),  # A única com adolescentes.
    ("Davi", "B6"),  # Pega a única vaga da B6.
    ("Eva", "B2"),  # A B6 lotou com o Davi.
    ("Fernanda", "B5"),  # "Mulheres": a célula só de mulheres é exata.
    ("Gabriel", None),  # Campo Grande: longe demais, fila do Join.
])
def test_primeira_sugestao_de_cada_convidado(primeiras, nome, celula):
    assert primeiras[nome] == celula


def test_formulario_enviado_duas_vezes_e_telefone_sem_o_9():
    convidados, celulas, acompanhamentos = planilhas()
    assert len(ler_convidados(PASTA / "convidados.csv").erros) == 1  # Heitor: telefone sem o 9.
    simulacao = simular(convidados, celulas, LocalizadorDosBairros(), hoje=date(2026, 12, 9))
    assert [c.nome for c in simulacao.repetidos] == ["Alice Exemplo"]


def test_um_setor_com_dois_supervisores_que_veem_tudo():
    """Como no exemplo real: os dois supervisores cuidam das seis células do setor."""
    convidados, celulas, acompanhamentos = planilhas()
    with Banco(":memory:", agora=lambda: datetime(2026, 12, 9, 10)) as banco:
        carga = carregar(banco, convidados, celulas, LocalizadorDosBairros(), acompanhamentos)
        [(setor, rede, supervisores)] = banco.setores()
        assert (setor, rede) == ("Setor Maré", "Rede Branca")
        assert [p.nome for p in supervisores] == ["Cecília Supervisora", "Hélio Supervisor"]
        filas = [len(banco.fila_do_supervisor(p.telefone)) for p in supervisores]
        assert filas == [carga.para_supervisores] * 2 == [6, 6]
