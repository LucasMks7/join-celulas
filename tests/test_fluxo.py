"""O caminho do convidado: aprovar, trocar, recusar e a fila do Join."""

from dataclasses import replace
from datetime import datetime, time
from pathlib import Path

import pytest

from join_celulas.banco import Banco, Situacao
from join_celulas.fluxo import (
    MAXIMO_DE_MEMBROS,
    CelulaNaoPermitida,
    MembrosInvalidos,
    MotivoObrigatorio,
    SemPermissao,
    aprovar,
    carregar,
    direcionar_pelo_join,
    receber_convidados,
    encaminhar,
    informar_acompanhamento,
    opcoes,
    recusar,
    trocar,
)
from join_celulas.localizacao import Coordenada, Local, Precisao
from join_celulas.modelo import Celula, Convidado, Dia, Pessoa, Publico, Sexo
from join_celulas.planilha import ler_acompanhamentos, ler_celulas, ler_convidados
from join_celulas.pontuacao import sugerir

EXEMPLOS = Path(__file__).parent.parent / "exemplos"
KM = 1 / 111.2  # graus de latitude por km

PAULA = Pessoa("Paula Supervisora", "+5521900002001")
ROBERTO = Pessoa("Roberto Supervisor", "+5521900002002")


def local(km: float) -> Local:
    return Local(Coordenada(-23.0 + km * KM, -43.4), Precisao.CEP)


def celula(codigo: str, supervisor: Pessoa | None, **trocas) -> Celula:
    base = Celula(
        codigo=codigo,
        nome=f"Célula {codigo}",
        campus="Sede",
        dia=Dia.TERCA,
        horario=time(20),
        endereco="Rua Fictícia, 1",
        bairro="Recreio",
        cidade="Rio de Janeiro",
        publicos=frozenset({Publico.JOVEM_CASADO}),
        lider=Pessoa(f"Líder {codigo}", f"+55219000010{codigo[-1]}0"),
        supervisor=supervisor,
        rede="Rede Azul",
        setor="Rede Azul",
    )
    # Como na planilha sem a coluna setor: a rede inteira é um setor só.
    if "rede" in trocas and "setor" not in trocas:
        trocas["setor"] = trocas["rede"]
    return replace(base, **trocas)


CONVIDADA = Convidado(
    nome="Ana Exemplo",
    telefone="+5521900000001",
    sexo=Sexo.FEMININO,
    endereco="Rua Fictícia, 10",
    bairro="Recreio",
    cidade="Rio de Janeiro",
    publico=Publico.JOVEM_CASADO,
    culto="Culto Domingo 11:00h",
    dias=frozenset(),
    cadastrado_em=datetime(2026, 12, 7, 11, 52),
)

# Setor Rede Azul (Paula): A1 1 km, A2 3 km, ADULTOS (não serve: público diferente).
# Setor Rede Laranja (Roberto): B1 2 km. SEM: sem setor e sem supervisor, 4 km.
CELULAS = [
    (celula("A1", PAULA), 1),
    (celula("B1", ROBERTO, rede="Rede Laranja"), 2),
    (celula("A2", PAULA), 3),
    (celula("SEM", None, rede=None), 4),
    (celula("ADULTOS", PAULA, publicos=frozenset({Publico.ADULTO_SOLTEIRO})), 1),
]


@pytest.fixture
def banco():
    with Banco(":memory:") as b:
        yield b


def preparar(banco, celulas=CELULAS):
    for c, km in celulas:
        banco.salvar_celula(c, local(km))
    convidado_id, _ = banco.salvar_convidado(CONVIDADA, local(0))
    resultado = sugerir(CONVIDADA, banco.celulas(so_ativas=True), local(0), banco.locais_das_celulas())
    banco.guardar_sugestoes(convidado_id, resultado)
    return convidado_id, encaminhar(banco, convidado_id).direcionamento_id


class TestEncaminhar:
    def test_vai_para_a_melhor_sugestao(self, banco):
        _, d = preparar(banco)
        assert banco.direcionamento(d).celula == "A1"
        assert [x.id for x in banco.fila_do_supervisor(PAULA.telefone)] == [d]

    def test_pula_celula_desativada_depois_da_sugestao(self, banco):
        convidado_id, d = preparar(banco)
        banco.salvar_celula(celula("B1", ROBERTO, rede="Rede Laranja", ativa=False), local(2))
        recusar(banco, d, PAULA, "célula lotada")
        [d2] = banco.fila_do_supervisor(PAULA.telefone)
        assert d2.celula == "A2"


