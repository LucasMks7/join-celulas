"""As telas, servidas pelo FastAPI: supervisor, líder, Join e a visão geral.

A página é montada no servidor, com formulários HTML comuns: aprovar é
um formulário com um botão. Funciona sem JavaScript, em qualquer
celular, e cada clique vira uma chamada às regras de `fluxo.py`.

Cada pedido abre a própria conexão com o banco: o SQLite não divide uma
conexão entre linhas de execução, e abrir um arquivo local custa pouco.

Ainda sem login: quem usa escolhe o próprio nome na página inicial. O
acesso por papel (Join, supervisor, líder) é a sessão 73; até lá, isto
só roda no próprio computador.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

from . import fluxo
from .banco import Banco, Direcionamento, Situacao
from .modelo import Acompanhamento, Celula, Convidado, Dia, Sexo
from .planilha import ErroDeLinha, decodificar, ler_convidados_de_texto
from .simulacao import Localiza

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
select, textarea, input[type=file] { width: 100%; font: inherit; padding: 8px; border: 1px solid var(--linha); border-radius: 8px; }
textarea { min-height: 64px; }
.opcao { font-size: 13px; color: var(--suave); }
.vazio { text-align: center; color: var(--suave); padding: 40px 0; }
.pessoas { list-style: none; padding: 0; }
.pessoas li { background: #fff; border: 1px solid var(--linha); border-radius: 12px; margin-bottom: 10px; }
.pessoas a { display: flex; justify-content: space-between; gap: 12px; padding: 14px 16px; text-decoration: none; color: inherit; }
.contagem { font-weight: 700; color: var(--verde); white-space: nowrap; }
h2.secao { font-size: 20px; margin: 28px 0 2px; }
.titulo { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.selo { font-size: 13px; font-weight: 600; border-radius: 999px; padding: 2px 10px; white-space: nowrap; }
.selo.verde { color: var(--verde); background: var(--verde-fundo); }
.selo.ambar { color: var(--ambar); background: var(--ambar-fundo); }
.selo.cinza { color: var(--suave); background: #eceef3; }
input[type=number] { width: 100%; font: inherit; padding: 8px 12px; border: 1px solid var(--linha); border-radius: 8px; }
fieldset { border: 0; padding: 0; margin: 10px 0 0; }
legend { font-size: 14px; padding: 0; margin-bottom: 4px; }
.escolhas { display: flex; gap: 8px; }
.escolhas label { flex: 1; margin: 0; text-align: center; font-size: 15px; border: 1px solid var(--linha);
  border-radius: 10px; padding: 10px 6px; cursor: pointer; background: #fff; }
.escolhas label:has(input:checked) { border: 2px solid var(--verde); background: var(--verde-fundo); color: var(--verde); font-weight: 600; }
.escolhas input { accent-color: var(--verde); }
.salvar { margin-top: 14px; }
.telefone { font-weight: 600; font-size: 17px; text-decoration: none; }
.passos { padding-left: 22px; margin: 8px 0 0; }
.passos li { margin-bottom: 6px; }
.numeros { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin: 16px 0; }
.numeros div { background: #fff; border: 1px solid var(--linha); border-radius: 12px; padding: 12px 14px; }
.numeros b { display: block; font-size: 28px; line-height: 1.1; }
.numeros span { font-size: 13px; color: var(--suave); }
.rolagem { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; background: #fff; }
th, td { text-align: left; vertical-align: top; padding: 8px 10px; border-bottom: 1px solid var(--linha); }
th { font-size: 13px; color: var(--suave); font-weight: 600; }
td.num { text-align: right; white-space: nowrap; }
.selo.azul { color: var(--azul); background: #e8eefc; }
main.largo { max-width: 1040px; }
"""


def _pagina(titulo: str, corpo: str, largo: bool = False) -> HTMLResponse:
    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{escape(titulo)} · join-celulas</title><style>{_ESTILO}</style></head>
