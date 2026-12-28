"""Pastas e arquivos usados pela aplicação."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
KIT = RAIZ / "kit"
ASSETS = RAIZ / "assets"
MUNICIPIOS = RAIZ / "dados_base" / "municipios.json"


def pasta_dados() -> Path:
    """Pasta gravável: banco, exportações, backups e registros. ATIVABUSCALEADS_DADOS troca o local (testes)."""
    pasta = Path(os.environ.get("ATIVABUSCALEADS_DADOS") or RAIZ / "data")
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def subpasta(nome: str) -> Path:
    pasta = pasta_dados() / nome
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def banco() -> Path:
    return pasta_dados() / "ativabuscaleads.db"
