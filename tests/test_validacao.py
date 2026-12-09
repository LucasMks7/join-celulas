"""Testes da validação do formulário. Todos os dados são inventados."""

import pytest

from join_celulas.modelo import Dia, Publico, Sexo
from join_celulas.validacao import (
    DadosInvalidos,
    convidado_do_formulario,
    normalizar_cep,
    normalizar_dias,
    normalizar_email,
    normalizar_publico,
    normalizar_sexo,
    normalizar_telefone,
    simplificar,
)


def formulario(**trocas):
    """Um formulário válido, com os campos trocados quando pedido."""
    campos = {
        "nome": "  Maria   da Silva ",
        "email": "Maria.Silva@Exemplo.com",
        "telefone": "(21) 98765-4321",
        "sexo": "Feminino",
        "endereco": "Rua das Flores, 100, apto 201",
        "bairro": "Recreio",
        "cidade": "Rio de Janeiro",
        "cep": "22790000",
        "faixa_etaria": "Jovens casados (18 à 25 anos)",
        "culto": "Culto Domingo 11:00h",
        "dias": ["terça", "quinta"],
    }
    campos.update(trocas)
    return campos


class TestSimplificar:
    def test_tira_acento_maiuscula_e_espacos(self):
        assert simplificar("  Terça-Feira   à  NOITE ") == "terca-feira a noite"


class TestTelefone:
    @pytest.mark.parametrize(
        "digitado",
        [
            "(21) 98765-4321",
            "21987654321",
            "21 9 8765 4321",
            "+55 21 98765-4321",
            "5521987654321",
            "021 98765-4321",
        ],
    )
    def test_formatos_comuns_do_mesmo_celular(self, digitado):
        assert normalizar_telefone(digitado) == "+5521987654321"

    def test_fixo(self):
        assert normalizar_telefone("(21) 2345-6789") == "+552123456789"

    def test_ddd_55_nao_e_confundido_com_o_codigo_do_pais(self):
        assert normalizar_telefone("(55) 99123-4567") == "+5555991234567"

    @pytest.mark.parametrize(
        ("digitado", "trecho"),
        [
            ("", "obrigatório"),
            (None, "obrigatório"),
            ("98765-4321", "DDD"),
            ("(01) 2345-6789", "DDD 01"),
            # Nenhum DDD começa com 0: 11 dígitos com 0 na frente são 0 + DDD + fixo.
            ("(01) 98765-4321", "falta o 9"),
            ("(21) 88765-4321", "começa com 9"),
            ("(21) 8765-4321", "falta o 9"),
            ("219876543210000", "DDD e o número"),
        ],
    )
    def test_recusa_com_mensagem_clara(self, digitado, trecho):
        with pytest.raises(ValueError, match=trecho):
            normalizar_telefone(digitado)


class TestCep:
    @pytest.mark.parametrize("digitado", ["22790-000", "22790000", "22.790-000", " 22790 000 "])
    def test_formata(self, digitado):
        assert normalizar_cep(digitado) == "22790-000"

    @pytest.mark.parametrize("vazio", [None, "", "   "])
    def test_opcional(self, vazio):
        assert normalizar_cep(vazio) is None

    def test_recusa_tamanho_errado(self):
        with pytest.raises(ValueError, match="8 dígitos"):
            normalizar_cep("2279-000")


class TestEmail:
    def test_minusculas_e_sem_espacos(self):
        assert normalizar_email("  Ana@Exemplo.COM ") == "ana@exemplo.com"

    def test_opcional(self):
        assert normalizar_email("") is None

    @pytest.mark.parametrize("digitado", ["ana", "ana@exemplo", "21987654321", "ana @exemplo.com"])
    def test_recusa_formato(self, digitado):
        with pytest.raises(ValueError):
            normalizar_email(digitado)