<body><main{' class="largo"' if largo else ''}>{corpo}</main></body></html>""")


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
    "trocado_aprovado": ("ok", "Trocado e já aprovado na {celula}, que também é do seu setor."),
    "trocado": ("ok", "Trocado. A {celula} é de outro setor e foi para os supervisores de lá."),
    "motivo": ("erro", "Diga o motivo: é com ele que a equipe ajusta as sugestões."),
    "nao_permitida": ("erro", "Essa célula não serve para este convidado ou já foi tentada."),
    "sem_permissao": ("erro", "Este convidado não está num setor que você supervisiona."),
    "ja_decidido": ("erro", "Alguém já decidiu sobre este convidado."),
    "acompanhamento": ("ok", "Acompanhamento da {celula} salvo. Ele já pesa nas próximas sugestões."),
    "membros": ("erro", f"Informe quantos membros ativos a célula tem, de 0 a {fluxo.MAXIMO_DE_MEMBROS}."),
    "so_o_lider": ("erro", "Só o líder da célula informa o acompanhamento."),
    "enviado": ("ok", "Enviado para os supervisores do setor da {celula}."),
    "fora_da_fila": ("erro", "Esse convidado já saiu da fila do Join."),
    "sem_arquivo": ("erro", "Escolha a planilha exportada do formulário (arquivo .csv)."),
}

_MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)

_PRECISA_DE = {Sexo.MASCULINO: "homens", Sexo.FEMININO: "mulheres", None: "tanto faz"}

# O selo de cada convidado na tela do líder.
_SELO_DO_LIDER = {
    Situacao.APROVADO: ("verde", "aprovado {quando}"),
    Situacao.LIDER_AVISADO: ("ambar", "avisado {quando}"),
    Situacao.CONTATO_FEITO: ("cinza", "contato feito"),
}


def _telefone_legivel(telefone: str) -> str:
    """+5521900001001 → (21) 90000-1001."""
    numero = telefone.removeprefix("+55")
    ddd, resto = numero[:2], numero[2:]
    return f"({ddd}) {resto[:-4]}-{resto[-4:]}"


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


def _localizador_da_internet() -> Localiza:
    from .localizacao import Localizador

    return Localizador()


def criar_app(
    caminho_do_banco: str | Path | None = None,
    agora=datetime.now,
    novo_localizador: Callable[[], Localiza] = _localizador_da_internet,
) -> FastAPI:
    app = FastAPI(title="join-celulas", docs_url=None, redoc_url=None, openapi_url=None)

    def abrir() -> Banco:
        return Banco(caminho_do_banco, agora=agora)

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        with abrir() as banco:
            supervisores = banco.supervisores()
            lideres = [(pid, p, celulas, len(_convidados_de(banco, celulas))) for pid, p, celulas in banco.lideres()]
            no_join = len(banco.fila_do_join())
        de_lideres = "".join(
            f'<li><a href="/lider/{pid}"><span><b>{escape(p.nome)}</b><br>'
            f'<span class="opcao">{escape(", ".join(celulas))}</span></span>'
            f'<span class="contagem">{n} convidado{"s" if n != 1 else ""}</span></a></li>'
            for pid, p, celulas, n in lideres
        )
        itens = "".join(
            f'<li><a href="/supervisor/{pid}"><span><b>{escape(p.nome)}</b><br>'
            f'<span class="opcao">{escape(", ".join(setores))}</span></span>'
            f'<span class="contagem">{n} aguardando</span></a></li>'
            for pid, p, setores, n in supervisores
        )
        return _pagina("Início", f"""
