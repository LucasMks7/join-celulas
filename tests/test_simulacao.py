"""Simulação de um lote, relatório e comando sugerir. Sem rede; dados inventados."""

from dataclasses import replace
from datetime import date, datetime, time
from pathlib import Path

from join_celulas.cli import main, sugerir as sugerir_cli
from join_celulas.localizacao import Coordenada, Local, Precisao
from join_celulas.modelo import Celula, Convidado, Dia, Pessoa, Publico, Sexo
from join_celulas.relatorio import formatar_telefone, html, texto
from join_celulas.simulacao import simular

EXEMPLOS = Path(__file__).parent.parent / "exemplos"
KM = 0.008993


class LocalizadorFalso:
    """Cada bairro fica a uma distância conhecida, ao norte de um ponto fixo."""

    def __init__(self, km_por_bairro: dict[str, float] | None = None):
        self.km_por_bairro = km_por_bairro or {}
        self.pedidos = 0

    def localizar(self, *, cidade, bairro, endereco="", cep=None):
        self.pedidos += 1
        km = self.km_por_bairro.get(bairro, 0.0)
        return Local(Coordenada(-23.0 + km * KM, -43.4), Precisao.BAIRRO)


def convidado(nome: str, hora: int | None, **trocas) -> Convidado:
    base = Convidado(
        nome=nome,
        # Um telefone por nome: o mesmo telefone no lote é a mesma visita.
        telefone=f"+55219{sum(map(ord, nome)) * 7919 % 10**8:08d}",
        sexo=Sexo.FEMININO,
        endereco="Rua Fictícia, 10",
        bairro="Recreio",
        cidade="Rio de Janeiro",
        publico=Publico.JOVEM_CASADO,
        culto="Culto Domingo 11:00h",
        dias=frozenset(),
        cadastrado_em=datetime(2026, 12, 7, hora) if hora is not None else None,
    )
    return replace(base, **trocas)


def celula(codigo: str, bairro: str, **trocas) -> Celula:
    base = Celula(
        codigo=codigo,
        nome=f"Célula {codigo}",
        campus="Sede",
        dia=Dia.TERCA,
        horario=time(20),
        endereco="Rua Fictícia, 50",
        bairro=bairro,
        cidade="Rio de Janeiro",
        publicos=frozenset({Publico.JOVEM_CASADO}),
        lider=Pessoa(f"Líder {codigo}", "+5521900001001"),
    )
    return replace(base, **trocas)


class TestLote:
    def test_ordem_do_cadastro_e_sem_data_no_fim(self):
        convidados = [convidado("Sem data", None), convidado("Tarde", 19), convidado("Manhã", 11)]
        simulacao = simular(convidados, [celula("A", "Recreio")], LocalizadorFalso())
        assert [c.convidado.nome for c in simulacao.casos] == ["Manhã", "Tarde", "Sem data"]

    def test_primeira_sugestao_ocupa_a_vaga(self):
        celulas = [celula("PERTO", "Recreio", vagas=1), celula("LONGE", "Barra")]
        localizador = LocalizadorFalso({"Barra": 3})
        simulacao = simular([convidado("Ana", 10), convidado("Bia", 11)], celulas, localizador)
        primeiras = [c.resultado.sugestoes[0].celula.codigo for c in simulacao.casos]
        assert primeiras == ["PERTO", "LONGE"]
        assert simulacao.reservas == {"PERTO": 1, "LONGE": 1}

    def test_reserva_conta_como_carga_do_lider(self):
        # Sem limite de vagas: a 2ª convidada vê o líder com 1 convidado.
        celulas = [celula("A", "Recreio")]
        simulacao = simular([convidado("Ana", 10), convidado("Bia", 11)], celulas, LocalizadorFalso())
        assert simulacao.casos[1].resultado.sugestoes[0].convidados_recentes == 1

    def test_carga_reparte_entre_celulas_proximas(self):
        # A fica 0,4 km mais perto; a cada reserva, ela perde 0,5 km.
        celulas = [celula("A", "Recreio"), celula("B", "Vizinho")]
        localizador = LocalizadorFalso({"Vizinho": 0.4})
        convidados = [convidado(n, h) for n, h in [("Ana", 10), ("Bia", 11), ("Cris", 12)]]
        simulacao = simular(convidados, celulas, localizador)
        assert [c.resultado.sugestoes[0].celula.codigo for c in simulacao.casos] == ["A", "B", "A"]

    def test_cada_celula_e_localizada_uma_vez(self):
        localizador = LocalizadorFalso()
        celulas = [celula("A", "Recreio"), celula("B", "Barra")]
        simular([convidado(str(i), i) for i in range(5)], celulas, localizador)
        assert localizador.pedidos == 2 + 5

    def test_numeros_do_resumo(self):
        celulas = [celula("A", "Recreio"), celula("Q", "Recreio", dia=Dia.QUINTA)]
        convidados = [
            convidado("Apta", 10),
            convidado("Ressalva", 11, dias=frozenset({Dia.QUINTA}), publico=Publico.ADULTO_CASADO),
            convidado("Criança", 12, publico=Publico.CRIANCA),
        ]
        celulas.append(celula("C", "Recreio", publicos=frozenset({Publico.ADULTO_CASADO}), dia=Dia.SEXTA))
        simulacao = simular(convidados, celulas, LocalizadorFalso())
        assert (simulacao.com_sugestao, simulacao.apta_em_primeiro, simulacao.fila_manual) == (2, 1, 1)


