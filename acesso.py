"""Usuários, perfis de acesso e a sessão de quem está usando o programa (SQLite). Use somente na thread principal.

Enquanto não houver usuário cadastrado, o programa abre sem senha e tudo é permitido. As permissões organizam o trabalho dentro do
programa: não cifram o banco, então quem tem acesso à pasta de dados no Windows consegue ler o arquivo.
"""
import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time

import database
from database import conexao

ADMIN = 1                       # id do perfil Administrador, que pode tudo e não muda
# (grupo, ((chave, rótulo), ...)). Um módulo novo acrescenta o grupo dele aqui e, se tiver tela, em TELAS.
PERMISSOES = (
    ("Captar", (("leads.usar", "Buscar leads, Meus leads e Histórico"),)),
    ("Vender", (("funil.usar", "Funil de vendas"), ("clientes.usar", "Clientes"), ("catalogo.usar", "Consultar produtos e serviços"),
                ("catalogo.editar", "Cadastrar e alterar produtos e serviços"), ("valores.custo", "Ver custo e margem"))),
    ("Vendas", (("pedidos.ver", "Ver os próprios orçamentos e pedidos"), ("pedidos.todos", "Ver os pedidos de toda a equipe"),
                ("pedidos.criar", "Criar e alterar orçamentos"), ("pedidos.confirmar", "Confirmar pedidos"), ("pedidos.cancelar", "Cancelar e reabrir pedidos"),
                ("pedidos.receber", "Registrar e estornar recebimentos"), ("pedidos.excluir", "Excluir orçamentos"))),
    ("Divulgar", (("whatsapp.enviar", "WhatsApp, uma empresa por vez"), ("campanhas.usar", "Campanhas, listas e autorizações"),
                  ("marketing.usar", "Marketing"), ("copiloto.usar", "Copiloto IA"), ("envios.liberar", "Iniciar campanhas e aprovar boas-vindas"))),
    ("Relatórios", (("relatorios.ver", "Ver relatórios dos módulos liberados acima"), ("relatorios.exportar", "Exportar relatórios em PDF, Excel e CSV"))),
    ("Dados e sistema", (("dados.exportar", "Exportar em Excel e CSV"), ("registros.excluir", "Excluir cadastros e retirar do funil"),
                         ("whatsapp.configurar", "Configurar o WhatsApp Connect"), ("sistema.configurar", "Configurações do programa"))),
)
SO_ADMIN = {"usuarios.gerir": "Usuários e perfis", "sistema.backup": "Backup e migração"}
TELAS = {"agente": "copiloto.usar", "relatorios": "relatorios.ver", "buscar": "leads.usar", "fornecedores": "leads.usar", "historico": "leads.usar", "funil": "funil.usar", "vendas": "pedidos.ver",
         "clientes": "clientes.usar", "produtos": "catalogo.usar", "servicos": "catalogo.usar", "campanhas": "campanhas.usar",
         "marketing": "marketing.usar", "whatsapp": "whatsapp.configurar", "config": "sistema.configurar", "usuarios": "usuarios.gerir"}
SENHA_MINIMA = 8
MAX_ERROS, ESPERA_S = 5, 30
_RECUPERACAO, _ULTIMO = "acesso_recuperacao", "acesso_ultimo"

_sessao = None
_erros = {}                     # login: (erros seguidos, momento do último)


class ErroAcesso(ValueError):
    pass


class SemPermissao(ErroAcesso):
    """O texto já pode ser mostrado."""

    def __init__(self, chave):
        super().__init__(f"O seu perfil não tem permissão para isto: {rotulo(chave)}.\n\nSe precisar, peça ao administrador.")
        self.chave = chave


def rotulo(chave: str) -> str:
    return {**dict(p for _, itens in PERMISSOES for p in itens), **SO_ADMIN}.get(chave, chave)


# ------------------------------------------------------------ sessão
def ativo() -> bool:
    """Se já existe usuário: a partir daí, o programa pede a senha ao abrir."""
    return conexao().execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None


def usuario():
    """{"id", "nome", "login", "perfil", "perfil_id", ...} de quem entrou, ou None."""
    return dict(_sessao["usuario"]) if _sessao else None


def pode(chave: str) -> bool:
    if _sessao is None:
        return not ativo()
    if _sessao["usuario"]["trocar_senha"]:
        return False
    return _sessao["usuario"]["perfil_id"] == ADMIN or chave in _sessao["permissoes"]


def exigir(chave: str):
    if not pode(chave):
        raise SemPermissao(chave)


