"""Mostra o resultado da simulação: texto para o terminal e HTML para o navegador.

O HTML é um arquivo só, com o estilo embutido e sem nada da internet:
abre sem rede e não envia dado de ninguém. Como leva nomes e telefones,
deve ficar fora do repositório (o .gitignore já cobre relatorio*.html).
"""

from __future__ import annotations

from datetime import datetime
from html import escape

from .localizacao import Precisao
from .modelo import Convidado, Dia
from .pontuacao import Sugestao
from .simulacao import Caso, Simulacao, contar_precisoes


def formatar_telefone(telefone: str) -> str:
    """+5521900001001 vira (21) 90000-1001."""
    digitos = telefone.removeprefix("+55")
    ddd, numero = digitos[:2], digitos[2:]
    return f"({ddd}) {numero[:-4]}-{numero[-4:]}"


def _dias(convidado: Convidado) -> str:
    if convidado.aceita_qualquer_dia:
        return "qualquer dia"
    return ", ".join(d.rotulo for d in Dia if d in convidado.dias)


def _precisoes(locais) -> str:
    contagem = contar_precisoes(locais)
    partes = [
        f"{contagem[Precisao.CEP]} pelo CEP",
        f"{contagem[Precisao.RUA]} pela rua",
        f"{contagem[Precisao.BAIRRO]} pelo bairro",
    ]
    if contagem[None]:
        partes.append(f"{contagem[None]} sem localização")
    return ", ".join(partes)


def resumo(simulacao: Simulacao) -> str:
    total = len(simulacao.casos)
    return (
        f"{total} convidados · {simulacao.com_sugestao} com sugestão "
        f"({simulacao.apta_em_primeiro} com célula apta em 1º) · "
        f"{simulacao.fila_manual} para a fila manual"
        + (f" · {len(simulacao.repetidos)} repetido(s) no lote" if simulacao.repetidos else "")
    )


# --- Texto --------------------------------------------------------------


def _lider(sugestao: Sugestao) -> str:
    lider = sugestao.celula.lider
    return f"{lider.nome} {formatar_telefone(lider.telefone)}"


def texto_do_caso(caso: Caso, numero: int, total: int) -> str:
    c = caso.convidado
    linhas = [f"[{numero}/{total}] {c.nome} · {c.publico.rotulo} · {c.bairro} · {_dias(c)}"]
    resultado = caso.resultado
    if resultado.fila_manual:
        linhas.append(f"    -> fila manual: {resultado.por_que_fila_manual}")
    for i, s in enumerate(resultado.sugestoes, 1):
        linhas.append(f"    {i}. {s.celula.codigo} {s.celula.nome} - {_lider(s)}")
        linhas.append(f"       {s.motivo}")
    return "\n".join(linhas)


def texto(simulacao: Simulacao) -> str:
    total = len(simulacao.casos)
    blocos = [texto_do_caso(caso, i, total) for i, caso in enumerate(simulacao.casos, 1)]
    blocos.append("Resumo: " + resumo(simulacao))
    return "\n\n".join(blocos)


# --- HTML ---------------------------------------------------------------

_ESTILO = """
:root { color-scheme: light; --tinta: #1d2433; --suave: #5b6478; --linha: #e3e6ee;
  --fundo: #f6f7fb; --apta: #1f7a4d; --apta-fundo: #e6f4ec; --ressalva: #8a5a00;
  --ressalva-fundo: #fff4dc; --manual: #a02c2c; --manual-fundo: #fde9e9; }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.5 system-ui, "Segoe UI", sans-serif; color: var(--tinta); background: var(--fundo); }
main { max-width: 980px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; }
.sub { color: var(--suave); margin: 0 0 24px; }
.numeros { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 28px; }
.numero { background: #fff; border: 1px solid var(--linha); border-radius: 10px; padding: 14px 16px; }
.numero b { display: block; font-size: 26px; font-variant-numeric: tabular-nums; }
.numero span { color: var(--suave); font-size: 13px; }
.caso { background: #fff; border: 1px solid var(--linha); border-left: 5px solid var(--apta);
  border-radius: 10px; padding: 16px 20px; margin-bottom: 14px; }
.caso.ressalva { border-left-color: var(--ressalva); }
.caso.manual { border-left-color: var(--manual); }
.caso h2 { font-size: 17px; margin: 0; }
.dados { color: var(--suave); font-size: 13px; margin: 2px 0 12px; }
ol { margin: 0; padding-left: 22px; }
li { margin: 8px 0; }
.celula { font-weight: 600; }
.lider { color: var(--suave); font-size: 13px; }
.motivo { font-size: 13px; }
.selo { display: inline-block; font-size: 12px; font-weight: 600; border-radius: 99px; padding: 1px 9px; margin-left: 6px; }
.selo.apta { color: var(--apta); background: var(--apta-fundo); }
.selo.ressalva { color: var(--ressalva); background: var(--ressalva-fundo); }
.selo.manual { color: var(--manual); background: var(--manual-fundo); }
.atencao { display: block; color: var(--ressalva); }
.aviso { display: block; color: var(--suave); font-style: italic; }
.fila { color: var(--manual); background: var(--manual-fundo); border-radius: 8px; padding: 8px 12px; margin: 0; }
footer { color: var(--suave); font-size: 12px; margin-top: 32px; }
"""