<h1>join-celulas</h1>
<p class="sub">Quem está usando?</p>
<p class="aviso-dev">Versão de teste, ainda sem login: o acesso por papel chega na sessão 73.</p>
<ul class="pessoas"><li><a href="/visao"><span><b>Visão geral</b><br>
<span class="opcao">como funciona, os setores, as células e onde está cada convidado</span></span>
<span class="contagem">abrir</span></a></li></ul>
<h2 class="secao">Supervisores</h2>
<ul class="pessoas">{itens or '<li class="vazio">Nenhum supervisor cadastrado. Rode <code>join-celulas carregar</code>.</li>'}</ul>
<h2 class="secao">Líderes</h2>
<ul class="pessoas">{de_lideres or '<li class="vazio">Nenhuma célula cadastrada.</li>'}</ul>
<h2 class="secao">Join</h2>
<ul class="pessoas"><li><a href="/join"><span><b>Equipe de integração</b><br>
<span class="opcao">enviar a planilha do formulário e cuidar da fila manual</span></span>
<span class="contagem">{no_join} na fila</span></a></li></ul>""")

    @app.get("/supervisor/{pessoa_id}", response_class=HTMLResponse)
    def fila(pessoa_id: int, request: Request):
        with abrir() as banco:
            supervisor = banco.pessoa_por_id(pessoa_id)
            if supervisor is None:
                raise HTTPException(404, "supervisor não encontrado")
            setores = next((st for pid, _, st, _ in banco.supervisores() if pid == pessoa_id), ())
            cartoes = [_cartao(banco, d, pessoa_id, agora()) for d in banco.fila_do_supervisor(supervisor.telefone)]
        total = len(cartoes)
        cabecalho = (
            f"{total} convidado{'s' if total != 1 else ''} esperando a sua aprovação"
            if total else "Nenhum convidado esperando"
        )
        return _pagina(f"Fila de {supervisor.nome}", f"""
<a href="/">← trocar de pessoa</a>
<h1>{escape(supervisor.nome)}</h1>
<p class="sub">{escape(", ".join(setores))} · {cabecalho}</p>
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

    @app.get("/lider/{pessoa_id}", response_class=HTMLResponse)
    def lider(pessoa_id: int, request: Request):
        with abrir() as banco:
            pessoa = banco.pessoa_por_id(pessoa_id)
            celulas = banco.celulas_da_pessoa(pessoa.telefone) if pessoa else []
            if not celulas:
                raise HTTPException(404, "líder não encontrado")
            mensais = banco.ultimos_acompanhamentos()
            secoes = [
                _secao_da_celula(banco, celula, mensais.get(celula.codigo), pessoa_id, agora())
                for celula in celulas
            ]
        return _pagina(f"Células de {pessoa.nome}", f"""
<a href="/">← trocar de pessoa</a>
<h1>{escape(pessoa.nome)}</h1>
{_recado(dict(request.query_params))}
{"".join(secoes)}""")

    @app.post("/celulas/{codigo}/acompanhamento")
    async def acompanhamento(codigo: str, request: Request):
        dados = await _formulario(request)
        try:
            pessoa_id = int(dados.get("por", ""))
        except ValueError:
            raise HTTPException(400, "falta quem informou")

        def voltar(recado: str) -> RedirectResponse:
            params = urlencode({"recado": recado, "celula": codigo})
            return RedirectResponse(f"/lider/{pessoa_id}?{params}", status_code=303)

        with abrir() as banco:
            pessoa = banco.pessoa_por_id(pessoa_id)
            if pessoa is None or banco.celula(codigo) is None:
                raise HTTPException(404)
            try:
                membros = int(dados.get("membros", "").strip())
            except ValueError:
                return voltar("membros")
            precisa_de = {"masculino": Sexo.MASCULINO, "feminino": Sexo.FEMININO}.get(dados.get("precisa_de", ""))
            try:
                fluxo.informar_acompanhamento(banco, codigo, pessoa, membros, precisa_de)
            except fluxo.SemPermissao:
                return voltar("so_o_lider")
            except fluxo.MembrosInvalidos:
                return voltar("membros")
        return voltar("acompanhamento")

    @app.get("/visao", response_class=HTMLResponse)
    def visao():
        with abrir() as banco:
            return _pagina("Visão geral", _tela_da_visao(banco, agora()), largo=True)

    @app.get("/join", response_class=HTMLResponse)
    def join(request: Request):
        with abrir() as banco:
            return _pagina("Join", _tela_do_join(banco, _recado(dict(request.query_params)), agora()))

    @app.post("/join/importar", response_class=HTMLResponse)
    async def importar(planilha: UploadFile | None = File(None)):
        dados = await planilha.read() if planilha else b""
        if not dados:
            return RedirectResponse("/join?recado=sem_arquivo", status_code=303)
        leitura = ler_convidados_de_texto(decodificar(dados))
        localizador = novo_localizador()
        try:
            with abrir() as banco:
                carga = fluxo.receber_convidados(banco, leitura.itens, localizador)
                resumo = _resumo_da_importacao(carga, leitura.erros)
                # A página vem na resposta, sem redirecionar, para mostrar as
                # linhas ignoradas. Enviar de novo não duplica: o mesmo
                # telefone em 30 dias é a mesma visita.
                return _pagina("Join", _tela_do_join(banco, resumo, agora()))
        finally:
            fechar = getattr(localizador, "fechar", None)
            if fechar:
                fechar()

    @app.post("/join/convidados/{convidado_id}/direcionar")
    async def direcionar(convidado_id: int, request: Request):
        dados = await _formulario(request)
        codigo = dados.get("celula", "")
        with abrir() as banco:
            if banco.convidado(convidado_id) is None:
                raise HTTPException(404)
            try:
                fluxo.direcionar_pelo_join(banco, convidado_id, codigo)
            except fluxo.CelulaNaoPermitida:
                na_fila = convidado_id in {cid for cid, _ in banco.fila_do_join()}
                return RedirectResponse(
                    f"/join?recado={'nao_permitida' if na_fila else 'fora_da_fila'}", status_code=303
                )
        return RedirectResponse(f"/join?{urlencode({'recado': 'enviado', 'celula': codigo})}", status_code=303)

    return app


