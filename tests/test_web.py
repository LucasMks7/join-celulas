"""A tela do supervisor, pelo caminho que o navegador faz."""

from dataclasses import replace as dataclass_replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from join_celulas import fluxo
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
    return TestClient(criar_app(caminho, novo_localizador=LocalizadorFalso))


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


class TestVisaoGeral:
    def test_mostra_o_caminho_os_setores_e_cada_convidado(self, cliente, caminho):
        pagina = cliente.get("/visao").text
        assert "Como funciona" in pagina and "supervisores do setor" in pagina
        assert "Supervisores: Paula Supervisora" in pagina
        with Banco(caminho) as banco:
            nomes = [c.nome for _, c in banco.convidados()]
            no_join = len(banco.fila_do_join())
        assert nomes and all(n in pagina for n in nomes)
        assert f"<b>{no_join}</b><span>na fila do Join" in pagina

    def test_nao_mostra_telefones(self, cliente):
        pagina = cliente.get("/visao").text
        assert "+5521" not in pagina and "90000-" not in pagina

    def test_diz_por_que_a_celula_foi_sugerida(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": pid})
        pagina = cliente.get("/visao").text
        assert f"com o líder · {d.celula}" in pagina
        assert "ª sugestão de" in pagina

    def test_banco_vazio(self, tmp_path):
        pagina = TestClient(criar_app(tmp_path / "vazio.db")).get("/visao").text
        assert "Nenhuma célula cadastrada" in pagina and "Nenhum convidado ainda" in pagina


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
        # Um convidado do setor Rede Azul, que só a Paula supervisiona.
        with Banco(caminho) as banco:
            paula = next(p for _, p, _, _ in banco.supervisores() if p.nome == "Paula Supervisora")
            d = next(x for x in banco.fila_do_supervisor(paula.telefone) if banco.celula(x.celula).setor == "Rede Azul")
        roberto, _ = primeiro_da_fila(caminho, "Roberto Supervisor")
        pagina = cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": roberto}).text
        assert "não está num setor que você supervisiona" in pagina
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


def lider_da_celula(caminho, codigo):
    with Banco(caminho) as banco:
        lider = banco.celula(codigo).lider
        return next(pid for pid, p, _ in banco.lideres() if p.telefone == lider.telefone)


class TestTelaDoLider:
    def test_inicio_lista_os_lideres(self, cliente):
        pagina = cliente.get("/").text
        assert "Líderes" in pagina and "auxiliar" not in pagina and "Marcos Líder" in pagina

    def test_convidado_aprovado_aparece_com_telefone(self, cliente, caminho):
        pid, d = primeiro_da_fila(caminho, "Paula Supervisora")
        lider = lider_da_celula(caminho, d.celula)
        with Banco(caminho) as banco:
            convidado, _ = banco.convidado(d.convidado_id)
        assert convidado.nome not in cliente.get(f"/lider/{lider}").text  # Antes da aprovação.

        cliente.post(f"/direcionamentos/{d.id}/aprovar", data={"por": pid})
        pagina = cliente.get(f"/lider/{lider}").text
        assert convidado.nome in pagina
        assert f'href="tel:{convidado.telefone}"' in pagina
        assert "aprovado há menos de 1 hora" in pagina

    def test_informar_acompanhamento(self, cliente, caminho):
        lider = lider_da_celula(caminho, "C01")
        pagina = cliente.get(f"/lider/{lider}").text
        assert "Acompanhamento de" in pagina
        pagina = cliente.post(
            "/celulas/C01/acompanhamento", data={"por": lider, "membros": "14", "precisa_de": "feminino"}
        ).text
        assert "Acompanhamento da C01 salvo" in pagina
        assert 'value="14"' in pagina and 'value="feminino" checked' in pagina
        with Banco(caminho) as banco:
            mensal = banco.ultimos_acompanhamentos()["C01"]
        assert (mensal.membros_ativos, mensal.precisa_de.value) == (14, "feminino")

    @pytest.mark.parametrize("membros", ["", "doze", "-3", "999"])
    def test_membros_invalidos(self, cliente, caminho, membros):
        lider = lider_da_celula(caminho, "C01")
        pagina = cliente.post("/celulas/C01/acompanhamento", data={"por": lider, "membros": membros}).text
        assert "Informe quantos membros ativos" in pagina

    def test_outro_lider_nao_informa(self, cliente, caminho):
        outro = lider_da_celula(caminho, "C02")
        pagina = cliente.post("/celulas/C01/acompanhamento", data={"por": outro, "membros": "10"}).text
        assert "Só o líder da célula" in pagina

    def test_supervisor_que_nao_lidera_nao_tem_tela(self, cliente, caminho):
        pid, _ = primeiro_da_fila(caminho, "Paula Supervisora")
        assert cliente.get(f"/lider/{pid}").status_code == 404


CABECALHO = (
    "Data;Nome Completo;E-MAIL;TELEFONE COM (DDD);Sexo;Qual seu endereço? (Rua, número e complemento);"
    "Bairro;Cidade;CEP (Exemplo.: XXXXX-XXX);Faixa Etária;Informe o Culto;"
    "Preferência em algum dia da Semana? (escreva mais de 1 opção)"
)


def enviar(cliente, texto, codificacao="utf-8"):
    arquivo = {"planilha": ("respostas.csv", texto.encode(codificacao), "text/csv")}
    return cliente.post("/join/importar", files=arquivo)


def na_fila_do_join(caminho):
    """Um convidado salvo sem sugestão: o caso "sem sugestão" da fila manual."""
    with Banco(caminho) as banco:
        modelo, local = banco.convidado(1)
        convidado_id, _ = banco.salvar_convidado(
            dataclass_replace(modelo, nome="Olga Sem Sugestão", telefone="+5521900000088"), local
        )
    return convidado_id


class TestTelaDoJoin:
    def test_inicio_leva_ao_join(self, cliente):
        assert 'href="/join"' in cliente.get("/").text

    def test_fila_manual_mostra_quem_nao_teve_celula(self, cliente, caminho):
        na_fila_do_join(caminho)
        pagina = cliente.get("/join").text
        # O localizador falso põe todos perto: há opção, e o motivo diz qual.
        assert "Olga Sem Sugestão" in pagina and "a mais perto passa do limite" in pagina
        assert "Enviar planilha" in pagina

    def test_planilha_do_formulario_como_veio(self, cliente, caminho):
        # Exportada pelo Excel: cp1252 e ponto e vírgula, com uma linha ruim.
        texto = "\n".join([
            CABECALHO,
            "09/12/2026 19:40;Nina Nova;;(21) 90000-0099;Feminino;Rua Fictícia, 1;Barra da Tijuca;Rio de Janeiro;;"
            "Jovens solteiros (18 à 25 anos);Culto Domingo 17:00h;quinta",
            "09/12/2026 19:41;Sem Telefone;;;Masculino;Rua Fictícia, 2;Taquara;Rio de Janeiro;;"
            "Adultos casados (+ 25 anos);Culto Domingo 17:00h;não tenho preferência",
        ])
        pagina = enviar(cliente, texto, "cp1252").text
        assert "Planilha recebida: 1 convidado novo" in pagina
        assert "1 linha ignorada" in pagina and "Linha 3" in pagina
        with Banco(caminho) as banco:
            assert any(banco.convidado(d.convidado_id)[0].nome == "Nina Nova"
                       for _, p, _, _ in banco.supervisores() for d in banco.fila_do_supervisor(p.telefone))

    def test_enviar_de_novo_nao_duplica(self, cliente):
        texto = (EXEMPLOS / "convidados.csv").read_text(encoding="utf-8")
        pagina = enviar(cliente, texto).text
        assert "Planilha recebida: 0 convidados novos" in pagina and "já estavam no sistema" in pagina

    def test_sem_arquivo(self, cliente):
        pagina = cliente.post("/join/importar", files={"planilha": ("vazio.csv", b"", "text/csv")}).text
        assert "Escolha a planilha exportada" in pagina

    def test_join_escolhe_a_celula(self, cliente, caminho):
        convidado_id = na_fila_do_join(caminho)
        with Banco(caminho) as banco:
            opcoes = fluxo.opcoes(banco, convidado_id)
        codigo = opcoes[0].celula.codigo
        pagina = cliente.post(f"/join/convidados/{convidado_id}/direcionar", data={"celula": codigo}).text
        assert f"Enviado para os supervisores do setor da {codigo}" in pagina
        with Banco(caminho) as banco:
            assert banco.fila_do_join() == []
            [d] = banco.direcionamentos_do_convidado(convidado_id)
            assert (d.celula, d.situacao) == (codigo, Situacao.AGUARDANDO_SUPERVISOR)

    def test_celula_que_nao_serve(self, cliente, caminho):
        convidado_id = na_fila_do_join(caminho)
        pagina = cliente.post(f"/join/convidados/{convidado_id}/direcionar", data={"celula": "NAOEXISTE"}).text
        assert "não serve para este convidado" in pagina