def _selo(classe: str, texto_do_selo: str) -> str:
    return f'<span class="selo {classe}">{escape(texto_do_selo)}</span>'


def _sugestao_html(s: Sugestao) -> str:
    selo = _selo("ressalva", "com ressalva") if s.ressalvas else _selo("apta", "apta")
    atencao = "".join(f'<span class="atencao">atenção: {escape(str(r))}</span>' for r in s.ressalvas)
    if s.aviso:
        atencao += f'<span class="aviso">aviso: {escape(s.aviso)}</span>'
    return (
        f'<li><span class="celula">{escape(s.celula.codigo)} · {escape(s.celula.nome)}</span>{selo}'
        f'<br><span class="lider">Líder: {escape(_lider(s))}</span>'
        f'<br><span class="motivo">{escape(s.descricao)}</span>{atencao}</li>'
    )


def _caso_html(caso: Caso) -> str:
    c, resultado = caso.convidado, caso.resultado
    if resultado.fila_manual:
        classe, selo = "manual", _selo("manual", "fila manual")
        corpo = f'<p class="fila">{escape(resultado.por_que_fila_manual or "")}</p>'
    else:
        primeira = resultado.sugestoes[0]
        classe = "ressalva" if primeira.ressalvas else "apta"
        selo = ""
        corpo = "<ol>" + "".join(_sugestao_html(s) for s in resultado.sugestoes) + "</ol>"
    chegou = f" · cadastro {c.cadastrado_em:%d/%m %H:%M}" if c.cadastrado_em else ""
    return (
        f'<section class="caso {classe}"><h2>{escape(c.nome)}{selo}</h2>'
        f'<p class="dados">{escape(c.publico.rotulo)} · {escape(c.bairro)}, {escape(c.cidade)}'
        f" · {escape(_dias(c))}{escape(chegou)}</p>{corpo}</section>"
    )


def html(simulacao: Simulacao, gerado_em: datetime | None = None) -> str:
    gerado_em = gerado_em or datetime.now()
    total = len(simulacao.casos)
    numeros = [
        (total, "convidados"),
        (simulacao.apta_em_primeiro, "com célula apta em 1º"),
        (simulacao.com_sugestao - simulacao.apta_em_primeiro, "só com ressalva em 1º"),
        (simulacao.fila_manual, "para a fila manual"),
    ]
    cartoes = "".join(f'<div class="numero"><b>{n}</b><span>{escape(r)}</span></div>' for n, r in numeros)
    casos = "".join(_caso_html(caso) for caso in simulacao.casos)
    localizacao = escape(_precisoes([c.local for c in simulacao.casos]))
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sugestões de células</title>
<style>{_ESTILO}</style>
</head>
<body>
<main>
<h1>Sugestões de células</h1>
<p class="sub">Gerado em {gerado_em:%d/%m/%Y %H:%M}. A 1ª sugestão de cada convidado reserva uma vaga para os seguintes, na ordem do cadastro.</p>
<div class="numeros">{cartoes}</div>
{casos}
<footer>Convidados localizados: {localizacao}. Dados de mapa © colaboradores do OpenStreetMap (ODbL). Este arquivo contém dados pessoais: não compartilhe fora da equipe.</footer>
</main>
</body>
</html>
"""
