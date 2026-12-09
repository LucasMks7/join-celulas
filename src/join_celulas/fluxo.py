"""O caminho do convidado depois da sugestão: supervisor aprova, troca ou recusa.

As regras ficam aqui, e não no servidor: a tela só traduz um clique numa
destas funções. Assim dá para testar tudo sem navegador, e as telas do
líder e do Join usam as mesmas regras.

O caminho:

1. `encaminhar` manda o convidado para a primeira sugestão ainda não
   tentada. Ela cai na fila dos supervisores da rede daquela célula.
2. O supervisor `aprova` (um clique), `troca` por outra célula que passe
   nos filtros, ou `recusa` com um motivo.
3. Na recusa, o convidado segue para a próxima sugestão, que pode ser de
   outra rede. Sem próxima, vai para a fila do Join.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date

from .banco import Banco, Direcionamento, Situacao
from .modelo import Acompanhamento, Celula, Convidado, Pessoa, Sexo
from .pontuacao import Sugestao, sugerir
from .simulacao import Localiza, simular


class SemPermissao(PermissionError):
    """Quem tentou não supervisiona a célula."""


class MotivoObrigatorio(ValueError):
    pass


class CelulaNaoPermitida(ValueError):
    """A célula escolhida não serve para este convidado."""


class MembrosInvalidos(ValueError):
    pass


# Uma célula passa de 12 e se multiplica; 200 só barra o erro de digitação.
MAXIMO_DE_MEMBROS = 200


@dataclass(frozen=True)
class Encaminhamento:
    """Para onde o convidado foi depois de uma decisão."""

    direcionamento_id: int | None  # None: foi para a fila do Join
    celula: str | None = None
    aprovado: bool = False


def com_vagas_restantes(banco: Banco, celulas: Iterable[Celula]) -> list[Celula]:
    """As células com as vagas que ainda sobram nos últimos 30 dias.

    `vagas` na planilha é quantos convidados novos a célula recebe por
    mês. Ocupam vaga quem espera o supervisor e quem já foi aceito; a
    recusa libera. Sem isso, cada planilha nova veria a célula vazia.
    """
    ocupadas = banco.convidados_recentes()
    return [
        replace(c, vagas=c.vagas - ocupadas.get(c.codigo, 0)) if c.vagas is not None else c
        for c in celulas
    ]


def _tentadas(banco: Banco, convidado_id: int) -> set[str]:
    return {d.celula for d in banco.direcionamentos_do_convidado(convidado_id)}


def encaminhar(banco: Banco, convidado_id: int) -> Encaminhamento:
    """Manda o convidado para a melhor sugestão que ainda não foi tentada."""
    tentadas = _tentadas(banco, convidado_id)
    celulas = {c.codigo: c for c in com_vagas_restantes(banco, banco.celulas(so_ativas=True))}
    for codigo, _custo, _motivo in banco.sugestoes(convidado_id):
        celula = celulas.get(codigo)
        # Desativada ou lotada depois da sugestão: segue para a próxima.
        if codigo in tentadas or celula is None or (celula.vagas is not None and celula.vagas <= 0):
            continue
        return Encaminhamento(banco.direcionar(convidado_id, codigo), codigo)
    return Encaminhamento(None)


def _conferir(banco: Banco, direcionamento_id: int, supervisor: Pessoa) -> tuple[Direcionamento, Celula]:
    direcionamento = banco.direcionamento(direcionamento_id)
    if direcionamento is None:
        raise KeyError(direcionamento_id)
    if not banco.pode_decidir(supervisor.telefone, direcionamento.celula):
        raise SemPermissao(f"{supervisor.nome} não supervisiona a célula {direcionamento.celula} nem a rede dela")
    return direcionamento, banco.celula(direcionamento.celula)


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
        com_vagas_restantes(banco, banco.celulas(so_ativas=True)),
        local,
        banco.locais_das_celulas(),
        banco.convidados_recentes(),
        quantidade=1000,
        acompanhamentos=mensais or None,
        hoje=banco.agora().date(),
    )
    todas = [*resultado.sugestoes, *resultado.fora_do_limite]
    return [s for s in todas if s.celula.codigo not in tentadas][:quantidade]


def trocar(
    banco: Banco, direcionamento_id: int, supervisor: Pessoa, codigo: str, motivo: str | None
) -> Encaminhamento:
    """O supervisor escolhe outra célula para o convidado.

    Se ele também pode decidir pela escolhida (mesma rede), ela já sai
    aprovada: não faz sentido ele aprovar a própria escolha. Senão, vai
    para os supervisores da rede dela.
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
    mesmo = banco.pode_decidir(supervisor.telefone, escolhida.codigo)
    if mesmo:
        banco.mudar_situacao(novo, Situacao.APROVADO, por=supervisor, observacao=f"escolhida por {supervisor.nome}")
    return Encaminhamento(novo, codigo, aprovado=mesmo)