class TestSexo:
    @pytest.mark.parametrize(("digitado", "esperado"), [
        ("Feminino", Sexo.FEMININO),
        ("F", Sexo.FEMININO),
        (" masculino ", Sexo.MASCULINO),
    ])
    def test_aceita(self, digitado, esperado):
        assert normalizar_sexo(digitado) is esperado

    def test_recusa(self):
        with pytest.raises(ValueError):
            normalizar_sexo("")


class TestPublico:
    # O texto exato de cada opção do formulário, inclusive a grafia "Mulherers".
    @pytest.mark.parametrize(("opcao", "esperado"), [
        ("Criança (03 à 10 anos)", Publico.CRIANCA),
        ("Sub 13 (11 à 13 anos)", Publico.SUB13),
        ("Adolescente (14 à 17 anos)", Publico.ADOLESCENTE),
        ("Jovens solteiros (18 à 25 anos)", Publico.JOVEM_SOLTEIRO),
        ("Jovens casados (18 à 25 anos)", Publico.JOVEM_CASADO),
        ("Adultos solteiros (+ 25 anos)", Publico.ADULTO_SOLTEIRO),
        ("Adultos casados (+ 25 anos)", Publico.ADULTO_CASADO),
        ("Adulto (+ 60 anos)", Publico.MELHOR_IDADE),
        ("Adulto com Kids", Publico.ADULTO_COM_FILHOS),
        ("Mulherers (célula somente de mulheres)", Publico.MULHERES),
    ])
    def test_cada_opcao_do_formulario(self, opcao, esperado):
        assert normalizar_publico(opcao) is esperado

    def test_aceita_o_nome_interno(self):
        assert normalizar_publico("jovem_casado") is Publico.JOVEM_CASADO

    def test_recusa_desconhecida(self):
        with pytest.raises(ValueError, match="desconhecida"):
            normalizar_publico("Terceira idade avançada")


class TestDias:
    def test_caixas_marcadas(self):
        assert normalizar_dias(["segunda", "quarta"]) == {Dia.SEGUNDA, Dia.QUARTA}

    def test_texto_de_planilha(self):
        assert normalizar_dias("Terça-feira, Quinta e sexta") == {
            Dia.TERCA,
            Dia.QUINTA,
            Dia.SEXTA,
        }

    @pytest.mark.parametrize("sem", ["não tenho preferência", "", None, ["segunda", "Não tenho preferência"]])
    def test_sem_preferencia_vira_qualquer_dia(self, sem):
        assert normalizar_dias(sem) == frozenset()

    def test_recusa_dia_desconhecido(self):
        with pytest.raises(ValueError, match="feriado"):
            normalizar_dias("segunda, feriado")


class TestConvidadoDoFormulario:
    def test_monta_o_convidado_limpo(self):
        convidado = convidado_do_formulario(formulario())
        assert convidado.nome == "Maria da Silva"
        assert convidado.email == "maria.silva@exemplo.com"
        assert convidado.telefone == "+5521987654321"
        assert convidado.sexo is Sexo.FEMININO
        assert convidado.cep == "22790-000"
        assert convidado.publico is Publico.JOVEM_CASADO
        assert convidado.dias == {Dia.TERCA, Dia.QUINTA}
        assert not convidado.aceita_qualquer_dia

    def test_campos_opcionais_vazios(self):
        convidado = convidado_do_formulario(formulario(email="", cep=None))
        assert convidado.email is None
        assert convidado.cep is None

    def test_junta_todos_os_problemas(self):
        with pytest.raises(DadosInvalidos) as erro:
            convidado_do_formulario(formulario(telefone="123", bairro="", faixa_etaria="?"))
        assert set(erro.value.problemas) == {"telefone", "bairro", "faixa_etaria"}
        assert "bairro: obrigatório" in str(erro.value)

    def test_campo_ausente_conta_como_vazio(self):
        campos = formulario()
        del campos["nome"]
        with pytest.raises(DadosInvalidos) as erro:
            convidado_do_formulario(campos)
        assert erro.value.problemas == {"nome": "obrigatório"}
