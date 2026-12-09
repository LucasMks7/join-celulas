"""Ordena as células que servem e explica cada sugestão.

Tudo vira uma única medida: **quilômetros equivalentes**. A distância
real entra como é, e cada porém soma uma distância fixa. Assim cada peso
tem uma leitura simples: "uma ressalva de dia vale como 3 km a mais".
Isso também deixa uma célula apta longe competir de forma justa com uma
com ressalva perto, em vez de toda apta ganhar sempre.

O campus não entra: o próprio formulário diz que o endereço escolhido
decide o campus, e a distância já cobre isso.

O acompanhamento mensal do líder (membros ativos e de quem a célula
mais precisa) pesa só quando é recente. Atualização velha ou ausente não
pesa: vira um aviso para o supervisor, em vez de punir a célula.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

from .filtros import Avaliacao, Ressalva, TipoDeRessalva, Triagem, triar
from .localizacao import Local, Precisao
from .modelo import Acompanhamento, Celula, Convidado, Sexo


@dataclass(frozen=True)
class Pesos:
    """Os pontos de ajuste, todos em km equivalentes.

    Ficam num lugar só para a equipe calibrar com o uso, sem mexer nas
    regras.
    """

    ressalva_de_publico_km: float = 4.0
    ressalva_de_dia_km: float = 3.0
    # Célula em outra cidade: a linha reta esconde baía, ponte e pedágio.
    ressalva_de_cidade_km: float = 10.0
    # Cada convidado recebido pelo líder nos últimos 30 dias.
    convidado_recente_km: float = 0.5
    # Quando o convidado ou a célula não têm localização.
    distancia_desconhecida_km: float = 8.0
    # Acima de qualquer um dos dois, a célula não é sugerida: para a
    # equipe, uma sugestão ruim atrapalha mais do que nenhuma.
    distancia_maxima_km: float = 15.0
    custo_maximo_km: float = 20.0
    # Acompanhamento mensal. Acima do tamanho ideal, cada membro ativo
    # pesa: célula cheia perde prioridade, sem ser bloqueada.
    tamanho_ideal: int = 12
    membro_acima_do_ideal_km: float = 0.5
    # A célula pediu o sexo do convidado: vantagem; pediu o oposto: peso.
    sexo_pedido_km: float = -1.0
    sexo_oposto_ao_pedido_km: float = 2.0
    validade_do_acompanhamento: timedelta = timedelta(days=45)

    def da_ressalva(self, ressalva: Ressalva) -> float:
        return {
            TipoDeRessalva.PUBLICO: self.ressalva_de_publico_km,
            TipoDeRessalva.DIA: self.ressalva_de_dia_km,
            TipoDeRessalva.CIDADE: self.ressalva_de_cidade_km,
        }[ressalva.tipo]


@dataclass(frozen=True)
class Sugestao:
    celula: Celula
    custo_km: float
    distancia_km: float | None
    aproximada: bool
    convidados_recentes: int
    ressalvas: tuple[Ressalva, ...]
    # Só quando recente; senão None e o aviso explica.
    acompanhamento: Acompanhamento | None = None
    aviso: str | None = None

    @property
    def descricao(self) -> str:
        """Distância, dia, horário, público, carga do líder e o que ele informou no mês."""
        c = self.celula
        partes = [
            _distancia(self.distancia_km, self.aproximada),
            f"{c.dia.rotulo} {c.horario:%H:%M}",
            ", ".join(sorted(p.rotulo for p in c.publicos)),
            _carga(self.convidados_recentes),
        ]
        if self.acompanhamento:
            partes.append(f"{self.acompanhamento.membros_ativos} membros ativos")
            if self.acompanhamento.precisa_de:
                partes.append(f"pediu mais {_SEXO_NO_PLURAL[self.acompanhamento.precisa_de]}")
        return " · ".join(partes)

    @property
    def motivo(self) -> str:
        """Uma linha para a equipe: a descrição, as ressalvas e o aviso."""
        texto = self.descricao
        if self.ressalvas:
            texto += " · atenção: " + "; ".join(str(r) for r in self.ressalvas)
        if self.aviso:
            texto += f" · aviso: {self.aviso}"
        return texto


_SEXO_NO_PLURAL = {Sexo.FEMININO: "mulheres", Sexo.MASCULINO: "homens"}


@dataclass
class Resultado:
    """As sugestões de um convidado, da melhor para a pior."""

    sugestoes: list[Sugestao] = field(default_factory=list)
    # Passaram nos filtros, mas estouraram a distância ou o custo máximo.
    fora_do_limite: list[Sugestao] = field(default_factory=list)
    triagem: Triagem = field(default_factory=Triagem)
    # Sem saber onde a pessoa está, toda célula fica "a 8 km" e a ordem
    # vira sorteio: melhor uma pessoa do Join conferir o endereço.
    sem_localizacao: bool = False

    @property
    def fila_manual(self) -> bool:
        return not self.sugestoes

    @property
    def por_que_fila_manual(self) -> str | None:
        if self.sugestoes:
            return None
        if self.sem_localizacao and self.fora_do_limite:
            return "endereço não localizado: confira bairro, cidade e CEP antes de escolher a célula"
        if self.fora_do_limite:
            melhor = self.fora_do_limite[0]
            return f"a melhor opção passa do limite: {melhor.celula.codigo} ({melhor.motivo})"
        return "nenhuma célula compatível com o público, o sexo ou as vagas"


def _km(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


# Abaixo disso, com pontos de bairro, os dois caíram no mesmo lugar.
_MESMO_BAIRRO_KM = 0.1


def _distancia(km: float | None, aproximada: bool) -> str:
    if km is None:
        return "distância desconhecida"
    if aproximada and km < _MESMO_BAIRRO_KM:
        return "mesmo bairro"
    return f"{'~' if aproximada else ''}{_km(km)} km"


def _carga(recentes: int) -> str:
    if recentes == 0:
        return "líder sem convidados nos últimos 30 dias"
    if recentes == 1:
        return "líder com 1 convidado nos últimos 30 dias"
    return f"líder com {recentes} convidados nos últimos 30 dias"


def acompanhamento_valido(
    acompanhamento: Acompanhamento | None, hoje: date, pesos: Pesos = Pesos()
) -> tuple[Acompanhamento | None, str | None]:
    """(o acompanhamento, se ainda vale; o aviso, se não vale)."""
    if acompanhamento is None:
        return None, "líder ainda não informou os membros ativos"
    informado = acompanhamento.informado_em.date() if acompanhamento.informado_em else acompanhamento.mes
    if hoje - informado > pesos.validade_do_acompanhamento:
        return None, f"última atualização do líder em {informado:%d/%m/%Y}"
    return acompanhamento, None


def peso_do_acompanhamento(
    acompanhamento: Acompanhamento | None, sexo: Sexo | None, pesos: Pesos = Pesos()
) -> float:
    """O quanto o acompanhamento (já validado) soma ou tira do custo."""
    if acompanhamento is None:
        return 0.0
    excedente = max(0, acompanhamento.membros_ativos - pesos.tamanho_ideal)
    custo = excedente * pesos.membro_acima_do_ideal_km
    if acompanhamento.precisa_de is not None and sexo is not None:
        if acompanhamento.precisa_de is sexo:
            custo += pesos.sexo_pedido_km
        else:
            custo += pesos.sexo_oposto_ao_pedido_km
    return custo


def pontuar(
    avaliacao: Avaliacao,
    local_do_convidado: Local | None,
    local_da_celula: Local | None,
    convidados_recentes: int = 0,
    pesos: Pesos = Pesos(),
    *,
    sexo: Sexo | None = None,
    acompanhamento: Acompanhamento | None = None,
    hoje: date | None = None,
    usar_acompanhamento: bool = False,
) -> Sugestao:
    """O custo de uma célula que passou nos filtros.

    `usar_acompanhamento` liga o acompanhamento mensal. Desligado, ele
    não pesa nem gera aviso: quem só usa as planilhas não vê ruído.
    """
    distancia = None
    if local_do_convidado and local_da_celula:
        distancia = local_do_convidado.ponto.distancia_km(local_da_celula.ponto)
    # Com CEP ou rua, o ponto é preciso; só pelo bairro, a distância é aproximada.
    aproximada = any(
        local is not None and local.precisao is Precisao.BAIRRO
        for local in (local_do_convidado, local_da_celula)
    )

    custo = distancia if distancia is not None else pesos.distancia_desconhecida_km
    custo += sum(pesos.da_ressalva(r) for r in avaliacao.ressalvas)
    custo += convidados_recentes * pesos.convidado_recente_km
    valido, aviso = None, None
    if usar_acompanhamento:
        valido, aviso = acompanhamento_valido(acompanhamento, hoje or date.today(), pesos)
        custo += peso_do_acompanhamento(valido, sexo, pesos)

    return Sugestao(
        celula=avaliacao.celula,
        custo_km=custo,
        distancia_km=distancia,
        aproximada=aproximada,
        convidados_recentes=convidados_recentes,
        ressalvas=avaliacao.ressalvas,
        acompanhamento=valido,
        aviso=aviso,
    )


def sugerir(
    convidado: Convidado,
    celulas: Iterable[Celula],
    local_do_convidado: Local | None,
    locais_das_celulas: Mapping[str, Local | None],
    convidados_recentes: Mapping[str, int] | None = None,
    pesos: Pesos = Pesos(),
    quantidade: int = 3,
    acompanhamentos: Mapping[str, Acompanhamento] | None = None,
    hoje: date | None = None,
) -> Resultado:
    """Filtra, pontua e devolve as melhores células, com o motivo de cada uma.

    Sem a localização do convidado, nada é sugerido: as células passam
    para `fora_do_limite`, e o Join escolhe depois de conferir o endereço.
    Célula sem localização continua valendo, com a distância desconhecida.

    `locais_das_celulas`, `convidados_recentes` e `acompanhamentos` são
    indexados pelo código da célula. Sem `acompanhamentos` (None), o
    acompanhamento mensal fica desligado; com ele, mesmo vazio, a célula
    que não informou o mês recebe um aviso. Empate no custo é desfeito pelo código, para a
    mesma entrada dar sempre a mesma resposta.
    """
    recentes = convidados_recentes or {}
    mensais = acompanhamentos or {}
    hoje = hoje or date.today()
    triagem = triar(convidado, celulas)
    pontuadas = [
        pontuar(
            avaliacao,
            local_do_convidado,
            locais_das_celulas.get(avaliacao.celula.codigo),
            recentes.get(avaliacao.celula.codigo, 0),
            pesos,
            sexo=convidado.sexo,
            acompanhamento=mensais.get(avaliacao.celula.codigo),
            hoje=hoje,
            usar_acompanhamento=acompanhamentos is not None,
        )
        for avaliacao in [*triagem.aptas, *triagem.com_ressalva]
    ]
    pontuadas.sort(key=lambda s: (s.custo_km, s.celula.codigo))

    def fora_do_limite(s: Sugestao) -> bool:
        longe = s.distancia_km is not None and s.distancia_km > pesos.distancia_maxima_km
        return longe or s.custo_km > pesos.custo_maximo_km

    if local_do_convidado is None:
        return Resultado(fora_do_limite=pontuadas, triagem=triagem, sem_localizacao=True)
    dentro = [s for s in pontuadas if not fora_do_limite(s)]
    fora = [s for s in pontuadas if fora_do_limite(s)]
    return Resultado(sugestoes=dentro[:quantidade], fora_do_limite=fora, triagem=triagem)