def _resumo_da_importacao(carga: fluxo.Carga, erros: list[ErroDeLinha]) -> str:
    partes = [
        f"{carga.convidados_novos} convidado{'s' if carga.convidados_novos != 1 else ''} novo"
        f"{'s' if carga.convidados_novos != 1 else ''}",
        f"{carga.para_supervisores} para os supervisores",
        f"{carga.para_o_join} para a fila manual",
    ]
    if carga.repetidos:
        partes.append(f"{carga.repetidos} já estava{'m' if carga.repetidos != 1 else ''} no sistema")
    linhas = "".join(
        f"<li>Linha {e.linha}: {escape('; '.join(f'{campo}: {problema}' for campo, problema in e.problemas.items()))}</li>"
        for e in erros
    )
    ignoradas = (
        f'<p class="recado erro">{len(erros)} linha{"s" if len(erros) != 1 else ""} ignorada'
        f'{"s" if len(erros) != 1 else ""}: corrija no formulário ou na planilha e envie de novo.</p>'
        f'<ul class="historico">{linhas}</ul>'
        if erros else ""
    )
    return f'<p class="recado ok" role="status">Planilha recebida: {" · ".join(partes)}.</p>{ignoradas}'


def _tela_do_join(banco: Banco, recado: str, agora: datetime) -> str:
    fila = banco.fila_do_join()
    cartoes = "".join(_cartao_do_join(banco, cid, motivo, agora) for cid, motivo in fila)
    return f"""<a href="/">← trocar de pessoa</a>
<h1>Join</h1>
<p class="sub">Equipe de integração · {len(fila)} convidado{'s' if len(fila) != 1 else ''} na fila manual</p>
{recado}
<article class="cartao"><h2>Enviar a planilha do formulário</h2>
<p class="dados">Exporte as respostas do formulário "Quero uma célula" e envie o arquivo .csv como veio.
Cada convidado novo recebe as sugestões e vai para os supervisores do setor da melhor célula.</p>
<form method="post" action="/join/importar" enctype="multipart/form-data">
<label for="planilha">Planilha (.csv)</label>
<input type="file" id="planilha" name="planilha" accept=".csv,text/csv" required>
<p class="salvar"><button class="aprovar">Enviar planilha</button></p></form></article>
<h2 class="secao">Fila manual</h2>
<p class="sub">Quem não teve célula adequada, teve todas as sugestões recusadas ou caiu num setor sem supervisor.</p>
{cartoes or '<p class="vazio">Ninguém na fila manual.</p>'}"""


