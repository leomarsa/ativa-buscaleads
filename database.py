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
    5: """
    CREATE TABLE modelos (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        nome      TEXT NOT NULL UNIQUE,
        texto     TEXT NOT NULL,
        imagem    TEXT NOT NULL DEFAULT '',
        criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE campanhas (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        nome          TEXT NOT NULL,
        lista_id      INTEGER REFERENCES listas(id) ON DELETE SET NULL,
        texto         TEXT NOT NULL DEFAULT '',
        imagem        TEXT NOT NULL DEFAULT '',
        inicio        TEXT NOT NULL,
        dias          TEXT NOT NULL,
        hora_inicio   TEXT NOT NULL,
        hora_fim      TEXT NOT NULL,
        limite_dia    INTEGER NOT NULL,
        intervalo_min INTEGER NOT NULL,
        situacao      TEXT NOT NULL DEFAULT 'rascunho'
                      CHECK (situacao IN ('rascunho', 'andamento', 'pausada', 'concluida', 'cancelada')),
        motivo        TEXT NOT NULL DEFAULT '',
        testada       TEXT NOT NULL DEFAULT '',
        teste_id      INTEGER REFERENCES whatsapp_mensagens(id) ON DELETE SET NULL,
        saidas_vistas INTEGER NOT NULL DEFAULT 0,
        criada_em     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        iniciada_em   TEXT NOT NULL DEFAULT '',
        concluida_em  TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE campanha_destinatarios (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        campanha_id INTEGER NOT NULL REFERENCES campanhas(id) ON DELETE CASCADE,
        lead_id     INTEGER REFERENCES leads(id) ON DELETE SET NULL,
        empresa     TEXT NOT NULL,
        numero      TEXT NOT NULL,
        chave       TEXT NOT NULL,
        texto       TEXT NOT NULL,
        situacao    TEXT NOT NULL DEFAULT 'fila'
                    CHECK (situacao IN ('fila', 'enviando', 'enviada', 'falha', 'incerta', 'fora')),
        motivo      TEXT NOT NULL DEFAULT '',
        resposta    TEXT NOT NULL DEFAULT '' CHECK (resposta IN ('', 'respondeu', 'saiu')),
        mensagem_id INTEGER REFERENCES whatsapp_mensagens(id) ON DELETE SET NULL,
        UNIQUE (campanha_id, chave)
    );
    CREATE INDEX idx_campanha_destinatarios_chave ON campanha_destinatarios (chave);
    CREATE INDEX idx_campanha_destinatarios_mensagem ON campanha_destinatarios (mensagem_id);
    CREATE TABLE whatsapp_recebidas (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        mensagem_id TEXT NOT NULL UNIQUE,
        numero      TEXT NOT NULL,
        campanha_id INTEGER REFERENCES campanhas(id) ON DELETE SET NULL,
        texto       TEXT NOT NULL,
        saiu        INTEGER NOT NULL DEFAULT 0,
        recebida_em TEXT NOT NULL
    );
    ALTER TABLE whatsapp_mensagens ADD COLUMN imagem TEXT NOT NULL DEFAULT '';
    ALTER TABLE whatsapp_mensagens ADD COLUMN campanha_id INTEGER REFERENCES campanhas(id) ON DELETE SET NULL;
    """,
    6: """
    CREATE TABLE oportunidades (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id      INTEGER NOT NULL REFERENCES leads(id) ON DELETE RESTRICT,
        etapa        TEXT NOT NULL DEFAULT 'a_contatar'
                     CHECK (etapa IN ('a_contatar', 'contatado', 'em_conversa', 'diagnostico', 'proposta')),
        servico      TEXT NOT NULL DEFAULT '',
        valor        INTEGER CHECK (valor >= 0),
        validade     TEXT NOT NULL DEFAULT '',
        contato      TEXT NOT NULL DEFAULT '',
        decisor      TEXT NOT NULL DEFAULT '',
        necessidade  TEXT NOT NULL DEFAULT '',
        prazo        TEXT NOT NULL DEFAULT '',
        acao         TEXT NOT NULL DEFAULT '',
        acao_data    TEXT NOT NULL DEFAULT '',
        acao_hora    TEXT NOT NULL DEFAULT '',
        desfecho     TEXT NOT NULL DEFAULT '' CHECK (desfecho IN ('', 'ganho', 'perdido')),
        motivo       TEXT NOT NULL DEFAULT '',
        criada_em    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        encerrada_em TEXT NOT NULL DEFAULT ''
    );
    CREATE UNIQUE INDEX idx_oportunidades_aberta ON oportunidades (lead_id) WHERE desfecho = '';
    CREATE INDEX idx_oportunidades_lead ON oportunidades (lead_id);
    CREATE TABLE oportunidade_eventos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        oportunidade_id INTEGER NOT NULL REFERENCES oportunidades(id) ON DELETE CASCADE,
        titulo          TEXT NOT NULL,
        texto           TEXT NOT NULL DEFAULT '',
        de              TEXT NOT NULL DEFAULT '',
        para            TEXT NOT NULL DEFAULT '',
        criado_em       TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE INDEX idx_oportunidade_eventos ON oportunidade_eventos (oportunidade_id, id);
    """,
    # refeita porque o nome passa a ser único dentro de cada uso, e o SQLite não troca essa regra em uma tabela pronta
    7: """
    CREATE TABLE modelos_novos (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        uso       TEXT NOT NULL DEFAULT 'campanha' CHECK (uso IN ('campanha', 'saudacao')),
        nome      TEXT NOT NULL,
        servico   TEXT NOT NULL DEFAULT '',
        texto     TEXT NOT NULL,
        imagem    TEXT NOT NULL DEFAULT '',
        chamada   TEXT NOT NULL DEFAULT '',
        apoio     TEXT NOT NULL DEFAULT '',
        figura    TEXT NOT NULL DEFAULT '',
        cor       TEXT NOT NULL DEFAULT '',
        foto      TEXT NOT NULL DEFAULT '',
        criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        UNIQUE (uso, nome)
    );
    INSERT INTO modelos_novos (id, nome, texto, imagem, criado_em) SELECT id, nome, texto, imagem, criado_em FROM modelos;
    DROP TABLE modelos;
    ALTER TABLE modelos_novos RENAME TO modelos;
    """,
    8: """
    CREATE TABLE clientes (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo                TEXT NOT NULL CHECK (tipo IN ('F', 'J')),
        documento           TEXT NOT NULL DEFAULT '',
        nome                TEXT NOT NULL,
        nome_fantasia       TEXT NOT NULL DEFAULT '',
        rg                  TEXT NOT NULL DEFAULT '',
        nascimento          TEXT NOT NULL DEFAULT '',
        inscricao_estadual  TEXT NOT NULL DEFAULT '',
        inscricao_municipal TEXT NOT NULL DEFAULT '',
        contato             TEXT NOT NULL DEFAULT '',
        atividade           TEXT NOT NULL DEFAULT '',
        origem              TEXT NOT NULL DEFAULT '',
        email               TEXT NOT NULL DEFAULT '',
        site                TEXT NOT NULL DEFAULT '',
        telefone            TEXT NOT NULL DEFAULT '',
        celular             TEXT NOT NULL DEFAULT '',
        cep                 TEXT NOT NULL DEFAULT '',
        logradouro          TEXT NOT NULL DEFAULT '',
        numero              TEXT NOT NULL DEFAULT '',
        complemento         TEXT NOT NULL DEFAULT '',
        bairro              TEXT NOT NULL DEFAULT '',
        municipio           TEXT NOT NULL DEFAULT '',
        uf                  TEXT NOT NULL DEFAULT '',
        observacao          TEXT NOT NULL DEFAULT '',
        ativo               INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
        lead_id             INTEGER REFERENCES leads(id) ON DELETE SET NULL,
        criado_em           TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        atualizado_em       TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE UNIQUE INDEX idx_clientes_documento ON clientes (documento) WHERE documento <> '';
    CREATE INDEX idx_clientes_lead ON clientes (lead_id);
    """,
    # os serviços que estavam só no Funil passam para o cadastro; o conjunto do portal da Ativa entra sem preço
    9: """
    CREATE TABLE produtos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo          TEXT NOT NULL UNIQUE,
        nome            TEXT NOT NULL,
        categoria       TEXT NOT NULL DEFAULT '',
        finalidade      TEXT NOT NULL CHECK (finalidade IN ('venda', 'locacao', 'ambos')),
        unidade         TEXT NOT NULL,
        marca           TEXT NOT NULL DEFAULT '',
        modelo          TEXT NOT NULL DEFAULT '',
        codigo_barras   TEXT NOT NULL DEFAULT '',
        ncm             TEXT NOT NULL DEFAULT '',
        fornecedor      TEXT NOT NULL DEFAULT '',
        localizacao     TEXT NOT NULL DEFAULT '',
        custo           INTEGER CHECK (custo >= 0),
        preco           INTEGER CHECK (preco >= 0),
        preco_locacao   INTEGER CHECK (preco_locacao >= 0),
        periodo_locacao TEXT NOT NULL DEFAULT '',
        estoque         INTEGER CHECK (estoque >= 0),
        estoque_minimo  INTEGER CHECK (estoque_minimo >= 0),
        foto            TEXT NOT NULL DEFAULT '',
        descricao       TEXT NOT NULL DEFAULT '',
        observacao      TEXT NOT NULL DEFAULT '',
        ativo           INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
        criado_em       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        atualizado_em   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE servicos (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo        TEXT NOT NULL UNIQUE,
        nome          TEXT NOT NULL COLLATE NOCASE UNIQUE,
        categoria     TEXT NOT NULL DEFAULT '',
        cobranca      TEXT NOT NULL DEFAULT 'Valor fechado',
        prazo         TEXT NOT NULL DEFAULT '',
        item_servico  TEXT NOT NULL DEFAULT '',
        custo         INTEGER CHECK (custo >= 0),
        preco         INTEGER CHECK (preco >= 0),
        descricao     TEXT NOT NULL DEFAULT '',
        incluso       TEXT NOT NULL DEFAULT '',
        observacao    TEXT NOT NULL DEFAULT '',
        no_funil      INTEGER NOT NULL DEFAULT 1 CHECK (no_funil IN (0, 1)),
        ativo         INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
        criado_em     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    WITH RECURSIVE
        texto (t) AS (SELECT COALESCE((SELECT valor FROM configuracoes WHERE chave = 'funil_servicos' AND valor <> ''),
                                      'Site' || char(10) || 'Perfil no Google' || char(10) || 'Site e perfil no Google') || char(10)),
        linhas (n, nome, resto) AS (
            SELECT 0, '', t FROM texto
            UNION ALL
            SELECT n + 1, substr(resto, 1, instr(resto, char(10)) - 1), substr(resto, instr(resto, char(10)) + 1)
            FROM linhas WHERE resto <> '')
    INSERT OR IGNORE INTO servicos (codigo, nome, categoria)
        SELECT 'S' || printf('%04d', n), nome, CASE WHEN nome IN ('Site', 'Perfil no Google', 'Site e perfil no Google')
                                                    THEN 'Presença digital' ELSE '' END
        FROM linhas WHERE nome <> '' ORDER BY n;
    INSERT OR IGNORE INTO servicos (codigo, nome, categoria, descricao)
        SELECT 'S' || printf('%04d', (SELECT MAX(CAST(substr(codigo, 2) AS INTEGER)) FROM servicos) + p.n), p.nome, p.categoria, p.descricao
        FROM (
            SELECT 1 AS n, 'Painel de LED' AS nome, 'Eventos' AS categoria, 'Locação de painéis de LED para feiras, congressos e eventos, com projeto, montagem, operação e desmontagem.' AS descricao
            UNION ALL SELECT 2, 'Totens interativos', 'Eventos', 'Totens com tela touch para credenciamento, autoatendimento e informação ao público.'
            UNION ALL SELECT 3, 'Sonorização', 'Eventos', 'Sonorização dimensionada para o público, o ambiente e a programação do evento.'
            UNION ALL SELECT 4, 'Iluminação cênica', 'Eventos', 'Iluminação para apresentações, shows e eventos corporativos, com moving heads, par LED e controle DMX.'
            UNION ALL SELECT 5, 'Estruturas para eventos', 'Eventos', 'Box truss e palco praticável para palcos, pórticos e estandes.'
            UNION ALL SELECT 6, 'Internet para eventos', 'Eventos', 'Conexão via satélite ou link dedicado, com equipamentos de rede e equipe técnica.'
            UNION ALL SELECT 7, 'Energia e climatização', 'Eventos', 'Locação de geradores e climatização para eventos, feiras e contingência.'
            UNION ALL SELECT 8, 'Sistema AtivaSGA', 'Sistemas', 'Filas e atendimento: senhas por totem ou QR Code, painel na TV e relatórios em tempo real.'
            UNION ALL SELECT 9, 'Sistema AtivaSGE', 'Sistemas', 'Credenciamento de eventos: inscrições, check-in por QR Code, impressão de crachás e certificados digitais.'
            UNION ALL SELECT 10, 'Sistema AtivaPOS', 'Sistemas', 'Pedidos e vendas: cardápio digital, totem, tela da cozinha e delivery em um só sistema.'
        ) AS p ORDER BY p.n;
    DELETE FROM configuracoes WHERE chave = 'funil_servicos';
    """,
    10: """
    CREATE TABLE agente_tarefas (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        nome       TEXT NOT NULL,
        parametros TEXT NOT NULL,
        montar_lista INTEGER NOT NULL DEFAULT 1,
        lista_id   INTEGER REFERENCES listas(id) ON DELETE SET NULL,
        repetir    TEXT NOT NULL CHECK (repetir IN ('uma', 'diaria', 'semanal')),
        dias       TEXT NOT NULL DEFAULT '',
        data       TEXT NOT NULL DEFAULT '',
        hora       TEXT NOT NULL,
        ativa      INTEGER NOT NULL DEFAULT 1,
        proxima    TEXT NOT NULL DEFAULT '',
        tentativas INTEGER NOT NULL DEFAULT 0,
        criada_em  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE TABLE agente_execucoes (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        tarefa_id    INTEGER REFERENCES agente_tarefas(id) ON DELETE SET NULL,
        nome         TEXT NOT NULL,
        manual       INTEGER NOT NULL DEFAULT 0,
        iniciada_em  TEXT NOT NULL,
        terminada_em TEXT NOT NULL DEFAULT '',
        situacao     TEXT NOT NULL,
        mensagem     TEXT NOT NULL DEFAULT '',
        busca_id     INTEGER REFERENCES buscas(id) ON DELETE SET NULL,
        lista_id     INTEGER REFERENCES listas(id) ON DELETE SET NULL,
        encontrados  INTEGER NOT NULL DEFAULT 0,
        novos        INTEGER NOT NULL DEFAULT 0,
        na_lista     INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX idx_agente_execucoes_tarefa ON agente_execucoes (tarefa_id);
    CREATE TABLE agente_vistos (
        tarefa_id INTEGER NOT NULL REFERENCES agente_tarefas(id) ON DELETE CASCADE,
        lista_id  INTEGER NOT NULL REFERENCES listas(id) ON DELETE CASCADE,
        lead_id   INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        PRIMARY KEY (tarefa_id, lista_id, lead_id)
    );
    """,
    # chave única: cada número recebe boas-vindas no máximo uma vez
    11: """
    CREATE TABLE boas_vindas (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        tarefa_id   INTEGER REFERENCES agente_tarefas(id) ON DELETE SET NULL,
        tarefa      TEXT NOT NULL DEFAULT '',
        lead_id     INTEGER REFERENCES leads(id) ON DELETE SET NULL,
        empresa     TEXT NOT NULL,
        numero      TEXT NOT NULL,
        chave       TEXT NOT NULL UNIQUE,
        texto       TEXT NOT NULL,
        situacao    TEXT NOT NULL DEFAULT 'pendente'
                    CHECK (situacao IN ('pendente', 'aprovada', 'enviando', 'enviada', 'falha', 'incerta', 'recusada', 'fora')),
        motivo      TEXT NOT NULL DEFAULT '',
        resposta    TEXT NOT NULL DEFAULT '' CHECK (resposta IN ('', 'respondeu', 'sim', 'saiu')),
        mensagem_id INTEGER REFERENCES whatsapp_mensagens(id) ON DELETE SET NULL,
        criada_em   TEXT NOT NULL,
        aprovada_em TEXT NOT NULL DEFAULT '',
        enviada_em  TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_boas_vindas_situacao ON boas_vindas (situacao);
    CREATE INDEX idx_boas_vindas_mensagem ON boas_vindas (mensagem_id);
    ALTER TABLE whatsapp_recebidas ADD COLUMN boas_vinda_id INTEGER REFERENCES boas_vindas(id) ON DELETE SET NULL;
    ALTER TABLE agente_tarefas ADD COLUMN boas_vindas INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE agente_tarefas ADD COLUMN saudacao_id INTEGER REFERENCES modelos(id) ON DELETE SET NULL;
    ALTER TABLE agente_execucoes ADD COLUMN boas_vindas INTEGER NOT NULL DEFAULT 0;
    """,
    # as permissões são chaves de acesso.py separadas por espaço; o perfil 1 pode tudo. As de pedidos e relatórios esperam os módulos deles
    12: """
    CREATE TABLE perfis (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        nome       TEXT NOT NULL COLLATE NOCASE UNIQUE,
        descricao  TEXT NOT NULL DEFAULT '',
        permissoes TEXT NOT NULL DEFAULT ''
    );
    INSERT INTO perfis (id, nome, descricao, permissoes) VALUES
        (1, 'Administrador', 'Acesso completo, inclusive usuários, perfis e backup.', ''),
        (2, 'Gerente', 'Acompanha e libera o trabalho da equipe, com custo e margem.',
         'leads.usar funil.usar clientes.usar catalogo.usar catalogo.editar valores.custo whatsapp.enviar campanhas.usar marketing.usar copiloto.usar envios.liberar dados.exportar registros.excluir pedidos.ver pedidos.criar pedidos.todos pedidos.confirmar pedidos.cancelar pedidos.receber pedidos.excluir relatorios.ver relatorios.exportar'),
        (3, 'Vendedor', 'Busca empresas, conduz o funil e atende clientes.',
         'leads.usar funil.usar clientes.usar catalogo.usar whatsapp.enviar pedidos.ver pedidos.criar pedidos.confirmar relatorios.ver'),
        (4, 'Operador', 'Cuida dos cadastros e prepara listas, campanhas e materiais.',
         'leads.usar clientes.usar catalogo.usar catalogo.editar whatsapp.enviar campanhas.usar marketing.usar copiloto.usar pedidos.ver pedidos.todos pedidos.receber relatorios.ver');
    CREATE TABLE usuarios (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        nome          TEXT NOT NULL,
        login         TEXT NOT NULL COLLATE NOCASE UNIQUE,
        email         TEXT NOT NULL DEFAULT '',
        telefone      TEXT NOT NULL DEFAULT '',
        perfil_id     INTEGER NOT NULL REFERENCES perfis(id) ON DELETE RESTRICT,
        senha         TEXT NOT NULL,
        trocar_senha  INTEGER NOT NULL DEFAULT 0 CHECK (trocar_senha IN (0, 1)),
        ativo         INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
        ultimo_acesso TEXT NOT NULL DEFAULT '',
        criado_em     TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    """,
    13: """
    CREATE TABLE pedidos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        cliente_id      INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
        vendedor_id     INTEGER REFERENCES usuarios(id) ON DELETE RESTRICT,
        oportunidade_id INTEGER REFERENCES oportunidades(id) ON DELETE SET NULL,
        situacao        TEXT NOT NULL DEFAULT 'orcamento'
                        CHECK (situacao IN ('orcamento', 'confirmado', 'andamento', 'concluido', 'cancelado')),
        referencia      TEXT NOT NULL DEFAULT '',
        data            TEXT NOT NULL,
        validade        TEXT NOT NULL DEFAULT '',
        entrega         TEXT NOT NULL DEFAULT '',
        devolucao       TEXT NOT NULL DEFAULT '',
        local_entrega   TEXT NOT NULL DEFAULT '',
        desconto        INTEGER NOT NULL DEFAULT 0 CHECK (desconto >= 0),
        desconto_pct    INTEGER CHECK (desconto_pct BETWEEN 0 AND 10000),
        frete           INTEGER NOT NULL DEFAULT 0 CHECK (frete >= 0),
        outras          INTEGER NOT NULL DEFAULT 0 CHECK (outras >= 0),
        total           INTEGER NOT NULL CHECK (total >= 0),
        custo           INTEGER,
        condicoes       TEXT NOT NULL DEFAULT '',
        interna         TEXT NOT NULL DEFAULT '',
        motivo          TEXT NOT NULL DEFAULT '',
        criado_em       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        atualizado_em   TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        confirmado_em   TEXT NOT NULL DEFAULT '',
        concluido_em    TEXT NOT NULL DEFAULT '',
        cancelado_em    TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_pedidos_cliente ON pedidos (cliente_id);
    CREATE INDEX idx_pedidos_oportunidade ON pedidos (oportunidade_id);
    CREATE TABLE pedido_itens (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        pedido_id    INTEGER NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
        ordem        INTEGER NOT NULL,
        tipo         TEXT NOT NULL CHECK (tipo IN ('produto', 'locacao', 'servico')),
        produto_id   INTEGER REFERENCES produtos(id) ON DELETE SET NULL,
        servico_id   INTEGER REFERENCES servicos(id) ON DELETE SET NULL,
        codigo       TEXT NOT NULL DEFAULT '',
        descricao    TEXT NOT NULL,
        detalhe      TEXT NOT NULL DEFAULT '',
        unidade      TEXT NOT NULL DEFAULT '',
        quantidade   INTEGER NOT NULL CHECK (quantidade > 0),
        periodos     INTEGER NOT NULL DEFAULT 1 CHECK (periodos > 0),
        periodo      TEXT NOT NULL DEFAULT '',
        preco        INTEGER NOT NULL CHECK (preco >= 0),
        desconto     INTEGER NOT NULL DEFAULT 0 CHECK (desconto >= 0),
        desconto_pct INTEGER CHECK (desconto_pct BETWEEN 0 AND 10000),
        total        INTEGER NOT NULL CHECK (total >= 0),
        custo        INTEGER CHECK (custo >= 0),
        baixa        INTEGER NOT NULL DEFAULT 0 CHECK (baixa >= 0)
    );
    CREATE INDEX idx_pedido_itens_pedido ON pedido_itens (pedido_id, ordem);
    CREATE INDEX idx_pedido_itens_produto ON pedido_itens (produto_id);
    CREATE TABLE pedido_parcelas (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        pedido_id   INTEGER NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
        numero      INTEGER NOT NULL,
        vencimento  TEXT NOT NULL,
        valor       INTEGER NOT NULL CHECK (valor > 0),
        forma       TEXT NOT NULL DEFAULT '',
        recebida_em TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX idx_pedido_parcelas_pedido ON pedido_parcelas (pedido_id, numero);
    CREATE TABLE pedido_eventos (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        pedido_id INTEGER NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
        usuario   TEXT NOT NULL DEFAULT '',
        titulo    TEXT NOT NULL,
        texto     TEXT NOT NULL DEFAULT '',
        criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
    );
    CREATE INDEX idx_pedido_eventos_pedido ON pedido_eventos (pedido_id, id);
    CREATE TABLE vendedor_metas (
        usuario_id INTEGER PRIMARY KEY REFERENCES usuarios(id) ON DELETE CASCADE,
        meta       INTEGER CHECK (meta >= 0),
        comissao   INTEGER CHECK (comissao BETWEEN 0 AND 10000)
    );
    """,
    # mensagem que leva o PDF de um pedido: o arquivo é gerado na hora do envio, e aqui fica só o nome dele
    14: """
    ALTER TABLE whatsapp_mensagens ADD COLUMN pedido_id INTEGER REFERENCES pedidos(id) ON DELETE SET NULL;
    ALTER TABLE whatsapp_mensagens ADD COLUMN documento TEXT NOT NULL DEFAULT '';
    CREATE INDEX idx_whatsapp_mensagens_pedido ON whatsapp_mensagens (pedido_id);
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