class TestAprovar:
    def test_um_clique(self, banco):
        _, d = preparar(banco)
        aprovar(banco, d, PAULA)
        assert banco.direcionamento(d).situacao is Situacao.APROVADO
        assert banco.fila_do_supervisor(PAULA.telefone) == []

    def test_qualquer_supervisor_do_setor(self, banco):
        # O setor ganha um segundo supervisor, sem célula anotada com ele.
        _, d = preparar(banco)
        banco.adicionar_supervisor_do_setor("Rede Azul", ROBERTO)
        assert [x.id for x in banco.fila_do_supervisor(ROBERTO.telefone)] == [d]
        aprovar(banco, d, ROBERTO)
        assert banco.direcionamento(d).situacao is Situacao.APROVADO
        assert banco.fila_do_supervisor(PAULA.telefone) == []

    def test_celula_sem_supervisor_anotado_vai_para_o_setor(self, banco):
        sem_anotacao = celula("A9", None)
        convidado_id, d = preparar(banco, [(celula("A1", PAULA, vagas=0), 1), (sem_anotacao, 2)])
        assert banco.direcionamento(d).celula == "A9"
        assert [x.id for x in banco.fila_do_supervisor(PAULA.telefone)] == [d]
        assert banco.fila_do_join() == []

    def test_so_quem_supervisiona(self, banco):
        _, d = preparar(banco)
        with pytest.raises(SemPermissao):
            aprovar(banco, d, ROBERTO)
        assert banco.direcionamento(d).situacao is Situacao.AGUARDANDO_SUPERVISOR


class TestRecusar:
    def test_motivo_obrigatorio(self, banco):
        _, d = preparar(banco)
        with pytest.raises(MotivoObrigatorio):
            recusar(banco, d, PAULA, "   ")
        assert banco.direcionamento(d).situacao is Situacao.AGUARDANDO_SUPERVISOR

    def test_proxima_sugestao_vai_para_o_supervisor_dela(self, banco):
        _, d = preparar(banco)
        seguinte = recusar(banco, d, PAULA, "célula lotada este mês")
        assert seguinte.celula == "B1"
        assert banco.direcionamento(d).situacao is Situacao.RECUSADO
        assert banco.direcionamento(d).observacao == "célula lotada este mês"
        assert [x.celula for x in banco.fila_do_supervisor(ROBERTO.telefone)] == ["B1"]
        assert banco.fila_do_supervisor(PAULA.telefone) == []

    def test_sem_mais_sugestoes_vai_para_o_join(self, banco):
        convidado_id, d = preparar(banco)
        # Sugestões: A1, B1, A2 (a SEM ficou de fora: só 3 por convidado).
        d = recusar(banco, d, PAULA, "lotada").direcionamento_id
        d = recusar(banco, d, ROBERTO, "longe").direcionamento_id
        fim = recusar(banco, d, PAULA, "líder viajando")
        assert fim.direcionamento_id is None
        assert banco.fila_do_join() == [(convidado_id, "3 sugestões recusadas, sem outra opção")]


class TestTrocar:
    def test_celula_do_mesmo_supervisor_ja_sai_aprovada(self, banco):
        _, d = preparar(banco)
        nova = trocar(banco, d, PAULA, "A2", "a A2 tem um casal da mesma idade")
        assert nova.aprovado
        assert banco.direcionamento(nova.direcionamento_id).situacao is Situacao.APROVADO
        assert banco.direcionamento(d).observacao == "trocada pela A2: a A2 tem um casal da mesma idade"

    def test_celula_de_outro_supervisor_vai_para_a_fila_dele(self, banco):
        _, d = preparar(banco)
        nova = trocar(banco, d, PAULA, "B1", "fica no caminho do trabalho dela")
        assert not nova.aprovado
        assert [x.id for x in banco.fila_do_supervisor(ROBERTO.telefone)] == [nova.direcionamento_id]

    def test_celula_que_nao_serve_e_recusada(self, banco):
        _, d = preparar(banco)
        with pytest.raises(CelulaNaoPermitida):
            trocar(banco, d, PAULA, "ADULTOS", "perto")
        assert banco.direcionamento(d).situacao is Situacao.AGUARDANDO_SUPERVISOR

    def test_opcoes_nao_repetem_a_que_ja_foi_tentada(self, banco):
        convidado_id, _ = preparar(banco)
        assert [s.celula.codigo for s in opcoes(banco, convidado_id)] == ["B1", "A2", "SEM"]


