"""Transforma CEP, rua e bairro em coordenadas.

A escolha das fontes veio de uma medição (docs/localizacao.md):

1. CEP na AwesomeAPI: erro mediano de 20 m e 70 ms. Recusada quando a
   cidade devolvida não é a informada, o que pega CEP digitado errado.
2. Rua, sem o número, com bairro e cidade, no Nominatim (OpenStreetMap).
   Aceita só se o bairro devolvido confere, porque há ruas com o mesmo
   nome em bairros diferentes.
3. Só o bairro, no Nominatim: erro mediano de 750 m, bom o bastante para
   escolher uma célula.

A BrasilAPI ficou de fora: para 29 de 30 CEPs devolveu o centro da
cidade, a 15 km do lugar certo, sem avisar.

Privacidade: só saem do computador o CEP, o nome da rua sem número, o
bairro e a cidade. Nunca nome, telefone, número ou complemento.

Toda resposta, inclusive "não achei", fica num cache SQLite: a mesma
rua não é perguntada duas vezes, e o programa respeita o limite de um
pedido por segundo do Nominatim.
"""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path

from .validacao import simplificar

AGENTE = "join-celulas/0.1 (+https://github.com/LucasMks7/join-celulas)"
URL_AWESOME = "https://cep.awesomeapi.com.br/json/{cep}"
URL_NOMINATIM = "https://nominatim.openstreetmap.org/search?{consulta}"

# O Nominatim pede no máximo um pedido por segundo.
INTERVALO_NOMINATIM = 1.1
# "Não achei" é perguntado de novo depois deste prazo: o mapa melhora.
VALIDADE_DA_FALTA = timedelta(days=30)


class Precisao(Enum):
    """De onde veio o ponto. Quanto mais fina, mais confiável a distância."""

    CEP = "cep"
    RUA = "rua"
    BAIRRO = "bairro"


@dataclass(frozen=True)
class Coordenada:
    lat: float
    lon: float

    def distancia_km(self, outra: Coordenada) -> float:
        """Distância em linha reta pela fórmula de haversine.

        Linha reta, não caminho: para comparar células próximas, a ordem
        quase sempre é a mesma, e não depende de serviço de rotas.
        """
        la1, lo1, la2, lo2 = map(math.radians, (self.lat, self.lon, outra.lat, outra.lon))
        h = (
            math.sin((la2 - la1) / 2) ** 2
            + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
        )
        return 2 * 6371.0 * math.asin(math.sqrt(h))


@dataclass(frozen=True)
class Local:
    ponto: Coordenada
    precisao: Precisao


# Depois do nome da rua vêm número e complemento: "100", "nº 100",
# "apto 201", "bloco 2". O nome pode ter número ("Rua 7 de Setembro"),
# então só sai o que vem depois de um marcador ou no fim do texto.
# Palavras como "casa" só marcam complemento seguidas de número: assim
# "Rua Casa Branca" continua inteira.
# Um número solto só é cortado no fim ou antes de um complemento:
# "Av. das Américas 4666 bloco 2" perde o 4666, "Rua 7 de Setembro" não.
_PALAVRA_DE_COMPLEMENTO = r"(?:apto|apartamento|ap|bloco|bl|casa|lote|lt|qd|quadra|sala|loja)\.?\s*\d"
_COMPLEMENTO = re.compile(
    r"\s*(?:,|\s(?:n[º°o]?\.?\s*\d|\d+[a-z]?(?:\s*$|\s+" + _PALAVRA_DE_COMPLEMENTO + r")"
    r"|" + _PALAVRA_DE_COMPLEMENTO + r")).*$",
    re.IGNORECASE,
)


def rua_sem_numero(endereco: str) -> str | None:
    """O nome da rua, sem número nem complemento."""
    rua = _COMPLEMENTO.sub("", " ".join((endereco or "").split())).strip(" ,.-")
    return rua if len(rua) >= 4 else None


class FonteIndisponivel(Exception):
    """A fonte não respondeu. Diferente de "não achei": não vai para o cache."""


def buscar_json(url: str) -> object:
    """GET com identificação do programa.

    Recusa do servidor (4xx, como CEP inexistente) é uma resposta: vira
    None. Rede fora, demora ou erro do servidor (5xx) lança
    FonteIndisponivel, para tentar de novo depois.
    """
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        if 400 <= erro.code < 500 and erro.code != 429:
            return None
        raise FonteIndisponivel(f"{erro.code} em {url}") from erro
    except (OSError, ValueError) as erro:
        raise FonteIndisponivel(str(erro)) from erro


def pasta_de_dados() -> Path:
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.local/share")
    return Path(base) / "join-celulas"


