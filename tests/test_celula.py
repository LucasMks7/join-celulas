"""Validação de uma linha da planilha de células. Dados inventados."""

from datetime import time

import pytest

from join_celulas.modelo import Dia, Pessoa, Publico, Sexo
from join_celulas.validacao import (
    DadosInvalidos,
    celula_da_planilha,
    normalizar_ativa,
    normalizar_dia,
    normalizar_horario,
    normalizar_publicos,
    normalizar_so_para,
    normalizar_vagas,
)


def linha(**trocas):
    campos = {
        "codigo": "C01",
        "nome": "Casais do Recreio",
        "campus": "Sede",
        "dia": "Terça-feira",
        "horario": "20h",
        "endereco": "Rua Fictícia, 50",
        "bairro": "Recreio dos Bandeirantes",
        "cidade": "Rio de Janeiro",
        "cep": "",
        "publicos": "jovem_casado; Adultos casados (+ 25 anos)",
        "so_para": "",
        "vagas": "5",
        "ativa": "sim",
        "lider_nome": "Marcos Líder",
        "lider_telefone": "(21) 90000-1001",
        "lider_email": "",
        "supervisor_nome": "Paula Supervisora",
        "supervisor_telefone": "(21) 90000-2001",
        "supervisor_email": "Paula@Exemplo.com",
        "rede": "Rede Azul",
        "setor": "Setor Oeste",
    }
    campos.update(trocas)
    return campos


class TestCampos:
    @pytest.mark.parametrize(("digitado", "esperado"), [
        ("19:30", time(19, 30)),
        ("19h30", time(19, 30)),
        ("19h30min", time(19, 30)),
        ("19h", time(19, 0)),
        ("7", time(7, 0)),
    ])
    def test_horario(self, digitado, esperado):
        assert normalizar_horario(digitado) == esperado

    @pytest.mark.parametrize("digitado", ["", "25:00", "19:75", "noite"])
    def test_horario_recusado(self, digitado):
        with pytest.raises(ValueError):
            normalizar_horario(digitado)

    def test_dia_unico(self):
        assert normalizar_dia("Sexta-feira") is Dia.SEXTA

    @pytest.mark.parametrize("digitado", ["sábado", "Domingo"])
    def test_fim_de_semana_nao_tem_celula(self, digitado):
        with pytest.raises(ValueError, match="segunda a sexta"):
            normalizar_dia(digitado)

    @pytest.mark.parametrize("digitado", ["", "terça e quinta", "não tenho preferência"])
    def test_celula_tem_um_dia(self, digitado):
        with pytest.raises(ValueError, match="um dia"):
            normalizar_dia(digitado)

    def test_publicos_misturam_nome_interno_e_texto_do_formulario(self):
        assert normalizar_publicos("jovem_casado, Adultos casados (+ 25 anos)") == {
            Publico.JOVEM_CASADO,
            Publico.ADULTO_CASADO,
        }

    def test_publicos_obrigatorios(self):
        with pytest.raises(ValueError, match="pelo menos um"):
            normalizar_publicos(" ; ")

    @pytest.mark.parametrize(("digitado", "esperado"), [
        ("", None),
        ("misto", None),
        ("Mulheres", Sexo.FEMININO),
        ("homens", Sexo.MASCULINO),
    ])
    def test_so_para(self, digitado, esperado):
        assert normalizar_so_para(digitado) is esperado

    def test_vagas(self):
        assert normalizar_vagas("") is None
        assert normalizar_vagas(" 0 ") == 0
        with pytest.raises(ValueError):
            normalizar_vagas("-1")

    @pytest.mark.parametrize(("digitado", "esperado"), [
        ("", True), ("Sim", True), ("não", False), ("inativa", False),
    ])
    def test_ativa(self, digitado, esperado):
        assert normalizar_ativa(digitado) is esperado


class TestCelulaDaPlanilha:
    def test_monta_a_celula(self):
        celula = celula_da_planilha(linha())
        assert celula.codigo == "C01"
        assert celula.dia is Dia.TERCA
        assert celula.horario == time(20, 0)
        assert celula.publicos == {Publico.JOVEM_CASADO, Publico.ADULTO_CASADO}
        assert celula.so_para is None
        assert celula.vagas == 5
        assert celula.ativa
        assert celula.lider == Pessoa("Marcos Líder", "+5521900001001")
        assert celula.supervisor == Pessoa(
            "Paula Supervisora", "+5521900002001", "paula@exemplo.com"
        )

    def test_sem_supervisor(self):
        celula = celula_da_planilha(linha(supervisor_nome="", supervisor_telefone="", supervisor_email=""))
        assert celula.supervisor is None

    def test_supervisor_precisa_de_telefone(self):
        with pytest.raises(DadosInvalidos) as erro:
            celula_da_planilha(linha(supervisor_telefone=""))
        assert "supervisor_telefone" in erro.value.problemas

    def test_setor_e_rede(self):
        celula = celula_da_planilha(linha())
        assert (celula.rede, celula.setor) == ("Rede Azul", "Setor Oeste")

    def test_planilha_sem_setor_usa_a_rede_como_setor(self):
        # Planilhas anteriores à sessão 72: o supervisor cuidava da rede inteira.
        assert celula_da_planilha(linha(setor="")).setor == "Rede Azul"

    def test_supervisor_precisa_de_setor(self):
        with pytest.raises(DadosInvalidos) as erro:
            celula_da_planilha(linha(rede="", setor=""))
        assert "setor" in erro.value.problemas

    def test_junta_os_problemas(self):
        with pytest.raises(DadosInvalidos) as erro:
            celula_da_planilha(linha(dia="", lider_telefone="123", publicos=""))
        assert set(erro.value.problemas) == {"dia", "lider_telefone", "publicos"}