class TestFilaDoJoin:
    def test_celula_sem_supervisor(self, banco):
        convidado_id, _ = preparar(banco, [(celula("SEM", None), 1)])
        assert banco.fila_do_join() == [(convidado_id, "o setor da célula SEM não tem supervisor")]

    def test_sem_nenhuma_sugestao(self, banco):
        convidado_id, d = preparar(banco, [(celula("ADULTOS", PAULA, publicos=frozenset({Publico.ADULTO_SOLTEIRO})), 1)])
        assert d is None
        assert banco.fila_do_join() == [(convidado_id, "sem sugestão")]


class LocalizadorFalso:
    def localizar(self, *, cidade, bairro, endereco="", cep=None):
        return Local(Coordenada(-23.0 + (len(bairro) % 7) * KM, -43.4), Precisao.BAIRRO)


class TestCarregar:
    def test_exemplos(self, banco):
        carga = carregar(
            banco,
            ler_convidados(EXEMPLOS / "convidados.csv").itens,
            ler_celulas(EXEMPLOS / "celulas.csv").itens,
            LocalizadorFalso(),
            ler_acompanhamentos(EXEMPLOS / "acompanhamentos.csv").itens,
        )
        assert carga.convidados_novos == 10
        assert carga.para_supervisores + carga.para_o_join == 10
        nomes = [p.nome for _, p, _, _ in banco.supervisores()]
        assert nomes == ["Paula Supervisora", "Roberto Supervisor"]
        # No setor Rede Laranja os dois supervisores veem o mesmo convidado: conta uma vez.
        aguardando = {d.id for _, p, _, _ in banco.supervisores() for d in banco.fila_do_supervisor(p.telefone)}
        sem_supervisor = sum("não tem supervisor" in motivo for _, motivo in banco.fila_do_join())
        assert len(aguardando) + sem_supervisor == carga.para_supervisores
        # A planilha de exemplo não tem a coluna setor: cada rede é um setor.
        setores = {p.nome: st for _, p, st, _ in banco.supervisores()}
        assert setores["Paula Supervisora"] == ("Rede Azul", "Rede Laranja")
        assert setores["Roberto Supervisor"] == ("Rede Branca", "Rede Laranja")

    def test_carregar_de_novo_nao_duplica(self, banco):
        args = (
            ler_convidados(EXEMPLOS / "convidados.csv").itens,
            ler_celulas(EXEMPLOS / "celulas.csv").itens,
            LocalizadorFalso(),
        )
        carregar(banco, *args)
        segunda = carregar(banco, *args)
        assert segunda.convidados_novos == 0
        assert segunda.repetidos == 10


class TestAcompanhamento:
    def preparar(self, relogio):
        banco = Banco(":memory:", agora=relogio)
        banco.salvar_celula(celula("A1", PAULA), local(1))
        return banco

    def test_lider_informa_o_mes_corrente(self):
        with self.preparar(lambda: datetime(2026, 12, 9, 21, 0)) as banco:
            lider = banco.celula("A1").lider
            informar_acompanhamento(banco, "A1", lider, 11, Sexo.MASCULINO)
            mensal = banco.ultimos_acompanhamentos()["A1"]
            assert mensal.mes.isoformat() == "2026-12-01"
            assert (mensal.membros_ativos, mensal.precisa_de) == (11, Sexo.MASCULINO)

    def test_informar_de_novo_corrige(self):
        with self.preparar(lambda: datetime(2026, 12, 9, 21, 0)) as banco:
            lider = banco.celula("A1").lider
            informar_acompanhamento(banco, "A1", lider, 11, Sexo.MASCULINO)
            informar_acompanhamento(banco, "A1", lider, 12, None)
            mensal = banco.ultimos_acompanhamentos()["A1"]
            assert (mensal.membros_ativos, mensal.precisa_de) == (12, None)

    def test_so_o_lider_informa(self):
        with self.preparar(datetime.now) as banco:
            with pytest.raises(SemPermissao):
                informar_acompanhamento(banco, "A1", PAULA, 11, None)
            assert banco.ultimos_acompanhamentos() == {}

    @pytest.mark.parametrize("membros", [-1, MAXIMO_DE_MEMBROS + 1])
    def test_membros_fora_do_razoavel(self, membros):
        with self.preparar(datetime.now) as banco:
            with pytest.raises(MembrosInvalidos):
                informar_acompanhamento(banco, "A1", banco.celula("A1").lider, membros, None)


