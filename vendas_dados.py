"""Gestão de vendas: orçamento, pedido, parcelas, estoque e resultado por vendedor (SQLite). Use somente na thread principal.

Valores em centavos, quantidades em milésimos e percentuais em centésimos (5% = 500), sempre inteiros. Venda é o pedido confirmado, em andamento ou
concluído, contada no dia da confirmação. As permissões são conferidas aqui; as telas só escondem o que a pessoa não pode usar.
"""
import calendar
import re
from datetime import date, timedelta

import acesso
import catalogo_dados as C
import clientes_dados
import funil_dados
from database import conexao

ORCAMENTO, CONFIRMADO, ANDAMENTO, CONCLUIDO, CANCELADO = "orcamento", "confirmado", "andamento", "concluido", "cancelado"
SITUACOES = {ORCAMENTO: "Orçamento", CONFIRMADO: "Confirmado", ANDAMENTO: "Em andamento", CONCLUIDO: "Concluído", CANCELADO: "Cancelado"}
VENDIDOS = (CONFIRMADO, ANDAMENTO, CONCLUIDO)
EDITAVEIS = (ORCAMENTO, CONFIRMADO, ANDAMENTO)
PRODUTO, LOCACAO, SERVICO = "produto", "locacao", "servico"
TIPOS = {PRODUTO: "Venda", LOCACAO: "Locação", SERVICO: "Serviço"}
FORMAS = ("Pix", "Boleto", "Cartão de crédito", "Cartão de débito", "Transferência", "Dinheiro", "Cheque")
MENSAL = "Todo mês"
INTERVALOS = {MENSAL: 0, "A cada 7 dias": 7, "A cada 15 dias": 15, "A cada 30 dias": 30}
MAX_PARCELAS, DIAS_VALIDADE = 60, 15
TEXTOS = ("referencia", "local_entrega")
LONGOS = ("condicoes", "interna")
DATAS = {"data": "data do pedido", "validade": "validade", "entrega": "entrega ou início", "devolucao": "devolução ou fim"}
CAMPOS_ITEM = ("tipo", "produto_id", "servico_id", "codigo", "descricao", "detalhe", "unidade", "quantidade", "periodos", "periodo", "preco",
               "desconto", "desconto_pct", "total", "custo")
COLUNAS_EXPORTAR = (("numero", "Número", 10), ("data_br", "Data", 12), ("cliente", "Cliente", 38), ("documento", "CPF/CNPJ", 20),
                    ("vendedor", "Vendedor", 24), ("situacao_nome", "Situação", 16), ("referencia", "Referência", 30),
                    ("entrega_br", "Entrega ou início", 16), ("devolucao_br", "Devolução ou fim", 16), ("total_num", "Total (R$)", 14),
                    ("recebido_num", "Recebido (R$)", 14), ("aberto_num", "A receber (R$)", 14), ("vencimento_br", "Próximo vencimento", 18))
COLUNAS_CUSTO = (("custo_num", "Custo (R$)", 14), ("margem", "Margem", 10))
COLUNAS_PARCELAS = (("numero_pedido", "Pedido", 10), ("cliente", "Cliente", 38), ("vendedor", "Vendedor", 24), ("parcela", "Parcela", 10),
                    ("vencimento_br", "Vencimento", 14), ("valor_num", "Valor (R$)", 14), ("forma", "Forma", 20), ("estado", "Situação", 14),
                    ("recebida_br", "Recebida em", 14))


class ErroVenda(ValueError):
    pass


def numero(pedido_id) -> str:
    return f"{pedido_id:05d}"


# ------------------------------------------------------------ leitura do que foi digitado
def ler_desconto(texto: str) -> tuple:
    """(centavos, percentual em centésimos): "50,00" vira (5000, None) e "7,5%" vira (0, 750)."""
    limpo = "".join(texto.split())
    if not limpo.endswith("%"):
        return funil_dados.ler_valor(limpo) or 0, None
    if not re.fullmatch(r"\d{1,3}(,\d{1,2})?%", limpo):
        raise ErroVenda("Informe o desconto em reais, como 50,00, ou em porcentagem, como 5%.")
    inteiro, _, resto = limpo[:-1].partition(",")
    pct = int(inteiro) * 100 + int(resto.ljust(2, "0"))
    if pct > 10000:
        raise ErroVenda("O desconto não pode passar de 100%.")
    return 0, pct


def mostrar_pct(pct) -> str:
    return "" if pct is None else f"{pct // 100}" + (f",{pct % 100:02d}".rstrip("0") if pct % 100 else "") + "%"


def mostrar_desconto(d: dict) -> str:
    """O desconto como foi digitado."""
    return mostrar_pct(d["desconto_pct"]) if d.get("desconto_pct") is not None else C.moeda(d["desconto"]) if d.get("desconto") else ""


def _parte(valor: int, pct: int) -> int:
    return (valor * pct + 5000) // 10000


# ------------------------------------------------------------ itens e totais
def bruto(item: dict) -> int:
    return (item["quantidade"] * item["periodos"] * item["preco"] + 500) // 1000