def pode_tela(tela: str) -> bool:
    return tela not in TELAS or pode(TELAS[tela])


def ultimo_login() -> str:
    return database.obter_config(_ULTIMO)


def _abrir_sessao(usuario_id: int):
    global _sessao
    u = obter(usuario_id)
    _sessao = {"usuario": u, "permissoes": frozenset(obter_perfil(u["perfil_id"])["permissoes"])}


def entrar(login: str, senha: str) -> dict:
    login = login.strip().lower()
    erros, quando = _erros.get(login, (0, 0))
    falta = ESPERA_S - (time.monotonic() - quando)
    if erros >= MAX_ERROS and falta > 0:
        raise ErroAcesso(f"Muitas tentativas. Espere {int(falta) + 1} segundos e tente de novo.")
    r = conexao().execute("SELECT id, senha, ativo FROM usuarios WHERE login = ?", (login,)).fetchone()
    if not _confere(senha, r["senha"] if r else _FALSA):
        _erros[login] = erros + 1, time.monotonic()
        raise ErroAcesso("Usuário ou senha incorretos.")
    if not r["ativo"]:
        raise ErroAcesso("Este usuário está inativo. Fale com o administrador.")
    _erros.pop(login, None)
    with conexao() as con:
        con.execute("UPDATE usuarios SET ultimo_acesso = datetime('now', 'localtime') WHERE id = ?", (r["id"],))
    database.salvar_config(_ULTIMO, login)
    _abrir_sessao(r["id"])
    return usuario()


def sair():
    global _sessao
    _sessao = None


# ------------------------------------------------------------ senhas
def _derivar(senha: str, sal: bytes) -> bytes:
    return hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 14, r=8, p=1, dklen=32)


def _guardar(senha: str) -> str:
    sal = secrets.token_bytes(16)
    return "scrypt$" + "$".join(base64.b64encode(b).decode() for b in (sal, _derivar(senha, sal)))


def _confere(senha: str, guardada: str) -> bool:
    try:
        tipo, sal, resumo = guardada.split("$")
        return tipo == "scrypt" and hmac.compare_digest(_derivar(senha, base64.b64decode(sal)), base64.b64decode(resumo))
    except ValueError:
        return False


_FALSA = _guardar(secrets.token_hex(8))         # usuário inexistente demora o mesmo que senha errada


def conferir_senha_nova(senha: str, confirmacao: str, login: str = ""):
    if len(senha) < SENHA_MINIMA:
        raise ErroAcesso(f"A senha precisa ter no mínimo {SENHA_MINIMA} caracteres.")
    if login and senha.lower() == login.strip().lower():
        raise ErroAcesso("A senha não pode ser igual ao usuário.")
    if senha != confirmacao:
        raise ErroAcesso("A senha e a confirmação não conferem.")


def trocar_senha(atual: str, nova: str, confirmacao: str):
    """A pessoa conectada troca a própria senha."""
    u = usuario()
    r = conexao().execute("SELECT senha FROM usuarios WHERE id = ?", (u["id"],)).fetchone()
    if not _confere(atual, r["senha"]):
        raise ErroAcesso("A senha atual não confere.")
    if atual == nova:
        raise ErroAcesso("A senha nova precisa ser diferente da atual.")
    conferir_senha_nova(nova, confirmacao, u["login"])
    _gravar_senha(u["id"], nova, False)
    _abrir_sessao(u["id"])


def _gravar_senha(usuario_id: int, senha: str, provisoria: bool):
    with conexao() as con:
        con.execute("UPDATE usuarios SET senha = ?, trocar_senha = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?",
                    (_guardar(senha), int(provisoria), usuario_id))


def _novo_codigo() -> str:
    """Código que devolve o acesso ao administrador que esqueceu a senha. Só o resumo dele fica guardado."""
    letras = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"           # sem as que se confundem
    codigo = "-".join("".join(secrets.choice(letras) for _ in range(4)) for _ in range(4))
    database.salvar_config(_RECUPERACAO, _guardar(codigo.replace("-", "")))
    return codigo


def novo_codigo() -> str:
    exigir("usuarios.gerir")
    return _novo_codigo()


