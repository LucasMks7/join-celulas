"""Guarda redes, setores, pessoas, células, acompanhamentos, convidados e direcionamentos.

SQLite com SQL escrito à mão. As mudanças de esquema são migrações
numeradas: o número da última aplicada fica em `PRAGMA user_version`,
e abrir um banco antigo aplica só as que faltam.

A hierarquia é rede → setor → célula → líder. Os supervisores cuidam
de um setor: qualquer um deles aprova o convidado de qualquer célula
do setor. Uma pessoa é identificada pelo telefone, porque o mesmo líder
pode aparecer em várias planilhas com o nome escrito de jeitos
diferentes.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum
from pathlib import Path

from .localizacao import Coordenada, Local, Precisao, pasta_de_dados
from .modelo import Acompanhamento, Celula, Convidado, Dia, Pessoa, Publico, Sexo
from .pontuacao import Resultado
from .validacao import simplificar

MIGRACOES: list[str] = [
    # 1: a estrutura inicial.
    """
    CREATE TABLE redes (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        chave TEXT NOT NULL UNIQUE  -- nome simplificado: "Rede Azul" = "rede azul"
    );
    CREATE TABLE pessoas (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        telefone TEXT NOT NULL UNIQUE,
        email TEXT
    );
    CREATE TABLE celulas (
        codigo TEXT PRIMARY KEY,
        nome TEXT NOT NULL,
        rede_id INTEGER REFERENCES redes(id),
        campus TEXT NOT NULL,
        dia TEXT NOT NULL,
        horario TEXT NOT NULL,
        endereco TEXT NOT NULL,
        bairro TEXT NOT NULL,
        cidade TEXT NOT NULL,
        cep TEXT,
        publicos TEXT NOT NULL,  -- valores do Enum, separados por vírgula
        so_para TEXT,
        vagas INTEGER,
        ativa INTEGER NOT NULL DEFAULT 1,
        lider_id INTEGER NOT NULL REFERENCES pessoas(id),
        supervisor_id INTEGER REFERENCES pessoas(id),
        lat REAL,
        lon REAL,
        precisao TEXT
    );
    CREATE TABLE auxiliares (
        celula TEXT NOT NULL REFERENCES celulas(codigo) ON DELETE CASCADE,
        pessoa_id INTEGER NOT NULL REFERENCES pessoas(id),
        PRIMARY KEY (celula, pessoa_id)
    );
    CREATE TABLE acompanhamentos (
        celula TEXT NOT NULL REFERENCES celulas(codigo) ON DELETE CASCADE,
        mes TEXT NOT NULL,  -- AAAA-MM
        membros_ativos INTEGER NOT NULL CHECK (membros_ativos >= 0),
        precisa_de TEXT,
        informado_em TEXT NOT NULL,
        PRIMARY KEY (celula, mes)
    );
    CREATE TABLE convidados (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        telefone TEXT NOT NULL,
        email TEXT,
        sexo TEXT NOT NULL,
        endereco TEXT NOT NULL,
        bairro TEXT NOT NULL,
        cidade TEXT NOT NULL,
        cep TEXT,
        publico TEXT NOT NULL,
        culto TEXT NOT NULL,
        dias TEXT NOT NULL,  -- vazio = qualquer dia
        cadastrado_em TEXT NOT NULL,
        lat REAL,
        lon REAL,
        precisao TEXT
    );
    CREATE INDEX convidados_por_telefone ON convidados (telefone, cadastrado_em);
    CREATE TABLE sugestoes (
        convidado_id INTEGER NOT NULL REFERENCES convidados(id) ON DELETE CASCADE,
        ordem INTEGER NOT NULL,
        celula TEXT NOT NULL REFERENCES celulas(codigo),
        custo_km REAL NOT NULL,
        motivo TEXT NOT NULL,
        PRIMARY KEY (convidado_id, ordem)
    );
    CREATE TABLE direcionamentos (
        id INTEGER PRIMARY KEY,
        convidado_id INTEGER NOT NULL REFERENCES convidados(id) ON DELETE CASCADE,
        celula TEXT NOT NULL REFERENCES celulas(codigo),
        situacao TEXT NOT NULL,
        criado_em TEXT NOT NULL,
        atualizado_em TEXT NOT NULL,
        atualizado_por INTEGER REFERENCES pessoas(id),
        observacao TEXT
    );
    CREATE INDEX direcionamentos_por_celula ON direcionamentos (celula, situacao);
    """,
    # 2: o supervisor cuida da rede inteira (decidido em 09/12): qualquer
    # supervisor da rede aprova o convidado de qualquer célula dela. Quem
    # já supervisionava uma célula passa a supervisionar a rede dela.
    """
    CREATE TABLE supervisores_da_rede (
        rede_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
        pessoa_id INTEGER NOT NULL REFERENCES pessoas(id),
        PRIMARY KEY (rede_id, pessoa_id)
    );
    INSERT INTO supervisores_da_rede (rede_id, pessoa_id)
        SELECT DISTINCT rede_id, supervisor_id FROM celulas
        WHERE rede_id IS NOT NULL AND supervisor_id IS NOT NULL;
    """,
    # 3: o supervisor cuida de um setor, não da rede inteira (Lucas, 09/12:
    # rede → distrito → área → setor → célula). Cada rede que já existia
    # vira um setor com o mesmo nome, e os supervisores dela passam para
    # ele: ninguém perde a fila. Os auxiliares saem do sistema.
    """
    CREATE TABLE setores (
        id INTEGER PRIMARY KEY,
        nome TEXT NOT NULL,
        chave TEXT NOT NULL UNIQUE,  -- nome simplificado, como na rede
        rede_id INTEGER REFERENCES redes(id)
    );
    CREATE TABLE supervisores_do_setor (
        setor_id INTEGER NOT NULL REFERENCES setores(id) ON DELETE CASCADE,
        pessoa_id INTEGER NOT NULL REFERENCES pessoas(id),
        PRIMARY KEY (setor_id, pessoa_id)
    );
    ALTER TABLE celulas ADD COLUMN setor_id INTEGER REFERENCES setores(id);
    INSERT INTO setores (nome, chave, rede_id) SELECT nome, chave, id FROM redes;
    UPDATE celulas SET setor_id = (SELECT s.id FROM setores s WHERE s.rede_id = celulas.rede_id);
    INSERT INTO supervisores_do_setor (setor_id, pessoa_id)
        SELECT s.id, sr.pessoa_id FROM supervisores_da_rede sr
        JOIN setores s ON s.rede_id = sr.rede_id;
    DROP TABLE supervisores_da_rede;
    DROP TABLE auxiliares;
    """,
]

# Quem pode decidir sobre a célula `c`: os supervisores do setor dela.
# `:telefone` é quem pergunta. Célula sem setor não tem quem decida: o
# convidado dela vai para o Join.
_PODE_DECIDIR = """c.setor_id IN (
    SELECT ss.setor_id FROM supervisores_do_setor ss
    JOIN pessoas p ON p.id = ss.pessoa_id
    WHERE p.telefone = :telefone)"""

# O mesmo telefone dentro deste prazo é a mesma visita: quem preencheu o
# formulário duas vezes não vira dois convidados.
JANELA_DE_DUPLICATA = timedelta(days=30)


class Situacao(Enum):
    AGUARDANDO_SUPERVISOR = "aguardando_supervisor"
    APROVADO = "aprovado"
    RECUSADO = "recusado"
    LIDER_AVISADO = "lider_avisado"
    CONTATO_FEITO = "contato_feito"
    SEM_CONTATO = "sem_contato"


# O caminho de um direcionamento. Recusado, contato feito e sem contato
# encerram; quem fica sem contato ganha um direcionamento novo.
TRANSICOES: dict[Situacao, frozenset[Situacao]] = {
    Situacao.AGUARDANDO_SUPERVISOR: frozenset({Situacao.APROVADO, Situacao.RECUSADO}),
    Situacao.APROVADO: frozenset({Situacao.LIDER_AVISADO}),
    Situacao.LIDER_AVISADO: frozenset({Situacao.CONTATO_FEITO, Situacao.SEM_CONTATO}),
    Situacao.RECUSADO: frozenset(),
    Situacao.CONTATO_FEITO: frozenset(),
    Situacao.SEM_CONTATO: frozenset(),
}

# Contam como carga do líder: o convidado já foi aceito para a célula.
_ACEITOS = (
    Situacao.APROVADO.value,
    Situacao.LIDER_AVISADO.value,
    Situacao.CONTATO_FEITO.value,
)

# Ocupam vaga e pesam na carga do líder: os aceitos e quem espera o supervisor.
_OCUPAM = (Situacao.AGUARDANDO_SUPERVISOR.value, *_ACEITOS)


class TransicaoInvalida(ValueError):
    pass


@dataclass(frozen=True)
class Direcionamento:
    id: int
    convidado_id: int
    celula: str
    situacao: Situacao
    criado_em: datetime
    atualizado_em: datetime
    observacao: str | None = None


def _mes(dia: date) -> str:
    return f"{dia:%Y-%m}"


def _texto(enum: Enum | None) -> str | None:
    return enum.value if enum is not None else None


class Banco:
    def __init__(
        self,
        caminho: str | Path | None = None,
        agora: Callable[[], datetime] = datetime.now,
    ):
        if caminho is None:
            pasta_de_dados().mkdir(parents=True, exist_ok=True)
            caminho = pasta_de_dados() / "join-celulas.db"
        self._con = sqlite3.connect(str(caminho))
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys = ON")
        self._agora = agora
        try:
            self.migrar()
        except Exception:
            # No Windows, uma conexão aberta prende o arquivo.
            self._con.close()
            raise

    def agora(self) -> datetime:
        """O relógio do banco: nos testes, um relógio fixo."""
        return self._agora()

    def fechar(self) -> None:
        self._con.close()

    def __enter__(self) -> Banco:
        return self

    def __exit__(self, *_: object) -> None:
        self.fechar()

    @property
    def versao(self) -> int:
        return self._con.execute("PRAGMA user_version").fetchone()[0]

    def migrar(self) -> None:
        """Aplica, em ordem, as migrações que faltam, cada uma numa transação.

        Se uma falhar no meio, nada dela fica: o banco continua na versão
        anterior, inteiro.
        """
        for numero, sql in enumerate(MIGRACOES, start=1):
            if numero <= self.versao:
                continue
            try:
                self._con.executescript(f"BEGIN; {sql}; PRAGMA user_version = {numero}; COMMIT;")
            except sqlite3.Error:
                if self._con.in_transaction:
                    self._con.execute("ROLLBACK")
                raise

    # --- Redes e pessoas ---------------------------------------------------

    def salvar_rede(self, nome: str) -> int:
        nome = " ".join(nome.split())
        with self._con:
            self._con.execute(
                "INSERT INTO redes (nome, chave) VALUES (?, ?) ON CONFLICT (chave) DO NOTHING",
                (nome, simplificar(nome)),
            )
        return self._con.execute("SELECT id FROM redes WHERE chave = ?", (simplificar(nome),)).fetchone()[0]

    def redes(self) -> list[str]:
        return [r["nome"] for r in self._con.execute("SELECT nome FROM redes ORDER BY chave")]

    def salvar_setor(self, nome: str, rede: str | None = None) -> int:
        """Pelo nome simplificado. A rede, se vier, atualiza a anterior."""
        nome = " ".join(nome.split())
        rede_id = self.salvar_rede(rede) if rede else None
        with self._con:
            self._con.execute(
                """INSERT INTO setores (nome, chave, rede_id) VALUES (?, ?, ?)
                   ON CONFLICT (chave) DO UPDATE SET rede_id = COALESCE(excluded.rede_id, setores.rede_id)""",
                (nome, simplificar(nome), rede_id),
            )
        return self._con.execute("SELECT id FROM setores WHERE chave = ?", (simplificar(nome),)).fetchone()[0]

    def setores(self) -> list[tuple[str, str | None, tuple[Pessoa, ...]]]:
        """(setor, rede, supervisores) de cada setor, em ordem de rede e de setor."""
        linhas = self._con.execute(
            """SELECT s.nome, r.nome AS rede, p.nome AS p_nome, p.telefone, p.email
               FROM setores s
               LEFT JOIN redes r ON r.id = s.rede_id
               LEFT JOIN supervisores_do_setor ss ON ss.setor_id = s.id
               LEFT JOIN pessoas p ON p.id = ss.pessoa_id
               ORDER BY r.chave, s.chave, p.nome"""
        )
        setores: dict[str, tuple[str | None, list[Pessoa]]] = {}
        for linha in linhas:
            _, pessoas = setores.setdefault(linha["nome"], (linha["rede"], []))
            if linha["p_nome"]:
                pessoas.append(Pessoa(linha["p_nome"], linha["telefone"], linha["email"]))
        return [(nome, rede, tuple(pessoas)) for nome, (rede, pessoas) in setores.items()]

    def salvar_pessoa(self, pessoa: Pessoa) -> int:
        """Pelo telefone: a mesma pessoa tem o nome e o e-mail atualizados."""
        with self._con:
            self._con.execute(
                """INSERT INTO pessoas (nome, telefone, email) VALUES (?, ?, ?)
                   ON CONFLICT (telefone) DO UPDATE SET
                       nome = excluded.nome,
                       email = COALESCE(excluded.email, pessoas.email)""",
                (pessoa.nome, pessoa.telefone, pessoa.email),
            )
        return self._con.execute(
            "SELECT id FROM pessoas WHERE telefone = ?", (pessoa.telefone,)
        ).fetchone()[0]

    def pessoa(self, telefone: str) -> Pessoa | None:
        linha = self._con.execute("SELECT * FROM pessoas WHERE telefone = ?", (telefone,)).fetchone()
        return Pessoa(linha["nome"], linha["telefone"], linha["email"]) if linha else None

    def pessoa_por_id(self, pessoa_id: int) -> Pessoa | None:
        linha = self._con.execute("SELECT * FROM pessoas WHERE id = ?", (pessoa_id,)).fetchone()
        return Pessoa(linha["nome"], linha["telefone"], linha["email"]) if linha else None

    def adicionar_supervisor_do_setor(self, setor: str, pessoa: Pessoa, rede: str | None = None) -> None:
        """Para o supervisor que nenhuma linha da planilha de células cita."""
        setor_id = self.salvar_setor(setor, rede)
        pessoa_id = self.salvar_pessoa(pessoa)
        with self._con:
            self._con.execute(
                "INSERT OR IGNORE INTO supervisores_do_setor (setor_id, pessoa_id) VALUES (?, ?)",
                (setor_id, pessoa_id),
            )

    def supervisores(self) -> list[tuple[int, Pessoa, tuple[str, ...], int]]:
        """(id, pessoa, setores, convidados aguardando), em ordem de nome."""
        linhas = self._con.execute(
            """SELECT p.id, p.nome, p.telefone, p.email, s.nome AS setor FROM pessoas p
               JOIN supervisores_do_setor ss ON ss.pessoa_id = p.id
               JOIN setores s ON s.id = ss.setor_id
               ORDER BY p.nome, s.chave"""
        )
        pessoas: dict[int, tuple[Pessoa, list[str]]] = {}
        for linha in linhas:
            _, setores = pessoas.setdefault(
                linha["id"], (Pessoa(linha["nome"], linha["telefone"], linha["email"]), [])
            )
            setores.append(linha["setor"])
        return [
            (pid, pessoa, tuple(setores), len(self.fila_do_supervisor(pessoa.telefone)))
            for pid, (pessoa, setores) in pessoas.items()
        ]

    def pode_decidir(self, telefone: str, codigo: str) -> bool:
        """Se a pessoa supervisiona o setor da célula."""
        return self._con.execute(
            f"SELECT 1 FROM celulas c WHERE c.codigo = :codigo AND {_PODE_DECIDIR}",
            {"codigo": codigo, "telefone": telefone},
        ).fetchone() is not None

    def lideres(self) -> list[tuple[int, Pessoa, tuple[str, ...]]]:
        """(id, pessoa, células que lidera), em ordem de nome."""
        linhas = self._con.execute(
            """SELECT p.id, p.nome, p.telefone, p.email, c.codigo AS celula FROM pessoas p
               JOIN celulas c ON c.lider_id = p.id
               ORDER BY p.nome, c.codigo"""
        )
        pessoas: dict[int, tuple[Pessoa, list[str]]] = {}
        for linha in linhas:
            _, celulas = pessoas.setdefault(
                linha["id"], (Pessoa(linha["nome"], linha["telefone"], linha["email"]), [])
            )
            celulas.append(linha["celula"])
        return [(pid, pessoa, tuple(celulas)) for pid, (pessoa, celulas) in pessoas.items()]

    def celulas_da_pessoa(self, telefone: str) -> list[Celula]:
        """As células que a pessoa lidera."""
        return [c for c in self.celulas() if c.lider.telefone == telefone]

    # --- Células ----------------------------------------------------------

    def salvar_celula(self, celula: Celula, local: Local | None = None) -> None:
        """Cria ou atualiza pelo código.

        O supervisor da linha passa a supervisionar o setor da célula. Com
        dois supervisores no setor, basta cada um aparecer em uma linha.
        """
        rede_id = self.salvar_rede(celula.rede) if celula.rede else None
        setor_id = self.salvar_setor(celula.setor, celula.rede) if celula.setor else None
        lider_id = self.salvar_pessoa(celula.lider)
        supervisor_id = self.salvar_pessoa(celula.supervisor) if celula.supervisor else None
        valores = {
            "codigo": celula.codigo,
            "nome": celula.nome,
            "rede_id": rede_id,
            "setor_id": setor_id,
            "campus": celula.campus,
            "dia": celula.dia.value,
            "horario": f"{celula.horario:%H:%M}",
            "endereco": celula.endereco,
            "bairro": celula.bairro,
            "cidade": celula.cidade,
            "cep": celula.cep,
            "publicos": ",".join(sorted(p.value for p in celula.publicos)),
            "so_para": _texto(celula.so_para),
            "vagas": celula.vagas,
            "ativa": int(celula.ativa),
            "lider_id": lider_id,
            "supervisor_id": supervisor_id,
            "lat": local.ponto.lat if local else None,
            "lon": local.ponto.lon if local else None,
            "precisao": _texto(local.precisao) if local else None,
        }
        colunas = ", ".join(valores)
        marcas = ", ".join(f":{c}" for c in valores)
        atualizar = ", ".join(f"{c} = excluded.{c}" for c in valores if c != "codigo")
        with self._con:
            self._con.execute(
                f"INSERT INTO celulas ({colunas}) VALUES ({marcas}) "
                f"ON CONFLICT (codigo) DO UPDATE SET {atualizar}",
                valores,
            )
            if setor_id is not None and supervisor_id is not None:
                self._con.execute(
                    "INSERT OR IGNORE INTO supervisores_do_setor (setor_id, pessoa_id) VALUES (?, ?)",
                    (setor_id, supervisor_id),
                )

    def celulas(self, so_ativas: bool = False) -> list[Celula]:
        sql = """
            SELECT c.*, r.nome AS rede, st.nome AS setor,
                   l.nome AS l_nome, l.telefone AS l_tel, l.email AS l_email,
                   s.nome AS s_nome, s.telefone AS s_tel, s.email AS s_email
            FROM celulas c
            JOIN pessoas l ON l.id = c.lider_id
            LEFT JOIN pessoas s ON s.id = c.supervisor_id
            LEFT JOIN redes r ON r.id = c.rede_id
            LEFT JOIN setores st ON st.id = c.setor_id
        """
        if so_ativas:
            sql += " WHERE c.ativa = 1"
        sql += " ORDER BY c.codigo"
        return [self._celula(linha) for linha in self._con.execute(sql)]

    @staticmethod
    def _celula(linha: sqlite3.Row) -> Celula:
        supervisor = Pessoa(linha["s_nome"], linha["s_tel"], linha["s_email"]) if linha["s_nome"] else None
        return Celula(
            codigo=linha["codigo"],
            nome=linha["nome"],
            campus=linha["campus"],
            dia=Dia(linha["dia"]),
            horario=time.fromisoformat(linha["horario"]),
            endereco=linha["endereco"],
            bairro=linha["bairro"],
            cidade=linha["cidade"],
            cep=linha["cep"],
            publicos=frozenset(Publico(p) for p in linha["publicos"].split(",")),
            so_para=Sexo(linha["so_para"]) if linha["so_para"] else None,
            vagas=linha["vagas"],
            ativa=bool(linha["ativa"]),
            lider=Pessoa(linha["l_nome"], linha["l_tel"], linha["l_email"]),
            supervisor=supervisor,
            rede=linha["rede"],
            setor=linha["setor"],
        )

    def celula(self, codigo: str) -> Celula | None:
        # As células de uma igreja são centenas, não milhões: reaproveitar a
        # consulta de todas é mais simples do que manter duas.
        return next((c for c in self.celulas() if c.codigo == codigo), None)

    def locais_das_celulas(self) -> dict[str, Local | None]:
        return {
            linha["codigo"]: _local(linha)
            for linha in self._con.execute("SELECT codigo, lat, lon, precisao FROM celulas")
        }

    # --- Acompanhamento mensal ----------------------------------------------

    def registrar_acompanhamento(self, acompanhamento: Acompanhamento) -> None:
        """Um por célula e mês: informar de novo no mesmo mês corrige o anterior."""
        informado = acompanhamento.informado_em or self._agora()
        with self._con:
            self._con.execute(
                """INSERT INTO acompanhamentos (celula, mes, membros_ativos, precisa_de, informado_em)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (celula, mes) DO UPDATE SET
                       membros_ativos = excluded.membros_ativos,
                       precisa_de = excluded.precisa_de,
                       informado_em = excluded.informado_em""",
                (
                    acompanhamento.celula,
                    _mes(acompanhamento.mes),
                    acompanhamento.membros_ativos,
                    _texto(acompanhamento.precisa_de),
                    informado.isoformat(timespec="seconds"),
                ),
            )

    def ultimos_acompanhamentos(self) -> dict[str, Acompanhamento]:
        """O acompanhamento mais recente de cada célula que já informou algum."""
        linhas = self._con.execute(
            """SELECT a.* FROM acompanhamentos a
               WHERE a.mes = (SELECT MAX(mes) FROM acompanhamentos b WHERE b.celula = a.celula)"""
        )
        return {
            linha["celula"]: Acompanhamento(
                celula=linha["celula"],
                mes=date.fromisoformat(f"{linha['mes']}-01"),
                membros_ativos=linha["membros_ativos"],
                precisa_de=Sexo(linha["precisa_de"]) if linha["precisa_de"] else None,
                informado_em=datetime.fromisoformat(linha["informado_em"]),
            )
            for linha in linhas
        }

    # --- Convidados ---------------------------------------------------------

    def salvar_convidado(self, convidado: Convidado, local: Local | None = None) -> tuple[int, bool]:
        """Devolve (id, novo). O mesmo telefone em 30 dias é a mesma visita."""
        quando = convidado.cadastrado_em or self._agora()
        repetido = self._con.execute(
            """SELECT id FROM convidados
               WHERE telefone = ? AND cadastrado_em >= ? AND cadastrado_em <= ?
               ORDER BY cadastrado_em DESC LIMIT 1""",
            (
                convidado.telefone,
                (quando - JANELA_DE_DUPLICATA).isoformat(timespec="seconds"),
                (quando + JANELA_DE_DUPLICATA).isoformat(timespec="seconds"),
            ),
        ).fetchone()
        if repetido:
            return repetido["id"], False

        with self._con:
            cursor = self._con.execute(
                """INSERT INTO convidados (nome, telefone, email, sexo, endereco, bairro, cidade,
                       cep, publico, culto, dias, cadastrado_em, lat, lon, precisao)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    convidado.nome,
                    convidado.telefone,
                    convidado.email,
                    convidado.sexo.value,
                    convidado.endereco,
                    convidado.bairro,
                    convidado.cidade,
                    convidado.cep,
                    convidado.publico.value,
                    convidado.culto,
                    ",".join(d.value for d in Dia if d in convidado.dias),
                    quando.isoformat(timespec="seconds"),
                    local.ponto.lat if local else None,
                    local.ponto.lon if local else None,
                    _texto(local.precisao) if local else None,
                ),
            )
        return cursor.lastrowid, True

    def convidado(self, convidado_id: int) -> tuple[Convidado, Local | None] | None:
        linha = self._con.execute("SELECT * FROM convidados WHERE id = ?", (convidado_id,)).fetchone()
        if not linha:
            return None
        convidado = Convidado(
            nome=linha["nome"],
            telefone=linha["telefone"],
            sexo=Sexo(linha["sexo"]),
            endereco=linha["endereco"],
            bairro=linha["bairro"],
            cidade=linha["cidade"],
            publico=Publico(linha["publico"]),
            culto=linha["culto"],
            dias=frozenset(Dia(d) for d in linha["dias"].split(",") if d),
            email=linha["email"],
            cep=linha["cep"],
            cadastrado_em=datetime.fromisoformat(linha["cadastrado_em"]),
        )
        return convidado, _local(linha)

    def convidados(self) -> list[tuple[int, Convidado]]:
        """Todos os convidados, do cadastro mais antigo ao mais novo."""
        ids = [linha["id"] for linha in self._con.execute("SELECT id FROM convidados ORDER BY cadastrado_em, id")]
        return [(i, self.convidado(i)[0]) for i in ids]

    # --- Sugestões e direcionamentos -------------------------------------------

    def guardar_sugestoes(self, convidado_id: int, resultado: Resultado) -> None:
        """Substitui as sugestões anteriores: guarda só a conta mais recente."""
        with self._con:
            self._con.execute("DELETE FROM sugestoes WHERE convidado_id = ?", (convidado_id,))
            self._con.executemany(
                "INSERT INTO sugestoes (convidado_id, ordem, celula, custo_km, motivo) VALUES (?, ?, ?, ?, ?)",
                [
                    (convidado_id, ordem, s.celula.codigo, s.custo_km, s.motivo)
                    for ordem, s in enumerate(resultado.sugestoes, 1)
                ],
            )

    def sugestoes(self, convidado_id: int) -> list[tuple[str, float, str]]:
        """(célula, custo, motivo), na ordem sugerida."""
        return [
            (linha["celula"], linha["custo_km"], linha["motivo"])
            for linha in self._con.execute(
                "SELECT * FROM sugestoes WHERE convidado_id = ? ORDER BY ordem", (convidado_id,)
            )
        ]

    def direcionar(self, convidado_id: int, celula: str) -> int:
        """Envia o convidado para a fila dos supervisores do setor da célula."""
        agora = self._agora().isoformat(timespec="seconds")
        with self._con:
            cursor = self._con.execute(
                """INSERT INTO direcionamentos (convidado_id, celula, situacao, criado_em, atualizado_em)
                   VALUES (?, ?, ?, ?, ?)""",
                (convidado_id, celula, Situacao.AGUARDANDO_SUPERVISOR.value, agora, agora),
            )
        return cursor.lastrowid

    def mudar_situacao(
        self,
        direcionamento_id: int,
        nova: Situacao,
        por: Pessoa | None = None,
        observacao: str | None = None,
    ) -> None:
        """Avança o direcionamento, só pelos caminhos de TRANSICOES."""
        atual = self.direcionamento(direcionamento_id)
        if atual is None:
            raise KeyError(direcionamento_id)
        if nova not in TRANSICOES[atual.situacao]:
            raise TransicaoInvalida(f"de {atual.situacao.value} não se vai para {nova.value}")
        pessoa_id = self.salvar_pessoa(por) if por else None
        with self._con:
            self._con.execute(
                """UPDATE direcionamentos
                   SET situacao = ?, atualizado_em = ?, atualizado_por = ?,
                       observacao = COALESCE(?, observacao)
                   WHERE id = ?""",
                (nova.value, self._agora().isoformat(timespec="seconds"), pessoa_id, observacao, direcionamento_id),
            )

    def direcionamento(self, direcionamento_id: int) -> Direcionamento | None:
        linha = self._con.execute(
            "SELECT * FROM direcionamentos WHERE id = ?", (direcionamento_id,)
        ).fetchone()
        return _direcionamento(linha) if linha else None

    def direcionamentos_do_convidado(self, convidado_id: int) -> list[Direcionamento]:
        linhas = self._con.execute(
            "SELECT * FROM direcionamentos WHERE convidado_id = ? ORDER BY criado_em, id", (convidado_id,)
        )
        return [_direcionamento(linha) for linha in linhas]

    def fila_do_join(self) -> list[tuple[int, str]]:
        """(convidado, por quê) de quem precisa de uma pessoa do Join.

        Duas situações: nenhum direcionamento em andamento (todas as
        sugestões recusadas, ou nenhuma), ou um direcionamento esperando
        numa célula cujo setor não tem supervisor.
        """
        sem_caminho = self._con.execute(
            """SELECT c.id FROM convidados c
               WHERE NOT EXISTS (
                   SELECT 1 FROM direcionamentos d
                   WHERE d.convidado_id = c.id AND d.situacao != ?)
               ORDER BY c.cadastrado_em, c.id""",
            (Situacao.RECUSADO.value,),
        )
        sem_supervisor = self._con.execute(
            """SELECT d.convidado_id, d.celula FROM direcionamentos d
               JOIN celulas c ON c.codigo = d.celula
               WHERE d.situacao = ?
                 AND NOT EXISTS (SELECT 1 FROM supervisores_do_setor ss WHERE ss.setor_id = c.setor_id)
               ORDER BY d.criado_em, d.id""",
            (Situacao.AGUARDANDO_SUPERVISOR.value,),
        )
        fila = []
        for linha in sem_caminho:
            recusas = len(self.direcionamentos_do_convidado(linha["id"]))
            if recusas:
                plural = "sugestão recusada" if recusas == 1 else "sugestões recusadas"
                fila.append((linha["id"], f"{recusas} {plural}, sem outra opção"))
            else:
                fila.append((linha["id"], "sem sugestão"))
        fila += [(linha["convidado_id"], f"o setor da célula {linha['celula']} não tem supervisor") for linha in sem_supervisor]
        return fila

    def fila_do_supervisor(self, telefone: str) -> list[Direcionamento]:
        """O que espera a aprovação nos setores da pessoa, do mais antigo ao mais novo."""
        linhas = self._con.execute(
            f"""SELECT d.* FROM direcionamentos d
                JOIN celulas c ON c.codigo = d.celula
                WHERE d.situacao = :aguardando AND {_PODE_DECIDIR}
                ORDER BY d.criado_em, d.id""",
            {"telefone": telefone, "aguardando": Situacao.AGUARDANDO_SUPERVISOR.value},
        )
        return [_direcionamento(linha) for linha in linhas]

    def aguardando_por_celula(self) -> dict[str, int]:
        """Quantos convidados esperam o supervisor em cada célula."""
        linhas = self._con.execute(
            "SELECT celula, COUNT(*) AS total FROM direcionamentos WHERE situacao = ? GROUP BY celula",
            (Situacao.AGUARDANDO_SUPERVISOR.value,),
        )
        return {linha["celula"]: linha["total"] for linha in linhas}

    def convidados_da_celula(self, codigo: str, dias: int = 30) -> list[Direcionamento]:
        """Os aceitos para a célula nos últimos dias, do mais recente ao mais antigo.

        O que ainda espera o supervisor não entra: o líder só recebe quem
        foi aprovado.
        """
        desde = (self._agora() - timedelta(days=dias)).isoformat(timespec="seconds")
        marcas = ", ".join("?" for _ in _ACEITOS)
        linhas = self._con.execute(
            f"""SELECT * FROM direcionamentos
                WHERE celula = ? AND situacao IN ({marcas}) AND criado_em >= ?
                ORDER BY atualizado_em DESC, id DESC""",
            (codigo, *_ACEITOS, desde),
        )
        return [_direcionamento(linha) for linha in linhas]

    def convidados_recentes(self, dias: int = 30) -> dict[str, int]:
        """Quantos convidados cada célula recebeu nos últimos dias: a carga do líder e as vagas ocupadas.

        Conta quem foi aceito e também quem ainda espera o supervisor: sem
        isso, duas planilhas na mesma semana mandariam dois convidados para
        a última vaga. A recusa libera a vaga.
        """
        desde = (self._agora() - timedelta(days=dias)).isoformat(timespec="seconds")
        marcas = ", ".join("?" for _ in _OCUPAM)
        linhas = self._con.execute(
            f"""SELECT celula, COUNT(*) AS total FROM direcionamentos
                WHERE situacao IN ({marcas}) AND criado_em >= ?
                GROUP BY celula""",
            (*_OCUPAM, desde),
        )
        return {linha["celula"]: linha["total"] for linha in linhas}

    def importar_celulas(self, celulas: Iterable[Celula], locais: dict[str, Local | None] | None = None) -> int:
        total = 0
        for celula in celulas:
            self.salvar_celula(celula, (locais or {}).get(celula.codigo))
            total += 1
        return total


def _local(linha: sqlite3.Row) -> Local | None:
    if linha["lat"] is None:
        return None
    return Local(Coordenada(linha["lat"], linha["lon"]), Precisao(linha["precisao"]))


def _direcionamento(linha: sqlite3.Row) -> Direcionamento:
    return Direcionamento(
        id=linha["id"],
        convidado_id=linha["convidado_id"],
        celula=linha["celula"],
        situacao=Situacao(linha["situacao"]),
        criado_em=datetime.fromisoformat(linha["criado_em"]),
        atualizado_em=datetime.fromisoformat(linha["atualizado_em"]),
        observacao=linha["observacao"],
    )
