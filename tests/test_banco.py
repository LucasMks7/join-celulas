"""Banco SQLite: hierarquia, acompanhamento mensal, convidados e direcionamentos."""

import sqlite3
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from join_celulas import banco as modulo
from join_celulas.banco import MIGRACOES, Banco, Situacao, TransicaoInvalida
from join_celulas.localizacao import Coordenada, Local, Precisao
from join_celulas.modelo import Acompanhamento, Celula, Convidado, Dia, Pessoa, Publico, Sexo
from join_celulas.planilha import ler_celulas
from join_celulas.pontuacao import sugerir

EXEMPLOS = Path(__file__).parent.parent / "exemplos"

LIDER = Pessoa("Marcos Líder", "+5521900001001", "marcos@exemplo.com")
SUPERVISORA = Pessoa("Paula Supervisora", "+5521900002001")
AUXILIAR = Pessoa("Rui Auxiliar", "+5521900003001")
LOCAL = Local(Coordenada(-23.01, -43.45), Precisao.BAIRRO)

CELULA = Celula(
    codigo="C01",
    nome="Casais do Recreio",
    campus="Sede",
    dia=Dia.TERCA,
    horario=time(20, 30),
    endereco="Rua Fictícia, 50",
    bairro="Recreio dos Bandeirantes",
    cidade="Rio de Janeiro",
    publicos=frozenset({Publico.JOVEM_CASADO, Publico.ADULTO_CASADO}),
    lider=LIDER,
    supervisor=SUPERVISORA,
    vagas=5,
    rede="Rede Azul",
    auxiliares=(AUXILIAR,),
)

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
    cadastrado_em=datetime(2026, 12, 7, 11, 52),
)


class Relogio:
    def __init__(self, inicio=datetime(2026, 12, 9, 10, 0)):
        self.agora = inicio

    def __call__(self):
        return self.agora


@pytest.fixture
def relogio():
    return Relogio()


@pytest.fixture
def banco(relogio):
    with Banco(":memory:", agora=relogio) as b:
        yield b


