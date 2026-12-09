"""Transforma o que foi digitado no formulário em um Convidado.

Cada `normalizar_*` recebe o texto cru e devolve o valor limpo, ou lança
ValueError com uma mensagem que a equipe do Join entende. A função
`convidado_do_formulario` chama todas e junta os problemas, em vez de
parar no primeiro: quem corrige o cadastro vê tudo de uma vez.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from datetime import datetime

from .modelo import Convidado, Dia, Publico, Sexo


class DadosInvalidos(ValueError):
    """Um ou mais campos do formulário não puderam ser aceitos."""

    def __init__(self, problemas: dict[str, str]):
        self.problemas = problemas
        lista = "; ".join(f"{campo}: {msg}" for campo, msg in problemas.items())
        super().__init__(f"Dados inválidos ({lista})")


def simplificar(texto: str) -> str:
    """Minúsculas, sem acento e com um espaço só entre as palavras.

    Serve para comparar o que a pessoa digitou ("Terça-Feira ") com o
    que o programa espera ("terca-feira").
    """
    sem_acento = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().split())


def _texto_obrigatorio(valor: str | None, minimo: int = 2) -> str:
    texto = " ".join((valor or "").split())
    if not texto:
        raise ValueError("obrigatório")
    if len(texto) < minimo:
        raise ValueError(f"precisa de pelo menos {minimo} letras")
    return texto


def normalizar_nome(valor: str | None) -> str:
    return _texto_obrigatorio(valor)


# Os DDDs brasileiros vão de 11 a 99 e nenhum tem zero.
_DDD = re.compile(r"[1-9]{2}")


def normalizar_telefone(valor: str | None) -> str:
    """Telefone brasileiro no formato +55 DDD número, só com dígitos.

    Aceita o que as pessoas costumam digitar: parênteses, traços,
    espaços, o +55 na frente e o zero do DDD ("021"). Celular tem 9
    dígitos e começa com 9; fixo tem 8 e começa com 2 a 5.
    """
    digitos = re.sub(r"\D", "", valor or "")
    if not digitos:
        raise ValueError("obrigatório")
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) in (11, 12) and digitos.startswith("0"):
        digitos = digitos[1:]
    if len(digitos) not in (10, 11):
        raise ValueError("informe o DDD e o número, como (21) 98765-4321")
    ddd, numero = digitos[:2], digitos[2:]
    if not _DDD.fullmatch(ddd):
        raise ValueError(f"DDD {ddd} não existe")
    if len(numero) == 9 and numero[0] != "9":
        raise ValueError("celular com 9 dígitos começa com 9")
    if len(numero) == 8 and numero[0] not in "2345":
        raise ValueError("número de 8 dígitos não parece fixo; falta o 9 do celular?")
    return f"+55{ddd}{numero}"


def normalizar_cep(valor: str | None) -> str | None:
    """CEP no formato 00000-000. O campo é opcional: vazio vira None."""
    if not (valor or "").strip():
        return None
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) != 8:
        raise ValueError("o CEP tem 8 dígitos, como 22790-000")
    return f"{digitos[:5]}-{digitos[5:]}"


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def normalizar_email(valor: str | None) -> str | None:
    """E-mail em minúsculas. Opcional: vazio vira None.

    A conferência é de formato, não de existência: só garantir que não
    foi digitado o telefone ou o nome no lugar.
    """
    texto = (valor or "").strip().lower()
    if not texto:
        return None
    if not _EMAIL.fullmatch(texto):
        raise ValueError("e-mail incompleto, como nome@exemplo.com")
    return texto


def normalizar_sexo(valor: str | None) -> Sexo:
    texto = simplificar(valor or "")
    if texto in ("feminino", "f"):
        return Sexo.FEMININO
    if texto in ("masculino", "m"):
        return Sexo.MASCULINO
    raise ValueError("escolha Feminino ou Masculino")


# A ordem importa: "adulto com kids" e "adulto (+ 60)" precisam ser
# reconhecidos antes de qualquer regra mais genérica de adulto.
_PUBLICOS: list[tuple[re.Pattern[str], Publico]] = [
    (re.compile(r"^crianca"), Publico.CRIANCA),
    (re.compile(r"^sub ?13"), Publico.SUB13),
    (re.compile(r"^adolescente"), Publico.ADOLESCENTE),
    (re.compile(r"^jove(m|ns) solteir"), Publico.JOVEM_SOLTEIRO),
    (re.compile(r"^jove(m|ns) casad"), Publico.JOVEM_CASADO),
    (re.compile(r"^adultos? com (kids|filhos)"), Publico.ADULTO_COM_FILHOS),
    (re.compile(r"^adultos? solteir"), Publico.ADULTO_SOLTEIRO),
    (re.compile(r"^adultos? casad"), Publico.ADULTO_CASADO),
    (re.compile(r"60|^melhor idade"), Publico.MELHOR_IDADE),
    # O formulário escreve "Mulherers"; "mulher" pega as duas grafias.
    (re.compile(r"^mulher"), Publico.MULHERES),
]


def normalizar_publico(valor: str | None) -> Publico:
    """A opção de faixa etária do formulário, ou o nome do Enum."""
    texto = simplificar(valor or "")
    if not texto:
        raise ValueError("obrigatório")
    try:
        return Publico(texto)
    except ValueError:
        pass
    for padrao, publico in _PUBLICOS:
        if padrao.search(texto):
            return publico
    raise ValueError(f"faixa etária desconhecida: {valor!r}")


_DIAS = {
    "segunda": Dia.SEGUNDA,
    "terca": Dia.TERCA,
    "quarta": Dia.QUARTA,
    "quinta": Dia.QUINTA,
    "sexta": Dia.SEXTA,
    "sabado": Dia.SABADO,
    "domingo": Dia.DOMINGO,
}
_SEM_PREFERENCIA = ("nao tenho preferencia", "sem preferencia", "qualquer dia")


def normalizar_dias(valor: str | Iterable[str] | None) -> frozenset[Dia]:
    """Os dias preferidos. Conjunto vazio quer dizer qualquer dia.

    Aceita a lista de caixas marcadas ou o texto de uma planilha
    ("segunda, quarta e sexta"). Quem marca "não tenho preferência"
    junto com algum dia disse que qualquer dia serve: vale o vazio.
    Campo vazio também vale como sem preferência, porque para escolher
    a célula dá no mesmo e não trava o cadastro.
    """
    if valor is None:
        return frozenset()
    if isinstance(valor, str):
        partes = re.split(r"[,;/]|\s+e\s+", valor)
    else:
        partes = list(valor)

    dias: set[Dia] = set()
    for parte in partes:
        texto = simplificar(parte).removesuffix("-feira").removesuffix(" feira")
        if not texto:
            continue
        if texto in _SEM_PREFERENCIA:
            return frozenset()
        if texto not in _DIAS:
            raise ValueError(f"dia desconhecido: {parte.strip()!r}")
        dias.add(_DIAS[texto])
    return frozenset(dias)


def convidado_do_formulario(
    campos: Mapping[str, object], cadastrado_em: datetime | None = None
) -> Convidado:
    """Valida todos os campos e monta o Convidado.

    As chaves são: nome, email, telefone, sexo, endereco, bairro,
    cidade, cep, faixa_etaria, culto e dias. Se algum campo falhar,
    lança DadosInvalidos com todos os problemas encontrados.
    """
    regras = {
        "nome": normalizar_nome,
        "email": normalizar_email,
        "telefone": normalizar_telefone,
        "sexo": normalizar_sexo,
        "endereco": _texto_obrigatorio,
        "bairro": _texto_obrigatorio,
        "cidade": _texto_obrigatorio,
        "cep": normalizar_cep,
        "faixa_etaria": normalizar_publico,
        "culto": _texto_obrigatorio,
        "dias": normalizar_dias,
    }
    valores: dict[str, object] = {}
    problemas: dict[str, str] = {}
    for campo, regra in regras.items():
        try:
            valores[campo] = regra(campos.get(campo))
        except ValueError as erro:
            problemas[campo] = str(erro)
    if problemas:
        raise DadosInvalidos(problemas)

    return Convidado(
        nome=valores["nome"],
        telefone=valores["telefone"],
        sexo=valores["sexo"],
        endereco=valores["endereco"],
        bairro=valores["bairro"],
        cidade=valores["cidade"],
        publico=valores["faixa_etaria"],
        culto=valores["culto"],
        dias=valores["dias"],
        email=valores["email"],
        cep=valores["cep"],
        cadastrado_em=cadastrado_em,
    )
