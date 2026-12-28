# -*- mode: python ; coding: utf-8 -*-
"""Gera dist/AtivaBuscaLEADs com dois executáveis: a janela e o motor de busca (com saída padrão, usado por busca.py)."""
import ast
from importlib.util import find_spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

raiz = Path(SPECPATH)
icone = str(raiz / "assets" / "icone.ico")

# O kit vai como arquivos .py, sem alterações e com a licença: ele se localiza pelo caminho dos próprios arquivos.
# Só entra o que está listado aqui; data/, kit/.engine e kit/.env ficam de fora.
kit = [(raiz / "kit" / nome, "kit") for nome in ("LICENSE", "CREDITS.md")]
modulos_kit = [a for pasta in ("engine", "scripts") for a in sorted((raiz / "kit" / pasta).glob("*.py"))
               if not a.name.startswith("test_")]
kit += [(a, f"kit/{a.parent.name}") for a in modulos_kit]
kit += [(a, "kit/engine/presets") for a in sorted((raiz / "kit" / "engine" / "presets").iterdir()) if a.is_file()]
nomes_kit = {a.stem for a in modulos_kit}


def importados(arquivo):
    """O PyInstaller não analisa arquivos de dados: estes são os módulos que o kit importa."""
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            yield from (n.name for n in no.names)
        elif isinstance(no, ast.ImportFrom) and no.level == 0:
            yield no.module


def existe(modulo):
    try:
        return find_spec(modulo) is not None
    except ModuleNotFoundError:
        return False


ocultos = sorted({m for a in modulos_kit for m in importados(a)
                  if m.split(".")[0] not in nomes_kit | {"playwright"} and existe(m)})

janela = Analysis(
    [str(raiz / "main.py")],
    pathex=[str(raiz)],
    datas=[(str(raiz / "assets"), "assets"), (str(raiz / "dados_base"), "dados_base"), *collect_data_files("tzdata")],
    # O Pillow carrega o _tkinter_finder pelo módulo C, e o PyInstaller não o detecta.
    hiddenimports=["PIL._tkinter_finder", "openpyxl", "tzdata"],
    excludes=["pytest"],
)
motor = Analysis(
    [str(raiz / "motor_busca.py")],
    pathex=[str(raiz)],
    datas=[(str(origem), destino) for origem, destino in kit],
    hiddenimports=["motor_servidor", *ocultos],
    excludes=[*nomes_kit, "playwright", "tkinter", "PIL", "pytest"],
)
exe_janela = EXE(PYZ(janela.pure), janela.scripts, [], exclude_binaries=True, name="AtivaBuscaLEADs",
                 console=False, upx=False, icon=icone)
# "u": sem buffer, para o andamento da busca chegar à janela na hora (o executável ignora PYTHONUNBUFFERED)
exe_motor = EXE(PYZ(motor.pure), motor.scripts, [("u", None, "OPTION")], exclude_binaries=True, name="AtivaBuscaMotor",
                console=True, upx=False, icon=icone)
COLLECT(exe_janela, janela.binaries, janela.datas, exe_motor, motor.binaries, motor.datas, upx=False, name="AtivaBuscaLEADs")
