"""Credenciais guardadas no SQLite com a proteção do Windows (DPAPI), vinculada ao usuário logado.

Quem copiar o banco para outro computador ou usuário não consegue ler as chaves. Isso não protege contra outro
programa executado pelo mesmo usuário do Windows.
"""
import ctypes
import sys

import database

EVOLUTION, AWESOMEAPI = "evolution", "awesomeapi"


class ErroCofre(Exception):
    pass


def _dpapi(dados: bytes, proteger: bool, entropia: bytes) -> bytes:
    if sys.platform != "win32":
        raise ErroCofre("As credenciais só podem ser guardadas no Windows.")
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("tamanho", wintypes.DWORD), ("dados", ctypes.POINTER(ctypes.c_char))]

    def blob(b):
        return BLOB(len(b), ctypes.cast(ctypes.create_string_buffer(b, len(b)), ctypes.POINTER(ctypes.c_char)))

    entrada, extra, saida = blob(dados), blob(entropia), BLOB()
    funcao = getattr(ctypes.windll.crypt32, "CryptProtectData" if proteger else "CryptUnprotectData")
    if not funcao(ctypes.byref(entrada), None, ctypes.byref(extra), None, None, 0x1, ctypes.byref(saida)):
        raise ErroCofre("O Windows não conseguiu " + ("proteger" if proteger else "abrir") + " a credencial neste usuário.")
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        livrar = ctypes.windll.kernel32.LocalFree
        livrar.argtypes = [ctypes.c_void_p]
        livrar(ctypes.cast(saida.dados, ctypes.c_void_p))


def _entropia(nome: str) -> bytes:
    return f"AtivaBuscaLEADs|{nome}".encode()


def salvar(nome: str, valor: str):
    protegido = _dpapi(valor.encode(), True, _entropia(nome))
    with database.conexao() as con:
        con.execute("INSERT INTO credenciais (nome, valor) VALUES (?, ?) ON CONFLICT (nome) DO UPDATE SET "
                    "valor = excluded.valor, atualizada_em = datetime('now', 'localtime')", (nome, protegido))


def obter(nome: str) -> str:
    """Vazio quando não existe ou quando veio de outro computador e não pode ser lida aqui."""
    r = database.conexao().execute("SELECT valor FROM credenciais WHERE nome = ?", (nome,)).fetchone()
    if r is None:
        return ""
    try:
        return _dpapi(bytes(r["valor"]), False, _entropia(nome)).decode()
    except (ErroCofre, UnicodeDecodeError):
        return ""


def excluir(nome: str):
    with database.conexao() as con:
        con.execute("DELETE FROM credenciais WHERE nome = ?", (nome,))


def todas() -> dict:
    nomes = [r["nome"] for r in database.conexao().execute("SELECT nome FROM credenciais")]
    return {n: v for n in nomes if (v := obter(n))}
