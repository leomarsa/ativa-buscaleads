"""Imagens das campanhas: confere, reduz e guarda em data/campanhas. O nome do arquivo vem do conteúdo, então não se repete."""
import hashlib
import io
import re
import warnings
from pathlib import Path

from PIL import Image, ImageOps

import paths

PASTA, LADO, LIMITE_MB = "campanhas", 1600, 25
NOME = re.compile(r"[0-9a-f]{64}\.jpg")


def caminho(nome: str) -> Path:
    if not NOME.fullmatch(nome):
        raise ValueError("Imagem inválida.")
    return paths.subpasta(PASTA) / nome


def existe(nome: str) -> bool:
    return caminho(nome).is_file()


def guardar(origem) -> str:
    """Copia uma imagem JPG ou PNG para a pasta das campanhas, em JPG com até 1600 pixels no maior lado."""
    origem = Path(origem)
    try:
        if origem.stat().st_size > LIMITE_MB * 1024 ** 2:
            raise ValueError(f"A imagem passa de {LIMITE_MB} MB. Escolha um arquivo menor.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(origem, formats=("JPEG", "PNG")) as img:
                img = ImageOps.exif_transpose(img)
                img.thumbnail((LADO, LADO))
                if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
                    img = img.convert("RGBA")
                    fundo = Image.new("RGBA", img.size, "white")
                    fundo.alpha_composite(img)
                    img = fundo
                saida = io.BytesIO()
                img.convert("RGB").save(saida, "JPEG", quality=88)
    except (OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("Não foi possível abrir a imagem. Use um arquivo JPG ou PNG.") from None
    dados = saida.getvalue()
    nome = hashlib.sha256(dados).hexdigest() + ".jpg"
    if not existe(nome):
        caminho(nome).write_bytes(dados)
    return nome
