"""Exportação das tabelas para CSV e Excel."""
import csv
import re
import unicodedata
from datetime import datetime

COLUNAS = (("nome", "Nome", 38), ("telefone", "Telefone", 20), ("email", "E-mail", 34), ("site", "Site", 34),
           ("categoria", "Categoria", 24), ("endereco", "Endereço", 52), ("cidade", "Cidade da busca", 20),
           ("uf", "UF", 6), ("nota", "Nota", 8), ("avaliacoes", "Avaliações", 12), ("instagram", "Instagram", 32),
           ("facebook", "Facebook", 32), ("linkedin", "LinkedIn", 32), ("tiktok", "TikTok", 28),
           ("youtube", "YouTube", 28), ("x", "X", 24), ("link_maps", "Google Maps", 40))
# Texto vindo da internet que o Excel executaria como fórmula. Telefones começados por + continuam iguais.
_FORMULA = re.compile(r"[=@\t\r]|[+-](?![\d\s().-]*$)")


def seguro(valor):
    if isinstance(valor, str) and _FORMULA.match(valor):
        return "'" + valor
    return "" if valor is None else valor


def nome_sugerido(rotulo: str, extensao: str) -> str:
    texto = unicodedata.normalize("NFKD", rotulo).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^A-Za-z0-9]+", "_", texto).strip("_")[:60] or "leads"
    return f"{texto}_{datetime.now():%Y%m%d_%H%M%S}.{extensao}"


def exportar(registros: list, destino: str, colunas=COLUNAS, titulo: str = "Leads") -> int:
    if str(destino).lower().endswith(".xlsx"):
        _excel(registros, destino, colunas, titulo)
    else:
        _csv(registros, destino, colunas)
    return len(registros)


def _csv(registros, destino, colunas):
    # BOM e ponto e vírgula: o Excel em português abre com acentos e colunas corretos
    with open(destino, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([titulo for _, titulo, _ in colunas])
        for r in registros:
            linha = [seguro(r.get(campo)) for campo, _, _ in colunas]
            w.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in linha])


def _excel(registros, destino, colunas, titulo):
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = titulo
    ws.append([t for _, t, _ in colunas])
    par = PatternFill("solid", fgColor="F2F6F9")
    for n, r in enumerate(registros, start=2):
        for c, (campo, _, _) in enumerate(colunas, start=1):
            valor = r.get(campo)
            if isinstance(valor, str):
                valor = ILLEGAL_CHARACTERS_RE.sub("", valor) or None
            cel = ws.cell(n, c, valor)
            if isinstance(valor, str):
                cel.data_type = "s"          # texto, mesmo começando com "="
            if campo == "nota":
                cel.number_format = "0.0"
            elif isinstance(valor, float):
                cel.number_format = "#,##0.00"
            if n % 2:
                cel.fill = par
    for c, (_, _, largura) in enumerate(colunas, start=1):
        cel = ws.cell(1, c)
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="142D3B")
        cel.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(c)].width = largura
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(destino)
