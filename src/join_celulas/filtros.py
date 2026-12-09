"""Separa, para um convidado, as células aptas, as com ressalva e as eliminadas.

Dois tipos de regra:

- **Rígida:** a célula é impossível. Inativa, sem vaga, restrita a outro
  sexo ou com público incompatível.
- **Flexível:** a célula serve, mas com um porém que a equipe precisa
  ver. Dia fora dos preferidos (o formulário pergunta "preferência",
  não "só posso") ou público vizinho (jovem casado em célula de
  adultos casados).

Toda decisão traz o motivo por escrito. Uma célula eliminada mostra
todas as regras que a eliminaram, não só a primeira: quem ajusta a
planilha vê de uma vez o que mudar.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum

from .localizacao import mesma_cidade, normalizar_cidade
from .modelo import Celula, Convidado, Dia, Publico, Sexo

P = Publico

# Para cada público do convidado, os públicos de célula que servem com
# ressalva quando não há célula do público exato. Crianças e sub 13 só
# vão para células de menores. Adolescentes de 16 e 17 anos frequentam
# células de jovens (Lucas, 09/12); como o formulário só diz "14 a 17",
# a ressalva pede para conferir a idade. "Mulheres" é o público de quem
# pediu célula só de mulheres: se não houver, uma mista de adultos serve.
# Ponto de ajuste: a equipe do Join pode mudar esta tabela com o uso.
VIZINHOS: dict[Publico, frozenset[Publico]] = {
    P.CRIANCA: frozenset(),
    P.SUB13: frozenset({P.ADOLESCENTE}),
    P.ADOLESCENTE: frozenset({P.SUB13, P.JOVEM_SOLTEIRO}),
    P.JOVEM_SOLTEIRO: frozenset({P.ADULTO_SOLTEIRO}),
    P.JOVEM_CASADO: frozenset({P.ADULTO_CASADO, P.ADULTO_COM_FILHOS}),
    P.ADULTO_SOLTEIRO: frozenset({P.JOVEM_SOLTEIRO, P.MELHOR_IDADE}),
    P.ADULTO_CASADO: frozenset({P.JOVEM_CASADO, P.ADULTO_COM_FILHOS, P.MELHOR_IDADE}),
    P.MELHOR_IDADE: frozenset({P.ADULTO_CASADO, P.ADULTO_SOLTEIRO}),
    P.ADULTO_COM_FILHOS: frozenset({P.ADULTO_CASADO, P.JOVEM_CASADO}),
    P.MULHERES: frozenset(
        {P.ADULTO_SOLTEIRO, P.ADULTO_CASADO, P.JOVEM_SOLTEIRO, P.JOVEM_CASADO,
         P.ADULTO_COM_FILHOS, P.MELHOR_IDADE}
    ),
}

# O que a equipe precisa conferir antes de aprovar certas combinações.
CONFERIR: dict[tuple[Publico, Publico], str] = {
    (P.ADOLESCENTE, P.JOVEM_SOLTEIRO): "conferir se tem 16 ou 17 anos",
}

_SEXO_DA_CELULA = {Sexo.FEMININO: "só de mulheres", Sexo.MASCULINO: "só de homens"}


class TipoDeRessalva(Enum):
    PUBLICO = "publico"
    DIA = "dia"
    CIDADE = "cidade"


@dataclass(frozen=True)
class Ressalva:
    """Um porém da célula. O tipo decide o peso na hora de ordenar."""

    tipo: TipoDeRessalva
    texto: str

    def __str__(self) -> str:
        return self.texto


@dataclass(frozen=True)
class Avaliacao:
    """O que uma célula é para um convidado."""

    celula: Celula
    eliminada_por: tuple[str, ...] = ()
    ressalvas: tuple[Ressalva, ...] = ()

    @property
    def apta(self) -> bool:
        return not self.eliminada_por and not self.ressalvas


@dataclass
class Triagem:
    """As células de um convidado, em três grupos."""

    aptas: list[Avaliacao] = field(default_factory=list)
    com_ressalva: list[Avaliacao] = field(default_factory=list)
    eliminadas: list[Avaliacao] = field(default_factory=list)

    @property
    def sem_opcao(self) -> bool:
        """Nenhuma célula serve: o convidado vai para a fila manual."""
        return not self.aptas and not self.com_ressalva


def _publico(convidado: Convidado, celula: Celula) -> tuple[str | None, Ressalva | None]:
    """(eliminação, ressalva) da regra de público."""
    if convidado.publico in celula.publicos:
        return None, None
    # Quem marcou "Mulheres" pediu célula só de mulheres: a de adultas é a
    # resposta exata, não um público próximo. Menores continuam de fora.
    if (
        convidado.publico is P.MULHERES
        and celula.so_para is Sexo.FEMININO
        and VIZINHOS[P.MULHERES] & celula.publicos
    ):
        return None, None
    recebe = ", ".join(sorted(p.rotulo for p in celula.publicos))
    vizinhos = VIZINHOS[convidado.publico] & celula.publicos
    if vizinhos:
        texto = f"público próximo: {convidado.publico.rotulo} numa célula de {recebe}"
        avisos = sorted({CONFERIR[(convidado.publico, v)] for v in vizinhos if (convidado.publico, v) in CONFERIR})
        if avisos:
            texto += f" ({'; '.join(avisos)})"
        return None, Ressalva(TipoDeRessalva.PUBLICO, texto)
    return f"recebe {recebe}, não {convidado.publico.rotulo}", None


def _dia(convidado: Convidado, celula: Celula) -> Ressalva | None:
    """Ressalva quando o dia da célula não está entre os preferidos."""
    if convidado.aceita_qualquer_dia or celula.dia in convidado.dias:
        return None
    preferidos = ", ".join(d.rotulo for d in Dia if d in convidado.dias)
    return Ressalva(
        TipoDeRessalva.DIA,
        f"{celula.dia.rotulo} não está entre os dias preferidos ({preferidos})",
    )


def avaliar(convidado: Convidado, celula: Celula) -> Avaliacao:
    """Aplica todas as regras e junta os motivos."""
    eliminada_por: list[str] = []
    ressalvas: list[Ressalva] = []

    if not celula.ativa:
        eliminada_por.append("célula inativa")
    if celula.vagas is not None and celula.vagas <= 0:
        eliminada_por.append("sem vagas")
    if celula.so_para is not None and celula.so_para != convidado.sexo:
        eliminada_por.append(f"célula {_SEXO_DA_CELULA[celula.so_para]}")

    elimina, ressalva = _publico(convidado, celula)
    if elimina:
        eliminada_por.append(elimina)
    if ressalva:
        ressalvas.append(ressalva)

    if ressalva_do_dia := _dia(convidado, celula):
        ressalvas.append(ressalva_do_dia)

    # Distância em linha reta não enxerga baía nem ponte: Botafogo e
    # Icaraí ficam a 10 km no mapa e bem mais longe na prática. Outra
    # cidade vira ressalva, não eliminação, por causa dos bairros de divisa.
    if not mesma_cidade(convidado.cidade, celula.cidade):
        ressalvas.append(
            Ressalva(TipoDeRessalva.CIDADE, f"fica em {normalizar_cidade(celula.cidade)}, outra cidade")
        )

    return Avaliacao(celula, tuple(eliminada_por), tuple(ressalvas))


def triar(convidado: Convidado, celulas: Iterable[Celula]) -> Triagem:
    """Avalia todas as células e separa nos três grupos."""
    triagem = Triagem()
    for celula in celulas:
        avaliacao = avaliar(convidado, celula)
        if avaliacao.eliminada_por:
            triagem.eliminadas.append(avaliacao)
        elif avaliacao.ressalvas:
            triagem.com_ressalva.append(avaliacao)
        else:
            triagem.aptas.append(avaliacao)
    return triagem
