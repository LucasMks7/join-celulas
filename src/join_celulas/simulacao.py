"""Sugere células para um lote de convidados, como se a equipe aprovasse cada 1ª sugestão.

Os convidados são processados na ordem do cadastro. A 1ª sugestão de
cada um vira uma reserva provisória: ocupa uma vaga da célula e conta
como carga do líder para os convidados seguintes. Sem isso, dez
convidados do mesmo bairro iriam todos para a mesma célula de uma vaga.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Protocol

from .localizacao import Local, Precisao
from .modelo import Acompanhamento, Celula, Convidado
from .pontuacao import Pesos, Resultado, sugerir


# O mesmo telefone dentro deste prazo é a mesma visita (vale também no banco).
JANELA_DE_DUPLICATA = timedelta(days=30)


class Localiza(Protocol):
    def localizar(
        self, *, cidade: str, bairro: str, endereco: str = "", cep: str | None = None
    ) -> Local | None: ...


@dataclass(frozen=True)
class Caso:
    convidado: Convidado
    local: Local | None
    resultado: Resultado


@dataclass
class Simulacao:
    casos: list[Caso] = field(default_factory=list)
    locais_das_celulas: dict[str, Local | None] = field(default_factory=dict)
    reservas: Counter[str] = field(default_factory=Counter)
    # Mesmo telefone em 30 dias dentro do lote: a mesma visita, enviada de novo.
    repetidos: list[Convidado] = field(default_factory=list)

    @property
    def com_sugestao(self) -> int:
        return sum(not c.resultado.fila_manual for c in self.casos)

    @property
    def apta_em_primeiro(self) -> int:
        return sum(
            1 for c in self.casos if c.resultado.sugestoes and not c.resultado.sugestoes[0].ressalvas
        )

    @property
    def fila_manual(self) -> int:
        return sum(c.resultado.fila_manual for c in self.casos)


def contar_precisoes(locais: Iterable[Local | None]) -> Counter[Precisao | None]:
    return Counter(local.precisao if local else None for local in locais)


def _ordem(convidado: Convidado) -> tuple[bool, datetime]:
    # Sem data vai para o fim, mantendo a ordem da planilha (sort estável).
    return (convidado.cadastrado_em is None, convidado.cadastrado_em or datetime.min)


def simular(
    convidados: Iterable[Convidado],
    celulas: Iterable[Celula],
    localizador: Localiza,
    convidados_recentes: Mapping[str, int] | None = None,
    pesos: Pesos = Pesos(),
    quantidade: int = 3,
    ao_avancar: Callable[[str, int, int], None] | None = None,
    acompanhamentos: Mapping[str, Acompanhamento] | None = None,
    hoje: date | None = None,
) -> Simulacao:
    """Localiza tudo e sugere as células de cada convidado, em ordem de cadastro.

    `ao_avancar(etapa, feito, total)` permite mostrar o progresso, porque
    o Nominatim aceita um pedido por segundo e um lote novo pode demorar.
    """
    celulas = list(celulas)
    convidados = sorted(convidados, key=_ordem)
    avisar = ao_avancar or (lambda *_: None)
    simulacao = Simulacao()

    for i, celula in enumerate(celulas, 1):
        simulacao.locais_das_celulas[celula.codigo] = localizador.localizar(
            cidade=celula.cidade, bairro=celula.bairro, endereco=celula.endereco, cep=celula.cep
        )
        avisar("células", i, len(celulas))

    recentes = Counter(convidados_recentes or {})
    vistos: dict[str, datetime | None] = {}
    for i, convidado in enumerate(convidados, 1):
        # Quem enviou o formulário duas vezes não reserva duas vagas.
        if convidado.telefone in vistos:
            antes, agora = vistos[convidado.telefone], convidado.cadastrado_em
            if antes is None or agora is None or agora - antes <= JANELA_DE_DUPLICATA:
                simulacao.repetidos.append(convidado)
                avisar("convidados", i, len(convidados))
                continue
        vistos[convidado.telefone] = convidado.cadastrado_em
        local = localizador.localizar(
            cidade=convidado.cidade,
            bairro=convidado.bairro,
            endereco=convidado.endereco,
            cep=convidado.cep,
        )
        # As vagas já reservadas neste lote saem da célula.
        disponiveis = [
            replace(c, vagas=c.vagas - simulacao.reservas[c.codigo]) if c.vagas is not None else c
            for c in celulas
        ]
        resultado = sugerir(
            convidado,
            disponiveis,
            local,
            simulacao.locais_das_celulas,
            recentes + simulacao.reservas,
            pesos,
            quantidade,
            acompanhamentos=acompanhamentos,
            hoje=hoje,
        )
        if resultado.sugestoes:
            simulacao.reservas[resultado.sugestoes[0].celula.codigo] += 1
        simulacao.casos.append(Caso(convidado, local, resultado))
        avisar("convidados", i, len(convidados))

    return simulacao
