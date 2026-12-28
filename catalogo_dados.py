"""Cadastro de produtos e de serviços (SQLite). Use somente na thread principal.

Valores em centavos; em branco (None) quer dizer que ainda não foi informado, e não zero. Quantidades em milésimos, porque há produto
medido em metros. Os serviços marcados para o funil são a lista de serviços do Funil de vendas.
"""
import re
import sqlite3

import funil_dados
import imagens
from database import conexao

VENDA, LOCACAO, AMBOS = "venda", "locacao", "ambos"
FINALIDADES = {VENDA: "Venda", LOCACAO: "Locação", AMBOS: "Venda e locação"}
UNIDADES = ("Unidade", "Metro", "m²", "Conjunto", "Kit", "Par", "Caixa", "Pacote", "Rolo", "Litro", "Kg")
PERIODOS = ("Diária", "Semana", "Quinzena", "Mês", "Evento")
COBRANCAS = ("Valor fechado", "Hora", "Diária", "Semana", "Mês", "Ano", "Evento", "m²", "Visita")


class ErroCatalogo(ValueError):
    pass


# ------------------------------------------------------------ valores e formatos
def moeda(centavos) -> str:
    """1.500,00. Em branco quando não informado."""
    return "" if centavos is None else f"{centavos / 100:,.2f}".translate(str.maketrans(",.", ".,"))


def reais(centavos) -> str:
    return "" if centavos is None else f"R$ {moeda(centavos)}"


def ler_quantidade(texto: str):
    """Quantidade em milésimos. Em branco: None."""
    limpo = "".join(texto.split())
    if not limpo:
        return None
    if not re.fullmatch(r"(\d{1,7}|\d{1,3}(\.\d{3}){1,2})(,\d{1,3})?", limpo):
        raise ErroCatalogo("Informe a quantidade em números, como 10 ou 12,5.")
    inteiro, _, resto = limpo.replace(".", "").partition(",")
    return int(inteiro) * 1000 + int(resto.ljust(3, "0"))


def quantidade(milesimos) -> str:
    if milesimos is None:
        return ""
    resto = f"{milesimos % 1000:03d}".rstrip("0")
    return f"{milesimos // 1000:,}".replace(",", ".") + (f",{resto}" if resto else "")


def margem(custo, preco):
    """(lucro em centavos, margem em % sobre o preço de venda), ou None se faltar um dos valores."""
    if custo is None or not preco:
        return None
    return preco - custo, 100 * (preco - custo) / preco


def mostrar_margem(custo, preco) -> str:
    m = margem(custo, preco)
    return "" if m is None else f"{m[1]:.1f}%".replace(".", ",")


def normalizar_ncm(texto: str) -> str:
    n = re.sub(r"[.\s]", "", texto)
    if n and not re.fullmatch(r"[0-9]{8}", n):
        raise ErroCatalogo("O NCM deve ter 8 dígitos.")
    return f"{n[:4]}.{n[4:6]}.{n[6:]}" if n else ""


def normalizar_barras(texto: str) -> str:
    """Código de barras (GTIN) de 8, 12, 13 ou 14 dígitos, com o verificador conferido."""
    n = re.sub(r"\s", "", texto)
    if not n:
        return ""
    if not re.fullmatch(r"[0-9]+", n) or len(n) not in (8, 12, 13, 14):
        raise ErroCatalogo("O código de barras deve ter 8, 12, 13 ou 14 dígitos.")
    soma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(n[:-1])))
    if (soma + int(n[-1])) % 10:
        raise ErroCatalogo("O dígito verificador do código de barras não confere.")
    return n


def normalizar_item_servico(texto: str) -> str:
    """Item da lista de serviços da LC 116, como 17.01, ou com o desdobramento nacional, como 17.01.01."""
    n = re.sub(r"[.\s]", "", texto)
    if n and not re.fullmatch(r"[0-9]{4}([0-9]{2})?", n):
        raise ErroCatalogo("O código do serviço deve ser como 17.01 ou 17.01.01.")
    return ".".join(n[i:i + 2] for i in range(0, len(n), 2))


