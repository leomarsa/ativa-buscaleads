"""Pastas e comando do motor no programa instalado (executável)."""
import importlib
import subprocess
import sys

import pytest

import paths

PYTHON, RAIZ = sys.executable, paths.RAIZ


@pytest.fixture
def instalado(tmp_path, monkeypatch):
    programa = tmp_path / "Program Files" / "AtivaBuscaLEADs"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(programa / "_internal"), raising=False)
    monkeypatch.setattr(sys, "executable", str(programa / "AtivaBuscaLEADs.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.delenv("ATIVABUSCALEADS_DADOS", raising=False)
    importlib.reload(paths)
    yield programa
    monkeypatch.undo()
    importlib.reload(paths)


def test_instalado_grava_so_no_perfil(instalado, tmp_path):
    perfil = tmp_path / "Local" / "AtivaBuscaLEADs"
    assert paths.banco() == perfil / "data" / "ativabuscaleads.db"
    assert paths.pasta_motor() == perfil / "motor"
    assert paths.ASSETS == instalado / "_internal" / "assets"
    assert paths.comando_motor() == [str(instalado / "AtivaBuscaMotor.exe")]


def test_instalado_nao_divide_o_motor_com_o_da_pasta():
    porta = "import busca; print(busca.PORTA)"
    pela_pasta = subprocess.check_output([PYTHON, "-c", porta], cwd=RAIZ, text=True).strip()
    como_instalado = subprocess.check_output(
        [PYTHON, "-c", f"import sys; sys.frozen, sys._MEIPASS = True, {str(RAIZ)!r}; {porta}"], cwd=RAIZ, text=True).strip()
    assert pela_pasta != como_instalado


def test_pelo_codigo_nada_muda():
    assert paths.pasta_motor() == paths.RAIZ / "kit" / ".engine"
    assert paths.comando_motor()[1] == str(paths.RAIZ / "motor_busca.py")
