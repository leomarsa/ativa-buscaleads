"""Fontes do programa (Barlow e Source Sans 3), carregadas da pasta assets sem instalar nada no computador."""
import ctypes
import sys

import paths

ARQUIVOS = ("SourceSans3-Regular.ttf", "SourceSans3-Bold.ttf", "SourceSans3-It.ttf", "Barlow-Regular.ttf", "Barlow-SemiBold.ttf")


def carregar() -> bool:
    """Deixa as fontes disponíveis só para este processo. Precisa rodar antes da primeira janela do Tk."""
    caminhos = [paths.ASSETS / "fontes" / nome for nome in ARQUIVOS]
    if not all(c.is_file() for c in caminhos):
        return False
    try:
        if sys.platform == "win32":
            gdi = ctypes.WinDLL("gdi32")
            gdi.AddFontResourceExW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p]
            return all([gdi.AddFontResourceExW(str(c), 0x10, None) for c in caminhos])       # 0x10: privada do processo
        if sys.platform.startswith("linux"):
            fc = ctypes.CDLL("libfontconfig.so.1")
            fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            return all([fc.FcConfigAppFontAddFile(None, str(c).encode()) for c in caminhos])
    except (OSError, AttributeError):
        pass
    return False