def _por_que_sem_sugestao(banco: Banco, convidado_id: int, opcoes) -> str:
    """O motivo de quem chegou sem nenhuma sugestão, para o Join saber o que fazer."""
    _, local = banco.convidado(convidado_id)
    if local is None:
        return "endereço não localizado"
    if not opcoes:
        return "nenhuma célula compatível"
    return f"a mais perto passa do limite: {opcoes[0].celula.codigo}, {opcoes[0].descricao.split(' · ')[0]}"


def _cartao_do_join(banco: Banco, convidado_id: int, motivo: str, agora: datetime) -> str:
    convidado, _ = banco.convidado(convidado_id)
    sexo = "mulher" if convidado.sexo is Sexo.FEMININO else "homem"
    historico = "".join(
        f"<li>{escape(x.celula)} {_SITUACAO_NO_HISTORICO.get(x.situacao, x.situacao.value)}"
        f"{': ' + escape(x.observacao) if x.observacao else ''}</li>"
        for x in banco.direcionamentos_do_convidado(convidado_id)
    )
    opcoes = fluxo.opcoes(banco, convidado_id, quantidade=6)
    if motivo == "sem sugestão":
        motivo = _por_que_sem_sugestao(banco, convidado_id, opcoes)
    escolhas = "".join(
        f'<option value="{escape(s.celula.codigo)}">{escape(s.celula.codigo)} · {escape(s.celula.nome)}'
        f' · {escape(s.descricao.split(" · ")[0])} · {escape(s.celula.dia.rotulo)}'
        f' · {escape(s.celula.setor or "sem setor")}</option>'
        for s in opcoes
    )
    escolher = (
        f"""<form method="post" action="/join/convidados/{convidado_id}/direcionar">
<label for="celula-j-{convidado_id}">Escolher a célula</label>
<select id="celula-j-{convidado_id}" name="celula">{escolhas}</select>
<p class="salvar"><button class="secundario">Enviar aos supervisores</button></p></form>"""
        if opcoes else
        '<p class="dados">Nenhuma célula atende este perfil. Fale com os supervisores sobre abrir uma.</p>'
    )
    return f"""<article class="cartao">
<div class="titulo"><h2>{escape(convidado.nome)}</h2><span class="selo ambar">{escape(motivo)}</span></div>
<p class="dados">{sexo} · {escape(convidado.publico.rotulo)} · {escape(convidado.bairro)}, {escape(convidado.cidade)}
 · {escape(_dias(convidado))} · cadastro {_ha_quanto(convidado.cadastrado_em, agora)}</p>
{f'<ul class="historico">{historico}</ul>' if historico else ''}
{escolher}
</article>"""


def _convidados_de(banco: Banco, codigos: Iterable[str]) -> list[Direcionamento]:
    return [d for codigo in codigos for d in banco.convidados_da_celula(codigo)]


def _secao_da_celula(
    banco: Banco,
    celula: Celula,
    ultimo: Acompanhamento | None,
    pessoa_id: int,
    agora: datetime,
) -> str:
    """Uma célula na tela do líder: o acompanhamento do mês e os convidados."""
    cabecalho = (
        f'<p class="sub">{escape(celula.codigo)} · {escape(celula.nome)} · {escape(celula.dia.rotulo)}, '
        f'{celula.horario:%H:%M} · {escape(celula.bairro)}</p>'
    )
    convidados = banco.convidados_da_celula(celula.codigo)
    cartoes = "".join(_cartao_do_lider(banco, d, agora) for d in convidados)
    return f"""<section>
{cabecalho}
{_cartao_do_acompanhamento(celula, ultimo, pessoa_id, agora)}
<h2 class="secao">Seus convidados</h2>
<p class="sub">Aprovados para a {escape(celula.codigo)} nos últimos 30 dias. Só o líder vê o telefone.</p>
{cartoes or '<p class="vazio">Nenhum convidado nos últimos 30 dias.</p>'}
</section>"""


