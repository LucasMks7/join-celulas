"""A tela do supervisor, pelo caminho que o navegador faz."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from join_celulas.banco import Banco, Situacao
from join_celulas.fluxo import carregar
from join_celulas.localizacao import Coordenada, Local, Precisao
from join_celulas.planilha import ler_acompanhamentos, ler_celulas, ler_convidados
from join_celulas.web import criar_app

EXEMPLOS = Path(__file__).parent.parent / "exemplos"


class LocalizadorFalso:
    def localizar(self, *, cidade, bairro, endereco="", cep=None):
        return Local(Coordenada(-23.0 + (len(bairro) % 7) / 111.2, -43.4), Precisao.BAIRRO)


@pytest.fixture
def caminho(tmp_path):
    caminho = tmp_path / "teste.db"
    with Banco(caminho) as banco:
        carregar(
            banco,
            ler_convidados(EXEMPLOS / "convidados.csv").itens,
            ler_celulas(EXEMPLOS / "celulas.csv").itens,
            LocalizadorFalso(),
            ler_acompanhamentos(EXEMPLOS / "acompanhamentos.csv").itens,
        )
    return caminho


@pytest.fixture
def cliente(caminho):
    return TestClient(criar_app(caminho))


def primeiro_da_fila(caminho, nome):
    with Banco(caminho) as banco:
        pid, supervisor, _, _ = next(s for s in banco.supervisores() if s[1].nome == nome)
        return pid, banco.fila_do_supervisor(supervisor.telefone)[0]


def situacao(caminho, direcionamento_id):
    with Banco(caminho) as banco:
        return banco.direcionamento(direcionamento_id)


class TestPaginas:
    def test_inicio_lista_os_supervisores(self, cliente):
        pagina = cliente.get("/").text
        assert "Paula Supervisora" in pagina and "Roberto Supervisor" in pagina
        assert "ainda sem login" in pagina

    def test_fila_mostra_o_convidado_sem_o_telefone(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        pagina = cliente.get(f"/supervisor/{pid}").text
        assert f"Aprovar {d.celula}" in pagina
        assert "1ª sugestão de" in pagina
        assert "90000-0" not in pagina and "+55219000000" not in pagina

    def test_supervisor_inexistente(self, cliente):
        assert cliente.get("/supervisor/9999").status_code == 404


class TestDecisoes:
    def test_aprovar(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        resposta = cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": pid}, follow_redirects=False)
        assert resposta.status_code == 303
        assert situacao(caminho, d.id).situacao is Situacao.APROVADO
        assert "O líder será avisado" in cliente.get(resposta.headers["location"]).text

    def test_aprovar_duas_vezes_nao_quebra(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": pid})
        pagina = cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": pid}).text
        assert "Alguém já decidiu" in pagina

    def test_outro_supervisor_nao_aprova(self, cliente, caminho):
        # Um convidado da Rede Azul, que só a Paula supervisiona.
        with Banco(caminho) as banco:
            paula = next(p for _, p, _, _ in banco.supervisores() if p.nome == "Paula Supervisora")
            d = next(x for x in banco.fila_do_supervisor(paula.telefone) if banco.celula(x.celula).rede == "Rede Azul")
        roberto, _ = primeiro_da_fila(caminho, "Roberto Supervisor")
        pagina = cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": roberto}).text
        assert "não está numa rede que você supervisiona" in pagina
        assert situacao(caminho, d.id).situacao is Situacao.AGUARDANDO_SUPERVISOR

    def test_recusar_sem_motivo(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        pagina = cliente.post(f"/direcionamentos/{d.id}/recusar", data={"por": pid, "motivo": " "}).text
        assert "Diga o motivo" in pagina
        assert situacao(caminho, d.id).situacao is Situacao.AGUARDANDO_SUPERVISOR

    def test_recusar_com_motivo(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        pagina = cliente.post(
            f"/direcionamentos/{d.id}/recusar", data={"por": pid, "motivo": "célula em pausa até janeiro"}
        ).text
        assert "Recusado." in pagina
        assert situacao(caminho, d.id).observacao == "célula em pausa até janeiro"

    def test_texto_do_convidado_e_escapado(self, cliente, caminho):
        # O nome vem de um formulário público: não pode virar código na página.
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        with Banco(caminho) as banco, banco._con:
            banco._con.execute(
                "UPDATE convidados SET nome = ? WHERE id = ?", ("<script>alert(1)</script>", d.convidado_id)
            )
        pagina = cliente.get(f"/supervisor/{pid}").text
        assert "<script>alert(1)</script>" not in pagina
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in pagina
