"""Cadastro de clientes, pessoa física e jurídica (SQLite). Use somente na thread principal.

O documento é guardado sem pontuação e não se repete. Empresa importada de uma busca entra sem CNPJ, para completar depois. Os dados ficam só no banco local.
"""
import re
import sqlite3
from datetime import date

import emitente
import funil_dados
from database import conexao

FISICA, JURIDICA = "F", "J"
TIPOS = {FISICA: "Pessoa física", JURIDICA: "Pessoa jurídica"}
ENDERECO = ("cep", "logradouro", "numero", "complemento", "bairro", "municipio", "uf")
CAMPOS = ("tipo", "documento", "nome", "nome_fantasia", "rg", "nascimento", "inscricao_estadual", "inscricao_municipal", "contato",
          "atividade", "origem", "email", "site", "telefone", "celular", *ENDERECO, "observacao")
# campos que só existem em um dos tipos
SO_FISICA, SO_JURIDICA = ("rg", "nascimento"), ("nome_fantasia", "inscricao_estadual", "inscricao_municipal", "contato")
ORIGENS = ("Google Maps", "Indicação", "Site", "Instagram", "WhatsApp", "Já era cliente")
UFS = ("AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO",
       "RR", "RS", "SC", "SE", "SP", "TO")
COLUNAS_EXPORTAR = (("tipo_nome", "Tipo", 16), ("documento_formatado", "CPF/CNPJ", 22), ("nome", "Nome ou razão social", 40),
                    ("nome_fantasia", "Nome fantasia", 32), ("atividade", "Atividade", 26), ("origem", "Origem", 16), ("contato", "Contato", 26), ("telefone", "Telefone", 18),
                    ("celular", "Celular", 18), ("email", "E-mail", 34), ("site", "Site", 34), ("rg", "RG", 16), ("nascimento_br", "Nascimento", 14),
                    ("inscricao_estadual", "Inscrição estadual", 20), ("inscricao_municipal", "Inscrição municipal", 20),
                    ("cep", "CEP", 12), ("logradouro", "Logradouro", 40), ("numero", "Número", 10), ("complemento", "Complemento", 22),
                    ("bairro", "Bairro", 24), ("municipio", "Município", 24), ("uf", "UF", 6), ("situacao", "Situação", 12),
                    ("observacao", "Observação", 40))


class ErroCliente(ValueError):
    pass


class DocumentoRepetido(ErroCliente):
    """cliente_id: quem já usa o documento."""

    def __init__(self, cliente_id, nome):
        super().__init__(f"Este documento já está cadastrado para {nome}.")
        self.cliente_id = cliente_id


# ------------------------------------------------------------ documentos e formatos
def normalizar_cpf(valor) -> str:
    cpf = re.sub(r"[.\s-]", "", str(valor or ""))
    if not re.fullmatch(r"[0-9]{11}", cpf) or len(set(cpf)) == 1:
        raise ErroCliente("Informe um CPF válido, com 11 dígitos.")
    for n in (9, 10):
        resto = sum(int(d) * (n + 1 - i) for i, d in enumerate(cpf[:n])) * 10 % 11 % 10
        if resto != int(cpf[n]):
            raise ErroCliente("Os dígitos verificadores do CPF não conferem.")
    return cpf


def normalizar_documento(tipo: str, valor) -> str:
    return normalizar_cpf(valor) if tipo == FISICA else emitente.normalizar_cnpj(valor)


def formatar_documento(doc: str) -> str:
    if len(doc) == 11:
        return f"{doc[:3]}.{doc[3:6]}.{doc[6:9]}-{doc[9:]}"
    if len(doc) == 14:
        return f"{doc[:2]}.{doc[2:5]}.{doc[5:8]}/{doc[8:12]}-{doc[12:]}"
    return doc


def formatar_telefone(texto: str) -> str:
    """Telefone do Brasil com DDD. O que não for reconhecido fica como foi digitado."""
    n = re.sub(r"[^0-9]", "", texto)
    if len(n) in (12, 13) and n.startswith("55"):
        n = n[2:]
    if len(n) not in (10, 11) or n.startswith("0") or re.search(r"[A-Za-z]", texto):
        return texto.strip()
    return f"({n[:2]}) {n[2:-4]}-{n[-4:]}"