def _cartao_do_acompanhamento(
    celula: Celula, ultimo: Acompanhamento | None, pessoa_id: int, agora: datetime
) -> str:
    mes = _MESES[agora.month - 1]
    deste_mes = ultimo is not None and (ultimo.mes.year, ultimo.mes.month) == (agora.year, agora.month)
    selo = (
        '<span class="selo verde">informado</span>' if deste_mes else '<span class="selo ambar">pendente</span>'
    )
    if ultimo is None:
        historico = "A célula ainda não informou nenhum acompanhamento."
    elif deste_mes and ultimo.informado_em:
        historico = f"Informado em {ultimo.informado_em:%d/%m} às {ultimo.informado_em:%H:%M}."
    else:
        historico = (
            f"Último: {_MESES[ultimo.mes.month - 1]}, {ultimo.membros_ativos} membro"
            f"{'s' if ultimo.membros_ativos != 1 else ''}, {_PRECISA_DE[ultimo.precisa_de]}."
        )
    titulo = f'<div class="titulo"><h2>Acompanhamento de {mes}</h2>{selo}</div>'

    membros = ultimo.membros_ativos if deste_mes else ""
    marcado = ultimo.precisa_de if deste_mes else None
    escolhas = "".join(
        f'<label><input type="radio" name="precisa_de" value="{valor}"'
        f'{" checked" if sexo is marcado else ""}> {rotulo}</label>'
        for valor, sexo, rotulo in (
            ("masculino", Sexo.MASCULINO, "Homens"),
            ("feminino", Sexo.FEMININO, "Mulheres"),
            ("", None, "Tanto faz"),
        )
    )
    return f"""<article class="cartao">{titulo}
<p class="dados">Leva 10 segundos e ajuda a mandar para a sua célula as pessoas certas.</p>
<form method="post" action="/celulas/{escape(celula.codigo)}/acompanhamento">
<input type="hidden" name="por" value="{pessoa_id}">
<label for="membros-{escape(celula.codigo)}">Membros ativos</label>
<input type="number" id="membros-{escape(celula.codigo)}" name="membros" min="0" max="{fluxo.MAXIMO_DE_MEMBROS}"
 inputmode="numeric" required value="{membros}">
<fieldset><legend>De quem a célula mais precisa?</legend><div class="escolhas">{escolhas}</div></fieldset>
<p class="salvar"><button class="aprovar">{"Corrigir" if deste_mes else "Salvar"} acompanhamento</button></p>
</form>
<p class="opcao">{escape(historico)}</p></article>"""


def _cartao_do_lider(banco: Banco, d: Direcionamento, agora: datetime) -> str:
    """Um convidado aprovado para a célula, com o telefone para o contato."""
    convidado, _ = banco.convidado(d.convidado_id)
    classe, texto = _SELO_DO_LIDER[d.situacao]
    sexo = "mulher" if convidado.sexo is Sexo.FEMININO else "homem"
    telefone = _telefone_legivel(convidado.telefone)
    return f"""<article class="cartao">
<div class="titulo"><h2>{escape(convidado.nome)}</h2>
<span class="selo {classe}">{escape(texto.format(quando=_ha_quanto(d.atualizado_em, agora)))}</span></div>
<p class="dados">{sexo} · {escape(convidado.publico.rotulo)} · {escape(convidado.bairro)}, {escape(convidado.cidade)}
 · {escape(_dias(convidado))}</p>
<a class="telefone" href="tel:{escape(convidado.telefone)}">{escape(telefone)}</a>
</article>"""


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
    ordem = f"{posicao}ª sugestão de {len(sugestoes)}" if posicao else "escolhida por um supervisor de outro setor"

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


