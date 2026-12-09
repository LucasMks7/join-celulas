"""Leitura dos CSV de convidados e células. Dados inventados."""

from datetime import date, datetime
from pathlib import Path

import pytest

from join_celulas.cli import main
from join_celulas.modelo import Publico, Sexo
from join_celulas.planilha import (
    PlanilhaInvalida,
    decodificar,
    ler_acompanhamentos,
    ler_acompanhamentos_de_texto,
    ler_celulas,
    ler_celulas_de_texto,
    ler_convidados,
    ler_convidados_de_texto,
    ler_data,
    mapear_colunas,
    COLUNAS_DO_CONVIDADO,
)
from join_celulas.validacao import DadosInvalidos

EXEMPLOS = Path(__file__).parent.parent / "exemplos"

# Cabeçalho com o texto das perguntas do formulário, como numa exportação.
CABECALHO_DO_FORMULARIO = (
    "Nome Completo;E-MAIL;TELEFONE COM (DDD);Sexo;"
    "Qual seu endereço? (Rua, número e complemento);Bairro;Cidade;"
    "CEP (Exemplo.: XXXXX-XXX);Faixa Etária;Informe o Culto;"
    "Preferência em algum dia da Semana? (escreva mais de 1 opção)"
)
LINHA_BOA = (
    "Ana Exemplo;;(21) 90000-0001;Feminino;Rua Fictícia, 10;Recreio;"
    "Rio de Janeiro;;Jovens casados (18 à 25 anos);Culto Domingo 11:00h;terça"
)


class TestColunas:
    def test_perguntas_do_formulario_viram_campos(self):
        posicoes = mapear_colunas(CABECALHO_DO_FORMULARIO.split(";"), COLUNAS_DO_CONVIDADO)
        assert posicoes == {
            "nome": 0, "email": 1, "telefone": 2, "sexo": 3, "endereco": 4,
            "bairro": 5, "cidade": 6, "cep": 7, "faixa_etaria": 8, "culto": 9, "dias": 10,
        }

    def test_nomes_internos_tambem_valem(self):
        cabecalho = ["nome", "telefone", "faixa_etaria", "bairro", "cadastrado_em"]
        posicoes = mapear_colunas(cabecalho, COLUNAS_DO_CONVIDADO)
        assert posicoes["faixa_etaria"] == 2
        assert posicoes["cadastrado_em"] == 4

    def test_coluna_desconhecida_e_ignorada(self):
        cabecalho = ["Pontuação", "Nome Completo"]
        assert mapear_colunas(cabecalho, COLUNAS_DO_CONVIDADO) == {"nome": 1}


class TestConvidados:
    def test_le_com_ponto_e_virgula(self):
        leitura = ler_convidados_de_texto(f"{CABECALHO_DO_FORMULARIO}\n{LINHA_BOA}\n")
        assert not leitura.erros
        [ana] = leitura.itens
        assert ana.nome == "Ana Exemplo"
        assert ana.publico is Publico.JOVEM_CASADO

    def test_le_com_virgula_e_aspas(self):
        texto = (
            'nome,telefone,faixa_etaria,bairro,cidade,endereco,sexo,culto,dias\n'
            '"Silva, Ana",21900000001,jovem_casado,Recreio,Rio,"Rua X, 1",F,Domingo,"terça, quinta"\n'
        )
        [ana] = ler_convidados_de_texto(texto).itens
        assert ana.nome == "Silva, Ana"
        assert len(ana.dias) == 2

    def test_linha_ruim_nao_impede_as_outras(self):
        ruim = LINHA_BOA.replace("(21) 90000-0001", "123")
        texto = f"{CABECALHO_DO_FORMULARIO}\n{LINHA_BOA}\n{ruim}\n\n;;;\n{LINHA_BOA}\n"
        leitura = ler_convidados_de_texto(texto)
        assert len(leitura.itens) == 2
        [erro] = leitura.erros
        assert erro.linha == 3  # Como no Excel: o cabeçalho é a linha 1.
        assert "telefone" in erro.problemas
        assert str(erro).startswith("linha 3: telefone:")

    def test_linha_curta_conta_como_campos_vazios(self):
        texto = f"{CABECALHO_DO_FORMULARIO}\nAna;;(21) 90000-0001\n"
        [erro] = ler_convidados_de_texto(texto).erros
        assert erro.problemas["bairro"] == "obrigatório"

    def test_data_errada_sai_junto_com_os_outros_problemas(self):
        texto = f"Data;{CABECALHO_DO_FORMULARIO}\nontem;{LINHA_BOA.replace('Feminino', '')}\n"
        [erro] = ler_convidados_de_texto(texto).erros
        assert set(erro.problemas) == {"cadastrado_em", "sexo"}

    def test_faltando_coluna_obrigatoria(self):
        with pytest.raises(PlanilhaInvalida, match="telefone"):
            ler_convidados_de_texto("Nome Completo;Bairro;Faixa Etária\nAna;Recreio;Sub 13\n")

    def test_arquivo_vazio(self):
        with pytest.raises(PlanilhaInvalida, match="vazio"):
            ler_convidados_de_texto("")


