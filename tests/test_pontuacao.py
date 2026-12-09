"""Pontos: a ordem das células que servem. Dados inventados."""

from dataclasses import replace
from datetime import date, datetime, time, timedelta

import pytest

from join_celulas.localizacao import Coordenada, Local, Precisao
from join_celulas.modelo import Acompanhamento, Celula, Convidado, Dia, Pessoa, Publico, Sexo
from join_celulas.pontuacao import Pesos, sugerir

# Um grau de latitude tem cerca de 111,2 km: 0,009 grau é cerca de 1 km.
KM = 0.008993


def local(km_ao_norte: float, precisao=Precisao.CEP) -> Local:
    return Local(Coordenada(-23.0 + km_ao_norte * KM, -43.4), precisao)


CASA = local(0)

CONVIDADO = Convidado(
    nome="Bruno Teste",
    telefone="+5521900000002",
    sexo=Sexo.MASCULINO,
    endereco="Rua Fictícia, 10",
    bairro="Recreio dos Bandeirantes",
    cidade="Rio de Janeiro",
    publico=Publico.JOVEM_CASADO,
    culto="Culto Domingo 11:00h",
    dias=frozenset({Dia.TERCA}),
)


def celula(codigo: str, **trocas) -> Celula:
    base = Celula(
        codigo=codigo,
        nome=f"Célula {codigo}",
        campus="Sede",
        dia=Dia.TERCA,
        horario=time(20),
        endereco="Rua Fictícia, 50",
        bairro="Recreio dos Bandeirantes",
        cidade="Rio de Janeiro",
        publicos=frozenset({Publico.JOVEM_CASADO}),
        lider=Pessoa(f"Líder {codigo}", "+5521900001001"),
    )
    return replace(base, **trocas)


def codigos(resultado):
    return [s.celula.codigo for s in resultado.sugestoes]


class TestOrdem:
    def test_mais_perto_primeiro(self):
        celulas = [celula("LONGE"), celula("PERTO")]
        locais = {"LONGE": local(5), "PERTO": local(1)}
        resultado = sugerir(CONVIDADO, celulas, CASA, locais)
        assert codigos(resultado) == ["PERTO", "LONGE"]
        assert resultado.sugestoes[0].distancia_km == pytest.approx(1, abs=0.01)

    def test_ressalva_de_publico_vale_4_km(self):
        # Adultos casados a 1 km (1 + 4 = 5) perde para jovens casados a 4,5 km.
        celulas = [
            celula("VIZINHA", publicos=frozenset({Publico.ADULTO_CASADO})),
            celula("EXATA"),
        ]
        locais = {"VIZINHA": local(1), "EXATA": local(4.5)}
        resultado = sugerir(CONVIDADO, celulas, CASA, locais)
        assert codigos(resultado) == ["EXATA", "VIZINHA"]
        assert resultado.sugestoes[1].custo_km == pytest.approx(5, abs=0.01)

    def test_com_ressalva_perto_pode_ganhar_de_apta_longe(self):
        # Quinta a 1 km (1 + 3 = 4) ganha de terça a 6 km: é o que a medida permite.
        celulas = [celula("QUINTA", dia=Dia.QUINTA), celula("TERCA")]
        locais = {"QUINTA": local(1), "TERCA": local(6)}
        assert codigos(sugerir(CONVIDADO, celulas, CASA, locais)) == ["QUINTA", "TERCA"]

    def test_lider_com_menos_convidados_desempata(self):
        celulas = [celula("CHEIO"), celula("LIVRE")]
        locais = {"CHEIO": local(1), "LIVRE": local(1.5)}
        resultado = sugerir(CONVIDADO, celulas, CASA, locais, convidados_recentes={"CHEIO": 4})
        # 1 + 4 x 0,5 = 3 contra 1,5.
        assert codigos(resultado) == ["LIVRE", "CHEIO"]

    def test_empate_decidido_pelo_codigo(self):
        celulas = [celula("B"), celula("A")]
        locais = {"A": local(2), "B": local(2)}
        assert codigos(sugerir(CONVIDADO, celulas, CASA, locais)) == ["A", "B"]

    def test_no_maximo_tres(self):
        celulas = [celula(f"C{i}") for i in range(6)]
        locais = {f"C{i}": local(i) for i in range(6)}
        assert codigos(sugerir(CONVIDADO, celulas, CASA, locais)) == ["C0", "C1", "C2"]

    def test_pesos_ajustaveis(self):
        celulas = [celula("QUINTA", dia=Dia.QUINTA), celula("TERCA")]
        locais = {"QUINTA": local(1), "TERCA": local(6)}
        pesos = Pesos(ressalva_de_dia_km=10)
        assert codigos(sugerir(CONVIDADO, celulas, CASA, locais, pesos=pesos)) == ["TERCA", "QUINTA"]


