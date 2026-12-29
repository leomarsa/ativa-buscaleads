"""Orçamento ou pedido de venda em PDF, para enviar ao cliente. Custo, margem e anotação interna nunca entram."""
import io
import re

from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Spacer, Table

import catalogo_dados as C
import clientes_dados
import emitente
import pdf_base as B
import vendas_dados as V
from busca import simplificar
from funil_dados import mostrar_data


def _cliente(p):
    c = clientes_dados.obter(p["cliente_id"])
    fantasia = c["nome_fantasia"] if c["nome_fantasia"] != c["nome"] else ""
    esquerda = [B.texto(c["nome"], fontName="Texto-Negrito"), *(B.texto(t, "suave") for t in (fantasia, clientes_dados.endereco(c)) if t)]
    direita = [B.rotulado(r, t, "suave") for r, t in (("CPF:" if c["tipo"] == clientes_dados.FISICA else "CNPJ:", c["documento_formatado"]), ("Contato:", c["contato"]),
                                                      ("Telefone:", c["fone"]), ("E-mail:", c["email"])) if t]
    return Table([[esquerda, direita]], colWidths=[B.LARGURA * .58, B.LARGURA * .42], style=[
        ("BACKGROUND", (0, 0), (-1, -1), B.MARFIM), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8)])


def _tabela(titulos, linhas, larguras, alinhar) -> Table:
    topo = [B.texto(t, "suave", fontName="Texto-Negrito", textColor=B.NOITE, alignment=a) for t, a in zip(titulos, alinhar)]
    corpo = [[c if isinstance(c, list) else B.texto(c, alignment=a) for c, a in zip(linha, alinhar)] for linha in linhas]
    return Table([topo, *corpo], colWidths=larguras, repeatRows=1, style=[
        ("BACKGROUND", (0, 0), (-1, 0), B.MARFIM), ("LINEBELOW", (0, 0), (-1, -1), .5, B.BORDA), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])


def _itens(p):
    com_desconto, linhas = any(i["desconto"] for i in p["itens"]), []
    for n, i in enumerate(p["itens"], start=1):
        descricao = [B.texto(i["descricao"])] + ([B.texto(i["detalhe"], "suave")] if i["detalhe"] else [])
        if i["tipo"] == V.LOCACAO:
            descricao.append(B.texto(f"Locação, {i['periodos']} × {i['periodo'].lower()}", "suave"))
        linha = [str(n), descricao, C.quantidade(i["quantidade"]), i["unidade"], C.moeda(i["preco"])]
        linhas.append(linha + ([C.moeda(i["desconto"]) if i["desconto"] else ""] if com_desconto else []) + [C.moeda(i["total"])])
    titulos = ["Nº", "Descrição", "Qtd.", "Unidade", "Preço (R$)"] + (["Desconto (R$)"] if com_desconto else []) + ["Total (R$)"]
    fixas = [9 * mm, None, 15 * mm, 24 * mm, 23 * mm] + ([24 * mm] if com_desconto else []) + [25 * mm]
    fixas[1] = B.LARGURA - sum(v for v in fixas if v)
    return _tabela(titulos, linhas, fixas, [TA_CENTER, 0, TA_RIGHT, TA_CENTER] + [TA_RIGHT] * (len(titulos) - 4))


