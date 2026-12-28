"""Leads e histórico de buscas no SQLite."""
import json

from database import conexao

REDES = ("instagram", "facebook", "linkedin", "tiktok", "youtube", "x")
# coluna do kit -> coluna do banco
_CAMPOS = {"title": "nome", "phone": "telefone", "emails": "email", "website": "site", "category": "categoria",
           "address": "endereco", "review_rating": "nota", "review_count": "avaliacoes", "latitude": "latitude",
           "longitude": "longitude", "link": "link_maps", **{r: r for r in REDES}}
_NUMEROS = {"nota": float, "avaliacoes": lambda v: int(float(v)), "latitude": float, "longitude": float}


def _chave(linha: dict) -> str:
    """Identidade da empresa: a do Google Maps ou, na falta dela, nome + endereço."""
    for campo in ("place_id", "cid"):
        if linha.get(campo):
            return f"{campo}:{linha[campo]}"
    return f"nome:{linha.get('title', '')}|{linha.get('address', '')}".casefold()


def converter(linha: dict, cidade: str, uf: str) -> dict:
    """Linha do google-maps-scraper-kit para as colunas do banco."""
    lead = {"chave": _chave(linha), "cidade": cidade, "uf": uf}
    for origem, destino in _CAMPOS.items():
        valor = str(linha.get(origem) or "").strip()
        if destino in _NUMEROS:
            try:
                valor = _NUMEROS[destino](valor)
            except (ValueError, OverflowError):
                valor = None
        lead[destino] = valor
    if not lead["nota"]:            # sem avaliações o Google devolve 0
        lead["nota"] = None
    return lead


def salvar_busca(parametros: dict, linhas: list, situacao: str, mensagem: str, duracao_s: int) -> dict:
    """Grava a busca e os leads em uma transação. Empresa já conhecida é atualizada, sem apagar o que já tinha."""
    p = dict(parametros)
    tipo, uf, cidade, bairro = p.pop("tipo"), p.pop("uf"), p.pop("cidade"), p.pop("bairro", "")
    convertidos = [converter(l, cidade, uf) for l in linhas if str(l.get("title") or "").strip()]
    novos = 0
    with conexao() as con:
        busca_id = con.execute(
            "INSERT INTO buscas (tipo, uf, cidade, bairro, opcoes, situacao, mensagem, duracao_s) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (tipo, uf, cidade, bairro, json.dumps(p), situacao, mensagem, duracao_s)).lastrowid
        ligados = set()
        for lead in convertidos:
            atual = con.execute("SELECT id FROM leads WHERE chave = ?", (lead["chave"],)).fetchone()
            if atual:
                lead_id = atual["id"]
                mudou = {k: v for k, v in lead.items() if v not in ("", None) and k not in ("chave", "cidade", "uf")}
                con.execute(f"UPDATE leads SET {', '.join(f'{k} = ?' for k in mudou)}, "
                            "atualizado_em = datetime('now', 'localtime') WHERE id = ?", (*mudou.values(), lead_id))
            else:
                lead_id = con.execute(f"INSERT INTO leads ({', '.join(lead)}) VALUES ({', '.join('?' * len(lead))})",
                                      tuple(lead.values())).lastrowid
                novos += 1
            if lead_id not in ligados:
                ligados.add(lead_id)
                con.execute("INSERT INTO busca_leads (busca_id, lead_id, novo) VALUES (?, ?, ?)",
                            (busca_id, lead_id, int(not atual)))
        con.execute("UPDATE buscas SET encontrados = ?, novos = ? WHERE id = ?", (len(ligados), novos, busca_id))
    return {"id": busca_id, "encontrados": len(ligados), "novos": novos}


def listar(busca_id=None) -> list:
    if busca_id is None:
        sql, args = "SELECT * FROM leads ORDER BY nome COLLATE NOCASE", ()
    else:
        sql = ("SELECT l.* FROM leads l JOIN busca_leads b ON b.lead_id = l.id WHERE b.busca_id = ? "
               "ORDER BY l.nome COLLATE NOCASE")
        args = (busca_id,)
    return [dict(r) for r in conexao().execute(sql, args)]


def excluir(ids) -> set:
    """Exclui os leads que nunca entraram no funil de vendas e devolve os ids deles. Os outros ficam, com o histórico."""
    with conexao() as con:
        ids = set(ids) - {r[0] for r in con.execute("SELECT lead_id FROM oportunidades")}
        con.executemany("DELETE FROM leads WHERE id = ?", [(i,) for i in ids])
    return ids


def buscas() -> list:
    return [dict(r) for r in conexao().execute("SELECT * FROM buscas ORDER BY id DESC")]


def excluir_busca(busca_id):
    """Apaga só o registro do histórico; os leads encontrados continuam salvos."""
    with conexao() as con:
        con.execute("DELETE FROM buscas WHERE id = ?", (busca_id,))


def totais() -> dict:
    con = conexao()
    return {"leads": con.execute("SELECT COUNT(*) FROM leads").fetchone()[0],
            "buscas": con.execute("SELECT COUNT(*) FROM buscas").fetchone()[0]}


def resumo() -> dict:
    """Números do Dashboard."""
    con = conexao()
    r = dict(con.execute(
        "SELECT COUNT(*) AS leads, COALESCE(SUM(telefone <> ''), 0) AS telefone, COALESCE(SUM(email <> ''), 0) AS email, "
        "COALESCE(SUM(site = ''), 0) AS sem_site, "
        "COALESCE(SUM(criado_em >= datetime('now', 'localtime', '-7 days')), 0) AS semana FROM leads").fetchone())
    return r


def ranking(busca_id: int = None) -> dict:
    """As 10 cidades e as 10 categorias com mais leads, no total ou em uma busca."""
    filtro = "(? IS NULL OR id IN (SELECT lead_id FROM busca_leads WHERE busca_id = ?))"
    return {nome: [tuple(l) for l in conexao().execute(
        f"SELECT {campo} AS rotulo, COUNT(*) AS n FROM leads WHERE {campo} <> '' AND {filtro} "
        "GROUP BY rotulo ORDER BY n DESC, rotulo LIMIT 10", (busca_id, busca_id))]
        for nome, campo in (("cidades", "cidade || ' - ' || uf"), ("categorias", "categoria"))}