# ------------------------------------------------------------ cadastro
class Cadastro:
    """O que produtos e serviços têm em comum. CAMPOS: todos os que a ficha grava."""

    TABELA = PREFIXO = NOME = ""
    TEXTOS, LONGOS, VALORES = ("codigo", "nome", "categoria"), ("descricao", "observacao"), ("custo", "preco")
    ROTULOS = {"custo": "Custo", "preco": "Preço"}

    @property
    def CAMPOS(self):
        return (*self.TEXTOS, *self.LONGOS, *self.VALORES)

    def _conferir(self, d: dict, dados: dict, tentar):
        """Regras de cada cadastro. tentar(campo, função, valor, rótulo) guarda o resultado em d ou anota o erro."""

    def validar(self, dados: dict) -> dict:
        """Dados prontos para gravar. Os valores chegam como texto. ErroCatalogo traz todos os problemas, um por linha."""
        d, erros = {c: " ".join(str(dados.get(c) or "").split()) for c in self.TEXTOS}, []
        d.update({c: str(dados.get(c) or "").strip() for c in self.LONGOS})

        def tentar(campo, funcao, valor, rotulo=""):
            try:
                d[campo] = funcao(str(valor or ""))
            except ValueError as exc:
                erros.append(f"{rotulo}: {exc}" if rotulo else str(exc))
        if not d["nome"]:
            erros.append(f"Informe o nome do {self.NOME}.")
        elif len(d["nome"]) > 80:
            erros.append("O nome pode ter até 80 caracteres.")
        d["codigo"] = d["codigo"].upper()
        for c in self.VALORES:
            tentar(c, funil_dados.ler_valor, dados.get(c), self.ROTULOS[c])
        self._conferir(d, dados, tentar)
        if erros:
            raise ErroCatalogo("\n".join(erros))
        return d

    def proximo_codigo(self) -> str:
        n = max((int(r[0][len(self.PREFIXO):]) for r in conexao().execute(f"SELECT codigo FROM {self.TABELA}")
                 if re.fullmatch(self.PREFIXO + r"[0-9]{1,9}", r[0])), default=0)
        return f"{self.PREFIXO}{n + 1:04d}"

    def _repetido(self, d: dict, item_id):
        for r in conexao().execute(f"SELECT id, codigo, nome FROM {self.TABELA} WHERE id IS NOT ?", (item_id,)):
            if r["codigo"] == d["codigo"]:
                raise ErroCatalogo(f"O código {d['codigo']} já é de {r['nome']}.")
            if r["nome"].casefold() == d["nome"].casefold():
                raise ErroCatalogo(f"Já existe um {self.NOME} com este nome ({r['codigo']}).")

    def salvar(self, dados: dict, item_id: int = None) -> int:
        """Cria ou, com item_id, atualiza. Código em branco recebe o próximo da sequência."""
        d = self.validar(dados)
        antes = self.obter(item_id) if item_id else None
        d["codigo"] = d["codigo"] or (antes["codigo"] if antes else self.proximo_codigo())
        self._repetido(d, item_id)
        try:
            with conexao() as con:
                if antes is None:
                    return con.execute(f"INSERT INTO {self.TABELA} ({', '.join(d)}) VALUES ({', '.join('?' * len(d))})", (*d.values(),)).lastrowid
                con.execute(f"UPDATE {self.TABELA} SET {', '.join(f'{c} = ?' for c in d)}, atualizado_em = datetime('now', 'localtime') "
                            "WHERE id = ?", (*d.values(), item_id))
                self._mudou(con, antes, d)
        except sqlite3.IntegrityError as exc:
            raise ErroCatalogo(f"Não foi possível salvar: {exc}") from None
        return item_id

    def _mudou(self, con, antes: dict, depois: dict):
        """Dentro da gravação, para ajustar o que depende do cadastro."""

    def mudar_situacao(self, item_id: int, ativo: bool):
        with conexao() as con:
            con.execute(f"UPDATE {self.TABELA} SET ativo = ?, atualizado_em = datetime('now', 'localtime') WHERE id = ?", (int(ativo), item_id))

    def excluir(self, item_id: int):
        with conexao() as con:
            con.execute(f"DELETE FROM {self.TABELA} WHERE id = ?", (item_id,))

    def copia(self, item: dict) -> dict:
        """Dados iniciais de um cadastro novo, igual a este, com outro código e outro nome."""
        nomes, base, n = {r["nome"].casefold() for r in self.listar()}, item["nome"][:68], 1
        nome = f"{base} (cópia)"
        while nome.casefold() in nomes:
            n += 1
            nome = f"{base} (cópia {n})"
        return {**item, "id": None, "codigo": "", "nome": nome}

    def _completar(self, r) -> dict:
        d = dict(r)
        d.update(situacao="Ativo" if d["ativo"] else "Inativo", margem=mostrar_margem(d["custo"], d["preco"]),
                 **{f"{c}_reais": reais(d[c]) for c in self.VALORES}, **{f"{c}_num": None if d[c] is None else d[c] / 100 for c in self.VALORES})
        return d

    def listar(self) -> list:
        return [self._completar(r) for r in conexao().execute(f"SELECT * FROM {self.TABELA} ORDER BY nome COLLATE NOCASE, id")]

    def obter(self, item_id: int) -> dict:
        r = conexao().execute(f"SELECT * FROM {self.TABELA} WHERE id = ?", (item_id,)).fetchone()
        if r is None:
            raise ErroCatalogo(f"Este {self.NOME} não está mais cadastrado.")
        return self._completar(r)

    def usados(self, campo: str) -> list:
        """Valores já usados em um campo de texto, para sugerir ao digitar."""
        if campo not in self.TEXTOS:
            raise ValueError(campo)
        return [r[0] for r in conexao().execute(
            f"SELECT DISTINCT {campo} FROM {self.TABELA} WHERE {campo} <> '' ORDER BY {campo} COLLATE NOCASE")]