# ------------------------------------------------------------ gravação
def validar(dados: dict) -> dict:
    """Dados prontos para gravar. ErroCliente traz todos os problemas, um por linha."""
    d, erros = {c: " ".join(str(dados.get(c) or "").split()) for c in CAMPOS}, []
    d["observacao"] = str(dados.get("observacao") or "").strip()
    if d["tipo"] not in TIPOS:
        raise ErroCliente("Escolha pessoa física ou jurídica.")
    fisica = d["tipo"] == FISICA
    for c in SO_JURIDICA if fisica else SO_FISICA:
        d[c] = ""
    if d["documento"]:
        try:
            d["documento"] = normalizar_documento(d["tipo"], d["documento"])
        except ValueError as exc:
            erros.append(str(exc))
    if not d["nome"]:
        erros.append("Informe o nome completo." if fisica else "Informe a razão social.")
    if d["nascimento"]:
        try:
            d["nascimento"] = funil_dados.ler_data(d["nascimento"])
            if not "1900" < d["nascimento"] <= date.today().isoformat():
                erros.append("Confira a data de nascimento.")
        except ValueError:
            erros.append("Informe o nascimento no formato dia/mês/ano.")
    if d["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]):
        erros.append("Informe um e-mail válido.")
    for c, nome in (("telefone", "telefone"), ("celular", "celular")):
        d[c] = formatar_telefone(d[c])
        if d[c] and len(re.sub(r"[^0-9]", "", d[c])) < 8:
            erros.append(f"Informe o {nome} com DDD.")
    if d["cep"]:
        cep = re.sub(r"[^0-9]", "", d["cep"])
        d["cep"] = f"{cep[:5]}-{cep[5:]}"
        if len(cep) != 8:
            erros.append("O CEP deve ter 8 dígitos.")
    d["uf"] = d["uf"].upper()
    if d["uf"] and d["uf"] not in UFS:
        erros.append("Escolha uma UF válida.")
    if erros:
        raise ErroCliente("\n".join(erros))
    return d


def salvar(dados: dict, cliente_id: int = None, lead_id: int = None) -> int:
    """Cria ou, com cliente_id, atualiza. lead_id liga o cliente novo à empresa captada."""
    d = validar(dados)
    r = d["documento"] and conexao().execute("SELECT id, nome FROM clientes WHERE documento = ? AND id IS NOT ?", (d["documento"], cliente_id)).fetchone()
    if r:
        raise DocumentoRepetido(r["id"], r["nome"])
    with conexao() as con:
        if cliente_id is None:
            return con.execute(f"INSERT INTO clientes ({', '.join(d)}, lead_id) VALUES ({', '.join('?' * len(d))}, ?)",
                               (*d.values(), lead_id)).lastrowid
        n = con.execute(f"UPDATE clientes SET {', '.join(f'{c} = ?' for c in d)}, atualizado_em = datetime('now', 'localtime') "
                        "WHERE id = ?", (*d.values(), cliente_id)).rowcount
    if not n:
        raise ErroCliente("Este cliente não está mais cadastrado.")
    return cliente_id


def mudar_situacao(cliente_id: int, ativo: bool):
    with conexao() as con:
        con.execute("UPDATE clientes SET ativo = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?", (int(ativo), cliente_id))


def excluir(cliente_id: int):
    try:
        with conexao() as con:
            con.execute("DELETE FROM clientes WHERE id = ?", (cliente_id,))
    except sqlite3.IntegrityError:
        raise ErroCliente("Este cliente tem pedidos em Vendas e não pode ser excluído. Use Inativar.") from None


# ------------------------------------------------------------ consulta
def _completar(r) -> dict:
    d = dict(r)
    d.update(tipo_nome=TIPOS[d["tipo"]], documento_formatado=formatar_documento(d["documento"]),
             nascimento_br=funil_dados.mostrar_data(d["nascimento"]), situacao="Ativo" if d["ativo"] else "Inativo",
             fone=d["celular"] or d["telefone"], cidade_uf=" - ".join(v for v in (d["municipio"], d["uf"]) if v))
    return d


def listar() -> list:
    return [_completar(r) for r in conexao().execute("SELECT * FROM clientes ORDER BY nome COLLATE NOCASE, id")]


def obter(cliente_id: int) -> dict:
    r = conexao().execute("SELECT * FROM clientes WHERE id = ?", (cliente_id,)).fetchone()
    if r is None:
        raise ErroCliente("Este cliente não está mais cadastrado.")
    return _completar(r)


def do_lead(lead_id: int):
    """Id do cliente cadastrado a partir deste lead, ou None."""
    r = conexao().execute("SELECT id FROM clientes WHERE lead_id = ? ORDER BY id LIMIT 1", (lead_id,)).fetchone()
    return r["id"] if r else None


def sugerir(lead: dict) -> dict:
    """Dados iniciais do cadastro de uma empresa captada. A razão social começa com o nome do Google, até o CNPJ trazer a oficial."""
    fone = formatar_telefone(lead["telefone"])
    celular = bool(re.fullmatch(r"\(\d\d\) 9\d{4}-\d{4}", fone))
    return {"tipo": JURIDICA, "nome": lead["nome"], "nome_fantasia": lead["nome"], "contato": lead.get("contato") or "", "site": lead["site"],
            "atividade": lead["categoria"], "origem": "Google Maps",
            "email": re.split(r"[,;\s]+", lead["email"].strip())[0], "celular" if celular else "telefone": fone,
            **separar_endereco(lead["endereco"], lead["cidade"], lead["uf"], lead["nome"])}


_VIA = re.compile(r"(?:r|rua|av|avenida|al|alameda|tv|trav|travessa|p[çc]a|pra[çc]a|rod|rodovia|estr|estrada|via|vd|viaduto|largo|quadra|qd|"
                  r"[a-z]{2}-\d{2,3})\b", re.I)
_CIDADE = re.compile(r"(?:^|, )(?P<municipio>[^,]+?) - (?P<uf>[A-Z]{2})(?:, (?P<cep>\d{5}-\d{3}))?(?:, Bras?il)?$")
_NUMERO = (re.compile(r"(?P<rua>.+?),? n[°ºo:]\.? ?(?P<numero>\d[\w-]*)[ ,]*(?P<resto>.*)", re.I),
           re.compile(r"(?P<rua>.+), (?P<numero>\d[\w-]*|s/?nº?)(?P<resto>)", re.I),
           re.compile(r"(?P<rua>(?!rod)[^,\d]+ [^,\d]+ [^,\d]+) (?P<numero>\d+)(?P<resto>)", re.I))       # "Rua das Begônias 615"
_PARTE_DO_PREDIO = re.compile(r"(?:sala|sl|loja|lj|andar|bloco|bl|box|anexo|torre|tower|conj|cj|galp|ed\.|edif|\d+[°ºo]? ?andar)", re.I)


def separar_endereco(texto: str, cidade: str, uf: str, nome: str = "") -> dict:
    """Endereço do Google, que vem em uma linha só e costuma começar pelo nome da empresa. O que não tem forma de rua, número ou
    bairro vai para o complemento, para nada se perder."""
    nome, texto = " ".join(nome.split()), " ".join(texto.split())
    sem_nome = bool(nome) and texto.startswith(nome)
    if sem_nome:
        texto = re.sub(r"^\s*[-,]\s*", "", texto[len(nome):])
    m = _CIDADE.search(texto)
    if not m:
        cep = re.search(r"\b\d{5}-\d{3}\b", texto)
        return {"logradouro": texto, "municipio": cidade, "uf": uf, "cep": cep.group() if cep else ""}
    partes = [p for p in texto[:m.start()].split(" - ") if p]
    vias = [n for n, p in enumerate(partes) if _VIA.match(p)]
    i = next((n for n in vias if _NUMERO[1].fullmatch(partes[n])), vias[0] if vias else None)      # a que tem número vem primeiro
    if i is None and partes and not partes[0].startswith("(") and (_NUMERO[1].fullmatch(partes[0]) or (
            sem_nome and len(partes) > 1 and not _PARTE_DO_PREDIO.match(partes[0]))):
        i = 0                                           # rua escrita sem "Rua"
    antes, depois = (partes[:i], partes[i + 1:]) if i is not None else ([], partes)
    rua, numero, extra = partes[i] if i is not None else "", "", []
    for padrao in _NUMERO:
        n = padrao.fullmatch(rua)
        if n:
            rua, numero = n["rua"], n["numero"]
            extra = [n["resto"]] if n["resto"] else []
            break
    bairro = depois.pop() if depois and not _PARTE_DO_PREDIO.match(depois[-1]) else ""
    return {"logradouro": rua, "numero": numero, "complemento": ", ".join(extra + depois + antes), "bairro": bairro,
            "municipio": m["municipio"], "uf": m["uf"], "cep": m["cep"] or ""}


def endereco(c: dict) -> str:
    """Endereço de um cliente ou do emitente em uma linha."""
    rua = ", ".join(t for t in (c["logradouro"], c["numero"], c["complemento"]) if t)
    cidade = " - ".join(t for t in (c["municipio"], c["uf"]) if t)
    return ", ".join(t for t in (rua, c["bairro"], cidade, c["cep"] and f"CEP {c['cep']}") if t)


def ja_cadastrados() -> set:
    """Ids dos leads que já viraram clientes."""
    return {r[0] for r in conexao().execute("SELECT lead_id FROM clientes WHERE lead_id IS NOT NULL")}


def importar(registros) -> int:
    """Cadastra de uma vez as empresas captadas que ainda não são clientes. Dado que a ficha recusaria fica em branco."""
    prontos, vistos = [], ja_cadastrados()
    for lead in registros:
        if lead["id"] in vistos:
            continue
        vistos.add(lead["id"])
        d = sugerir(lead)
        for c in ("email", "telefone", "celular", "uf", "cep"):
            try:
                validar({"tipo": JURIDICA, "nome": "x", c: d.get(c)})
            except ErroCliente:
                d[c] = ""
        prontos.append((lead["id"], validar(d)))
    with conexao() as con:
        for lead_id, d in prontos:
            con.execute(f"INSERT INTO clientes ({', '.join(d)}, lead_id) VALUES ({', '.join('?' * len(d))}, ?)", (*d.values(), lead_id))
    return len(prontos)