def recuperar(login: str, codigo: str, nova: str, confirmacao: str) -> str:
    """Troca a senha de um administrador com o código de recuperação e entra. Devolve o código novo, porque o usado deixa de valer."""
    erros, quando = _erros.get("", (0, 0))
    if erros >= MAX_ERROS and time.monotonic() - quando < ESPERA_S:
        raise ErroAcesso(f"Muitas tentativas. Espere {ESPERA_S} segundos e tente de novo.")
    r = conexao().execute("SELECT id FROM usuarios WHERE login = ? AND perfil_id = ? AND ativo = 1", (login.strip().lower(), ADMIN)).fetchone()
    if not _confere(re.sub(r"[\s-]", "", codigo).upper(), database.obter_config(_RECUPERACAO)) or r is None:
        _erros[""] = erros + 1, time.monotonic()
        raise ErroAcesso("O usuário não é de um administrador ativo ou o código não confere.")
    conferir_senha_nova(nova, confirmacao, login)
    _gravar_senha(r["id"], nova, False)
    _erros.clear()
    entrar(login, nova)
    return _novo_codigo()


# ------------------------------------------------------------ usuários
_CONSULTA = ("SELECT u.id, u.nome, u.login, u.email, u.telefone, u.perfil_id, p.nome AS perfil, u.ativo, u.trocar_senha, u.ultimo_acesso, u.criado_em "
             "FROM usuarios u JOIN perfis p ON p.id = u.perfil_id ")


def listar() -> list:
    return [dict(r) for r in conexao().execute(_CONSULTA + "ORDER BY u.nome COLLATE NOCASE, u.id")]


def usuarios_ativos() -> list:
    return [u for u in listar() if u["ativo"]]


def obter(usuario_id: int) -> dict:
    r = conexao().execute(_CONSULTA + "WHERE u.id = ?", (usuario_id,)).fetchone()
    if r is None:
        raise ErroAcesso("Este usuário não está mais cadastrado.")
    return dict(r)