class Localizador:
    """Encontra o ponto de um endereço, pela fonte mais precisa que responder."""

    def __init__(
        self,
        cache: str | Path | None = None,
        buscar: Callable[[str], object] = buscar_json,
        relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
        agora: Callable[[], datetime] = datetime.now,
    ):
        if cache is None:
            pasta_de_dados().mkdir(parents=True, exist_ok=True)
            cache = pasta_de_dados() / "localizacao.db"
        self._banco = sqlite3.connect(str(cache))
        self._banco.execute(
            """CREATE TABLE IF NOT EXISTS localizacoes (
                   chave TEXT PRIMARY KEY,
                   lat REAL,
                   lon REAL,
                   consultado_em TEXT NOT NULL
               )"""
        )
        self._buscar = buscar
        self._relogio = relogio
        self._dormir = dormir
        self._agora = agora
        self._ultimo_nominatim: float | None = None

    def fechar(self) -> None:
        self._banco.close()

    def __enter__(self) -> Localizador:
        return self

    def __exit__(self, *_: object) -> None:
        self.fechar()

    # --- O caminho principal -------------------------------------------

    def localizar(
        self, *, cidade: str, bairro: str, endereco: str = "", cep: str | None = None
    ) -> Local | None:
        """O melhor ponto que as fontes derem, ou None para a fila manual.

        Uma fonte fora do ar não impede as outras: o programa desce para
        a próxima e tenta a que falhou de novo na próxima vez.
        """
        cidade = normalizar_cidade(cidade)
        if cep:
            ponto = self._com_cache(f"cep:{cep}|{simplificar(cidade)}", lambda: self._por_cep(cep, cidade))
            if ponto:
                return Local(ponto, Precisao.CEP)

        rua = rua_sem_numero(endereco)
        if rua:
            chave = f"rua:{simplificar(rua)}|{simplificar(bairro)}|{simplificar(cidade)}"
            ponto = self._com_cache(chave, lambda: self._por_rua(rua, bairro, cidade))
            if ponto:
                return Local(ponto, Precisao.RUA)

        chave = f"bairro:{simplificar(bairro)}|{simplificar(cidade)}"
        ponto = self._com_cache(chave, lambda: self._por_bairro(bairro, cidade))
        if ponto:
            return Local(ponto, Precisao.BAIRRO)
        return None

    # --- Fontes ---------------------------------------------------------

    def _por_cep(self, cep: str, cidade: str) -> Coordenada | None:
        dados = self._buscar(URL_AWESOME.format(cep=re.sub(r"\D", "", cep)))
        if not isinstance(dados, dict) or not dados.get("lat") or not dados.get("lng"):
            return None
        if not mesma_cidade(dados.get("city", ""), cidade):
            return None  # CEP de outra cidade: provavelmente digitado errado.
        return Coordenada(float(dados["lat"]), float(dados["lng"]))

    def _por_rua(self, rua: str, bairro: str, cidade: str) -> Coordenada | None:
        resultado = self._nominatim({"street": rua, "city": cidade, "country": "Brasil"})
        if not resultado:
            return None
        endereco = resultado.get("address") or {}
        bairro_achado = endereco.get("suburb") or endereco.get("neighbourhood") or ""
        if not mesmo_bairro(bairro_achado, bairro):
            return None  # Rua com o mesmo nome em outro bairro.
        return Coordenada(float(resultado["lat"]), float(resultado["lon"]))

    def _por_bairro(self, bairro: str, cidade: str) -> Coordenada | None:
        # Busca livre: o Nominatim recusa (erro 400) "q" junto com campos
        # estruturados como "country". O país já vai em "countrycodes".
        resultado = self._nominatim({"q": f"{bairro}, {cidade}"})
        if not resultado:
            return None
        return Coordenada(float(resultado["lat"]), float(resultado["lon"]))

    def _nominatim(self, parametros: dict[str, str]) -> dict | None:
        if self._ultimo_nominatim is not None:
            espera = INTERVALO_NOMINATIM - (self._relogio() - self._ultimo_nominatim)
            if espera > 0:
                self._dormir(espera)
        self._ultimo_nominatim = self._relogio()
        consulta = urllib.parse.urlencode(
            {**parametros, "countrycodes": "br", "format": "jsonv2", "limit": "1", "addressdetails": "1"}
        )
        dados = self._buscar(URL_NOMINATIM.format(consulta=consulta))
        return dados[0] if isinstance(dados, list) and dados else None

    # --- Cache ----------------------------------------------------------

    def _com_cache(self, chave: str, consultar: Callable[[], Coordenada | None]) -> Coordenada | None:
        linha = self._banco.execute(
            "SELECT lat, lon, consultado_em FROM localizacoes WHERE chave = ?", (chave,)
        ).fetchone()
        if linha:
            lat, lon, quando = linha
            if lat is not None:
                return Coordenada(lat, lon)
            if self._agora() - datetime.fromisoformat(quando) < VALIDADE_DA_FALTA:
                return None

        try:
            ponto = consultar()
        except FonteIndisponivel:
            return None
        self._banco.execute(
            "INSERT OR REPLACE INTO localizacoes (chave, lat, lon, consultado_em) VALUES (?, ?, ?, ?)",
            (
                chave,
                ponto.lat if ponto else None,
                ponto.lon if ponto else None,
                self._agora().isoformat(timespec="seconds"),
            ),
        )
        self._banco.commit()
        return ponto


def _sem_parenteses(texto: str) -> str:
    return simplificar(re.sub(r"\(.*?\)", "", texto or ""))


# Como as pessoas escrevem a cidade, e o nome que as fontes usam.
APELIDOS_DE_CIDADE = {
    "rio": "Rio de Janeiro",
    "rj": "Rio de Janeiro",
    "rio de janeiro": "Rio de Janeiro",
    "niteroi": "Niterói",
    "sao goncalo": "São Gonçalo",
}


def normalizar_cidade(cidade: str) -> str:
    """'Rio - RJ', 'rio', 'Rio de Janeiro/RJ' viram 'Rio de Janeiro'."""
    texto = " ".join((cidade or "").split())
    chave = re.sub(r"[\s,/-]+rj$", "", _sem_parenteses(texto)).strip()
    return APELIDOS_DE_CIDADE.get(chave, texto)


def mesma_cidade(a: str, b: str) -> bool:
    return _sem_parenteses(normalizar_cidade(a)) == _sem_parenteses(normalizar_cidade(b))


def mesmo_bairro(achado: str, informado: str) -> bool:
    """Compara bairros sem acento e sem o que vem entre parênteses.

    "Freguesia (Jacarepaguá)" e "Freguesia" são o mesmo bairro.
    """
    a, b = _sem_parenteses(achado), _sem_parenteses(informado)
    return bool(a) and a == b
