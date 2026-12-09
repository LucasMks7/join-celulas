"""O caminho do convidado depois da sugestão: supervisor aprova, troca ou recusa.

As regras ficam aqui, e não no servidor: a tela só traduz um clique numa
destas funções. Assim dá para testar tudo sem navegador, e as telas do
líder e do Join usam as mesmas regras.

O caminho:

1. `encaminhar` manda o convidado para a primeira sugestão ainda não
   tentada. Ela cai na fila do supervisor daquela célula.
2. O supervisor `aprova` (um clique), `troca` por outra célula que passe
   nos filtros, ou `recusa` com um motivo.
3. Na recusa, o convidado segue para a próxima sugestão, que pode ser de
   outro supervisor. Sem próxima, vai para a fila do Join.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .banco import Banco, Direcionamento, Situacao
from .modelo import Acompanhamento, Celula, Convidado, Pessoa
from .pontuacao import Sugestao, sugerir
from .simulacao import Localiza, simular


class SemPermissao(PermissionError):
    """Quem tentou não supervisiona a célula."""


class MotivoObrigatorio(ValueError):
    pass


class CelulaNaoPermitida(ValueError):
    """A célula escolhida não serve para este convidado."""


@dataclass(frozen=True)
class Encaminhamento:
    """Para onde o convidado foi depois de uma decisão."""

    direcionamento_id: int | None  # None: foi para a fila do Join
    celula: str | None = None
    aprovado: bool = False


def _tentadas(banco: Banco, convidado_id: int) -> set[str]:
    return {d.celula for d in banco.direcionamentos_do_convidado(convidado_id)}


def encaminhar(banco: Banco, convidado_id: int) -> Encaminhamento:
    """Manda o convidado para a melhor sugestão que ainda não foi tentada."""
    tentadas = _tentadas(banco, convidado_id)
    for codigo, _custo, _motivo in banco.sugestoes(convidado_id):
        celula = banco.celula(codigo)
        if codigo in tentadas or celula is None or not celula.ativa:
            continue
        return Encaminhamento(banco.direcionar(convidado_id, codigo), codigo)
    return Encaminhamento(None)


def _conferir(banco: Banco, direcionamento_id: int, supervisor: Pessoa) -> tuple[Direcionamento, Celula]:
    direcionamento = banco.direcionamento(direcionamento_id)
    if direcionamento is None:
        raise KeyError(direcionamento_id)
    celula = banco.celula(direcionamento.celula)
    if celula is None or celula.supervisor is None or celula.supervisor.telefone != supervisor.telefone:
        raise SemPermissao(f"{supervisor.nome} não supervisiona a célula {direcionamento.celula}")
    return direcionamento, celula


def _motivo(motivo: str | None) -> str:
    texto = " ".join((motivo or "").split())
    if not texto:
        raise MotivoObrigatorio("diga o motivo: é com ele que a equipe ajusta as sugestões")
    return texto


def aprovar(banco: Banco, direcionamento_id: int, supervisor: Pessoa) -> None:
    _conferir(banco, direcionamento_id, supervisor)
    banco.mudar_situacao(direcionamento_id, Situacao.APROVADO, por=supervisor)


def recusar(banco: Banco, direcionamento_id: int, supervisor: Pessoa, motivo: str | None) -> Encaminhamento:
    """Recusa e já manda o convidado para a próxima sugestão."""
    direcionamento, _ = _conferir(banco, direcionamento_id, supervisor)
    banco.mudar_situacao(direcionamento_id, Situacao.RECUSADO, por=supervisor, observacao=_motivo(motivo))
    return encaminhar(banco, direcionamento.convidado_id)


def opcoes(banco: Banco, convidado_id: int, quantidade: int = 5) -> list[Sugestao]:
    """As células que passam nos filtros e ainda não foram tentadas, da melhor para a pior.

    Entram também as que passam do limite de distância: quem conhece a
    região pode saber de um caminho que a linha reta não vê.
    """
    encontrado = banco.convidado(convidado_id)
    if encontrado is None:
        raise KeyError(convidado_id)
    convidado, local = encontrado
    tentadas = _tentadas(banco, convidado_id)
    mensais = banco.ultimos_acompanhamentos()
    resultado = sugerir(
        convidado,
        banco.celulas(so_ativas=True),
        local,
        banco.locais_das_celulas(),
        banco.convidados_recentes(),
        quantidade=1000,
        acompanhamentos=mensais or None,
    )
    todas = [*resultado.sugestoes, *resultado.fora_do_limite]
    return [s for s in todas if s.celula.codigo not in tentadas][:quantidade]


def trocar(
    banco: Banco, direcionamento_id: int, supervisor: Pessoa, codigo: str, motivo: str | None
) -> Encaminhamento:
    """O supervisor escolhe outra célula para o convidado.

    Se ele também supervisiona a escolhida, ela já sai aprovada: não faz
    sentido ele aprovar a própria escolha. Senão, vai para o supervisor dela.
    """
    direcionamento, _ = _conferir(banco, direcionamento_id, supervisor)
    texto = _motivo(motivo)
    permitidas = {s.celula.codigo: s.celula for s in opcoes(banco, direcionamento.convidado_id, 1000)}
    escolhida = permitidas.get(codigo)
    if escolhida is None:
        raise CelulaNaoPermitida(f"a célula {codigo} não serve para este convidado ou já foi tentada")

    banco.mudar_situacao(
        direcionamento_id, Situacao.RECUSADO, por=supervisor, observacao=f"trocada pela {codigo}: {texto}"
    )
    novo = banco.direcionar(direcionamento.convidado_id, codigo)
    mesmo = escolhida.supervisor is not None and escolhida.supervisor.telefone == supervisor.telefone
    if mesmo:
        banco.mudar_situacao(novo, Situacao.APROVADO, por=supervisor, observacao=f"escolhida por {supervisor.nome}")
    return Encaminhamento(novo, codigo, aprovado=mesmo)



@dataclass
class Carga:
    convidados_novos: int = 0
    repetidos: int = 0  # mesmo telefone em 30 dias: a mesma visita
    para_supervisores: int = 0
    para_o_join: int = 0


def carregar(
    banco: Banco,
    convidados: Iterable[Convidado],
    celulas: Iterable[Celula],
    localizador: Localiza,
    acompanhamentos: Iterable[Acompanhamento] = (),
    ao_avancar: Callable[[str, int, int], None] | None = None,
) -> Carga:
    """Importa células e convidados, sugere e põe cada convidado novo na fila certa.

    Reaproveita a simulação do comando `sugerir`, que reserva as vagas
    dentro do lote, com a carga dos líderes e o acompanhamento mensal que
    o banco já conhece.
    """
    celulas = list(celulas)
    # Primeiro as células, porque o acompanhamento aponta para elas.
    banco.importar_celulas(celulas)
    for a in acompanhamentos:
        banco.registrar_acompanhamento(a)

    simulacao = simular(
        convidados,
        celulas,
        localizador,
        banco.convidados_recentes(),
        ao_avancar=ao_avancar,
        acompanhamentos=banco.ultimos_acompanhamentos() or None,
    )
    banco.importar_celulas(celulas, simulacao.locais_das_celulas)

    carga = Carga()
    for caso in simulacao.casos:
        convidado_id, novo = banco.salvar_convidado(caso.convidado, caso.local)
        if not novo:
            carga.repetidos += 1
            continue
        carga.convidados_novos += 1
        banco.guardar_sugestoes(convidado_id, caso.resultado)
        if encaminhar(banco, convidado_id).direcionamento_id is None:
            carga.para_o_join += 1
        else:
            carga.para_supervisores += 1
    return carga
