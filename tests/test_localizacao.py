"""Localização sem rede: uma fonte falsa responde no lugar das APIs."""

from datetime import datetime, timedelta
from urllib.parse import unquote_plus

import pytest

from join_celulas.localizacao import (
    Coordenada,
    FonteIndisponivel,
    Localizador,
    Precisao,
    mesmo_bairro,
    normalizar_cidade,
    rua_sem_numero,
)

BARRA = {"lat": "-23.0000", "lon": "-43.3600"}


class FonteFalsa:
    """Responde conforme um trecho da URL e guarda tudo o que foi pedido."""

    def __init__(self, respostas):
        self.respostas = respostas
        self.pedidos: list[str] = []

    def __call__(self, url):
        self.pedidos.append(unquote_plus(url))
        for trecho, resposta in self.respostas.items():
            if trecho in url:
                if isinstance(resposta, Exception):
                    raise resposta
                return resposta
        return []


class Relogio:
    def __init__(self):
        self.agora = 0.0
        self.esperas: list[float] = []

    def __call__(self):
        return self.agora

    def dormir(self, segundos):
        self.esperas.append(round(segundos, 2))
        self.agora += segundos


def localizador(fonte, tmp_path, relogio=None, agora=None):
    relogio = relogio or Relogio()
    return Localizador(
        cache=tmp_path / "cache.db",
        buscar=fonte,
        relogio=relogio,
        dormir=relogio.dormir,
        agora=agora or (lambda: datetime(2026, 12, 9, 12, 0)),
    )


def rua_na_barra(rua="Rua Fictícia"):
    return [{**BARRA, "address": {"road": rua, "suburb": "Barra da Tijuca"}}]


class TestCoordenada:
    def test_distancia_conhecida(self):
        # Um grau de latitude tem cerca de 111 km.
        assert Coordenada(-22, -43).distancia_km(Coordenada(-23, -43)) == pytest.approx(111.2, abs=0.1)

    def test_mesmo_ponto(self):
        assert Coordenada(-23, -43.3).distancia_km(Coordenada(-23, -43.3)) == 0


class TestRuaSemNumero:
    @pytest.mark.parametrize(("endereco", "rua"), [
        ("Rua das Flores, 100, apto 201", "Rua das Flores"),
        ("Rua das Flores 100", "Rua das Flores"),
        ("Rua das Flores nº 100", "Rua das Flores"),
        ("Avenida das Américas 4666 bloco 2", "Avenida das Américas"),
        ("Rua 7 de Setembro, 50", "Rua 7 de Setembro"),
        ("Rua Casa Branca, 10", "Rua Casa Branca"),
        ("Estrada do Pau Ferro casa 3", "Estrada do Pau Ferro"),
        ("  Rua   Sem   Número  ", "Rua Sem Número"),
    ])
    def test_tira_numero_e_complemento(self, endereco, rua):
        assert rua_sem_numero(endereco) == rua

    @pytest.mark.parametrize("endereco", ["", "100", "Ap 2"])
    def test_sem_rua(self, endereco):
        assert rua_sem_numero(endereco) is None


class TestNomes:
    @pytest.mark.parametrize("digitado", ["Rio", "RJ", "rio de janeiro", "Rio - RJ", "Rio de Janeiro/RJ"])
    def test_cidade(self, digitado):
        assert normalizar_cidade(digitado) == "Rio de Janeiro"

    def test_cidade_desconhecida_fica_como_veio(self):
        assert normalizar_cidade("Petrópolis") == "Petrópolis"

    def test_bairro_ignora_acento_e_parenteses(self):
        assert mesmo_bairro("Freguesia (Jacarepaguá)", "freguesia")
        assert not mesmo_bairro("", "")
        assert not mesmo_bairro("Barra da Tijuca", "Recreio dos Bandeirantes")


