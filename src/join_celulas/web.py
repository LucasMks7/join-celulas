"""As telas, servidas pelo FastAPI. Por enquanto, a do supervisor.

A página é montada no servidor, com formulários HTML comuns: aprovar é
um formulário com um botão. Funciona sem JavaScript, em qualquer
celular, e cada clique vira uma chamada às regras de `fluxo.py`.

Cada pedido abre a própria conexão com o banco: o SQLite não divide uma
conexão entre linhas de execução, e abrir um arquivo local custa pouco.

Ainda sem login: quem usa escolhe o próprio nome na página inicial. O
acesso por papel (Join, supervisor, líder, auxiliar) é a sessão 75; até
lá, isto só roda no próprio computador, com dados fictícios.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import fluxo
from .banco import Banco, Direcionamento, Situacao
from .modelo import Convidado, Dia, Sexo

_ESTILO = """
:root { color-scheme: light; --tinta: #1d2433; --suave: #5b6478; --linha: #e3e6ee; --fundo: #f6f7fb;
  --verde: #1f7a4d; --verde-fundo: #e6f4ec; --ambar: #8a5a00; --ambar-fundo: #fff4dc;
  --vermelho: #a02c2c; --vermelho-fundo: #fde9e9; --azul: #2457c5; }
* { box-sizing: border-box; }
body { margin: 0; font: 16px/1.5 system-ui, "Segoe UI", sans-serif; color: var(--tinta); background: var(--fundo); }
main { max-width: 720px; margin: 0 auto; padding: 20px 16px 64px; }
a { color: var(--azul); }
h1 { font-size: 24px; margin: 8px 0 2px; }
.sub { color: var(--suave); margin: 0 0 20px; }
.aviso-dev { font-size: 13px; color: var(--ambar); background: var(--ambar-fundo); border-radius: 8px; padding: 8px 12px; }
.recado { border-radius: 8px; padding: 10px 14px; margin: 0 0 16px; font-weight: 600; }
.recado.ok { color: var(--verde); background: var(--verde-fundo); }
.recado.erro { color: var(--vermelho); background: var(--vermelho-fundo); }
.cartao { background: #fff; border: 1px solid var(--linha); border-radius: 12px; padding: 16px; margin-bottom: 16px; }
.cartao h2 { font-size: 18px; margin: 0; }
.dados { color: var(--suave); font-size: 14px; margin: 2px 0 12px; }
.sugerida { border-left: 4px solid var(--verde); padding: 4px 0 4px 12px; margin: 12px 0; }
.sugerida b { font-size: 16px; }
.motivo { font-size: 14px; }
.historico { font-size: 13px; color: var(--suave); margin: 8px 0; padding-left: 18px; }
form { margin: 0; }
button { font: inherit; font-weight: 600; border: 0; border-radius: 10px; padding: 12px 18px; cursor: pointer; }
.aprovar { background: var(--verde); color: #fff; width: 100%; font-size: 17px; }
.secundario { background: #fff; color: var(--tinta); border: 1px solid var(--linha); }
.perigo { background: var(--vermelho); color: #fff; }
details { margin-top: 10px; border-top: 1px solid var(--linha); padding-top: 10px; }
summary { cursor: pointer; color: var(--azul); font-weight: 600; padding: 4px 0; }
label { display: block; font-size: 14px; margin: 10px 0 4px; }
select, textarea { width: 100%; font: inherit; padding: 8px; border: 1px solid var(--linha); border-radius: 8px; }
textarea { min-height: 64px; }
.opcao { font-size: 13px; color: var(--suave); }
.vazio { text-align: center; color: var(--suave); padding: 40px 0; }
.pessoas { list-style: none; padding: 0; }
.pessoas li { background: #fff; border: 1px solid var(--linha); border-radius: 12px; margin-bottom: 10px; }
.pessoas a { display: flex; justify-content: space-between; gap: 12px; padding: 14px 16px; text-decoration: none; color: inherit; }
.contagem { font-weight: 700; color: var(--verde); white-space: nowrap; }
"""


def _pagina(titulo: str, corpo: str) -> HTMLResponse:
    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{escape(titulo)} · join-celulas</title><style>{_ESTILO}</style></head>
<body><main>{corpo}</main></body></html>""")


def _dias(convidado: Convidado) -> str:
    if convidado.aceita_qualquer_dia:
        return "qualquer dia"
    return ", ".join(d.rotulo for d in Dia if d in convidado.dias)


def _ha_quanto(momento: datetime, agora: datetime) -> str:
    horas = int((agora - momento).total_seconds() // 3600)
    if horas < 1:
        return "há menos de 1 hora"
    if horas < 48:
        return f"há {horas} hora{'s' if horas > 1 else ''}"
    return f"há {horas // 24} dias"


_SITUACAO_NO_HISTORICO = {
    Situacao.RECUSADO: "recusada",
    Situacao.APROVADO: "aprovada",
    Situacao.AGUARDANDO_SUPERVISOR: "aguardando",
}

# Os recados depois de cada ação. Na URL vai só a chave e o código da
# célula, nunca dado do convidado.
_RECADOS = {
    "aprovado": ("ok", "Aprovado. O líder será avisado."),
    "recusado": ("ok", "Recusado. O convidado seguiu para a próxima sugestão: {celula}."),
    "recusado_join": ("ok", "Recusado. Não havia outra sugestão: o convidado foi para a fila do Join."),
    "trocado_aprovado": ("ok", "Trocado e já aprovado na {celula}, que também é da sua rede."),
    "trocado": ("ok", "Trocado. A {celula} é de outra rede e foi para os supervisores de lá."),
    "motivo": ("erro", "Diga o motivo: é com ele que a equipe ajusta as sugestões."),
    "nao_permitida": ("erro", "Essa célula não serve para este convidado ou já foi tentada."),
    "sem_permissao": ("erro", "Este convidado não está numa rede que você supervisiona."),
    "ja_decidido": ("erro", "Alguém já decidiu sobre este convidado."),
}


def _recado(params: dict[str, str]) -> str:
    chave = params.get("recado")
    if chave not in _RECADOS:
        return ""
    classe, texto = _RECADOS[chave]
    return f'<p class="recado {classe}" role="status">{escape(texto.format(celula=params.get("celula", "")))}</p>'


async def _formulario(request: Request) -> dict[str, str]:
    # Lido à mão para não depender do python-multipart só por três campos.
    corpo = (await request.body()).decode("utf-8")
    return {chave: valores[0] for chave, valores in parse_qs(corpo).items()}


def criar_app(caminho_do_banco: str | Path | None = None, agora=datetime.now) -> FastAPI:
    app = FastAPI(title="join-celulas", docs_url=None, redoc_url=None, openapi_url=None)

    def abrir() -> Banco:
        return Banco(caminho_do_banco, agora=agora)

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        with abrir() as banco:
            supervisores = banco.supervisores()
            no_join = len(banco.fila_do_join())
        itens = "".join(
            f'<li><a href="/supervisor/{pid}"><span><b>{escape(p.nome)}</b><br>'
            f'<span class="opcao">{escape(", ".join(redes) or "sem rede")}</span></span>'
            f'<span class="contagem">{n} aguardando</span></a></li>'
            for pid, p, redes, n in supervisores
        )
        return _pagina("Início", f"""
<h1>join-celulas</h1>
<p class="sub">Quem está usando?</p>
<p class="aviso-dev">Versão de teste, com dados fictícios e ainda sem login: o acesso por papel chega na sessão 75.</p>
<ul class="pessoas">{itens or '<li class="vazio">Nenhum supervisor cadastrado. Rode <code>join-celulas carregar</code>.</li>'}</ul>
<p class="sub">Fila do Join: {no_join} convidado{'s' if no_join != 1 else ''} esperando uma pessoa da equipe.</p>""")

    @app.get("/supervisor/{pessoa_id}", response_class=HTMLResponse)
    def fila(pessoa_id: int, request: Request):
        with abrir() as banco:
            supervisor = banco.pessoa_por_id(pessoa_id)
            if supervisor is None:
                raise HTTPException(404, "supervisor não encontrado")
            redes = next((r for pid, _, r, _ in banco.supervisores() if pid == pessoa_id), ())
            cartoes = [_cartao(banco, d, pessoa_id, agora()) for d in banco.fila_do_supervisor(supervisor.telefone)]
        total = len(cartoes)
        cabecalho = (
            f"{total} convidado{'s' if total != 1 else ''} esperando a sua aprovação"
            if total else "Nenhum convidado esperando"
        )
        return _pagina(f"Fila de {supervisor.nome}", f"""
<a href="/">← trocar de pessoa</a>
<h1>{escape(supervisor.nome)}</h1>
<p class="sub">{escape(", ".join(redes))} · {cabecalho}</p>
{_recado(dict(request.query_params))}
{"".join(cartoes) or '<p class="vazio">Tudo em dia.</p>'}""")

    def _voltar(pessoa_id: int, recado: str, celula: str | None = None) -> RedirectResponse:
        # 303: depois de um POST, o navegador volta com GET. Atualizar a
        # página não repete a ação.
        params = {"recado": recado, **({"celula": celula} if celula else {})}
        return RedirectResponse(f"/supervisor/{pessoa_id}?{urlencode(params)}", status_code=303)

    async def _decidir(direcionamento_id: int, request: Request, acao) -> RedirectResponse:
        dados = await _formulario(request)
        try:
            pessoa_id = int(dados.get("por", ""))
        except ValueError:
            raise HTTPException(400, "falta quem decidiu")
        with abrir() as banco:
            supervisor = banco.pessoa_por_id(pessoa_id)
            direcionamento = banco.direcionamento(direcionamento_id)
            if supervisor is None or direcionamento is None:
                raise HTTPException(404)
            if direcionamento.situacao is not Situacao.AGUARDANDO_SUPERVISOR:
                return _voltar(pessoa_id, "ja_decidido")
            try:
                return _voltar(pessoa_id, *acao(banco, supervisor, dados))
            except fluxo.SemPermissao:
                return _voltar(pessoa_id, "sem_permissao")
            except fluxo.MotivoObrigatorio:
                return _voltar(pessoa_id, "motivo")
            except fluxo.CelulaNaoPermitida:
                return _voltar(pessoa_id, "nao_permitida")

    @app.post("/direcionamentos/{direcionamento_id}/aprovar")
    async def aprovar(direcionamento_id: int, request: Request):
        def acao(banco, supervisor, dados):
            fluxo.aprovar(banco, direcionamento_id, supervisor)
            return ("aprovado",)

        return await _decidir(direcionamento_id, request, acao)

    @app.post("/direcionamentos/{direcionamento_id}/recusar")
    async def recusar(direcionamento_id: int, request: Request):
        def acao(banco, supervisor, dados):
            seguinte = fluxo.recusar(banco, direcionamento_id, supervisor, dados.get("motivo"))
            if seguinte.direcionamento_id is None:
                return ("recusado_join",)
            return ("recusado", seguinte.celula)

        return await _decidir(direcionamento_id, request, acao)

    @app.post("/direcionamentos/{direcionamento_id}/trocar")
    async def trocar(direcionamento_id: int, request: Request):
        def acao(banco, supervisor, dados):
            nova = fluxo.trocar(banco, direcionamento_id, supervisor, dados.get("celula", ""), dados.get("motivo"))
            return ("trocado_aprovado" if nova.aprovado else "trocado", nova.celula)

        return await _decidir(direcionamento_id, request, acao)

    return app


def _cartao(banco: Banco, d: Direcionamento, pessoa_id: int, agora: datetime) -> str:
    """Um convidado na fila: quem é, a célula sugerida e as três decisões.

    O telefone do convidado não aparece: o supervisor não precisa dele
    para decidir, e quem liga é o líder.
    """
    convidado, _ = banco.convidado(d.convidado_id)
    celula = banco.celula(d.celula)
    sugestoes = banco.sugestoes(d.convidado_id)
    posicao = next((i for i, (c, _, _) in enumerate(sugestoes, 1) if c == d.celula), None)
    motivo = next((m for c, _, m in sugestoes if c == d.celula), None)
    ordem = f"{posicao}ª sugestão de {len(sugestoes)}" if posicao else "escolhida por um supervisor de outra rede"

    anteriores = [x for x in banco.direcionamentos_do_convidado(d.convidado_id) if x.id != d.id]
    historico = "".join(
        f"<li>{escape(x.celula)} {_SITUACAO_NO_HISTORICO.get(x.situacao, x.situacao.value)}"
        f"{': ' + escape(x.observacao) if x.observacao else ''}</li>"
        for x in anteriores
    )
    opcoes = fluxo.opcoes(banco, d.convidado_id, quantidade=6)
    escolhas = "".join(
        f'<option value="{escape(s.celula.codigo)}">{escape(s.celula.codigo)} · {escape(s.celula.nome)}'
        f' · {escape(s.descricao.split(" · ")[0])} · {escape(s.celula.dia.rotulo)}</option>'
        for s in opcoes
    )
    sexo = "mulher" if convidado.sexo is Sexo.FEMININO else "homem"
    por = f'<input type="hidden" name="por" value="{pessoa_id}">'
    base = f"/direcionamentos/{d.id}"
    trocar = (
        f"""<details><summary>Escolher outra célula</summary>
<form method="post" action="{base}/trocar">{por}
<label for="celula-{d.id}">Célula</label><select id="celula-{d.id}" name="celula">{escolhas}</select>
<label for="motivo-t-{d.id}">Por quê?</label><textarea id="motivo-t-{d.id}" name="motivo" required></textarea>
<p><button class="secundario">Trocar de célula</button></p></form></details>"""
        if opcoes else ""
    )
    return f"""<article class="cartao">
<h2>{escape(convidado.nome)}</h2>
<p class="dados">{sexo} · {escape(convidado.publico.rotulo)} · {escape(convidado.bairro)}, {escape(convidado.cidade)}
 · {escape(_dias(convidado))} · {escape(convidado.culto)} · na fila {_ha_quanto(d.criado_em, agora)}</p>
<div class="sugerida"><b>{escape(d.celula)} · {escape(celula.nome if celula else "")}</b>
 <span class="opcao">({ordem}) · líder {escape(celula.lider.nome if celula else "")}</span>
 {f'<div class="motivo">{escape(motivo)}</div>' if motivo else ''}</div>
{f'<ul class="historico">{historico}</ul>' if historico else ''}
<form method="post" action="{base}/aprovar">{por}<button class="aprovar">Aprovar {escape(d.celula)}</button></form>
{trocar}
<details><summary>Recusar</summary>
<form method="post" action="{base}/recusar">{por}
<label for="motivo-r-{d.id}">Por quê? O convidado segue para a próxima sugestão.</label>
<textarea id="motivo-r-{d.id}" name="motivo" required></textarea>
<p><button class="perigo">Recusar</button></p></form></details>
</article>"""
