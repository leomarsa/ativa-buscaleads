"""PROVISORIO: substituido pelo modulo da branch claude/project-thread-ifpu1f."""
from database import conexao
class SemPermissao(ValueError): pass
_ATUAL=None; _PODE=None
def usuario(): return _ATUAL
def usuarios_ativos(): return [dict(r) for r in conexao().execute("SELECT id,nome,login,perfil FROM usuarios WHERE ativo=1 ORDER BY nome")]
def pode(c): return _PODE is None or c in _PODE
def exigir(c):
    if not pode(c): raise SemPermissao("Seu perfil não permite esta ação.")
