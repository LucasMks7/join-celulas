"""Lê convidados e células de arquivos CSV.

Ainda não sabemos em que formato a plataforma da igreja exporta os
convidados. Por isso a leitura é tolerante ao que costuma aparecer:

- o Excel brasileiro salva com ponto e vírgula e em Windows-1252;
- exportações de formulário usam a pergunta inteira como cabeçalho
  ("TELEFONE COM (DDD)"), não um nome curto;
- uma linha com erro não pode impedir a leitura das outras.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Generic, TypeVar

from .modelo import Acompanhamento, Celula, Convidado
from .validacao import (
    DadosInvalidos,
    celula_da_planilha,
    convidado_do_formulario,
    normalizar_so_para,
    normalizar_vagas,
    simplificar,
)

T = TypeVar("T")


class PlanilhaInvalida(ValueError):
    """O arquivo inteiro não pode ser lido: vazio ou sem colunas obrigatórias."""


@dataclass(frozen=True)
class ErroDeLinha:
    """Uma linha recusada. `linha` conta como o Excel: o cabeçalho é a 1."""

    linha: int
    problemas: dict[str, str]

    def __str__(self) -> str:
        detalhes = "; ".join(f"{campo}: {msg}" for campo, msg in self.problemas.items())
        return f"linha {self.linha}: {detalhes}"


@dataclass
class Leitura(Generic[T]):
    """O que foi aceito e o que foi recusado, linha a linha."""

    itens: list[T] = field(default_factory=list)
    erros: list[ErroDeLinha] = field(default_factory=list)


# Cada campo interno, com os começos de cabeçalho que o representam,
# já simplificados (sem acento, minúsculas). A comparação é por começo
# porque as perguntas do formulário têm explicações entre parênteses.
COLUNAS_DO_CONVIDADO: dict[str, tuple[str, ...]] = {
    "nome": ("nome",),
    "email": ("email", "e-mail"),
    "telefone": ("telefone", "celular", "whatsapp"),
    "sexo": ("sexo",),
    "endereco": ("endereco", "qual seu endereco"),
    "bairro": ("bairro",),
    "cidade": ("cidade",),
    "cep": ("cep",),
    "faixa_etaria": ("faixa_etaria", "faixa etaria"),
    "culto": ("culto", "informe o culto"),
    "dias": ("dias", "preferencia em algum dia"),
    "cadastrado_em": ("cadastrado_em", "data", "carimbo de data"),
}
OBRIGATORIAS_DO_CONVIDADO = ("nome", "telefone", "faixa_etaria", "bairro")

# A planilha de células é nossa: os cabeçalhos são os nomes internos.
COLUNAS_DA_CELULA: dict[str, tuple[str, ...]] = {
    nome: (nome,)
    for nome in (
        "codigo", "nome", "campus", "dia", "horario", "endereco", "bairro",
        "cidade", "cep", "publicos", "so_para", "vagas", "ativa",
        "lider_nome", "lider_telefone", "lider_email",
        "supervisor_nome", "supervisor_telefone", "supervisor_email", "rede", "setor",
    )
}
OBRIGATORIAS_DA_CELULA = ("codigo", "dia", "publicos", "lider_nome", "lider_telefone")


def decodificar(dados: bytes) -> str:
    """UTF-8 (com ou sem BOM) e, se falhar, Windows-1252, a do Excel."""
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252")


def _separador(texto: str) -> str:
    """Vírgula, ponto e vírgula ou tabulação, pelo que mais aparece no cabeçalho."""
    cabecalho = texto.splitlines()[0] if texto else ""
    return max((";", ",", "\t"), key=cabecalho.count)


def mapear_colunas(
    cabecalho: list[str], colunas: Mapping[str, tuple[str, ...]]
) -> dict[str, int]:
    """Diz em que posição do arquivo está cada campo interno.

    A primeira coluna que combina ganha; colunas desconhecidas são
    ignoradas, porque exportações costumam trazer campos a mais.
    """
    posicoes: dict[str, int] = {}
    for indice, titulo in enumerate(cabecalho):
        simples = simplificar(titulo).replace("_", " ")
        for campo, inicios in colunas.items():
            if campo in posicoes:
                continue
            if any(simples.startswith(i.replace("_", " ")) for i in inicios):
                posicoes[campo] = indice
                break
    return posicoes


def _linhas(
    texto: str, colunas: Mapping[str, tuple[str, ...]], obrigatorias: tuple[str, ...]
) -> Iterator[tuple[int, dict[str, str]]]:
    leitor = csv.reader(io.StringIO(texto), delimiter=_separador(texto))
    cabecalho = next(leitor, None)
    if not cabecalho:
        raise PlanilhaInvalida("o arquivo está vazio")
    posicoes = mapear_colunas(cabecalho, colunas)
    faltando = [c for c in obrigatorias if c not in posicoes]
    if faltando:
        raise PlanilhaInvalida(f"faltam as colunas: {', '.join(faltando)}")

    for numero, linha in enumerate(leitor, start=2):
        if not any(c.strip() for c in linha):
            continue  # Linha em branco no fim da planilha: comum e inofensiva.
        yield numero, {
            campo: linha[i] if i < len(linha) else "" for campo, i in posicoes.items()
        }


def _ler(
    texto: str,
    colunas: Mapping[str, tuple[str, ...]],
    obrigatorias: tuple[str, ...],
    montar: Callable[[dict[str, str], int], T],
) -> Leitura[T]:
    leitura: Leitura[T] = Leitura()
    for numero, campos in _linhas(texto, colunas, obrigatorias):
        try:
            leitura.itens.append(montar(campos, numero))
        except DadosInvalidos as erro:
            leitura.erros.append(ErroDeLinha(numero, erro.problemas))
    return leitura


_FORMATOS_DE_DATA = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S")


def ler_data(valor: str | None) -> datetime | None:
    """Data do cadastro, nos formatos brasileiro e ISO. Vazio é None."""
    texto = (valor or "").strip()
    if not texto:
        return None
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        pass
    for formato in _FORMATOS_DE_DATA:
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            continue
    raise DadosInvalidos({"cadastrado_em": f"data desconhecida: {texto!r}; use 31/12/2026 19:30"})


def _convidado(campos: dict[str, str], _numero: int) -> Convidado:
    # A data é conferida junto com o resto, para os problemas saírem juntos.
    problemas: dict[str, str] = {}
    data = None
    try:
        data = ler_data(campos.get("cadastrado_em"))
    except DadosInvalidos as erro:
        problemas.update(erro.problemas)
    try:
        convidado = convidado_do_formulario(campos, cadastrado_em=data)
    except DadosInvalidos as erro:
        problemas = {**erro.problemas, **problemas}
    if problemas:
        raise DadosInvalidos(problemas)
    return convidado


def ler_convidados_de_texto(texto: str) -> Leitura[Convidado]:
    return _ler(texto, COLUNAS_DO_CONVIDADO, OBRIGATORIAS_DO_CONVIDADO, _convidado)


def ler_celulas_de_texto(texto: str) -> Leitura[Celula]:
    # Código repetido faria um convidado ir para a célula errada:
    # fica a primeira linha, e as outras viram erro com o número delas.
    primeira_linha: dict[str, int] = {}

    def montar(campos: dict[str, str], numero: int) -> Celula:
        celula = celula_da_planilha(campos)
        if celula.codigo in primeira_linha:
            raise DadosInvalidos(
                {"codigo": f"{celula.codigo!r} repetido; já está na linha {primeira_linha[celula.codigo]}"}
            )
        primeira_linha[celula.codigo] = numero
        return celula

    return _ler(texto, COLUNAS_DA_CELULA, OBRIGATORIAS_DA_CELULA, montar)


# O acompanhamento mensal de cada célula: quem já tem o sistema informa
# pela tela (sessão 70); a planilha serve para simular e para importar.
COLUNAS_DO_ACOMPANHAMENTO: dict[str, tuple[str, ...]] = {
    "codigo": ("codigo",),
    "membros_ativos": ("membros_ativos", "membros"),
    "precisa_de": ("precisa_de", "precisa"),
    "informado_em": ("informado_em", "data"),
}
OBRIGATORIAS_DO_ACOMPANHAMENTO = ("codigo", "membros_ativos", "informado_em")


def _acompanhamento(campos: dict[str, str], _numero: int) -> Acompanhamento:
    problemas: dict[str, str] = {}
    codigo = (campos.get("codigo") or "").strip()
    if not codigo:
        problemas["codigo"] = "obrigatório"
    membros = precisa_de = informado = None
    try:
        membros = normalizar_vagas(campos.get("membros_ativos"))
        if membros is None:
            problemas["membros_ativos"] = "obrigatório"
    except ValueError as erro:
        problemas["membros_ativos"] = str(erro)
    try:
        precisa_de = normalizar_so_para(campos.get("precisa_de"))
    except ValueError as erro:
        problemas["precisa_de"] = str(erro)
    try:
        informado = ler_data(campos.get("informado_em"))
        if informado is None:
            problemas["informado_em"] = "obrigatório"
    except DadosInvalidos as erro:
        problemas["informado_em"] = erro.problemas["cadastrado_em"]
    if problemas:
        raise DadosInvalidos(problemas)
    return Acompanhamento(codigo, informado.date().replace(day=1), membros, precisa_de, informado)


def ler_acompanhamentos_de_texto(texto: str) -> Leitura[Acompanhamento]:
    return _ler(texto, COLUNAS_DO_ACOMPANHAMENTO, OBRIGATORIAS_DO_ACOMPANHAMENTO, _acompanhamento)


def ler_acompanhamentos(caminho: str | Path) -> Leitura[Acompanhamento]:
    return ler_acompanhamentos_de_texto(decodificar(Path(caminho).read_bytes()))


def ler_convidados(caminho: str | Path) -> Leitura[Convidado]:
    return ler_convidados_de_texto(decodificar(Path(caminho).read_bytes()))


def ler_celulas(caminho: str | Path) -> Leitura[Celula]:
    return ler_celulas_de_texto(decodificar(Path(caminho).read_bytes()))
