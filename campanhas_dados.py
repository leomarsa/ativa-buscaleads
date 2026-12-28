"""Listas de empresas para campanhas. A lista guarda as empresas escolhidas; a permissão de cada uma fica em permissoes.py."""
import leads
import permissoes
import whatsapp_dados
from database import conexao


def listas() -> list:
    return [dict(r) for r in conexao().execute(
        "SELECT l.*, COUNT(i.lead_id) AS total FROM listas l LEFT JOIN lista_leads i ON i.lista_id = l.id "
        "GROUP BY l.id ORDER BY l.id DESC")]


def _validar_nome(nome: str, lista_id=None) -> str:
    nome = " ".join(nome.split())
    if not nome:
        raise ValueError("Informe o nome da lista.")
    if len(nome) > 80:
        raise ValueError("O nome da lista pode ter até 80 caracteres.")
    if any(l["nome"].casefold() == nome.casefold() and l["id"] != lista_id for l in listas()):
        raise ValueError("Já existe uma lista com este nome.")
    return nome


def criar(nome: str) -> int:
    nome = _validar_nome(nome)
    with conexao() as con:
        return con.execute("INSERT INTO listas (nome) VALUES (?)", (nome,)).lastrowid


def renomear(lista_id: int, nome: str):
    nome = _validar_nome(nome, lista_id)
    with conexao() as con:
        con.execute("UPDATE listas SET nome = ? WHERE id = ?", (nome, lista_id))


def excluir(lista_id: int):
    """Os leads e as permissões continuam salvos."""
    with conexao() as con:
        con.execute("DELETE FROM listas WHERE id = ?", (lista_id,))


def separar(registros: list) -> dict:
    """Quem pode entrar em uma lista: {"entram", "sem_telefone", "bloqueados"}."""
    fora, r = permissoes.bloqueados(), {"entram": [], "sem_telefone": [], "bloqueados": []}
    for lead in registros:
        numero = whatsapp_dados.numero_verificavel(lead["telefone"])
        r["sem_telefone" if not numero else "bloqueados" if permissoes.chave(numero) in fora else "entram"].append(lead)
    return r


def adicionar(lista_id: int, ids) -> dict:
    """Devolve quantas entraram, já estavam, não têm telefone ou não querem receber."""
    ids = set(ids)
    s = separar([l for l in leads.listar() if l["id"] in ids])
    with conexao() as con:
        antes = con.total_changes
        con.executemany("INSERT OR IGNORE INTO lista_leads (lista_id, lead_id) VALUES (?, ?)",
                        [(lista_id, l["id"]) for l in s["entram"]])
        novas = con.total_changes - antes
    return {"novas": novas, "ja_estavam": len(s["entram"]) - novas, "sem_telefone": len(s["sem_telefone"]),
            "bloqueados": len(s["bloqueados"])}


def retirar(lista_id: int, ids):
    with conexao() as con:
        con.executemany("DELETE FROM lista_leads WHERE lista_id = ? AND lead_id = ?", [(lista_id, i) for i in ids])


def empresas(lista_id: int) -> list:
    return [dict(r) for r in conexao().execute(
        "SELECT l.* FROM leads l JOIN lista_leads i ON i.lead_id = l.id WHERE i.lista_id = ? "
        "ORDER BY l.nome COLLATE NOCASE", (lista_id,))]


def marcar_situacao(registros: list):
    """_situacao de cada lead: novo, contatado, autorizou, nao_quer, ou "" sem telefone. situacao traz o nome para a tela."""
    atuais, contatados = permissoes.atuais(), permissoes.contatados()
    for r in registros:
        numero = whatsapp_dados.numero_verificavel(r["telefone"])
        chave = permissoes.chave(numero) if numero else ""
        r["_situacao"] = "" if not numero else atuais[chave]["situacao"] if chave in atuais else (
            permissoes.CONTATADO if chave in contatados else permissoes.NOVO)
        r["situacao"] = permissoes.NOMES.get(r["_situacao"], "Sem telefone")


def filtrar(registros: list, cidade="", categoria="", nota=None, site="") -> list:
    """site: "" tanto faz, "com" ou "sem"."""
    return [r for r in registros
            if (not cidade or f"{r['cidade']} - {r['uf']}" == cidade) and (not categoria or r["categoria"] == categoria)
            and (nota is None or (r["nota"] or 0) >= nota) and (not site or bool(r["site"]) == (site == "com"))]