# --- Visão geral -------------------------------------------------------------

_ONDE_ESTA = {
    Situacao.AGUARDANDO_SUPERVISOR: ("azul", "aguardando o supervisor"),
    Situacao.APROVADO: ("verde", "com o líder"),
    Situacao.LIDER_AVISADO: ("verde", "com o líder"),
    Situacao.CONTATO_FEITO: ("cinza", "contato feito"),
    Situacao.SEM_CONTATO: ("ambar", "sem contato"),
}


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _tela_da_visao(banco: Banco, agora: datetime) -> str:
    """Uma página só para entender e mostrar o sistema: o caminho, os setores e cada convidado.

    Não mostra telefones: é a página para compartilhar numa reunião.
    """
    celulas = banco.celulas()
    ocupadas = banco.convidados_recentes()
    no_join = dict(banco.fila_do_join())
    linhas_convidados, contagem = [], {"azul": 0, "verde": 0, "ambar": 0}
    for convidado_id, convidado in banco.convidados():
        linha, classe = _linha_do_convidado(banco, convidado_id, convidado, no_join)
        linhas_convidados.append(linha)
        if classe in contagem:
            contagem[classe] += 1

    secoes = []
    for setor, rede, supervisores in banco.setores():
        do_setor = [c for c in celulas if c.setor == setor]
        if not do_setor:
            continue
        nomes = ", ".join(p.nome for p in supervisores) or "nenhum: os convidados daqui vão para o Join"
        linhas = "".join(_linha_da_celula(banco, c, ocupadas) for c in do_setor)
        secoes.append(f"""<h2 class="secao">{escape(rede + " · " if rede else "")}{escape(setor)}</h2>
<p class="sub">Supervisores: {escape(nomes)} · {_plural(len(do_setor), "célula", "células")}</p>
<div class="rolagem"><table>
<thead><tr><th>Célula</th><th>Líder</th><th>Onde e quando</th><th>Recebe</th><th class="num">Vagas no mês</th><th class="num">Aguardando</th><th class="num">Aprovados</th></tr></thead>
<tbody>{linhas}</tbody></table></div>""")
    sem_setor = [c for c in celulas if c.setor is None]
    if sem_setor:
        linhas = "".join(_linha_da_celula(banco, c, ocupadas) for c in sem_setor)
        secoes.append(f"""<h2 class="secao">Sem setor</h2>
<p class="sub">Ninguém aprova os convidados destas células: eles vão para o Join.</p>
<div class="rolagem"><table><tbody>{linhas}</tbody></table></div>""")

    total = len(linhas_convidados)
    return f"""<a href="/">← início</a>
<h1>Visão geral</h1>
<p class="sub">Como os convidados chegam às células, e onde cada um está agora · {agora:%d/%m/%Y %H:%M}</p>
<article class="cartao"><h2>Como funciona</h2>
<ol class="passos">
<li>O convidado preenche o formulário "Quero uma célula" no Join.</li>
<li>O sistema compara o convidado com cada célula: elimina as de outro público, de outro sexo, inativas ou sem vaga, e ordena as que sobram pela distância, pelo dia preferido e pela carga do líder.</li>
<li>A melhor vai para os <b>supervisores do setor</b> daquela célula. Qualquer um deles aprova, troca por outra célula ou recusa com o motivo; na recusa, o convidado segue para a próxima sugestão.</li>
<li>Aprovado, o convidado aparece para o <b>líder</b>, que entra em contato.</li>
<li>Quem não tem célula adequada, ou teve todas recusadas, vai para a <b>fila do Join</b>, onde uma pessoa escolhe.</li>
</ol></article>
<div class="numeros">
<div><b>{total}</b><span>convidados</span></div>
<div><b>{contagem["azul"]}</b><span>aguardando supervisor</span></div>
<div><b>{contagem["verde"]}</b><span>com o líder</span></div>
<div><b>{contagem["ambar"]}</b><span>na fila do Join</span></div>
</div>
{"".join(secoes) or '<p class="vazio">Nenhuma célula cadastrada.</p>'}
<h2 class="secao">Convidados</h2>
<p class="sub">Do cadastro mais antigo ao mais novo. A sugestão diz por que aquela célula foi escolhida.</p>
<div class="rolagem"><table>
<thead><tr><th>Convidado</th><th>Perfil</th><th>Onde está</th><th>Por quê</th><th>Caminho</th></tr></thead>
<tbody>{"".join(linhas_convidados) or '<tr><td colspan="5">Nenhum convidado ainda.</td></tr>'}</tbody></table></div>"""