class Produtos(Cadastro):
    TABELA, PREFIXO, NOME = "produtos", "P", "produto"
    TEXTOS = (*Cadastro.TEXTOS, "finalidade", "unidade", "marca", "modelo", "codigo_barras", "ncm", "fornecedor", "localizacao",
              "periodo_locacao")
    LONGOS = (*Cadastro.LONGOS, "foto")
    VALORES = (*Cadastro.VALORES, "preco_locacao")
    ROTULOS = {"custo": "Custo", "preco": "Preço de venda", "preco_locacao": "Preço de locação"}
    QUANTIDADES = ("estoque", "estoque_minimo")
    COLUNAS_EXPORTAR = (("codigo", "Código", 12), ("nome", "Produto", 40), ("categoria", "Categoria", 24), ("finalidade_nome", "Para", 18),
                        ("marca", "Marca", 18), ("modelo", "Modelo", 18), ("unidade", "Unidade", 12), ("codigo_barras", "Código de barras", 18),
                        ("ncm", "NCM", 14), ("custo_num", "Custo (R$)", 14), ("preco_num", "Preço de venda (R$)", 20), ("margem", "Margem", 10),
                        ("preco_locacao_num", "Preço de locação (R$)", 22), ("periodo_locacao", "Período da locação", 18),
                        ("estoque_num", "Estoque", 12), ("estoque_minimo_num", "Estoque mínimo", 16), ("localizacao", "Onde fica", 22),
                        ("fornecedor", "Fornecedor", 28), ("situacao", "Situação", 12), ("descricao", "Descrição", 50),
                        ("observacao", "Observação", 40))

    def _conferir(self, d, dados, tentar):
        d["finalidade"] = d["finalidade"] or VENDA
        if d["finalidade"] not in FINALIDADES:
            raise ErroCatalogo("Escolha venda, locação ou os dois.")
        d["unidade"] = d["unidade"] or UNIDADES[0]
        if d["finalidade"] == VENDA:                # o que não vale para a finalidade não fica guardado escondido
            d["preco_locacao"], d["periodo_locacao"] = None, ""
        else:
            d["periodo_locacao"] = d["periodo_locacao"] or PERIODOS[0]
        if d["finalidade"] == LOCACAO:
            d["preco"] = None
        tentar("ncm", normalizar_ncm, d["ncm"])
        tentar("codigo_barras", normalizar_barras, d["codigo_barras"])
        for c, rotulo in zip(self.QUANTIDADES, ("Estoque", "Estoque mínimo")):
            tentar(c, ler_quantidade, dados.get(c), rotulo)
        if d["foto"]:
            imagens.caminho(d["foto"])

    def _completar(self, r):
        d = super()._completar(r)
        locacao = d["preco_locacao_reais"] and f"{d['preco_locacao_reais']} / {d['periodo_locacao'].lower()}"
        d.update(finalidade_nome=FINALIDADES[d["finalidade"]], locacao_texto=locacao,
                 estoque_texto=quantidade(d["estoque"]), **{f"{c}_num": None if d[c] is None else d[c] / 1000 for c in self.QUANTIDADES},
                 estoque_baixo=None not in (d["estoque"], d["estoque_minimo"]) and d["estoque"] <= d["estoque_minimo"],
                 sem_preco=d["finalidade"] != LOCACAO and d["preco"] is None or d["finalidade"] != VENDA and d["preco_locacao"] is None)
        return d


class Servicos(Cadastro):
    TABELA, PREFIXO, NOME = "servicos", "S", "serviço"
    TEXTOS = (*Cadastro.TEXTOS, "cobranca", "prazo", "item_servico")
    LONGOS = ("descricao", "incluso", "observacao")
    ROTULOS = {"custo": "Custo", "preco": "Preço"}
    COLUNAS_EXPORTAR = (("codigo", "Código", 12), ("nome", "Serviço", 40), ("categoria", "Categoria", 24), ("cobranca", "Cobrança por", 16),
                        ("custo_num", "Custo (R$)", 14), ("preco_num", "Preço (R$)", 14), ("margem", "Margem", 10), ("prazo", "Prazo", 22),
                        ("item_servico", "Código LC 116", 16), ("funil_texto", "No funil", 10), ("situacao", "Situação", 12),
                        ("descricao", "Descrição", 50), ("incluso", "O que está incluso", 50), ("observacao", "Observação", 40))

    def _conferir(self, d, dados, tentar):
        d["cobranca"] = d["cobranca"] or COBRANCAS[0]
        d["no_funil"] = int(bool(dados.get("no_funil")))
        tentar("item_servico", normalizar_item_servico, d["item_servico"])

    def _mudou(self, con, antes, depois):
        """As negociações abertas acompanham o nome novo. As encerradas guardam o nome da época."""
        if antes["nome"] != depois["nome"]:
            con.execute("UPDATE oportunidades SET servico = ? WHERE servico = ? AND desfecho = ''", (depois["nome"], antes["nome"]))

    def _completar(self, r):
        d = super()._completar(r)
        d.update(funil_texto="Sim" if d["no_funil"] else "Não", sem_preco=d["preco"] is None)
        return d


PRODUTOS, SERVICOS = Produtos(), Servicos()