def _totais(p):
    t = V.totais(p["itens"], p["desconto"], p["desconto_pct"], p["frete"], p["outras"])
    linhas = [("Itens", t["subtotal"], ""), ("Desconto", t["desconto"], "− "), ("Frete", t["frete"], ""), ("Outras despesas", t["outras"], "")]
    linhas = [(r, sinal + C.reais(v)) for r, v, sinal in linhas if v]
    linhas = linhas if len(linhas) > 1 else []
    corpo = [[B.texto(r, "suave"), B.texto(v, alignment=TA_RIGHT)] for r, v in linhas]
    corpo.append([B.texto("Total", fontName="Titulo", fontSize=12, leading=16), B.texto(C.reais(t["total"]), fontName="Titulo", fontSize=13, leading=16, alignment=TA_RIGHT)])
    return Table(corpo, colWidths=[36 * mm, 40 * mm], hAlign="RIGHT", style=[("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                                                                        ("LINEABOVE", (0, -1), (-1, -1), .8, B.TERRACOTA)])


def _secao(titulo, *partes):
    return KeepTogether([Spacer(1, 5 * mm), B.texto(titulo, "secao"), Spacer(1, 1.5 * mm), *partes])


def gerar(p: dict, destino):
    """p: o pedido completo, de vendas_dados.obter."""
    B.preparar()
    orcamento = p["situacao"] == V.ORCAMENTO
    titulo = "Orçamento" if orcamento else "Pedido de venda"
    partes = [B.cabecalho(titulo, (f"Nº {p['numero']}", f"Data: {p['data_br']}", f"Válido até {p['validade_br']}" if orcamento and p["validade"] else "",
                                   f"Vendedor: {p['vendedor']}" if p["vendedor"] else "", "CANCELADO" if p["situacao"] == V.CANCELADO else "")),
              Spacer(1, 4 * mm), _cliente(p)]
    if p["referencia"]:
        partes += [Spacer(1, 3 * mm), B.rotulado("Referência:", p["referencia"])]
    partes += [Spacer(1, 4 * mm), _itens(p), Spacer(1, 2 * mm), _totais(p)]
    if p["entrega"] or p["local_entrega"]:
        locacao = any(i["tipo"] == V.LOCACAO for i in p["itens"])
        partes.append(_secao("Entrega", *(B.rotulado(r, t) for r, t in (
            ("Entrega ou início:" if locacao else "Data:", p["entrega_br"]), ("Devolução ou fim:", p["devolucao_br"]), ("Local:", p["local_entrega"])) if t)))
    if p["parcelas"]:
        linhas = [(f"{n} de {len(p['parcelas'])}", mostrar_data(x["vencimento"]), x["forma"] or "A combinar",
                   C.moeda(x["valor"])) for n, x in enumerate(p["parcelas"], start=1)]
        tabela = _tabela(("Parcela", "Vencimento", "Forma", "Valor (R$)"), linhas, [24 * mm, 32 * mm, B.LARGURA - 90 * mm, 34 * mm], (TA_CENTER, TA_CENTER, 0, TA_RIGHT))
        partes += [_secao("Pagamento", tabela)] if len(linhas) <= 12 else [Spacer(1, 5 * mm), B.texto("Pagamento", "secao"), Spacer(1, 1.5 * mm), tabela]
    if p["condicoes"]:
        partes += [Spacer(1, 5 * mm), B.texto("Condições e observações", "secao"), Spacer(1, 1.5 * mm), B.texto(p["condicoes"])]
    if p["situacao"] != V.CANCELADO:
        linha = [[B.texto(t, "suave", alignment=TA_CENTER) for t in (p["cliente"], "", "Responsável pela venda")]]
        partes.append(KeepTogether([Spacer(1, 20 * mm), Table(linha, colWidths=[B.LARGURA * .45, B.LARGURA * .1, B.LARGURA * .45], style=[
            ("LINEABOVE", (0, 0), (0, 0), .7, B.SUAVE), ("LINEABOVE", (2, 0), (2, 0), .7, B.SUAVE)])]))
    B.gravar(destino, partes, f"{titulo} {p['numero']}", f"{titulo} {p['numero']}. Este documento não é nota fiscal.")


def nome_arquivo(p: dict) -> str:
    cliente = re.sub("[^a-z0-9]+", "_", simplificar(p["cliente"])).strip("_")[:40]
    return f"{'Orcamento' if p['situacao'] == V.ORCAMENTO else 'Pedido'}_{p['numero']}_{cliente}.pdf"


def conteudo(p: dict) -> bytes:
    """O mesmo PDF, sem gravar no disco."""
    b = io.BytesIO()
    gerar(p, b)
    return b.getvalue()


def mensagem(p: dict) -> str:
    """Texto que acompanha o PDF no WhatsApp. A pessoa pode mudar antes de enviar."""
    e, c = emitente.obter(), clientes_dados.obter(p["cliente_id"])
    empresa, contato = e["nome_fantasia"] or e["razao_social"], c["contato"].split()
    orcamento = p["situacao"] == V.ORCAMENTO
    partes = [f"Olá{', ' + contato[0] if contato else ''}! {f'Aqui é da {empresa}. ' if empresa else ''}"
              f"Segue {'o orçamento' if orcamento else 'o pedido'} {p['numero']}, no valor de {p['total_reais']}."]
    if orcamento and p["validade"] and not p["vencido"]:
        partes.append(f"Ele é válido até {p['validade_br']}.")
    return " ".join(partes) + "\n\nQualquer dúvida, é só responder por aqui."


def resumo(p: dict) -> str:
    """Texto curto para colar em uma conversa."""
    titulo = "Orçamento" if p["situacao"] == V.ORCAMENTO else "Pedido"
    linhas = [f"*{titulo} {p['numero']}*", p["cliente"], ""]
    for i in p["itens"]:
        periodos = f", {i['periodos']} × {i['periodo'].lower()}" if i["tipo"] == V.LOCACAO else ""
        linhas.append(f"• {C.quantidade(i['quantidade'])} × {i['descricao']}{periodos}: {C.reais(i['total'])}")
    linhas += ["", f"*Total: {p['total_reais']}*"]
    if p["parcelas"]:
        abertas = p["parcelas"]
        linhas.append("Pagamento: " + (f"{len(abertas)} parcelas, a primeira em {mostrar_data(abertas[0]['vencimento'])}" if len(abertas) > 1 else
                                       f"{abertas[0]['forma'] or 'à vista'}, em {mostrar_data(abertas[0]['vencimento'])}"))
    if p["entrega"]:
        linhas.append(f"Entrega: {p['entrega_br']}" + (f", devolução: {p['devolucao_br']}" if p["devolucao"] else ""))
    if p["situacao"] == V.ORCAMENTO and p["validade"]:
        linhas.append(f"Válido até {p['validade_br']}")
    return "\n".join(linhas)