class TestOutraCidade:
    def test_vale_10_km_a_mais(self):
        # Botafogo e Icaraí: perto no mapa, com a baía no meio.
        celulas = [celula("ICARAI", cidade="Niterói"), celula("BARRA")]
        locais = {"ICARAI": local(9.8), "BARRA": local(12)}
        resultado = sugerir(CONVIDADO, celulas, CASA, locais)
        assert codigos(resultado) == ["BARRA", "ICARAI"]
        assert resultado.sugestoes[1].motivo.endswith("atenção: fica em Niterói, outra cidade")

    def test_apelido_da_cidade_nao_conta_como_outra(self):
        convidado = replace(CONVIDADO, cidade="Rio - RJ")
        resultado = sugerir(convidado, [celula("A")], CASA, {"A": local(1)})
        assert not resultado.sugestoes[0].ressalvas


class TestSemLocalizacao:
    def test_conta_como_8_km(self):
        celulas = [celula("SEM"), celula("LONGE")]
        locais = {"SEM": None, "LONGE": local(9)}
        resultado = sugerir(CONVIDADO, celulas, CASA, locais)
        assert codigos(resultado) == ["SEM", "LONGE"]
        assert resultado.sugestoes[0].distancia_km is None
        assert "distância desconhecida" in resultado.sugestoes[0].motivo

    def test_convidado_sem_localizacao_vai_para_a_fila_manual(self):
        # Sem saber onde a pessoa está, a ordem seria sorteio (PLANO, Riscos).
        resultado = sugerir(CONVIDADO, [celula("A"), celula("B")], None, {"A": local(1), "B": local(2)})
        assert resultado.fila_manual
        assert resultado.por_que_fila_manual.startswith("endereço não localizado")
        # O Join ainda escolhe entre as que passam nos filtros.
        assert [s.celula.codigo for s in resultado.fora_do_limite] == ["A", "B"]


class TestLongeDemais:
    def test_acima_de_15_km_nao_e_sugerida(self):
        celulas = [celula("NITEROI"), celula("PERTO")]
        locais = {"NITEROI": local(20), "PERTO": local(2)}
        resultado = sugerir(CONVIDADO, celulas, CASA, locais)
        assert codigos(resultado) == ["PERTO"]
        assert [s.celula.codigo for s in resultado.fora_do_limite] == ["NITEROI"]

    def test_so_longe_vai_para_a_fila_manual_com_o_motivo(self):
        resultado = sugerir(CONVIDADO, [celula("NITEROI")], CASA, {"NITEROI": local(20)})
        assert resultado.fila_manual
        assert resultado.por_que_fila_manual.startswith("a melhor opção passa do limite: NITEROI (20,0 km")

    def test_perto_mas_com_porens_demais_tambem_fica_de_fora(self):
        # Outra cidade (10) + público vizinho (4) + dia (3) + 9 km = 26 > 20.
        ruim = celula(
            "RUIM", cidade="Niterói", dia=Dia.SEXTA, publicos=frozenset({Publico.ADULTO_CASADO})
        )
        resultado = sugerir(CONVIDADO, [ruim], CASA, {"RUIM": local(9)})
        assert resultado.fila_manual
        assert "fica em Niterói" in resultado.por_que_fila_manual

    def test_nenhuma_compativel(self):
        crianca = replace(CONVIDADO, publico=Publico.CRIANCA)
        resultado = sugerir(crianca, [celula("A")], CASA, {"A": local(1)})
        assert resultado.fila_manual
        assert "público" in resultado.por_que_fila_manual


class TestMotivo:
    def test_explica_a_sugestao(self):
        resultado = sugerir(CONVIDADO, [celula("A")], CASA, {"A": local(1.2)}, {"A": 2})
        assert resultado.sugestoes[0].motivo == (
            "1,2 km · terça 20:00 · jovens casados · líder com 2 convidados nos últimos 30 dias"
        )

    def test_aproximada_pelo_bairro(self):
        resultado = sugerir(CONVIDADO, [celula("A")], local(0, Precisao.BAIRRO), {"A": local(1.2)})
        assert resultado.sugestoes[0].motivo.startswith("~1,2 km")

    def test_mesmo_bairro_em_vez_de_zero_km(self):
        bairro = local(0, Precisao.BAIRRO)
        resultado = sugerir(CONVIDADO, [celula("A")], bairro, {"A": bairro})
        assert resultado.sugestoes[0].motivo.startswith("mesmo bairro ·")

    def test_ponto_exato_perto_mostra_a_distancia(self):
        # Com CEP ou rua, distância curta é real, não "mesmo bairro".
        resultado = sugerir(CONVIDADO, [celula("A")], CASA, {"A": local(0.3)})
        assert resultado.sugestoes[0].motivo.startswith("0,3 km")

    def test_ressalvas_aparecem_no_fim(self):
        resultado = sugerir(CONVIDADO, [celula("A", dia=Dia.QUINTA)], CASA, {"A": local(1)})
        motivo = resultado.sugestoes[0].motivo
        assert motivo.endswith("atenção: quinta não está entre os dias preferidos (terça)")
        assert "líder sem convidados" in motivo


