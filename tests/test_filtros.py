"""Filtros: aptas, com ressalva e eliminadas. Dados inventados."""

from dataclasses import replace
from datetime import time
from pathlib import Path

import pytest

from join_celulas.filtros import VIZINHOS, TipoDeRessalva, avaliar, triar
from join_celulas.modelo import Celula, Convidado, Dia, Pessoa, Publico, Sexo
from join_celulas.planilha import ler_celulas, ler_convidados

EXEMPLOS = Path(__file__).parent.parent / "exemplos"
MENORES = {Publico.CRIANCA, Publico.SUB13, Publico.ADOLESCENTE}


def textos(ressalvas):
    return [str(r) for r in ressalvas]

CONVIDADA = Convidado(
    nome="Ana Exemplo",
    telefone="+5521900000001",
    sexo=Sexo.FEMININO,
    endereco="Rua Fictícia, 10",
    bairro="Recreio dos Bandeirantes",
    cidade="Rio de Janeiro",
    publico=Publico.JOVEM_CASADO,
    culto="Culto Domingo 11:00h",
    dias=frozenset({Dia.TERCA, Dia.QUINTA}),
)
CELULA = Celula(
    codigo="C01",
    nome="Casais do Recreio",
    campus="Sede",
    dia=Dia.TERCA,
    horario=time(20),
    endereco="Rua Fictícia, 50",
    bairro="Recreio dos Bandeirantes",
    cidade="Rio de Janeiro",
    publicos=frozenset({Publico.JOVEM_CASADO, Publico.ADULTO_CASADO}),
    lider=Pessoa("Líder Um", "+5521900001001"),
)


class TestRegras:
    def test_tudo_certo_e_apta(self):
        avaliacao = avaliar(CONVIDADA, CELULA)
        assert avaliacao.apta
        assert avaliacao.eliminada_por == avaliacao.ressalvas == ()

    def test_inativa(self):
        assert avaliar(CONVIDADA, replace(CELULA, ativa=False)).eliminada_por == ("célula inativa",)

    @pytest.mark.parametrize(("vagas", "elimina"), [(0, True), (1, False), (None, False)])
    def test_vagas(self, vagas, elimina):
        avaliacao = avaliar(CONVIDADA, replace(CELULA, vagas=vagas))
        assert ("sem vagas" in avaliacao.eliminada_por) is elimina

    def test_celula_de_outro_sexo(self):
        celula = replace(CELULA, so_para=Sexo.MASCULINO)
        assert avaliar(CONVIDADA, celula).eliminada_por == ("célula só de homens",)
        assert avaliar(CONVIDADA, replace(CELULA, so_para=Sexo.FEMININO)).apta

    def test_publico_incompativel(self):
        celula = replace(CELULA, publicos=frozenset({Publico.ADOLESCENTE}))
        assert avaliar(CONVIDADA, celula).eliminada_por == ("recebe adolescentes, não jovens casados",)

    def test_publico_vizinho_e_ressalva(self):
        celula = replace(CELULA, publicos=frozenset({Publico.ADULTO_CASADO}))
        avaliacao = avaliar(CONVIDADA, celula)
        assert not avaliacao.eliminada_por
        assert textos(avaliacao.ressalvas) == ["público próximo: jovens casados numa célula de adultos casados"]
        assert avaliacao.ressalvas[0].tipo is TipoDeRessalva.PUBLICO

    def test_dia_fora_da_preferencia_e_ressalva(self):
        avaliacao = avaliar(CONVIDADA, replace(CELULA, dia=Dia.SEXTA))
        assert textos(avaliacao.ressalvas) == ["sexta não está entre os dias preferidos (terça, quinta)"]
        assert avaliacao.ressalvas[0].tipo is TipoDeRessalva.DIA

    def test_sem_preferencia_de_dia_aceita_qualquer_um(self):
        convidada = replace(CONVIDADA, dias=frozenset())
        assert all(avaliar(convidada, replace(CELULA, dia=d)).apta for d in Dia)

    def test_junta_todos_os_motivos(self):
        celula = replace(
            CELULA, ativa=False, vagas=0, so_para=Sexo.MASCULINO,
            publicos=frozenset({Publico.CRIANCA}), dia=Dia.SEXTA,
        )
        avaliacao = avaliar(CONVIDADA, celula)
        assert len(avaliacao.eliminada_por) == 4
        assert len(avaliacao.ressalvas) == 1


class TestMulheres:
    """Quem marca "Mulheres" não pode ficar sem célula se não houver célula só de mulheres."""

    def test_celula_mista_de_adultos_serve_com_ressalva(self):
        convidada = replace(CONVIDADA, publico=Publico.MULHERES, dias=frozenset())
        avaliacao = avaliar(convidada, CELULA)
        assert not avaliacao.eliminada_por
        assert "público próximo: mulheres" in str(avaliacao.ressalvas[0])

    def test_celula_de_mulheres_e_apta(self):
        convidada = replace(CONVIDADA, publico=Publico.MULHERES, dias=frozenset())
        celula = replace(CELULA, publicos=frozenset({Publico.MULHERES}), so_para=Sexo.FEMININO)
        assert avaliar(convidada, celula).apta