def _validar(dados: dict) -> dict:
    d = {c: " ".join(str(dados.get(c) or "").split()) for c in ("nome", "login", "email", "telefone")}
    d["login"] = d["login"].lower()
    erros = []
    if not d["nome"]:
        erros.append("Informe o nome.")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,29}", d["login"]):
        erros.append("O usuário deve ter de 3 a 30 letras sem acento, números, ponto, hífen ou sublinhado.")
    if d["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]):
        erros.append("Confira o e-mail.")
    if erros:
        raise ErroAcesso("\n".join(erros))
    return d


def criar_administrador(dados: dict, senha: str, confirmacao: str) -> str:
    """Primeiro usuário: liga o controle de acesso, já entra e devolve o código de recuperação."""
    if ativo():
        raise ErroAcesso("O administrador já foi cadastrado.")
    d = _validar(dados)
    conferir_senha_nova(senha, confirmacao, d["login"])
    with conexao() as con:
        con.execute("INSERT INTO usuarios (nome, login, email, telefone, perfil_id, senha) VALUES (?, ?, ?, ?, ?, ?)",
                    (d["nome"], d["login"], d["email"], d["telefone"], ADMIN, _guardar(senha)))
    entrar(d["login"], senha)
    return _novo_codigo()


def salvar(dados: dict, usuario_id: int = None, senha: str = "", confirmacao: str = "") -> int:
    """Cria ou atualiza. A senha dada pelo administrador é provisória: a pessoa cria a dela ao entrar."""
    exigir("usuarios.gerir")
    if not ativo():
        raise ErroAcesso("Cadastre antes o administrador.")
    d = _validar(dados)
    d["perfil_id"] = obter_perfil(dados.get("perfil_id"))["id"]
    proprio = _sessao["usuario"]["id"] == usuario_id
    if usuario_id is None or senha:
        if proprio:
            raise ErroAcesso("Para trocar a sua própria senha, use Trocar senha, no menu com o seu nome.")
        conferir_senha_nova(senha, confirmacao, d["login"])
    if proprio and d["perfil_id"] != ADMIN:
        raise ErroAcesso("Você não pode retirar o seu próprio acesso de administrador.")
    try:
        with conexao() as con:
            if usuario_id is None:
                return con.execute("INSERT INTO usuarios (nome, login, email, telefone, perfil_id, senha, trocar_senha) VALUES (?, ?, ?, ?, ?, ?, 1)",
                                   (*d.values(), _guardar(senha))).lastrowid
            con.execute("UPDATE usuarios SET nome = ?, login = ?, email = ?, telefone = ?, perfil_id = ?, "
                        "atualizado_em = datetime('now', 'localtime') WHERE id = ?", (*d.values(), usuario_id))
            if senha:
                con.execute("UPDATE usuarios SET senha = ?, trocar_senha = 1 WHERE id = ?", (_guardar(senha), usuario_id))
    except sqlite3.IntegrityError:
        raise ErroAcesso(f"O usuário {d['login']} já existe.") from None
    if proprio:
        _abrir_sessao(usuario_id)
    return usuario_id


def mudar_situacao(usuario_id: int, ativar: bool):
    """Usuário não é apagado, porque o nome dele continua nos registros que fez."""
    exigir("usuarios.gerir")
    if not ativar and _sessao["usuario"]["id"] == usuario_id:          # por isto sempre sobra um administrador ativo
        raise ErroAcesso("Você não pode inativar o seu próprio usuário.")
    with conexao() as con:
        con.execute("UPDATE usuarios SET ativo = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?", (int(ativar), usuario_id))


# ------------------------------------------------------------ perfis
def _perfil(r) -> dict:
    d = dict(r)
    d["permissoes"] = set(d["permissoes"].split())
    return d


def perfis() -> list:
    """Com a quantidade de usuários de cada um, ativos e inativos."""
    return [_perfil(r) for r in conexao().execute(
        "SELECT p.*, (SELECT COUNT(*) FROM usuarios u WHERE u.perfil_id = p.id) AS usuarios FROM perfis p ORDER BY p.id")]


def obter_perfil(perfil_id) -> dict:
    r = conexao().execute("SELECT * FROM perfis WHERE id = ?", (perfil_id,)).fetchone()
    if r is None:
        raise ErroAcesso("Escolha um perfil de acesso.")
    return _perfil(r)


def salvar_perfil(nome: str, descricao: str, permissoes, perfil_id: int = None) -> int:
    exigir("usuarios.gerir")
    if perfil_id == ADMIN:
        raise ErroAcesso("O perfil Administrador pode tudo e não é alterado.")
    nome, descricao, conhecidas = " ".join(nome.split()), " ".join(descricao.split()), {c for _, itens in PERMISSOES for c, _ in itens}
    if not nome or len(nome) > 40:
        raise ErroAcesso("Informe o nome do perfil, com até 40 caracteres.")
    if any(p["nome"].casefold() == nome.casefold() and p["id"] != perfil_id for p in perfis()):
        raise ErroAcesso(f"Já existe um perfil com o nome {nome}.")
    permissoes = set(permissoes) & conhecidas
    if "catalogo.editar" in permissoes:
        permissoes.add("catalogo.usar")
    if any(c.startswith("pedidos.") for c in permissoes):
        permissoes.add("pedidos.ver")
    if "relatorios.exportar" in permissoes:
        permissoes.add("relatorios.ver")
    if perfil_id:                       # permissões de módulos que esta versão não mostra continuam guardadas
        permissoes |= obter_perfil(perfil_id)["permissoes"] - conhecidas
    texto = " ".join(sorted(permissoes))
    with conexao() as con:
        if perfil_id is None:
            return con.execute("INSERT INTO perfis (nome, descricao, permissoes) VALUES (?, ?, ?)", (nome, descricao, texto)).lastrowid
        con.execute("UPDATE perfis SET nome = ?, descricao = ?, permissoes = ? WHERE id = ?", (nome, descricao, texto, perfil_id))
    return perfil_id


def excluir_perfil(perfil_id: int):
    exigir("usuarios.gerir")
    if perfil_id == ADMIN:
        raise ErroAcesso("O perfil Administrador não pode ser excluído.")
    if conexao().execute("SELECT 1 FROM usuarios WHERE perfil_id = ?", (perfil_id,)).fetchone():
        raise ErroAcesso("Há usuários com este perfil. Escolha outro perfil para eles antes de excluir.")
    with conexao() as con:
        con.execute("DELETE FROM perfis WHERE id = ?", (perfil_id,))


# ------------------------------------------------------------ importação de backup
def fotografar() -> dict:
    """Usuários, perfis e código deste momento, para não perder o controle de acesso ao importar um backup sem usuários."""
    con = conexao()
    return {"perfis": [dict(r) for r in con.execute("SELECT * FROM perfis")], "usuarios": [dict(r) for r in con.execute("SELECT * FROM usuarios")],
            "codigo": database.obter_config(_RECUPERACAO)}


def manter(foto: dict):
    if ativo() or not foto["usuarios"]:
        return
    with conexao() as con:
        con.execute("DELETE FROM perfis")
        for tabela in ("perfis", "usuarios"):
            for r in foto[tabela]:
                con.execute(f"INSERT INTO {tabela} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", (*r.values(),))
    database.salvar_config(_RECUPERACAO, foto["codigo"])