class TestAcompanhamento:
    """O que o líder informa no mês pesa na ordem, sem excluir ninguém."""

    HOJE = date(2026, 12, 9)

    def mensal(self, codigo, membros, precisa_de=None, dias_atras=5):
        informado = datetime.combine(self.HOJE - timedelta(days=dias_atras), time(9))
        return Acompanhamento(codigo, informado.date().replace(day=1), membros, precisa_de, informado)

    def sugerir(self, convidado, celulas, locais, mensais):
        return sugerir(convidado, celulas, CASA, locais, acompanhamentos=mensais, hoje=self.HOJE)

    def test_celula_cheia_perde_prioridade(self):
        # 16 membros: 4 acima do ideal x 0,5 = 2 km. 1 + 2 = 3 perde para 2,5.
        celulas = [celula("CHEIA"), celula("LEVE")]
        locais = {"CHEIA": local(1), "LEVE": local(2.5)}
        mensais = {"CHEIA": self.mensal("CHEIA", 16), "LEVE": self.mensal("LEVE", 8)}
        resultado = self.sugerir(CONVIDADO, celulas, locais, mensais)
        assert codigos(resultado) == ["LEVE", "CHEIA"]
        assert resultado.sugestoes[1].custo_km == pytest.approx(3, abs=0.01)
        assert "16 membros ativos" in resultado.sugestoes[1].motivo

    def test_ate_o_tamanho_ideal_nao_pesa(self):
        resultado = self.sugerir(CONVIDADO, [celula("A")], {"A": local(1)}, {"A": self.mensal("A", 12)})
        assert resultado.sugestoes[0].custo_km == pytest.approx(1, abs=0.01)

    def test_sexo_pedido_e_vantagem_e_o_oposto_e_peso(self):
        # O convidado é homem. Pediu homens: 2 - 1 = 1. Neutra: 1,5. Pediu mulheres: 0,5 + 2 = 2,5.
        celulas = [celula("MULHERES"), celula("NEUTRA"), celula("HOMENS")]
        locais = {"MULHERES": local(0.5), "NEUTRA": local(1.5), "HOMENS": local(2)}
        mensais = {
            "MULHERES": self.mensal("MULHERES", 10, Sexo.FEMININO),
            "NEUTRA": self.mensal("NEUTRA", 10),
            "HOMENS": self.mensal("HOMENS", 10, Sexo.MASCULINO),
        }
        resultado = self.sugerir(CONVIDADO, celulas, locais, mensais)
        assert codigos(resultado) == ["HOMENS", "NEUTRA", "MULHERES"]
        assert "pediu mais homens" in resultado.sugestoes[0].motivo
        assert "pediu mais mulheres" in resultado.sugestoes[2].motivo

    def test_pedido_de_sexo_nao_exclui_ninguem(self):
        mensais = {"A": self.mensal("A", 10, Sexo.FEMININO)}
        resultado = self.sugerir(CONVIDADO, [celula("A")], {"A": local(1)}, mensais)
        assert codigos(resultado) == ["A"]

    def test_atualizacao_velha_nao_pesa_e_vira_aviso(self):
        mensais = {"A": self.mensal("A", 20, Sexo.FEMININO, dias_atras=60)}
        [sugestao] = self.sugerir(CONVIDADO, [celula("A")], {"A": local(1)}, mensais).sugestoes
        assert sugestao.custo_km == pytest.approx(1, abs=0.01)
        assert sugestao.acompanhamento is None
        assert sugestao.motivo.endswith("aviso: última atualização do líder em 10/10/2026")
        assert "membros ativos ·" not in sugestao.motivo

    def test_45_dias_ainda_vale(self):
        mensais = {"A": self.mensal("A", 14, dias_atras=45)}
        [sugestao] = self.sugerir(CONVIDADO, [celula("A")], {"A": local(1)}, mensais).sugestoes
        assert sugestao.custo_km == pytest.approx(2, abs=0.01)
        assert sugestao.aviso is None

    def test_celula_que_nao_informou_recebe_aviso(self):
        [sugestao] = self.sugerir(CONVIDADO, [celula("A")], {"A": local(1)}, {}).sugestoes
        assert sugestao.aviso == "líder ainda não informou os membros ativos"

    def test_desligado_nao_gera_aviso(self):
        [sugestao] = sugerir(CONVIDADO, [celula("A")], CASA, {"A": local(1)}).sugestoes
        assert sugestao.aviso is None