class TestMigracoes:
    def test_banco_novo_fica_na_ultima_versao(self, banco):
        assert banco.versao == len(MIGRACOES)

    def test_abrir_de_novo_nao_reaplica(self, tmp_path):
        arquivo = tmp_path / "join.db"
        with Banco(arquivo) as b:
            b.salvar_rede("Rede Azul")
        with Banco(arquivo) as b:
            assert b.redes() == ["Rede Azul"]

    def test_migracao_2_leva_os_supervisores_das_celulas_para_a_rede(self, tmp_path):
        arquivo = tmp_path / "join.db"
        with Banco(arquivo) as b:
            b.salvar_celula(CELULA, LOCAL)
        # Volta o arquivo para a versão 1: a supervisora só anotada na célula.
        con = sqlite3.connect(arquivo)
        con.executescript("DROP TABLE supervisores_da_rede; PRAGMA user_version = 1;")
        con.close()
        with Banco(arquivo) as b:
            assert b.versao == 2
            [(_, pessoa, redes, _)] = b.supervisores()
            assert pessoa.nome == SUPERVISORA.nome and redes == ("Rede Azul",)

    def test_migracao_com_erro_nao_deixa_nada_pela_metade(self, tmp_path, monkeypatch):
        arquivo = tmp_path / "join.db"
        Banco(arquivo).fechar()
        quebrada = "CREATE TABLE nova (id INTEGER); INSERT INTO tabela_que_nao_existe VALUES (1)"
        monkeypatch.setattr(modulo, "MIGRACOES", [*MIGRACOES, quebrada])
        with pytest.raises(sqlite3.Error):
            Banco(arquivo)
        con = sqlite3.connect(arquivo)
        assert con.execute("PRAGMA user_version").fetchone()[0] == len(MIGRACOES)
        tabelas = {t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert "nova" not in tabelas
        con.close()


class TestHierarquia:
    def test_celula_vai_e_volta_igual(self, banco):
        banco.salvar_celula(CELULA, LOCAL)
        assert banco.celulas() == [CELULA]
        assert banco.locais_das_celulas() == {"C01": LOCAL}

    def test_rede_com_grafias_diferentes_e_a_mesma(self, banco):
        assert banco.salvar_rede("Rede Azul") == banco.salvar_rede("  rede   AZUL ")
        assert banco.redes() == ["Rede Azul"]

    def test_pessoa_e_identificada_pelo_telefone(self, banco):
        banco.salvar_celula(CELULA)
        # O mesmo líder, com o nome escrito diferente e sem e-mail, em outra célula.
        banco.salvar_celula(replace(CELULA, codigo="C02", lider=Pessoa("Marcos", LIDER.telefone)))
        assert banco.pessoa(LIDER.telefone) == Pessoa("Marcos", LIDER.telefone, LIDER.email)

    def test_atualizar_celula_troca_os_auxiliares(self, banco):
        banco.salvar_celula(CELULA)
        outro = Pessoa("Sara Auxiliar", "+5521900003002")
        banco.salvar_celula(replace(CELULA, auxiliares=(outro,), ativa=False))
        [celula] = banco.celulas()
        assert celula.auxiliares == (outro,)
        assert not celula.ativa
        assert banco.celulas(so_ativas=True) == []

    def test_sem_rede_nem_supervisor(self, banco):
        sozinha = replace(CELULA, rede=None, supervisor=None, auxiliares=())
        banco.salvar_celula(sozinha)
        assert banco.celulas() == [sozinha]
        assert banco.locais_das_celulas() == {"C01": None}

    def test_importa_os_exemplos(self, banco):
        celulas = ler_celulas(EXEMPLOS / "celulas.csv").itens
        assert banco.importar_celulas(celulas) == 8
        assert banco.celulas() == sorted(celulas, key=lambda c: c.codigo)
        assert banco.redes() == ["Rede Azul", "Rede Branca", "Rede Laranja"]


class TestAcompanhamento:
    def test_um_por_mes_e_o_mais_recente_vale(self, banco, relogio):
        banco.salvar_celula(CELULA)
        banco.registrar_acompanhamento(Acompanhamento("C01", date(2026, 11, 1), 10))
        banco.registrar_acompanhamento(
            Acompanhamento("C01", date(2026, 12, 1), 14, precisa_de=Sexo.MASCULINO)
        )
        atual = banco.ultimos_acompanhamentos()["C01"]
        assert (atual.mes, atual.membros_ativos, atual.precisa_de) == (date(2026, 12, 1), 14, Sexo.MASCULINO)
        assert atual.informado_em == relogio.agora

    def test_informar_de_novo_no_mes_corrige(self, banco):
        banco.salvar_celula(CELULA)
        banco.registrar_acompanhamento(Acompanhamento("C01", date(2026, 12, 1), 14))
        banco.registrar_acompanhamento(Acompanhamento("C01", date(2026, 12, 15), 12))
        assert banco.ultimos_acompanhamentos()["C01"].membros_ativos == 12

    def test_celula_inexistente_e_recusada(self, banco):
        with pytest.raises(sqlite3.IntegrityError):
            banco.registrar_acompanhamento(Acompanhamento("NAO", date(2026, 12, 1), 3))

    def test_membros_negativos_sao_recusados(self, banco):
        banco.salvar_celula(CELULA)
        with pytest.raises(sqlite3.IntegrityError):
            banco.registrar_acompanhamento(Acompanhamento("C01", date(2026, 12, 1), -1))


class TestConvidados:
    def test_vai_e_volta_igual(self, banco):
        convidado_id, novo = banco.salvar_convidado(CONVIDADA, LOCAL)
        assert novo
        assert banco.convidado(convidado_id) == (CONVIDADA, LOCAL)

    def test_mesmo_telefone_em_30_dias_e_a_mesma_visita(self, banco):
        primeiro, _ = banco.salvar_convidado(CONVIDADA)
        de_novo = replace(CONVIDADA, nome="Ana B. Exemplo", cadastrado_em=CONVIDADA.cadastrado_em + timedelta(days=7))
        assert banco.salvar_convidado(de_novo) == (primeiro, False)

    def test_voltou_dois_meses_depois_e_nova_visita(self, banco):
        primeiro, _ = banco.salvar_convidado(CONVIDADA)
        depois = replace(CONVIDADA, cadastrado_em=CONVIDADA.cadastrado_em + timedelta(days=60))
        segundo, novo = banco.salvar_convidado(depois)
        assert novo and segundo != primeiro

    def test_sem_data_usa_a_hora_do_cadastro(self, banco, relogio):
        convidado_id, _ = banco.salvar_convidado(replace(CONVIDADA, cadastrado_em=None))
        convidado, _ = banco.convidado(convidado_id)
        assert convidado.cadastrado_em == relogio.agora


class TestDirecionamentos:
    @pytest.fixture
    def preparado(self, banco):
        banco.salvar_celula(CELULA, LOCAL)
        convidado_id, _ = banco.salvar_convidado(CONVIDADA, LOCAL)
        return banco, convidado_id

    def test_sugestoes_guardadas_em_ordem(self, preparado):
        banco, convidado_id = preparado
        resultado = sugerir(CONVIDADA, banco.celulas(), LOCAL, banco.locais_das_celulas())
        banco.guardar_sugestoes(convidado_id, resultado)
        [(celula, custo, motivo)] = banco.sugestoes(convidado_id)
        assert celula == "C01" and custo == 0
        assert motivo.startswith("mesmo bairro")

    def test_vai_para_a_fila_do_supervisor_da_celula(self, preparado):
        banco, convidado_id = preparado
        direcionamento_id = banco.direcionar(convidado_id, "C01")
        [na_fila] = banco.fila_do_supervisor(SUPERVISORA.telefone)
        assert na_fila.id == direcionamento_id
        assert na_fila.situacao is Situacao.AGUARDANDO_SUPERVISOR
        assert banco.fila_do_supervisor(LIDER.telefone) == []

    def test_caminho_completo(self, preparado, relogio):
        banco, convidado_id = preparado
        d = banco.direcionar(convidado_id, "C01")
        relogio.agora += timedelta(hours=2)
        banco.mudar_situacao(d, Situacao.APROVADO, por=SUPERVISORA)
        banco.mudar_situacao(d, Situacao.LIDER_AVISADO)
        banco.mudar_situacao(d, Situacao.CONTATO_FEITO, por=AUXILIAR, observacao="ligou na quarta")
        final = banco.direcionamento(d)
        assert final.situacao is Situacao.CONTATO_FEITO
        assert final.atualizado_em == relogio.agora
        assert final.observacao == "ligou na quarta"
        assert banco.fila_do_supervisor(SUPERVISORA.telefone) == []

    @pytest.mark.parametrize(("caminho", "proibida"), [
        ([], Situacao.CONTATO_FEITO),  # Pular a aprovação.
        ([Situacao.RECUSADO], Situacao.APROVADO),  # Reabrir uma recusa.
        ([Situacao.APROVADO], Situacao.AGUARDANDO_SUPERVISOR),  # Voltar atrás.
    ])
    def test_transicao_proibida(self, preparado, caminho, proibida):
        banco, convidado_id = preparado
        d = banco.direcionar(convidado_id, "C01")
        for situacao in caminho:
            banco.mudar_situacao(d, situacao)
        with pytest.raises(TransicaoInvalida):
            banco.mudar_situacao(d, proibida)

    def test_carga_conta_aceitos_e_quem_espera_dos_ultimos_30_dias(self, preparado, relogio):
        banco, _ = preparado
        ids = [banco.salvar_convidado(replace(CONVIDADA, telefone=f"+55219000001{i:02}"))[0] for i in range(4)]
        aprovado, recusado, esperando, antigo = (banco.direcionar(i, "C01") for i in ids)
        banco.mudar_situacao(aprovado, Situacao.APROVADO)
        banco.mudar_situacao(recusado, Situacao.RECUSADO)
        banco.mudar_situacao(antigo, Situacao.APROVADO)
        banco._con.execute("UPDATE direcionamentos SET criado_em = '2026-10-01T10:00:00' WHERE id = ?", (antigo,))
        # Aprovado e esperando contam; recusado libera; antigo já passou.
        assert banco.convidados_recentes() == {"C01": 2}


class TestTelaDoLider:
    @pytest.fixture
    def preparado(self, banco):
        banco.salvar_celula(CELULA, LOCAL)
        convidado_id, _ = banco.salvar_convidado(CONVIDADA, LOCAL)
        return banco, convidado_id

    def test_lider_e_auxiliar_aparecem_com_a_celula(self, preparado):
        banco, _ = preparado
        nomes = {p.nome: celulas for _, p, celulas in banco.lideres()}
        assert nomes == {"Marcos Líder": ("C01",), "Rui Auxiliar": ("C01",)}

    def test_celulas_da_pessoa_dizem_quem_e_o_lider(self, preparado):
        banco, _ = preparado
        [(celula, e_lider)] = banco.celulas_da_pessoa(LIDER.telefone)
        assert celula.codigo == "C01" and e_lider
        [(_, e_lider)] = banco.celulas_da_pessoa(AUXILIAR.telefone)
        assert not e_lider
        assert banco.celulas_da_pessoa(SUPERVISORA.telefone) == []

    def test_convidados_da_celula_so_os_aceitos(self, preparado):
        banco, convidado_id = preparado
        d = banco.direcionar(convidado_id, "C01")
        assert banco.convidados_da_celula("C01") == []  # Ainda espera o supervisor.
        banco.mudar_situacao(d, Situacao.APROVADO, por=SUPERVISORA)
        [aceito] = banco.convidados_da_celula("C01")
        assert aceito.id == d

    def test_convidados_da_celula_esquece_depois_de_30_dias(self, preparado, relogio):
        banco, convidado_id = preparado
        d = banco.direcionar(convidado_id, "C01")
        banco.mudar_situacao(d, Situacao.APROVADO, por=SUPERVISORA)
        relogio.agora += timedelta(days=31)
        assert banco.convidados_da_celula("C01") == []