def informar_acompanhamento(
    banco: Banco, codigo: str, lider: Pessoa, membros_ativos: int, precisa_de: Sexo | None
) -> Acompanhamento:
    """O acompanhamento do mês corrente, informado pelo líder da célula.

    Só o líder informa: o auxiliar vê os convidados, mas o retrato da
    célula é responsabilidade de quem a lidera. Informar de novo no mesmo
    mês corrige o anterior.
    """
    celula = banco.celula(codigo)
    if celula is None:
        raise KeyError(codigo)
    if celula.lider.telefone != lider.telefone:
        raise SemPermissao(f"{lider.nome} não lidera a célula {codigo}")
    if not 0 <= membros_ativos <= MAXIMO_DE_MEMBROS:
        raise MembrosInvalidos(f"membros ativos vai de 0 a {MAXIMO_DE_MEMBROS}")
    hoje = banco.agora()
    acompanhamento = Acompanhamento(codigo, date(hoje.year, hoje.month, 1), membros_ativos, precisa_de)
    banco.registrar_acompanhamento(acompanhamento)
    return acompanhamento


@dataclass
class Carga:
    convidados_novos: int = 0
    repetidos: int = 0  # mesmo telefone em 30 dias: a mesma visita
    para_supervisores: int = 0
    para_o_join: int = 0


def receber_convidados(
    banco: Banco,
    convidados: Iterable[Convidado],
    localizador: Localiza,
    ao_avancar: Callable[[str, int, int], None] | None = None,
    celulas: Iterable[Celula] | None = None,
) -> Carga:
    """Sugere e põe cada convidado novo na fila certa, com as células do banco.

    É o que o Join faz com a planilha exportada do formulário. Reaproveita
    a simulação do comando `sugerir`, que reserva as vagas dentro do lote,
    com a carga dos líderes e o acompanhamento mensal que o banco conhece.
    """
    celulas = list(celulas) if celulas is not None else banco.celulas()
    simulacao = simular(
        convidados,
        com_vagas_restantes(banco, celulas),
        localizador,
        banco.convidados_recentes(),
        ao_avancar=ao_avancar,
        acompanhamentos=banco.ultimos_acompanhamentos() or None,
        hoje=banco.agora().date(),
    )
    sem_local = {codigo for codigo, local in banco.locais_das_celulas().items() if local is None}
    banco.importar_celulas(
        [c for c in celulas if c.codigo in sem_local],
        simulacao.locais_das_celulas,
    )

    carga = Carga(repetidos=len(simulacao.repetidos))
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


def carregar(
    banco: Banco,
    convidados: Iterable[Convidado],
    celulas: Iterable[Celula],
    localizador: Localiza,
    acompanhamentos: Iterable[Acompanhamento] = (),
    ao_avancar: Callable[[str, int, int], None] | None = None,
) -> Carga:
    """Importa células e acompanhamentos e depois recebe os convidados."""
    celulas = list(celulas)
    # Primeiro as células, porque o acompanhamento aponta para elas.
    banco.importar_celulas(celulas)
    for a in acompanhamentos:
        banco.registrar_acompanhamento(a)
    return receber_convidados(banco, convidados, localizador, ao_avancar, celulas)


def direcionar_pelo_join(banco: Banco, convidado_id: int, codigo: str) -> Encaminhamento:
    """Uma pessoa do Join escolhe a célula de quem está na fila manual.

    O convidado vai para os supervisores da rede da célula, como qualquer
    outro: o Join escolhe, quem conhece a célula aprova. Se ele esperava
    numa célula cuja rede não tem supervisor, aquele envio se encerra.
    """
    if convidado_id not in {cid for cid, _ in banco.fila_do_join()}:
        raise CelulaNaoPermitida("este convidado não está na fila do Join")
    if codigo not in {s.celula.codigo for s in opcoes(banco, convidado_id, 1000)}:
        raise CelulaNaoPermitida(f"a célula {codigo} não serve para este convidado ou já foi tentada")
    for d in banco.direcionamentos_do_convidado(convidado_id):
        if d.situacao is Situacao.AGUARDANDO_SUPERVISOR:
            banco.mudar_situacao(d.id, Situacao.RECUSADO, observacao=f"o Join escolheu a {codigo}")
    return Encaminhamento(banco.direcionar(convidado_id, codigo), codigo)
