"""Pastas e arquivos usados pela aplicação."""
import os
import sys
from pathlib import Path

INSTALADO = bool(getattr(sys, "frozen", False))         # executável gerado pelo app.spec
RAIZ = Path(sys._MEIPASS).resolve() if INSTALADO else Path(__file__).resolve().parent
KIT = RAIZ / "kit"
ASSETS = RAIZ / "assets"
MUNICIPIOS = RAIZ / "dados_base" / "municipios.json"


def _perfil() -> Path:
    """O programa instalado fica em Arquivos de Programas, que é só leitura: tudo que muda vai para o perfil do usuário."""
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "AtivaBuscaLEADs"


def pasta_dados() -> Path:
    """Pasta gravável: banco, exportações, backups e registros. ATIVABUSCALEADS_DADOS troca o local (testes)."""
    pasta = Path(os.environ.get("ATIVABUSCALEADS_DADOS") or (_perfil() if INSTALADO else RAIZ) / "data")
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def subpasta(nome: str) -> Path:
    pasta = pasta_dados() / nome
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def banco() -> Path:
    return pasta_dados() / "ativabuscaleads.db"


def pasta_motor() -> Path:
    """Estado, registro e navegador baixado do motor do kit."""
    return _perfil() / "motor" if INSTALADO else KIT / ".engine"


def comando_motor() -> list:
    """Como executar o motor_busca.py: no programa instalado ele é um executável próprio, com saída padrão."""
    if INSTALADO:
        return [str(Path(sys.executable).with_name("AtivaBuscaMotor" + Path(sys.executable).suffix))]
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":               # pythonw não tem saída padrão
        exe = exe.with_name("python.exe")
    return [str(exe), str(RAIZ / "motor_busca.py")]


def registrar_mutex():
    """Avisa o instalador que o programa está aberto. O Windows libera o mutex quando o processo termina."""
    if INSTALADO and sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.CreateMutexW(None, False, "AtivaBuscaLEADs.App")