def montar_item(dados: dict) -> dict:
    """Confere um item e calcula o total. quantidade, periodos, preco e desconto chegam como texto; o resto, do cadastro."""
    d = {"tipo": dados.get("tipo") or PRODUTO, "produto_id": dados.get("produto_id"), "servico_id": dados.get("servico_id"), "custo": dados.get("custo")}
    d.update({c: " ".join(str(dados.get(c) or "").split()) for c in ("codigo", "descricao", "unidade", "periodo")}, detalhe=str(dados.get("detalhe") or "").strip())
    erros = []
    if d["tipo"] not in TIPOS:
        raise ErroVenda("Escolha venda, locação ou serviço.")
    if not d["descricao"]:
        erros.append("Informe a descrição do item.")
    try:
        d["quantidade"] = C.ler_quantidade(str(dados.get("quantidade") or ""))
        if not d["quantidade"]:
            erros.append("Informe a quantidade.")
    except ValueError as exc:
        erros.append(str(exc))
    try:
        d["preco"] = funil_dados.ler_valor(str(dados.get("preco") or ""))
        if d["preco"] is None:
            erros.append("Informe o preço. Para um item sem cobrança, use 0.")
    except ValueError as exc:
        erros.append(str(exc))
    d["periodos"] = 1
    if d["tipo"] == LOCACAO:
        texto = str(dados.get("periodos") or "1").strip()
        if re.fullmatch(r"[0-9]{1,3}", texto) and int(texto):
            d["periodos"] = int(texto)
        else:
            erros.append("Informe por quantos períodos é a locação, de 1 a 999.")
        d["periodo"], d["custo"] = d["periodo"] or C.PERIODOS[0], None       # o custo de compra não é o custo da locação
    else:
        d["periodo"] = ""
    try:
        d["desconto"], d["desconto_pct"] = ler_desconto(str(dados.get("desconto") or ""))
    except ValueError as exc:
        erros.append(str(exc))
    if erros:
        raise ErroVenda("\n".join(erros))
    valor = bruto(d)
    if d["desconto_pct"] is not None:
        d["desconto"] = _parte(valor, d["desconto_pct"])
    if d["desconto"] > valor:
        raise ErroVenda("O desconto é maior que o valor do item.")
    d["total"] = valor - d["desconto"]
    return d


def catalogo() -> list:
    """O que pode entrar em um pedido: produtos para venda, produtos para locação e serviços, só os ativos."""
    r = []
    for p in C.PRODUTOS.listar():
        if p["ativo"]:
            comum = {"produto_id": p["id"], "servico_id": None, "codigo": p["codigo"], "descricao": p["nome"], "unidade": p["unidade"],
                     "categoria": p["categoria"], "estoque_texto": p["estoque_texto"]}
            if p["finalidade"] != C.LOCACAO:
                r.append({**comum, "tipo": PRODUTO, "preco": p["preco"], "custo": p["custo"], "periodo": ""})
            if p["finalidade"] != C.VENDA:
                r.append({**comum, "tipo": LOCACAO, "preco": p["preco_locacao"], "custo": None, "periodo": p["periodo_locacao"]})
    r += [{"produto_id": None, "servico_id": s["id"], "codigo": s["codigo"], "descricao": s["nome"], "unidade": s["cobranca"], "categoria": s["categoria"],
           "estoque_texto": "", "tipo": SERVICO, "preco": s["preco"], "custo": s["custo"], "periodo": ""} for s in C.SERVICOS.listar() if s["ativo"]]
    return r


