"""Os dados de um convidado, já validados.

As opções seguem o formulário de integração. Cada valor fechado vira um
Enum: assim um erro de digitação no código quebra na hora, e não numa
comparação de texto que silenciosamente nunca dá verdadeiro.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from enum import Enum


class Sexo(Enum):
    FEMININO = "feminino"
    MASCULINO = "masculino"


class Publico(Enum):
    """A "faixa etária" do formulário.

    No formulário, ela mistura idade, estado civil e situação ("com
    filhos", "só mulheres"). Por isso o nome aqui é público: é o que a
    célula declara que atende.
    """

    CRIANCA = "crianca"  # 3 a 10 anos
    SUB13 = "sub13"  # 11 a 13 anos
    ADOLESCENTE = "adolescente"  # 14 a 17 anos
    JOVEM_SOLTEIRO = "jovem_solteiro"  # 18 a 25 anos
    JOVEM_CASADO = "jovem_casado"  # 18 a 25 anos
    ADULTO_SOLTEIRO = "adulto_solteiro"  # mais de 25 anos
    ADULTO_CASADO = "adulto_casado"  # mais de 25 anos
    MELHOR_IDADE = "melhor_idade"  # mais de 60 anos
    ADULTO_COM_FILHOS = "adulto_com_filhos"
    MULHERES = "mulheres"  # quer célula só de mulheres

    @property
    def rotulo(self) -> str:
        return _ROTULOS_DE_PUBLICO[self]


class Dia(Enum):
    """Dias de célula: de segunda a sexta.

    Células não acontecem no fim de semana, e o formulário também só
    oferece esses dias.
    """

    SEGUNDA = "segunda"
    TERCA = "terca"
    QUARTA = "quarta"
    QUINTA = "quinta"
    SEXTA = "sexta"

    @property
    def rotulo(self) -> str:
        return _ROTULOS_DE_DIA[self]


_ROTULOS_DE_PUBLICO = {
    Publico.CRIANCA: "crianças",
    Publico.SUB13: "sub 13",
    Publico.ADOLESCENTE: "adolescentes",
    Publico.JOVEM_SOLTEIRO: "jovens solteiros",
    Publico.JOVEM_CASADO: "jovens casados",
    Publico.ADULTO_SOLTEIRO: "adultos solteiros",
    Publico.ADULTO_CASADO: "adultos casados",
    Publico.MELHOR_IDADE: "melhor idade",
    Publico.ADULTO_COM_FILHOS: "adultos com filhos",
    Publico.MULHERES: "mulheres",
}
_ROTULOS_DE_DIA = {
    Dia.SEGUNDA: "segunda",
    Dia.TERCA: "terça",
    Dia.QUARTA: "quarta",
    Dia.QUINTA: "quinta",
    Dia.SEXTA: "sexta",
}


@dataclass(frozen=True)
class Convidado:
    """Um convidado pronto para ser direcionado.

    `dias` vazio quer dizer "não tenho preferência": qualquer dia serve.
    `telefone` fica no formato internacional (+5521987654321), que é o
    que o link do WhatsApp aceita.
    """

    nome: str
    telefone: str
    sexo: Sexo
    endereco: str
    bairro: str
    cidade: str
    publico: Publico
    culto: str
    dias: frozenset[Dia]
    email: str | None = None
    cep: str | None = None
    cadastrado_em: datetime | None = None

    @property
    def aceita_qualquer_dia(self) -> bool:
        return not self.dias


@dataclass(frozen=True)
class Pessoa:
    """Alguém da liderança: líder ou supervisor."""

    nome: str
    telefone: str
    email: str | None = None


@dataclass(frozen=True)
class Celula:
    """Uma célula e o que ela oferece a quem chega.

    `publicos` diz quem a célula recebe; uma célula de casais pode
    aceitar jovens e adultos casados, por exemplo. `so_para` restringe
    pelo sexo (célula só de mulheres ou só de homens); None aceita
    todos. `vagas` None quer dizer sem limite declarado.

    A hierarquia é rede → setor → célula → líder. Os supervisores do
    setor aprovam os convidados enviados a qualquer célula dele;
    `supervisor` é o que veio na linha da planilha. Distrito e área ainda
    não entram: não mudam quem aprova.
    """

    codigo: str
    nome: str
    campus: str
    dia: Dia
    horario: time
    endereco: str
    bairro: str
    cidade: str
    publicos: frozenset[Publico]
    lider: Pessoa
    supervisor: Pessoa | None = None
    cep: str | None = None
    so_para: Sexo | None = None
    vagas: int | None = None
    ativa: bool = True
    rede: str | None = None
    setor: str | None = None


@dataclass(frozen=True)
class Acompanhamento:
    """O que o líder informa no começo de cada mês.

    `precisa_de` é o sexo que a célula mais precisa receber, para
    equilibrar o grupo. Pesa na ordem das sugestões, mas não exclui
    ninguém. None quer dizer sem preferência.
    """

    celula: str
    mes: date  # Sempre o dia 1 do mês.
    membros_ativos: int
    precisa_de: Sexo | None = None
    informado_em: datetime | None = None