class TestDatas:
    @pytest.mark.parametrize(("texto", "esperado"), [
        ("07/12/2026 11:52", datetime(2026, 12, 7, 11, 52)),
        ("07/12/2026 11:52:30", datetime(2026, 12, 7, 11, 52, 30)),
        ("07/12/2026", datetime(2026, 12, 7)),
        ("2026-12-07T11:52:00", datetime(2026, 12, 7, 11, 52)),
    ])
    def test_formatos(self, texto, esperado):
        assert ler_data(texto) == esperado

    def test_vazia(self):
        assert ler_data(" ") is None

    def test_desconhecida(self):
        with pytest.raises(DadosInvalidos):
            ler_data("7 de dezembro")


class TestCodificacao:
    def test_utf8_com_bom(self):
        assert decodificar("﻿Faixa Etária".encode("utf-8")) == "Faixa Etária"

    def test_windows_1252_do_excel(self):
        assert decodificar("Faixa Etária".encode("cp1252")) == "Faixa Etária"

    def test_arquivo_salvo_pelo_excel(self, tmp_path):
        arquivo = tmp_path / "convidados.csv"
        arquivo.write_bytes(f"{CABECALHO_DO_FORMULARIO}\r\n{LINHA_BOA}\r\n".encode("cp1252"))
        [ana] = ler_convidados(arquivo).itens
        assert ana.publico is Publico.JOVEM_CASADO


class TestCelulas:
    def test_codigo_repetido_vira_erro_com_a_linha(self):
        cabecalho = "codigo,dia,publicos,lider_nome,lider_telefone,nome,campus,horario,endereco,bairro,cidade"
        celula = "C1,quarta,jovem_casado,Líder Um,21900001001,Casais,Sede,20h,Rua X,Barra,Rio"
        leitura = ler_celulas_de_texto(f"{cabecalho}\n{celula}\n{celula}\n")
        assert len(leitura.itens) == 1
        [erro] = leitura.erros
        assert erro.linha == 3
        assert "linha 2" in erro.problemas["codigo"]


class TestExemplos:
    """Os arquivos de exemplo do repositório continuam válidos."""

    def test_convidados(self):
        leitura = ler_convidados(EXEMPLOS / "convidados.csv")
        assert len(leitura.itens) == 10
        # Duas linhas têm erro de propósito, para mostrar o relatório.
        assert [e.linha for e in leitura.erros] == [8, 12]

    def test_celulas(self):
        leitura = ler_celulas(EXEMPLOS / "celulas.csv")
        assert not leitura.erros
        assert len(leitura.itens) == 8


class TestComando:
    def test_conferir_com_erros_devolve_1(self, capsys):
        assert main(["conferir", "convidados", str(EXEMPLOS / "convidados.csv")]) == 1
        saida = capsys.readouterr().out
        assert "10 convidados aceitos, 2 recusados." in saida
        assert "linha 8: telefone" in saida

    def test_conferir_sem_erros_devolve_0(self, capsys):
        assert main(["conferir", "celulas", str(EXEMPLOS / "celulas.csv")]) == 0
        assert "8 células aceitas, 0 recusadas." in capsys.readouterr().out

    def test_arquivo_inexistente_devolve_2(self, tmp_path, capsys):
        assert main(["conferir", "convidados", str(tmp_path / "nao.csv")]) == 2
        assert "não encontrado" in capsys.readouterr().err


class TestAcompanhamentos:
    def test_exemplos(self):
        leitura = ler_acompanhamentos(EXEMPLOS / "acompanhamentos.csv")
        assert not leitura.erros
        por_codigo = {a.celula: a for a in leitura.itens}
        assert por_codigo["C01"].membros_ativos == 9
        assert por_codigo["C01"].precisa_de is Sexo.MASCULINO
        assert por_codigo["C01"].mes == date(2026, 12, 1)
        assert por_codigo["C02"].precisa_de is None

    def test_linha_com_problemas(self):
        texto = "codigo,membros_ativos,precisa_de,informado_em\nC01,muitos,crianças,\n"
        [erro] = ler_acompanhamentos_de_texto(texto).erros
        assert set(erro.problemas) == {"membros_ativos", "precisa_de", "informado_em"}