class TestVizinhos:
    def test_todo_publico_tem_regra(self):
        assert set(VIZINHOS) == set(Publico)

    def test_nenhum_publico_e_vizinho_de_si_mesmo(self):
        assert all(p not in vizinhos for p, vizinhos in VIZINHOS.items())

    @pytest.mark.parametrize("crianca", [Publico.CRIANCA, Publico.SUB13])
    def test_crianca_e_sub13_nunca_vao_para_celula_de_adulto(self, crianca):
        assert VIZINHOS[crianca] <= MENORES

    def test_adolescente_so_alcanca_jovens_solteiros(self):
        assert VIZINHOS[Publico.ADOLESCENTE] - MENORES == {Publico.JOVEM_SOLTEIRO}

    def test_adolescente_em_celula_de_jovens_pede_para_conferir_a_idade(self):
        adolescente = replace(CONVIDADA, publico=Publico.ADOLESCENTE, dias=frozenset())
        celula = replace(CELULA, publicos=frozenset({Publico.JOVEM_SOLTEIRO}))
        avaliacao = avaliar(adolescente, celula)
        assert not avaliacao.eliminada_por
        assert textos(avaliacao.ressalvas) == [
            "público próximo: adolescentes numa célula de jovens solteiros"
            " (conferir se tem 16 ou 17 anos)"
        ]

    def test_jovem_nao_vai_para_celula_de_adolescentes(self):
        """A regra dos 16 e 17 anos vale num sentido só."""
        jovem = replace(CONVIDADA, publico=Publico.JOVEM_SOLTEIRO)
        celula = replace(CELULA, publicos=frozenset({Publico.ADOLESCENTE}))
        assert avaliar(jovem, celula).eliminada_por

    def test_adulto_nunca_vai_para_celula_de_menor(self):
        for publico, vizinhos in VIZINHOS.items():
            if publico not in MENORES:
                assert not vizinhos & MENORES, publico


class TestTriagem:
    def test_separa_em_tres_grupos(self):
        celulas = [
            CELULA,
            replace(CELULA, codigo="C02", dia=Dia.SEXTA),
            replace(CELULA, codigo="C03", ativa=False),
        ]
        triagem = triar(CONVIDADA, celulas)
        assert [a.celula.codigo for a in triagem.aptas] == ["C01"]
        assert [a.celula.codigo for a in triagem.com_ressalva] == ["C02"]
        assert [a.celula.codigo for a in triagem.eliminadas] == ["C03"]
        assert not triagem.sem_opcao

    def test_sem_opcao_vai_para_a_fila_manual(self):
        triagem = triar(replace(CONVIDADA, publico=Publico.CRIANCA), [CELULA])
        assert triagem.sem_opcao
        assert triagem.eliminadas[0].eliminada_por == (
            "recebe adultos casados, jovens casados, não crianças",
        )

    def test_exemplos(self):
        """Cada convidado de exemplo é triado contra as células de exemplo."""
        convidados = {c.nome: c for c in ler_convidados(EXEMPLOS / "convidados.csv").itens}
        celulas = ler_celulas(EXEMPLOS / "celulas.csv").itens

        ana = triar(convidados["Ana Beatriz Exemplo"], celulas)
        assert [a.celula.codigo for a in ana.aptas] == ["C01"]

        # Marcou "Mulheres", e não há célula só de mulheres: a mista de
        # adultos no dia que ela prefere aparece com ressalva.
        carla = triar(convidados["Carla Modelo"], celulas)
        assert not carla.aptas
        assert "C03" in [a.celula.codigo for a in carla.com_ressalva]

        heitor = triar(convidados["Heitor Rascunho"], celulas)  # Adolescente.
        assert [a.celula.codigo for a in heitor.aptas] == ["C06"]
        # A célula de jovens solteiros (quinta) aparece com ressalva de idade e de dia.
        assert [a.celula.codigo for a in heitor.com_ressalva] == ["C02"]


MULHER = replace(CONVIDADA, publico=Publico.MULHERES, dias=frozenset())


class TestPedidoDeMulheres:
    """Quem marca "Mulheres" na faixa etária pediu célula só de mulheres."""

    def test_celula_so_de_mulheres_adultas_e_exata(self):
        so_delas = replace(CELULA, so_para=Sexo.FEMININO, publicos=frozenset({Publico.ADULTO_CASADO}))
        assert avaliar(MULHER, so_delas).apta

    def test_mista_de_adultos_continua_com_ressalva(self):
        mista = replace(CELULA, publicos=frozenset({Publico.ADULTO_CASADO}))
        [ressalva] = avaliar(MULHER, mista).ressalvas
        assert ressalva.tipo is TipoDeRessalva.PUBLICO

    def test_so_de_meninas_nao_serve(self):
        adolescentes = replace(CELULA, so_para=Sexo.FEMININO, publicos=frozenset({Publico.ADOLESCENTE}))
        assert avaliar(MULHER, adolescentes).eliminada_por