def totais(itens, desconto=0, desconto_pct=None, frete=0, outras=0) -> dict:
    """custo, lucro e margem ficam None quando falta o custo de algum item que não é locação, ou quando só há locação."""
    r = {"bruto": sum(bruto(i) for i in itens), "desconto_itens": sum(i["desconto"] for i in itens)}
    r["subtotal"] = r["bruto"] - r["desconto_itens"]
    r["desconto"] = desconto if desconto_pct is None else _parte(r["subtotal"], desconto_pct)
    if r["desconto"] > r["subtotal"]:
        raise ErroVenda("O desconto é maior que o valor dos itens.")
    r.update(frete=frete, outras=outras, total=r["subtotal"] - r["desconto"] + frete + outras, custo=None, lucro=None, margem=None)
    r["sem_custo"] = sum(i["custo"] is None for i in itens)
    if itens and not r["sem_custo"]:
        r["custo"] = sum((i["custo"] * i["quantidade"] + 500) // 1000 for i in itens)
        r["lucro"] = r["subtotal"] - r["desconto"] - r["custo"]             # frete e outras despesas são só repassados
        r["margem"] = 100 * r["lucro"] / (r["subtotal"] - r["desconto"]) if r["subtotal"] > r["desconto"] else None
    return r


# ------------------------------------------------------------ parcelas
def somar_meses(d: date, meses: int) -> date:
    ano, mes = divmod(d.year * 12 + d.month - 1 + meses, 12)
    return date(ano, mes + 1, min(d.day, calendar.monthrange(ano, mes + 1)[1]))


def dividir(valor: int, partes: int) -> list:
    """Partes iguais; os centavos que sobram ficam nas primeiras."""
    base, resto = divmod(valor, partes)
    return [base + (n < resto) for n in range(partes)]


def gerar_parcelas(total: int, vezes: int, primeiro: str, intervalo: str = MENSAL, forma: str = "", entrada: int = 0, data_entrada: str = "") -> list:
    """vezes não conta a entrada. primeiro e data_entrada em AAAA-MM-DD."""
    if not 1 <= vezes <= MAX_PARCELAS:
        raise ErroVenda(f"Informe de 1 a {MAX_PARCELAS} parcelas.")
    if entrada > total:
        raise ErroVenda("A entrada é maior que o total.")
    inicio, dias, r = date.fromisoformat(primeiro), INTERVALOS[intervalo], []
    if entrada:
        r.append((data_entrada or date.today().isoformat(), entrada))
    r += [((inicio + timedelta(days=dias * n) if dias else somar_meses(inicio, n)).isoformat(), v) for n, v in enumerate(dividir(total - entrada, vezes))]
    return [{"id": None, "vencimento": d, "valor": v, "forma": forma, "recebida_em": ""} for d, v in r if v]


def ajustar_parcelas(parcelas: list, total: int) -> list:
    """As mesmas parcelas para um total novo. As recebidas não mudam; a diferença vai para as abertas, na proporção de cada uma."""
    abertas = [p for p in parcelas if not p["recebida_em"]]
    falta, antes = total - sum(p["valor"] for p in parcelas if p["recebida_em"]), sum(p["valor"] for p in abertas)
    if falta < 0:
        raise ErroVenda("O total ficou menor que o valor já recebido. Estorne o recebimento antes de diminuir o pedido.")
    if falta and not abertas:
        return parcelas + gerar_parcelas(falta, 1, (date.today() + timedelta(days=30)).isoformat(), forma=parcelas[-1]["forma"] if parcelas else "")
    novas, resto = {}, falta
    for n, p in enumerate(abertas):
        novas[id(p)] = resto if n == len(abertas) - 1 else p["valor"] * falta // antes
        resto -= novas[id(p)]
    return [{**p, "valor": novas.get(id(p), p["valor"])} for p in parcelas if novas.get(id(p), 1)]


def mudar_parcela(parcelas: list, n: int, vencimento: str, valor: int, forma: str) -> list:
    """Muda uma parcela aberta e passa a diferença para as outras abertas: primeiro as que vêm depois dela."""
    if parcelas[n]["recebida_em"]:
        raise ErroVenda("Esta parcela já foi recebida.")
    if not valor:
        raise ErroVenda("Informe o valor da parcela.")
    outras = [i for i, p in enumerate(parcelas) if i > n and not p["recebida_em"]] or [i for i, p in enumerate(parcelas) if i != n and not p["recebida_em"]]
    disponivel = parcelas[n]["valor"] + sum(parcelas[i]["valor"] for i in outras)
    if not outras and valor != disponivel:
        raise ErroVenda("É a única parcela em aberto. Para mudar o valor dela, divida o pagamento em mais parcelas.")
    if valor > disponivel - len(outras):
        raise ErroVenda("O valor passa do que falta parcelar.")
    r = [dict(p) for p in parcelas]
    r[n].update(vencimento=vencimento, valor=valor, forma=forma)
    for i, v in zip(outras, dividir(disponivel - valor, len(outras)) if outras else ()):
        r[i]["valor"] = v
    return r


# ------------------------------------------------------------ quem pode ver e fazer
def _meu_id():
    u = acesso.usuario()
    return u and u["id"]


def visiveis() -> tuple:
    """(condição, valores) para o WHERE, com pedidos chamada de p. Sem a permissão de ver todos, a pessoa só alcança os próprios pedidos."""
    acesso.exigir("pedidos.ver")
    return ("1 = 1", ()) if acesso.pode("pedidos.todos") else ("p.vendedor_id IS ?", (_meu_id(),))


def vendedores() -> list:
    """Quem pode aparecer como vendedor. Sem a permissão de ver todos, só a própria pessoa."""
    todos = acesso.usuarios_ativos()
    return todos if acesso.pode("pedidos.todos") else [u for u in todos if u["id"] == _meu_id()]


# ------------------------------------------------------------ consultas
_PEDIDO = """
    SELECT p.*, c.nome AS cliente, c.nome_fantasia AS fantasia, c.documento AS documento_cliente, COALESCE(u.nome, '') AS vendedor,
           (SELECT COALESCE(SUM(valor), 0) FROM pedido_parcelas x WHERE x.pedido_id = p.id AND x.recebida_em <> '') AS recebido,
           (SELECT COALESCE(MIN(vencimento), '') FROM pedido_parcelas x WHERE x.pedido_id = p.id AND x.recebida_em = '') AS vencimento
    FROM pedidos p JOIN clientes c ON c.id = p.cliente_id LEFT JOIN usuarios u ON u.id = p.vendedor_id
"""


def _completar(r) -> dict:
    d, hoje, br = dict(r), date.today().isoformat(), funil_dados.mostrar_data
    vendido = d["situacao"] in VENDIDOS
    d.update(numero=numero(d["id"]), situacao_nome=SITUACOES[d["situacao"]], documento=clientes_dados.formatar_documento(d["documento_cliente"]),
             aberto=d["total"] - d["recebido"] if vendido else 0, vencimento=d["vencimento"] if vendido else "",
             vencido=d["situacao"] == ORCAMENTO and bool(d["validade"]) and d["validade"] < hoje)
    d["em_atraso"] = bool(d["vencimento"]) and d["vencimento"] < hoje
    d["entrega_atrasada"] = d["situacao"] in (CONFIRMADO, ANDAMENTO) and bool(d["entrega"]) and d["entrega"] < hoje and not d["devolucao"]
    if d["vencido"]:
        d["situacao_nome"] = "Orçamento vencido"
    d.update({f"{c}_br": br(d[c]) for c in ("data", "validade", "entrega", "devolucao", "vencimento")})
    d.update({f"{c}_reais": C.reais(d[c]) for c in ("total", "recebido", "aberto")}, **{f"{c}_num": d[c] / 100 for c in ("total", "recebido", "aberto")})
    receita = d["total"] - d["frete"] - d["outras"]
    d.update(custo_num=None if d["custo"] is None else d["custo"] / 100, margem=C.mostrar_margem(d["custo"], receita))
    return d


def listar() -> list:
    """Do mais novo para o mais antigo."""
    onde, valores = visiveis()
    return [_completar(r) for r in conexao().execute(f"{_PEDIDO} WHERE {onde} ORDER BY p.data DESC, p.id DESC", valores)]


def obter(pedido_id: int) -> dict:
    """Com itens, parcelas e eventos."""
    onde, valores = visiveis()
    con = conexao()
    r = con.execute(f"{_PEDIDO} WHERE p.id = ? AND {onde}", (pedido_id, *valores)).fetchone()
    if r is None:
        raise ErroVenda("Este pedido não existe mais, ou é de outro vendedor.")
    d = _completar(r)
    d["itens"] = [dict(i) for i in con.execute("SELECT * FROM pedido_itens WHERE pedido_id = ? ORDER BY ordem", (pedido_id,))]
    d["parcelas"] = [dict(i) for i in con.execute("SELECT * FROM pedido_parcelas WHERE pedido_id = ? ORDER BY numero", (pedido_id,))]
    d["eventos"] = [dict(i) for i in con.execute("SELECT * FROM pedido_eventos WHERE pedido_id = ? ORDER BY id DESC", (pedido_id,))]
    return d


def da_oportunidade(oportunidade_id: int):
    """Id do pedido feito a partir desta negociação do funil, ou None."""
    r = conexao().execute("SELECT id FROM pedidos WHERE oportunidade_id = ? AND situacao <> 'cancelado' ORDER BY id DESC LIMIT 1", (oportunidade_id,)).fetchone()
    return r and r["id"]


def parcelas() -> list:
    """Todas as parcelas dos pedidos vendidos, pelo vencimento."""
    onde, valores = visiveis()
    hoje, r = date.today().isoformat(), []
    for p in conexao().execute(f"""
            SELECT x.*, c.nome AS cliente, COALESCE(u.nome, '') AS vendedor, (SELECT COUNT(*) FROM pedido_parcelas y WHERE y.pedido_id = p.id) AS de
            FROM pedido_parcelas x JOIN pedidos p ON p.id = x.pedido_id JOIN clientes c ON c.id = p.cliente_id LEFT JOIN usuarios u ON u.id = p.vendedor_id
            WHERE p.situacao IN ('confirmado', 'andamento', 'concluido') AND {onde} ORDER BY x.vencimento, x.id""", valores):
        d = dict(p)
        d.update(numero_pedido=numero(d["pedido_id"]), parcela=f"{d['numero']} de {d['de']}", valor_reais=C.reais(d["valor"]), valor_num=d["valor"] / 100,
                 vencimento_br=funil_dados.mostrar_data(d["vencimento"]), recebida_br=funil_dados.mostrar_data(d["recebida_em"]),
                 atrasada=not d["recebida_em"] and d["vencimento"] < hoje)
        d["estado"] = "Recebida" if d["recebida_em"] else "Vencida" if d["atrasada"] else "Vence hoje" if d["vencimento"] == hoje else "A receber"
        r.append(d)
    return r


# ------------------------------------------------------------ gravação
def novo(cliente_id=None) -> dict:
    """Dados iniciais de um orçamento."""
    hoje = date.today()
    return {"cliente_id": cliente_id, "vendedor_id": _meu_id(), "oportunidade_id": None, "situacao": ORCAMENTO, "data": hoje.isoformat(),
            "validade": (hoje + timedelta(days=DIAS_VALIDADE)).isoformat(), "entrega": "", "devolucao": "", "desconto": 0, "desconto_pct": None,
            "frete": 0, "outras": 0, "itens": [], "parcelas": [], "eventos": [], **dict.fromkeys(TEXTOS + LONGOS, "")}


def novo_da_oportunidade(o: dict, cliente_id: int) -> dict:
    """Orçamento com o serviço e o valor que foram fechados no funil."""
    d = {**novo(cliente_id), "oportunidade_id": o["id"]}
    s = next((s for s in C.SERVICOS.listar() if s["nome"].casefold() == o["servico"].casefold()), None)
    if o["servico"]:
        d["itens"] = [montar_item({"tipo": SERVICO, "servico_id": s and s["id"], "codigo": s and s["codigo"], "descricao": o["servico"], "custo": s and s["custo"],
                                   "unidade": s["cobranca"] if s else "", "quantidade": "1", "preco": C.moeda(o["valor"] or 0)})]
    return d


def copia(pedido_id: int) -> dict:
    """Orçamento novo com os mesmos itens, de hoje, sem datas de entrega nem recebimentos."""
    p = obter(pedido_id)
    d = novo(p["cliente_id"])
    d.update({c: p[c] for c in ("vendedor_id", "desconto", "desconto_pct", "frete", "outras", *TEXTOS, *LONGOS)},
             itens=[{c: i[c] for c in CAMPOS_ITEM} for i in p["itens"]])
    if d["vendedor_id"] not in {u["id"] for u in vendedores()}:             # quem vendeu pode ter saído da empresa
        d["vendedor_id"] = _meu_id()
    return d


def _conferir(d: dict) -> tuple:
    """(campos do pedido, itens, parcelas) prontos para gravar."""
    erros, v = [], {c: " ".join(str(d.get(c) or "").split()) for c in TEXTOS}
    v.update({c: str(d.get(c) or "").strip() for c in LONGOS}, cliente_id=d.get("cliente_id"), vendedor_id=d.get("vendedor_id"),
             oportunidade_id=d.get("oportunidade_id"), **{c: d.get(c) or "" for c in DATAS})
    if not v["cliente_id"]:
        erros.append("Escolha o cliente.")
    if not v["data"]:
        erros.append("Informe a data do pedido.")
    if not d["itens"]:
        erros.append("Inclua pelo menos um item.")
    if v["validade"] and v["validade"] < v["data"]:
        erros.append("A validade é anterior à data do pedido.")
    if v["devolucao"] and not v["entrega"]:
        erros.append("Informe a data de entrega ou início.")
    elif v["devolucao"] and v["devolucao"] < v["entrega"]:
        erros.append("A devolução é anterior à entrega.")
    if erros:
        raise ErroVenda("\n".join(erros))
    t = totais(d["itens"], d["desconto"], d["desconto_pct"], d["frete"], d["outras"])
    v.update(desconto_pct=d["desconto_pct"], **{c: t[c] for c in ("desconto", "frete", "outras", "total", "custo")})
    parcelas = d["parcelas"] or (gerar_parcelas(t["total"], 1, v["data"]) if t["total"] else [])
    if sum(p["valor"] for p in parcelas) != t["total"]:
        raise ErroVenda("A soma das parcelas é diferente do total. Refaça as parcelas.")
    return v, d["itens"], sorted(parcelas, key=lambda p: p["vencimento"])


def salvar(dados: dict, pedido_id: int = None) -> int:
    """Cria um orçamento ou, com pedido_id, atualiza. Em um pedido já confirmado, o estoque acompanha a mudança dos itens."""
    acesso.exigir("pedidos.criar")
    v, itens, novas = _conferir(dados)
    if not acesso.pode("pedidos.todos") and v["vendedor_id"] != _meu_id():
        raise ErroVenda("Você só pode gravar pedidos em seu nome.")
    antes = obter(pedido_id) if pedido_id else None
    if antes:
        if antes["situacao"] not in EDITAVEIS:
            raise ErroVenda(f"Um pedido {SITUACOES[antes['situacao']].lower()} não pode ser mudado.")
        if antes["situacao"] != ORCAMENTO:
            acesso.exigir("pedidos.confirmar")
            _exigir_datas(v, itens)
    recebidas = {p["id"]: p["valor"] for p in antes["parcelas"] if p["recebida_em"]} if antes else {}
    if {p["id"]: p["valor"] for p in novas if p["recebida_em"]} != recebidas:
        raise ErroVenda("Os recebimentos deste pedido mudaram. Feche e abra o pedido de novo.")
    with conexao() as con:
        if antes:
            _devolver_estoque(con, pedido_id)
            con.execute(f"UPDATE pedidos SET {', '.join(f'{c} = ?' for c in v)}, atualizado_em = datetime('now', 'localtime') WHERE id = ?", (*v.values(), pedido_id))
            con.execute("DELETE FROM pedido_itens WHERE pedido_id = ?", (pedido_id,))
            con.execute("DELETE FROM pedido_parcelas WHERE pedido_id = ? AND recebida_em = ''", (pedido_id,))
            if antes["total"] != v["total"]:
                _evento(con, pedido_id, "Valor alterado", f"De {C.reais(antes['total'])} para {C.reais(v['total'])}")
            elif antes["situacao"] != ORCAMENTO:
                _evento(con, pedido_id, "Pedido alterado")
        else:
            pedido_id = con.execute(f"INSERT INTO pedidos ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", (*v.values(),)).lastrowid
            _evento(con, pedido_id, "Orçamento criado", C.reais(v["total"]))
        con.executemany(f"INSERT INTO pedido_itens (pedido_id, ordem, {', '.join(CAMPOS_ITEM)}) VALUES ({', '.join('?' * (len(CAMPOS_ITEM) + 2))})",
                        [(pedido_id, n, *(i[c] for c in CAMPOS_ITEM)) for n, i in enumerate(itens, start=1)])
        for n, p in enumerate(novas, start=1):
            if p["recebida_em"]:
                con.execute("UPDATE pedido_parcelas SET numero = ? WHERE id = ?", (n, p["id"]))
            else:
                con.execute("INSERT INTO pedido_parcelas (pedido_id, numero, vencimento, valor, forma) VALUES (?, ?, ?, ?, ?)",
                            (pedido_id, n, p["vencimento"], p["valor"], p["forma"]))
        if antes and antes["situacao"] in VENDIDOS:
            _baixar_estoque(con, pedido_id)
    return pedido_id


def excluir(pedido_id: int):
    acesso.exigir("pedidos.excluir")
    if obter(pedido_id)["situacao"] != ORCAMENTO:
        raise ErroVenda("Só um orçamento pode ser excluído. Use Cancelar pedido, que guarda o histórico.")
    with conexao() as con:
        con.execute("DELETE FROM pedidos WHERE id = ?", (pedido_id,))


def _evento(con, pedido_id, titulo, texto=""):
    con.execute("INSERT INTO pedido_eventos (pedido_id, usuario, titulo, texto) VALUES (?, ?, ?, ?)",
                (pedido_id, (acesso.usuario() or {}).get("nome", ""), titulo, texto.strip()))


# ------------------------------------------------------------ estoque
def _devolver_estoque(con, pedido_id):
    con.execute("""UPDATE produtos SET estoque = estoque + (SELECT SUM(baixa) FROM pedido_itens i WHERE i.pedido_id = ? AND i.produto_id = produtos.id)
                   WHERE estoque IS NOT NULL AND id IN (SELECT produto_id FROM pedido_itens WHERE pedido_id = ? AND baixa > 0)""", (pedido_id, pedido_id))
    con.execute("UPDATE pedido_itens SET baixa = 0 WHERE pedido_id = ?", (pedido_id,))


def _baixar_estoque(con, pedido_id):
    """Só a venda tira do estoque. Se faltar, tira o que há, e o item guarda quanto saiu para devolver certo no cancelamento."""
    for i in con.execute("""SELECT i.id, i.quantidade, i.produto_id FROM pedido_itens i JOIN produtos p ON p.id = i.produto_id
                            WHERE i.pedido_id = ? AND i.tipo = 'produto' AND p.estoque IS NOT NULL ORDER BY i.ordem""", (pedido_id,)).fetchall():
        sai = min(i["quantidade"], con.execute("SELECT estoque FROM produtos WHERE id = ?", (i["produto_id"],)).fetchone()[0])
        con.execute("UPDATE produtos SET estoque = estoque - ? WHERE id = ?", (sai, i["produto_id"]))
        con.execute("UPDATE pedido_itens SET baixa = ? WHERE id = ?", (sai, i["id"]))


def faltas(itens, entrega="", devolucao="", pedido_id=None) -> list:
    """Avisos do que não há em quantidade suficiente: estoque para a venda e peças livres no período para a locação."""
    con, r, precisa = conexao(), [], {}
    for i in itens:
        if i["produto_id"] and i["tipo"] != SERVICO:
            precisa[i["tipo"], i["produto_id"]] = precisa.get((i["tipo"], i["produto_id"]), 0) + i["quantidade"]
    for (tipo, produto_id), quantidade in precisa.items():
        p = con.execute("SELECT nome, estoque FROM produtos WHERE id = ?", (produto_id,)).fetchone()
        if p is None or p["estoque"] is None:
            continue
        baixado = con.execute("SELECT COALESCE(SUM(baixa), 0) FROM pedido_itens WHERE pedido_id IS ? AND produto_id = ?", (pedido_id, produto_id)).fetchone()[0]
        livre, onde = p["estoque"] + baixado, "em estoque"
        if tipo == LOCACAO:
            livre -= baixado + con.execute("""SELECT COALESCE(SUM(i.quantidade), 0) FROM pedido_itens i JOIN pedidos p ON p.id = i.pedido_id
                WHERE i.produto_id = ? AND i.tipo = 'locacao' AND p.id IS NOT ? AND p.situacao IN ('confirmado', 'andamento')
                AND p.entrega <= ? AND p.devolucao >= ?""", (produto_id, pedido_id, devolucao, entrega)).fetchone()[0]
            onde = "livre no período"
        if quantidade > livre:
            r.append(f"{p['nome']}: precisa de {C.quantidade(quantidade)}, há {C.quantidade(max(0, livre))} {onde}.")
    return r


# ------------------------------------------------------------ andamento
def _exigir_datas(p, itens):
    if any(i["tipo"] == LOCACAO for i in itens) and not (p["entrega"] and p["devolucao"]):
        raise ErroVenda("Há item de locação: informe a data de entrega e a de devolução.")


def _mudar(pedido_id, de, para, permissao, titulo, texto="", **campos):
    acesso.exigir(permissao)
    p = obter(pedido_id)
    if p["situacao"] not in de:
        raise ErroVenda(f"O pedido está {SITUACOES[p['situacao']].lower()} e não aceita esta mudança. Atualize a lista.")
    if para == CONFIRMADO:
        _exigir_datas(p, p["itens"])
    if para == CANCELADO and p["recebido"]:
        raise ErroVenda("O pedido tem parcela recebida. Estorne o recebimento antes de cancelar.")
    campos["situacao"] = para
    with conexao() as con:
        con.execute(f"UPDATE pedidos SET {', '.join(f'{c} = ?' for c in campos)}, atualizado_em = datetime('now', 'localtime') WHERE id = ?",
                    (*campos.values(), pedido_id))
        if para == CONFIRMADO:
            _baixar_estoque(con, pedido_id)
        elif para in (CANCELADO, ORCAMENTO):
            _devolver_estoque(con, pedido_id)
        _evento(con, pedido_id, titulo, texto)


def confirmar(pedido_id: int):
    """O cliente aprovou: o orçamento vira pedido, conta como venda e o estoque baixa."""
    _mudar(pedido_id, (ORCAMENTO,), CONFIRMADO, "pedidos.confirmar", "Pedido confirmado", confirmado_em=date.today().isoformat())


def iniciar(pedido_id: int):
    _mudar(pedido_id, (CONFIRMADO,), ANDAMENTO, "pedidos.ver", "Em andamento")


def concluir(pedido_id: int):
    _mudar(pedido_id, (CONFIRMADO, ANDAMENTO), CONCLUIDO, "pedidos.ver", "Pedido concluído", concluido_em=date.today().isoformat())


def cancelar(pedido_id: int, motivo: str):
    if not motivo.strip():
        raise ErroVenda("Informe o motivo do cancelamento.")
    _mudar(pedido_id, EDITAVEIS, CANCELADO, "pedidos.cancelar", "Pedido cancelado", motivo, motivo=motivo.strip(), cancelado_em=date.today().isoformat())


def reabrir(pedido_id: int):
    """O concluído volta para em andamento. O cancelado volta a ser orçamento, para confirmar de novo."""
    if obter(pedido_id)["situacao"] == CONCLUIDO:
        return _mudar(pedido_id, (CONCLUIDO,), ANDAMENTO, "pedidos.cancelar", "Pedido reaberto", concluido_em="")
    _mudar(pedido_id, (CANCELADO,), ORCAMENTO, "pedidos.cancelar", "Pedido reaberto como orçamento", motivo="", cancelado_em="", confirmado_em="")


def anotar(pedido_id: int, texto: str):
    if not texto.strip():
        raise ErroVenda("Escreva a anotação.")
    obter(pedido_id)
    with conexao() as con:
        _evento(con, pedido_id, "Anotação", texto)


def registrar_envio(pedido_id: int, destino: str):
    """Guarda no histórico que o PDF foi enviado ao cliente."""
    with conexao() as con:
        _evento(con, pedido_id, "Enviado por WhatsApp", f"Para {destino}")


# ------------------------------------------------------------ recebimentos
def _parcela(parcela_id: int) -> tuple:
    r = conexao().execute("SELECT pedido_id FROM pedido_parcelas WHERE id = ?", (parcela_id,)).fetchone()
    if r is None:
        raise ErroVenda("Esta parcela não existe mais. Atualize a lista.")
    p = obter(r["pedido_id"])
    return p, next(x for x in p["parcelas"] if x["id"] == parcela_id)


def receber(parcela_id: int, data: str, forma: str):
    acesso.exigir("pedidos.receber")
    p, x = _parcela(parcela_id)
    if p["situacao"] not in VENDIDOS:
        raise ErroVenda("Confirme o pedido antes de registrar o recebimento.")
    if x["recebida_em"]:
        raise ErroVenda("Esta parcela já foi recebida.")
    if data > date.today().isoformat():
        raise ErroVenda("A data do recebimento não pode ser futura.")
    if not forma.strip():
        raise ErroVenda("Informe a forma de pagamento.")
    with conexao() as con:
        con.execute("UPDATE pedido_parcelas SET recebida_em = ?, forma = ? WHERE id = ?", (data, " ".join(forma.split()), parcela_id))
        _evento(con, p["id"], f"Parcela {x['numero']} recebida", f"{C.reais(x['valor'])}, {forma.strip()}, em {funil_dados.mostrar_data(data)}")


def estornar(parcela_id: int):
    acesso.exigir("pedidos.receber")
    p, x = _parcela(parcela_id)
    if not x["recebida_em"]:
        raise ErroVenda("Esta parcela ainda não foi recebida.")
    with conexao() as con:
        con.execute("UPDATE pedido_parcelas SET recebida_em = '' WHERE id = ?", (parcela_id,))
        _evento(con, p["id"], f"Recebimento da parcela {x['numero']} estornado", C.reais(x["valor"]))


# ------------------------------------------------------------ resultado
def resumo(pedidos: list) -> dict:
    """Números dos cards, a partir de listar()."""
    hoje = date.today().isoformat()
    grupos = {"orcamentos": [p for p in pedidos if p["situacao"] == ORCAMENTO], "abertos": [p for p in pedidos if p["situacao"] in (CONFIRMADO, ANDAMENTO)],
              "mes": [p for p in pedidos if p["situacao"] in VENDIDOS and p["confirmado_em"][:7] == hoje[:7]]}
    r = {k: {"n": len(v), "valor": sum(p["total"] for p in v)} for k, v in grupos.items()}
    r["receber"] = {"n": sum(p["em_atraso"] for p in pedidos), "valor": sum(p["aberto"] for p in pedidos)}
    return r


def desempenho(inicio: str, fim: str) -> list:
    """Resultado de cada vendedor entre dois dias. A comissão é sobre os itens com desconto, sem frete nem outras despesas.

    orcamentos: feitos no período; aprovados: quantos deles viraram venda, até hoje. A meta é mensal e é multiplicada pelos meses do período."""
    onde, valores = visiveis()
    con, r = conexao(), {}
    metas = {m["usuario_id"]: dict(m) for m in con.execute("SELECT * FROM vendedor_metas")}
    ativos = {u["id"]: u["nome"] for u in vendedores()}
    for p in con.execute(f"SELECT p.*, COALESCE(u.nome, 'Sem vendedor') AS vendedor FROM pedidos p LEFT JOIN usuarios u ON u.id = p.vendedor_id WHERE {onde}", valores):
        v = r.setdefault(p["vendedor_id"], {"nome": p["vendedor"], "orcamentos": 0, "aprovados": 0, "vendas": 0, "valor": 0, "base": 0})
        vendido = p["situacao"] in VENDIDOS
        if inicio <= p["data"] <= fim:
            v["orcamentos"] += 1
            v["aprovados"] += vendido
        if vendido and inicio <= p["confirmado_em"] <= fim:
            v["vendas"] += 1
            v["valor"] += p["total"]
            v["base"] += p["total"] - p["frete"] - p["outras"]
    for uid, nome in ativos.items():
        r.setdefault(uid, {"nome": nome, "orcamentos": 0, "aprovados": 0, "vendas": 0, "valor": 0, "base": 0})
    meses = (int(fim[:4]) - int(inicio[:4])) * 12 + int(fim[5:7]) - int(inicio[5:7]) + 1
    for uid, v in r.items():
        m = metas.get(uid) or {"meta": None, "comissao": None}
        v.update(id=uid, meta=m["meta"] and m["meta"] * meses, comissao_pct=m["comissao"], comissao=None if m["comissao"] is None else _parte(v["base"], m["comissao"]),
                 ticket=v["valor"] // v["vendas"] if v["vendas"] else None, conversao=100 * v["aprovados"] / v["orcamentos"] if v["orcamentos"] else None)
        v["atingido"] = 100 * v["valor"] / v["meta"] if v["meta"] else None
    return sorted((v for uid, v in r.items() if uid in ativos or v["orcamentos"] or v["vendas"]), key=lambda v: (-v["valor"], v["nome"].casefold()))


def meta(usuario_id: int) -> dict:
    r = conexao().execute("SELECT meta, comissao FROM vendedor_metas WHERE usuario_id = ?", (usuario_id,)).fetchone()
    return dict(r) if r else {"meta": None, "comissao": None}


def definir_meta(usuario_id: int, valor: str, comissao: str):
    """Meta mensal em reais e comissão em porcentagem, como digitadas. Em branco: não definida."""
    acesso.exigir("valores.custo")
    texto = comissao.strip()
    pct = ler_desconto(texto if texto.endswith("%") else texto + "%")[1] if texto else None
    with conexao() as con:
        con.execute("INSERT INTO vendedor_metas (usuario_id, meta, comissao) VALUES (?, ?, ?) "
                    "ON CONFLICT (usuario_id) DO UPDATE SET meta = excluded.meta, comissao = excluded.comissao", (usuario_id, funil_dados.ler_valor(valor), pct))