def _linha_da_celula(banco: Banco, c: Celula, ocupadas: dict[str, int]) -> str:
    aguardando = banco.aguardando_por_celula().get(c.codigo, 0)
    aprovados = len(banco.convidados_da_celula(c.codigo))
    if c.vagas is None:
        vagas = "sem limite"
    else:
        vagas = f"{max(c.vagas - ocupadas.get(c.codigo, 0), 0)} de {c.vagas}"
    publico = ", ".join(sorted(p.rotulo for p in c.publicos))
    if c.so_para is Sexo.FEMININO:
        publico += " · só mulheres"
    elif c.so_para is Sexo.MASCULINO:
        publico += " · só homens"
    inativa = ' <span class="selo cinza">encerrada</span>' if not c.ativa else ""
    return (
        f"<tr><td><b>{escape(c.codigo)}</b> {escape(c.nome)}{inativa}</td>"
        f"<td>{escape(c.lider.nome)}</td>"
        f"<td>{escape(c.bairro)} · {escape(c.dia.rotulo)}, {c.horario:%H:%M}</td>"
        f"<td>{escape(publico)}</td>"
        f'<td class="num">{vagas}</td><td class="num">{aguardando}</td><td class="num">{aprovados}</td></tr>'
    )


def _linha_do_convidado(
    banco: Banco, convidado_id: int, convidado: Convidado, no_join: dict[int, str]
) -> tuple[str, str]:
    """A linha do convidado na visão geral e a cor do selo, que também serve de contagem."""
    direcionamentos = banco.direcionamentos_do_convidado(convidado_id)
    sugestoes = banco.sugestoes(convidado_id)
    atual = next((d for d in reversed(direcionamentos) if d.situacao is not Situacao.RECUSADO), None)
    if convidado_id in no_join:
        classe, onde = "ambar", "fila do Join"
        motivo = no_join[convidado_id]
        if motivo == "sem sugestão":
            motivo = _por_que_sem_sugestao(banco, convidado_id, fluxo.opcoes(banco, convidado_id, 1))
        porque = motivo
    else:
        classe, texto = _ONDE_ESTA[atual.situacao]
        onde = f"{texto} · {atual.celula}"
        posicao = next((i for i, (c, _, _) in enumerate(sugestoes, 1) if c == atual.celula), None)
        motivo = next((m for c, _, m in sugestoes if c == atual.celula), None)
        if posicao:
            porque = f"{posicao}ª sugestão de {len(sugestoes)}: {motivo}"
        else:
            porque = atual.observacao or "escolhida por uma pessoa"
    caminho = "; ".join(
        f"{d.celula} recusada{': ' + d.observacao if d.observacao else ''}"
        for d in direcionamentos if d.situacao is Situacao.RECUSADO
    )
    perfil = f"{convidado.publico.rotulo} · {convidado.bairro} · {_dias(convidado)}"
    linha = (
        f"<tr><td><b>{escape(convidado.nome)}</b></td><td>{escape(perfil)}</td>"
        f'<td><span class="selo {classe}">{escape(onde)}</span></td>'
        f"<td>{escape(porque)}</td><td>{escape(caminho or '—')}</td></tr>"
    )
    return linha, classe