class TestJoinEscolhe:
    def test_tira_da_celula_sem_supervisor(self, banco):
        convidado_id, d = preparar(banco, [(celula("SEM", None, rede=None), 1), (celula("A1", PAULA), 2)])
        assert banco.direcionamento(d).celula == "SEM"
        assert [cid for cid, _ in banco.fila_do_join()] == [convidado_id]

        novo = direcionar_pelo_join(banco, convidado_id, "A1")
        assert banco.direcionamento(d).situacao is Situacao.RECUSADO
        assert banco.direcionamento(d).observacao == "o Join escolheu a A1"
        assert [x.id for x in banco.fila_do_supervisor(PAULA.telefone)] == [novo.direcionamento_id]
        assert banco.fila_do_join() == []

    def test_so_quem_esta_na_fila(self, banco):
        convidado_id, _ = preparar(banco)  # Foi direto para a Paula.
        with pytest.raises(CelulaNaoPermitida):
            direcionar_pelo_join(banco, convidado_id, "A2")


class LocalizadorNoZero:
    def localizar(self, *, cidade, bairro, endereco="", cep=None):
        return local(0)


class TestVagasEntrePlanilhas:
    """`vagas` vale para 30 dias: cada planilha nova vê o que já foi ocupado."""

    def preparar(self, banco):
        banco.salvar_celula(celula("A1", PAULA, vagas=1), local(1))
        banco.salvar_celula(celula("A2", PAULA), local(3))

    def test_quem_espera_o_supervisor_ocupa_a_vaga(self, banco):
        self.preparar(banco)
        receber_convidados(banco, [CONVIDADA], LocalizadorNoZero())
        receber_convidados(banco, [replace(CONVIDADA, nome="Bia", telefone="+5521900000002")], LocalizadorNoZero())
        assert [d.celula for d in banco.fila_do_supervisor(PAULA.telefone)] == ["A1", "A2"]

    def test_recusa_libera_a_vaga(self, banco):
        self.preparar(banco)
        receber_convidados(banco, [CONVIDADA], LocalizadorNoZero())
        [d] = banco.fila_do_supervisor(PAULA.telefone)
        recusar(banco, d.id, PAULA, "não combinou")
        receber_convidados(banco, [replace(CONVIDADA, nome="Bia", telefone="+5521900000002")], LocalizadorNoZero())
        assert "A1" in [x.celula for x in banco.fila_do_supervisor(PAULA.telefone)]

    def test_proxima_sugestao_pula_celula_que_lotou(self, banco):
        # A Ana tem A1 e A2 sugeridas; enquanto espera, a Bia ocupa a única vaga da A2.
        self.preparar(banco)
        banco.salvar_celula(celula("A2", PAULA, vagas=1), local(3))
        receber_convidados(banco, [CONVIDADA], LocalizadorNoZero())
        bia = replace(CONVIDADA, nome="Bia", telefone="+5521900000002")
        bia_id, _ = banco.salvar_convidado(bia, local(0))
        banco.direcionar(bia_id, "A2")
        [d_ana] = [d for d in banco.fila_do_supervisor(PAULA.telefone) if d.celula == "A1"]
        seguinte = recusar(banco, d_ana.id, PAULA, "célula em pausa")
        assert seguinte.direcionamento_id is None  # A2 lotou: fila do Join.


class TestSupervisorQueLidera:
    def test_mesma_pessoa_nos_dois_papeis(self, banco):
        # Paula supervisiona o setor e lidera a A1.
        banco.salvar_celula(celula("A1", PAULA, lider=PAULA), local(1))
        convidado_id, d = preparar(banco, [(celula("A1", PAULA, lider=PAULA), 1)])
        assert [x.id for x in banco.fila_do_supervisor(PAULA.telefone)] == [d]
        aprovar(banco, d, PAULA)
        assert [c.codigo for c in banco.celulas_da_pessoa(PAULA.telefone)] == ["A1"]
        assert [x.id for x in banco.convidados_da_celula("A1")] == [d]