class TestLocalizar:
    def test_cep_primeiro(self, tmp_path):
        fonte = FonteFalsa({"awesomeapi": {"lat": "-23.01", "lng": "-43.45", "city": "Rio de Janeiro"}})
        local = localizador(fonte, tmp_path).localizar(
            cidade="Rio", bairro="Recreio", endereco="Rua X, 10", cep="22790-000"
        )
        assert local.precisao is Precisao.CEP
        assert local.ponto == Coordenada(-23.01, -43.45)
        assert len(fonte.pedidos) == 1

    def test_cep_de_outra_cidade_e_recusado(self, tmp_path):
        fonte = FonteFalsa({
            "awesomeapi": {"lat": "-22.9", "lng": "-43.1", "city": "Niterói"},
            "street=": rua_na_barra(),
        })
        local = localizador(fonte, tmp_path).localizar(
            cidade="Rio de Janeiro", bairro="Barra da Tijuca", endereco="Rua Fictícia, 10", cep="24000-000"
        )
        assert local.precisao is Precisao.RUA

    def test_sem_cep_usa_a_rua_sem_numero(self, tmp_path):
        fonte = FonteFalsa({"street=": rua_na_barra()})
        local = localizador(fonte, tmp_path).localizar(
            cidade="Rio", bairro="Barra da Tijuca", endereco="Rua Fictícia, 321, apto 1202"
        )
        assert local.precisao is Precisao.RUA
        [pedido] = fonte.pedidos
        assert "street=Rua Fictícia" in pedido
        assert "city=Rio de Janeiro" in pedido

    def test_rua_em_outro_bairro_cai_para_o_bairro(self, tmp_path):
        fonte = FonteFalsa({
            "street=": [{**BARRA, "address": {"suburb": "Tijuca"}}],
            "q=": [{"lat": "-23.02", "lon": "-43.48"}],
        })
        local = localizador(fonte, tmp_path).localizar(
            cidade="Rio", bairro="Recreio dos Bandeirantes", endereco="Rua Fictícia, 1"
        )
        assert local.precisao is Precisao.BAIRRO
        assert local.ponto == Coordenada(-23.02, -43.48)

    def test_nada_encontrado_vai_para_a_fila_manual(self, tmp_path):
        assert localizador(FonteFalsa({}), tmp_path).localizar(cidade="Rio", bairro="Inexistente") is None

    def test_so_sai_o_necessario(self, tmp_path):
        """Número, complemento e nada além de rua, bairro e cidade saem do PC."""
        fonte = FonteFalsa({})
        localizador(fonte, tmp_path).localizar(
            cidade="Rio", bairro="Barra da Tijuca", endereco="Rua Fictícia, 321, apto 1202"
        )
        enviados = " ".join(fonte.pedidos)
        assert "321" not in enviados
        assert "1202" not in enviados


    def test_busca_livre_nao_mistura_campos_estruturados(self, tmp_path):
        """O Nominatim recusa "q" junto com street, city ou country."""
        fonte = FonteFalsa({})
        localizador(fonte, tmp_path).localizar(cidade="Rio", bairro="Botafogo")
        [pedido] = fonte.pedidos
        assert "q=Botafogo, Rio de Janeiro" in pedido
        for campo in ("street=", "city=", "country=", "state="):
            assert campo not in pedido


class TestCache:
    def test_mesma_rua_nao_e_perguntada_de_novo(self, tmp_path):
        fonte = FonteFalsa({"street=": rua_na_barra()})
        with localizador(fonte, tmp_path) as loc:
            primeiro = loc.localizar(cidade="Rio", bairro="Barra da Tijuca", endereco="Rua Fictícia, 1")
        # Outro número da mesma rua, outro dia, outra execução do programa.
        with localizador(fonte, tmp_path) as loc:
            segundo = loc.localizar(cidade="RJ", bairro="barra da tijuca", endereco="Rua Fictícia 900")
        assert primeiro == segundo
        assert len(fonte.pedidos) == 1

    def test_nao_achei_vale_por_30_dias(self, tmp_path):
        fonte = FonteFalsa({})
        dia = datetime(2026, 12, 9)
        localizador(fonte, tmp_path, agora=lambda: dia).localizar(cidade="Rio", bairro="Nenhum")
        localizador(fonte, tmp_path, agora=lambda: dia + timedelta(days=29)).localizar(
            cidade="Rio", bairro="Nenhum"
        )
        assert len(fonte.pedidos) == 1
        localizador(fonte, tmp_path, agora=lambda: dia + timedelta(days=31)).localizar(
            cidade="Rio", bairro="Nenhum"
        )
        assert len(fonte.pedidos) == 2

    def test_fonte_fora_do_ar_nao_entra_no_cache(self, tmp_path):
        fora = FonteFalsa({"awesomeapi": FonteIndisponivel("sem rede"), "q=": [{"lat": "-23", "lon": "-43"}]})
        local = localizador(fora, tmp_path).localizar(cidade="Rio", bairro="Recreio", cep="22790-000")
        assert local.precisao is Precisao.BAIRRO  # Desceu para a próxima fonte.

        voltou = FonteFalsa({"awesomeapi": {"lat": "-23.01", "lng": "-43.45", "city": "Rio de Janeiro"}})
        local = localizador(voltou, tmp_path).localizar(cidade="Rio", bairro="Recreio", cep="22790-000")
        assert local.precisao is Precisao.CEP


class TestLimiteDoNominatim:
    def test_um_pedido_por_segundo(self, tmp_path):
        relogio = Relogio()
        loc = localizador(FonteFalsa({}), tmp_path, relogio=relogio)
        # Rua e bairro: dois pedidos seguidos ao Nominatim.
        loc.localizar(cidade="Rio", bairro="A", endereco="Rua Um, 1")
        loc.localizar(cidade="Rio", bairro="B")
        assert relogio.esperas == [1.1, 1.1]

    def test_cep_nao_espera(self, tmp_path):
        relogio = Relogio()
        fonte = FonteFalsa({"awesomeapi": {"lat": "-23", "lng": "-43", "city": "Rio de Janeiro"}})
        loc = localizador(fonte, tmp_path, relogio=relogio)
        for cep in ("22790-000", "22790-001", "22790-002"):
            loc.localizar(cidade="Rio", bairro="Recreio", cep=cep)
        assert relogio.esperas == []