class TestRelatorio:
    def test_telefone(self):
        assert formatar_telefone("+5521900001001") == "(21) 90000-1001"
        assert formatar_telefone("+552123456789") == "(21) 2345-6789"

    def test_texto(self):
        simulacao = simular([convidado("Ana", 10)], [celula("A", "Recreio")], LocalizadorFalso())
        saida = texto(simulacao)
        assert "[1/1] Ana · jovens casados · Recreio · qualquer dia" in saida
        assert "1. A Célula A - Líder A (21) 90000-1001" in saida
        assert "mesmo bairro · terça 20:00" in saida
        assert saida.endswith("1 convidados · 1 com sugestão (1 com célula apta em 1º) · 0 para a fila manual")

    def test_html_escapa_o_que_foi_digitado(self):
        malicioso = convidado("<script>alert(1)</script>", 10)
        pagina = html(simular([malicioso], [celula("A", "Recreio")], LocalizadorFalso()))
        assert "<script>" not in pagina
        assert "&lt;script&gt;" in pagina

    def test_html_nao_carrega_nada_de_fora(self):
        pagina = html(simular([convidado("Ana", 10)], [celula("A", "Recreio")], LocalizadorFalso()))
        assert "http://" not in pagina
        assert "https://" not in pagina
        assert 'class="caso apta"' in pagina

    def test_html_mostra_a_fila_manual(self):
        crianca = convidado("Pedro", 10, publico=Publico.CRIANCA)
        pagina = html(simular([crianca], [celula("A", "Recreio")], LocalizadorFalso()))
        assert 'class="caso manual"' in pagina
        assert "fila manual" in pagina


class TestComandoSugerir:
    def test_exemplos_com_html(self, tmp_path, capsys):
        saida_html = tmp_path / "relatorio.html"
        codigo = sugerir_cli(
            str(EXEMPLOS / "convidados.csv"),
            str(EXEMPLOS / "celulas.csv"),
            html=str(saida_html),
            localizador=LocalizadorFalso(),
        )
        assert codigo == 0
        capturado = capsys.readouterr()
        assert "Resumo: 10 convidados" in capturado.out
        # As duas linhas com erro de propósito aparecem, mas não param o comando.
        assert "linha 8: telefone" in capturado.err
        assert "Localizando convidados: 10/10" in capturado.err
        assert "Sugestões de células" in saida_html.read_text(encoding="utf-8")

    def test_arquivo_inexistente(self, tmp_path, capsys):
        assert main(["sugerir", str(tmp_path / "nao.csv"), str(EXEMPLOS / "celulas.csv")]) == 2
        assert "não encontrado" in capsys.readouterr().err

    def test_com_acompanhamentos(self, tmp_path, capsys):
        codigo = sugerir_cli(
            str(EXEMPLOS / "convidados.csv"),
            str(EXEMPLOS / "celulas.csv"),
            localizador=LocalizadorFalso(),
            arquivo_de_acompanhamentos=str(EXEMPLOS / "acompanhamentos.csv"),
            hoje=date(2026, 12, 9),
        )
        assert codigo == 0
        saida = capsys.readouterr().out
        assert "9 membros ativos · pediu mais homens" in saida
        # C06 informou em outubro; C08 nunca informou.
        assert "aviso: última atualização do líder em 10/10/2026" in saida

    def test_sem_acompanhamentos_nao_ha_aviso(self, capsys):
        sugerir_cli(
            str(EXEMPLOS / "convidados.csv"),
            str(EXEMPLOS / "celulas.csv"),
            localizador=LocalizadorFalso(),
        )
        assert "aviso:" not in capsys.readouterr().out
