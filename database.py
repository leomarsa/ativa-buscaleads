"""Banco SQLite: conexão, criação, migrações numeradas (PRAGMA user_version), configurações e backup."""
import sqlite3
from contextlib import closing
from datetime import datetime

import paths

# Cada número é aplicado uma única vez. Para mudar a estrutura, acrescente um número: nunca edite os anteriores.
MIGRACOES = {
    1: """
    CREATE TABLE configuracoes (
        chave TEXT PRIMARY KEY,
        valor TEXT NOT NULL
    );
    CREATE TABLE buscas (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo         TEXT NOT NULL,
        uf           TEXT NOT NULL,
        cidade       TEXT NOT NULL,
        bairro       TEXT NOT NULL DEFAULT '',
        opcoes       TEXT NOT NULL DEFAULT '{}',
        situacao     TEXT NOT NULL,
        mensagem     TEXT NOT NULL DEFAULT '',
        encontrados  INTEGER NOT NULL DEFAULT 0,
        novos        INTEGER NOT NULL DEFAULT 0,
        duracao_s    INTEGER NOT NULL DEFAULT 0,
        criada_em    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE leads (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        chave         TEXT NOT NULL UNIQUE,
        nome          TEXT NOT NULL,
        telefone      TEXT NOT NULL DEFAULT '',
        email         TEXT NOT NULL DEFAULT '',
        site          TEXT NOT NULL DEFAULT '',
        categoria     TEXT NOT NULL DEFAULT '',
        endereco      TEXT NOT NULL DEFAULT '',
        cidade        TEXT NOT NULL DEFAULT '',
        uf            TEXT NOT NULL DEFAULT '',
        nota          REAL,
        avaliacoes    INTEGER,
        latitude      REAL,
        longitude     REAL,
        link_maps     TEXT NOT NULL DEFAULT '',
        instagram     TEXT NOT NULL DEFAULT '',
        facebook      TEXT NOT NULL DEFAULT '',
        linkedin      TEXT NOT NULL DEFAULT '',
        tiktok        TEXT NOT NULL DEFAULT '',
        youtube       TEXT NOT NULL DEFAULT '',
        x             TEXT NOT NULL DEFAULT '',
        criado_em     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE busca_leads (
        busca_id INTEGER NOT NULL REFERENCES buscas(id) ON DELETE CASCADE,
        lead_id  INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        novo     INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (busca_id, lead_id)
    );
    CREATE INDEX idx_leads_cidade ON leads (uf, cidade);
    CREATE INDEX idx_busca_leads_lead ON busca_leads (lead_id);
    """,
    2: """
    CREATE TABLE credenciais (
        nome          TEXT PRIMARY KEY,
        valor         BLOB NOT NULL,
        atualizada_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE whatsapp_instancias (
        nome          TEXT PRIMARY KEY,
        integracao    TEXT NOT NULL DEFAULT '',
        numero        TEXT NOT NULL DEFAULT '',
        perfil        TEXT NOT NULL DEFAULT '',
        estado        TEXT NOT NULL DEFAULT '',
        verificada_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE whatsapp_autorizados (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        numero    TEXT NOT NULL UNIQUE,
        nome      TEXT NOT NULL DEFAULT '',
        ativo     INTEGER NOT NULL DEFAULT 1,
        criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE whatsapp_mensagens (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id     INTEGER REFERENCES leads(id) ON DELETE SET NULL,
        instancia   TEXT NOT NULL,
        numero      TEXT NOT NULL,
        conteudo    TEXT NOT NULL,
        status      TEXT NOT NULL CHECK (status IN ('enviando', 'enviada', 'falha')),
        tentativas  INTEGER NOT NULL DEFAULT 1,
        mensagem_id TEXT NOT NULL DEFAULT '',
        erro        TEXT NOT NULL DEFAULT '',
        criada_em   TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        enviada_em  TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_whatsapp_mensagens_lead ON whatsapp_mensagens (lead_id);
    """,
    3: """
    CREATE TABLE whatsapp_numeros (
        numero        TEXT PRIMARY KEY,
        existe        INTEGER NOT NULL,
        verificado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    """,
    4: """
    CREATE TABLE whatsapp_permissoes (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        numero     TEXT NOT NULL,
        situacao   TEXT NOT NULL CHECK (situacao IN ('autorizou', 'nao_quer', 'removida')),
        origem     TEXT NOT NULL DEFAULT '',
        observacao TEXT NOT NULL DEFAULT '',
        data       TEXT NOT NULL,
        criado_em  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE INDEX idx_whatsapp_permissoes_numero ON whatsapp_permissoes (numero, id);
    CREATE TABLE listas (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        nome      TEXT NOT NULL,
        criada_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE lista_leads (
        lista_id INTEGER NOT NULL REFERENCES listas(id) ON DELETE CASCADE,
        lead_id  INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        PRIMARY KEY (lista_id, lead_id)
    );
    CREATE INDEX idx_lista_leads_lead ON lista_leads (lead_id);
    """,
}
VERSAO = max(MIGRACOES)

_con = None


def conexao() -> sqlite3.Connection:
    """Conexão única da interface. Use somente na thread principal."""
    if _con is None:
        inicializar()
    return _con


def inicializar():
    global _con
    fechar()
    caminho = paths.banco()
    existia = caminho.exists() and caminho.stat().st_size > 0
    con = sqlite3.connect(caminho, timeout=30)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        if versao > VERSAO:
            raise sqlite3.DatabaseError("O banco foi criado por uma versão mais nova do AtivaBuscaLEADs.")
        if existia and versao < VERSAO:
            copiar(con, paths.subpasta("backups") / f"antes_v{VERSAO}_{_agora()}.db")
        for numero in range(versao + 1, VERSAO + 1):
            # o script inteiro e o número da versão entram juntos, ou nada entra
            con.executescript(f"BEGIN IMMEDIATE;{MIGRACOES[numero]};PRAGMA user_version = {numero};COMMIT;")
    except BaseException:
        con.close()
        raise
    _con = con
    return con


def fechar():
    global _con
    if _con is not None:
        _con.close()
        _con = None


def obter_config(chave: str, padrao: str = "") -> str:
    r = conexao().execute("SELECT valor FROM configuracoes WHERE chave = ?", (chave,)).fetchone()
    return r["valor"] if r else padrao


def salvar_config(chave: str, valor):
    with conexao() as con:
        con.execute("INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                    "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor", (chave, str(valor)))


def salvar_configs(valores: dict):
    """Grava várias configurações de uma vez: ou todas, ou nenhuma."""
    with conexao() as con:
        con.executemany("INSERT INTO configuracoes (chave, valor) VALUES (?, ?) "
                        "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                        [(k, str(v)) for k, v in valores.items()])


def _agora() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def copiar(origem: sqlite3.Connection, destino):
    with closing(sqlite3.connect(destino)) as copia:
        origem.backup(copia)


def fazer_backup(prefixo: str = "ativabuscaleads") -> str:
    destino = paths.subpasta("backups") / f"{prefixo}_{_agora()}.db"
    copiar(conexao(), destino)
    return str(destino)
