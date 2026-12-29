"""Tela Campanhas: listas de empresas, campanhas, respostas e permissões. Campanhas e respostas ficam em disparos_tela.py."""
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import acesso
import campanhas_dados as C
import estilo as E
import leads
import permissoes as P
import ui_icons as UI
from componentes import CampoFiltro, ListaLeads, cabecalho, data_br, simplificar
from whatsapp_api import formatar_numero

TITULO = "Campanhas"
CORES = {P.AUTORIZOU: E.POSITIVO, P.NAO_QUER: E.NEGATIVO}


def qtd(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def frase_entram(separadas: dict) -> str:
    n = len(separadas["entram"])
    return qtd(n, "empresa com telefone", "empresas com telefone") if n else "Nenhuma empresa com telefone nesta seleção"


def frase_fora(separadas: dict) -> str:
    fora = [qtd(len(separadas[c]), um, varios) for c, um, varios in (
        ("sem_telefone", "sem telefone", "sem telefone"), ("bloqueados", "não quer receber", "não querem receber")) if separadas[c]]
    return "Ficam de fora: " + " e ".join(fora) if fora else " "


def frase_adicao(r: dict) -> str:
    """Resultado de campanhas_dados.adicionar em uma frase para a tela."""
    partes = [qtd(r["novas"], "empresa adicionada", "empresas adicionadas")]
    for campo, um, varios in (("ja_estavam", "já estava na lista", "já estavam na lista"),
                              ("sem_telefone", "sem telefone", "sem telefone"),
                              ("bloqueados", "não quer receber", "não querem receber")):
        if r[campo]:
            partes.append(qtd(r[campo], um, varios))
    return " · ".join(partes)


class EmpresasDaLista(ListaLeads):
    """A tabela de leads com a situação de cada empresa e as ações de permissão."""

    COLUNAS = (("nome", "Nome", 240, "w"), ("telefone", "Telefone", 170, "w"), ("situacao", "Situação", 135, "center"),
               ("categoria", "Categoria", 150, "w"), ("cidade", "Cidade", 120, "w"), ("nota", "Nota", 75, "center"),
               ("email", "E-mail", 200, "w"), ("site", "Site", 200, "w"), ("endereco", "Endereço", 300, "w"))
    OCULTAVEIS = ("endereco", "site", "email")
    EXCLUIR = "campanhas.usar"                  # aqui só retira da lista
    UNIDADE = "da lista"
    CARDS = (("total", "Empresas", "fornecedores", None), ("whatsapp", "Com WhatsApp", "telefone", lambda r: r["_whatsapp"]),
             ("autorizou", "Autorizaram", "enviadas", lambda r: r["_situacao"] == P.AUTORIZOU),
             ("nao_quer", "Não querem receber", "alertas", lambda r: r["_situacao"] == P.NAO_QUER))
    FILTROS = {"Todas": lambda r: True, "Novas": lambda r: r["_situacao"] == P.NOVO,
               "Contatadas": lambda r: r["_situacao"] == P.CONTATADO, "Autorizaram": lambda r: r["_situacao"] == P.AUTORIZOU,
               "Não querem receber": lambda r: r["_situacao"] == P.NAO_QUER, "Com WhatsApp": lambda r: r["_whatsapp"],
               "Sem WhatsApp": lambda r: r["_whatsapp"] is False}

    def __init__(self, pai, app, ao_mudar):
        self.ao_mudar, self.lista_id = ao_mudar, None
        super().__init__(pai, app, "lista", "Nenhuma empresa nesta lista.")
        self.bt_lista.pack_forget()
        self.bt_funil.pack_forget()             # continua no menu do botão direito
        for b in (self.bt_site, self.bt_maps, self.bt_fone, self.bt_excluir):
            b.pack_forget()
        acoes = self.bt_zap.master
        self.bt_autorizou = ttk.Button(acoes, text="Registrar autorização", command=self.autorizou)
        self.bt_nao_quer = ttk.Button(acoes, text="Não quer receber", command=self.nao_quer)
        for b in (self.bt_autorizou, self.bt_nao_quer):
            b.pack(side="left", padx=(0, 4))
        self.bt_csv.configure(style="TButton")          # aqui a ação principal é Nova lista
        UI.botao(self.bt_csv, "baixar", E.TEXTO)
        self.bt_excluir.configure(text="Retirar da lista")
        self.bt_excluir.pack(side="left", padx=(0, 4))
        self.tv.tag_configure(P.AUTORIZOU, foreground=E.POSITIVO)
        self.tv.tag_configure(P.NAO_QUER, foreground=E.NEGATIVO)
        self.atualizar()

    def abrir(self, lista):
        """lista: registro de campanhas_dados.listas(), ou None."""
        self.lista_id = lista["id"] if lista else None
        self.vazio = "Nenhuma empresa nesta lista. Use Importar busca." if lista else "Crie uma lista para começar."
        self.definir(C.empresas(lista["id"]) if lista else [], lista["nome"] if lista else "lista")

    def recarregar(self):
        selecao = self.marcados()
        self.definir(C.empresas(self.lista_id) if self.lista_id else [])
        self.marcar(selecao)

    def _marcar_whatsapp(self):
        super()._marcar_whatsapp()
        C.marcar_situacao(self.registros)

    def _marcas(self, r) -> tuple:
        return (r["_situacao"],) if r["_situacao"] in CORES else ()

    def _estado_acoes(self):
        super()._estado_acoes()
        if not hasattr(self, "bt_autorizou"):       # ainda montando a tela
            return
        sel = self.selecionados()
        self.bt_zap.configure(text="Primeiro contato" if len(sel) == 1 and sel[0]["_situacao"] in (P.NOVO, P.CONTATADO)
                              else "Enviar WhatsApp")
        for botao, ativo in ((self.bt_zap, len(sel) == 1 and sel[0]["_situacao"] not in ("", P.NAO_QUER)),
                             (self.bt_autorizou, any(r["_numero"] for r in sel)),
                             (self.bt_nao_quer, any(r["_situacao"] not in ("", P.NAO_QUER) for r in sel))):
            botao.state(["!disabled" if ativo else "disabled"])

    def _menu_contexto(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid:
            return
        if iid not in self.tv.selection():
            self.marcar([iid])
        self._estado_acoes()
        m = tk.Menu(self, tearoff=0)
        restritos = {self.bt_zap: "whatsapp.enviar", self.bt_funil: "funil.usar"}
        for botao, acao in ((self.bt_zap, self.enviar_whatsapp), (self.bt_autorizou, self.autorizou),
                            (self.bt_nao_quer, self.nao_quer), (self.bt_funil, self.adicionar_ao_funil), (None, None),
                            (self.bt_maps, self.abrir_maps), (self.bt_site, self.abrir_site),
                            (self.bt_fone, lambda: self.copiar("telefone")), (None, None),
                            (self.bt_excluir, self.excluir)):
            if botao is None:
                m.add_separator()
            elif botao not in restritos or acesso.pode(restritos[botao]):
                m.add_command(label=botao.cget("text"), command=acao, state="normal" if botao.instate(["!disabled"]) else "disabled")
        m.tk_popup(ev.x_root, ev.y_root)

    # ------------------------------------------------------------ ações
    def _abrir_mensagem(self, lead):
        from whatsapp import JanelaMensagem
        self.wait_window(JanelaMensagem(self, self.app, lead, convite=lead["_situacao"] != P.AUTORIZOU))
        if self.winfo_exists():
            self.recarregar()

    def autorizou(self):
        sel = [r for r in self.selecionados() if r["_numero"]]
        if not sel:
            return
        bloqueadas = sum(r["_situacao"] == P.NAO_QUER for r in sel)
        if bloqueadas and not E.confirmar(self, "Registrar autorização", qtd(bloqueadas, "empresa pediu", "empresas pediram")
                                          + " para não receber mensagens.\n\nContinue só se a própria empresa voltou a autorizar."):
            return
        janela = JanelaAutorizacao(self, sel)
        self.wait_window(janela)
        if janela.registrou:
            self.app.avisar("Autorização registrada para " + qtd(len(sel), "empresa", "empresas"))
            self._permissao_mudou()

    def nao_quer(self):
        sel = [r for r in self.selecionados() if r["_situacao"] not in ("", P.NAO_QUER)]
        if not sel:
            return
        alvo = f'"{sel[0]["nome"]}"' if len(sel) == 1 else f"{len(sel)} empresas"
        if E.confirmar(self, "Não quer receber", f"Marcar {alvo} como não quer receber?\n\nO programa deixa de enviar mensagens para "
                                                 "o número, mesmo que o lead seja excluído e encontrado de novo."):
            P.registrar([r["_numero"] for r in sel], P.NAO_QUER)
            self._permissao_mudou()

    def _permissao_mudou(self):
        self.recarregar()
        self.ao_mudar()

    def excluir(self):
        sel = self.selecionados()
        if sel and E.confirmar(self, "Retirar da lista", f"Retirar {qtd(len(sel), 'empresa', 'empresas')} desta lista?{self.aviso_fora()}\nOs leads continuam salvos em "
                                                         "Meus leads."):
            C.retirar(self.lista_id, [r["id"] for r in sel])
            self.recarregar()
            self.ao_mudar()


class TelaCampanhas(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.listas, self._atual = app, [], None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        cabecalho(self, TITULO, "Monte a lista, importe as buscas, crie a campanha e escolha quando ela é enviada.").grid(
            row=0, column=0, sticky="ew", pady=(0, 6))
        self.nb = ttk.Notebook(self)
        self.nb.grid(row=1, column=0, sticky="nsew")
        for titulo, montar in (("Listas", self._montar_listas), ("Campanhas", self._montar_campanhas),
                               ("Respostas", self._montar_respostas), ("Permissões", self._montar_permissoes)):
            f = ttk.Frame(self.nb, padding=(0, 9, 0, 0))
            self.nb.add(f, text=titulo)
            montar(f)

    def _montar_campanhas(self, f):
        from disparos_tela import AbaCampanhas          # usa as janelas deste módulo
        self.campanhas = AbaCampanhas(f, self.app)
        self.campanhas.pack(fill="both", expand=True)

    def _montar_respostas(self, f):
        from disparos_tela import AbaRespostas
        self.respostas = AbaRespostas(f, self.app, self._permissao_na_resposta)
        self.respostas.pack(fill="both", expand=True)

    def criar_com(self, c):
        """Abre a janela Nova campanha com o texto e a imagem de um material."""
        self.nb.select(self.campanhas.master)
        self.campanhas._janela(c)

    def _permissao_na_resposta(self):
        self.lista.recarregar()
        self._listar_permissoes()

    # ------------------------------------------------------------ aba Listas
    def _montar_listas(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        barra = ttk.Frame(f)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ttk.Label(barra, text="Lista:").pack(side="left", padx=(0, 6))
        self.cb = ttk.Combobox(barra, state="readonly", width=38)
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._abrir(self.listas[self.cb.current()]["id"]))
        UI.botao(ttk.Button(barra, text="Nova lista", style="Accent.TButton", command=self.nova), "novo", E.BRANCO).pack(side="left", padx=(6, 4))
        self.botoes = [ttk.Button(barra, text="Importar busca", command=self.adicionar),
                       ttk.Button(barra, text="Renomear", command=self.renomear),
                       ttk.Button(barra, text="Excluir lista", style="Perigo.TButton", command=self.excluir)]
        for b in self.botoes:
            b.pack(side="left", padx=(0, 4))
        self.lista = EmpresasDaLista(f, self.app, self._mudou)
        self.lista.grid(row=1, column=0, sticky="nsew")

    def ao_mostrar(self):
        self._abrir(self._atual)
        self._listar_permissoes()
        self.campanhas.atualizar()
        self.respostas.atualizar()

    def abrir_lista(self, lista_id):
        self._atual = lista_id
        self.nb.select(0)
        self.app.mostrar("campanhas")

    def _mudou(self):
        """Totais e permissões, sem reabrir a lista."""
        self._listar_nomes()
        self._listar_permissoes()

    def _listar_nomes(self):
        self.listas = C.listas()
        self.cb.configure(values=[f"{l['nome']} ({l['total']})" for l in self.listas])
        i = next((i for i, l in enumerate(self.listas) if l["id"] == self._atual), 0 if self.listas else None)
        self._atual = self.listas[i]["id"] if i is not None else None
        if i is None:
            self.cb.set("")
        else:
            self.cb.current(i)
        for b in self.botoes:
            b.state(["!disabled" if self.listas else "disabled"])
        return self.listas[i] if i is not None else None

    def _abrir(self, lista_id):
        self._atual = lista_id
        self.lista.abrir(self._listar_nomes())

    def _registro(self):
        return next(l for l in self.listas if l["id"] == self._atual)

    def nova(self):
        janela = JanelaEmpresas(self, self.app)
        self.wait_window(janela)
        if janela.lista_id:
            self._abrir(janela.lista_id)

    def adicionar(self):
        janela = JanelaEmpresas(self, self.app, self._registro())
        self.wait_window(janela)
        if janela.lista_id:
            self._abrir(janela.lista_id)

    def renomear(self):
        nome = E.pedir_texto("Renomear lista", "Nome da lista", self._registro()["nome"], self)
        if nome is None:
            return
        try:
            C.renomear(self._atual, nome)
        except ValueError as exc:
            return E.erro(self, str(exc), "Renomear lista")
        self._abrir(self._atual)

    def excluir(self):
        if E.confirmar(self, "Excluir lista", f"Excluir a lista \"{self._registro()['nome']}\"?\n\nOs leads e as permissões "
                                              "continuam salvos."):
            C.excluir(self._atual)
            self._abrir(None)

    # ------------------------------------------------------------ aba Permissões
    def _montar_permissoes(self, f):
        ttk.Label(f, text="Quem autorizou e quem não quer receber. O registro é do número e continua mesmo sem o lead.",
                  style="Suave.TLabel").pack(anchor="w", pady=(0, 6))
        barra = ttk.Frame(f)
        barra.pack(fill="x", pady=(0, 6))
        self.v_texto = tk.StringVar(self)
        CampoFiltro(barra, self.v_texto, "Filtrar por empresa ou número", 34).pack(side="left", padx=(0, 6))
        self.v_situacao = tk.StringVar(self, value="Todas")
        ttk.Combobox(barra, textvariable=self.v_situacao, state="readonly", width=18,
                     values=["Todas", P.NOMES[P.AUTORIZOU], P.NOMES[P.NAO_QUER]]).pack(side="left")
        for v in (self.v_texto, self.v_situacao):
            v.trace_add("write", lambda *_: self._listar_permissoes())
        self.bt_remover = ttk.Button(barra, text="Remover registro", style="Perigo.TButton", command=self.remover_permissao)
        self.bt_remover.pack(side="right")
        q, self.tv = E.tabela_com_rolagem(f, (
            ("empresa", "Empresa", 260, "w"), ("numero", "Número", 170, "center"), ("situacao", "Situação", 140, "center"),
            ("data", "Data", 100, "center"), ("origem", "Como autorizou", 180, "w"), ("observacao", "Observação", 320, "w")),
            selectmode="browse")
        q.pack(fill="both", expand=True)
        for chave, cor in CORES.items():
            self.tv.tag_configure(chave, foreground=cor)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.bt_remover.state(["!disabled" if self.tv.selection() else "disabled"]))

    def _listar_permissoes(self):
        self.permissoes = {r["numero"]: r for r in P.listar()}
        termos, situacao = simplificar(self.v_texto.get()).split(), self.v_situacao.get()
        self.tv.delete(*self.tv.get_children())
        n = 0
        for numero, r in self.permissoes.items():
            texto = simplificar(f"{r['empresa']} {numero} {formatar_numero(numero)} {r['origem']} {r['observacao']}")
            if situacao in ("Todas", P.NOMES[r["situacao"]]) and all(t in texto for t in termos):
                self.tv.insert("", "end", iid=numero, tags=("impar" if n % 2 else "par", r["situacao"]), values=(
                    r["empresa"], formatar_numero(numero), P.NOMES[r["situacao"]], data_br(r["data"])[:10], r["origem"],
                    r["observacao"]))
                n += 1
        self.bt_remover.state(["disabled"])

    def remover_permissao(self):
        sel = self.tv.selection()
        if not sel:
            return
        r = self.permissoes[sel[0]]
        aviso = ("Este número pediu para não receber. Remova só se foi marcado por engano: ele volta a aceitar mensagens."
                 if r["situacao"] == P.NAO_QUER else "O número deixa de constar como autorizado.")
        if E.confirmar(self, "Remover registro", f"{r['empresa'] or formatar_numero(r['numero'])}\n\n{aviso}\n\nContinuar?"):
            P.registrar([r["numero"]], P.REMOVIDA)
            self.ao_mostrar()


# ------------------------------------------------------------ janelas
class Janela(tk.Toplevel):
    """Base das janelas desta tela: formulário, mensagem e botões."""

    def __init__(self, pai, titulo, acao):
        super().__init__(pai, bg=E.FUNDO)
        self.title(titulo)
        self.transient(pai.winfo_toplevel())
        self.resizable(False, False)
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        self.corpo = ttk.Frame(f)
        self.corpo.pack(fill="both", expand=True)
        self.corpo.columnconfigure(1, weight=1)
        pe = ttk.Frame(f)
        pe.pack(side="bottom", fill="x", pady=(14, 0), before=self.corpo)      # em tela baixa, os botões não somem
        self.bt = ttk.Button(pe, text=acao, style="Accent.TButton", command=self.confirmar)
        self.bt.pack(side="right")
        ttk.Button(pe, text="Cancelar", command=self.destroy).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.bt.invoke())

    def campo(self, linha, rotulo, widget):
        ttk.Label(self.corpo, text=rotulo).grid(row=linha, column=0, sticky="w", padx=(0, 12), pady=4)
        widget.grid(row=linha, column=1, sticky="ew", pady=4)
        return widget

    def abrir(self, foco):
        E.centralizar(self, self.master.winfo_toplevel())
        self.grab_set()
        foco.focus_set()


class JanelaEmpresas(Janela):
    """Cria uma lista, ou completa uma existente, a partir de uma busca e de filtros. lista_id fica None se nada foi feito."""

    VAZIA, TODOS = "Nenhuma por enquanto (lista vazia)", "Todos os leads"
    SITES = {"Tanto faz": "", "Com site": "com", "Sem site": "sem"}
    NOTAS = {"Qualquer nota": None, "3,0 ou mais": 3.0, "4,0 ou mais": 4.0, "4,5 ou mais": 4.5}

    def __init__(self, pai, app, lista=None):
        super().__init__(pai, "Importar busca" if lista else "Nova lista", "Importar" if lista else "Criar lista")
        self.app, self.lista, self.lista_id, self.registros = app, lista, None, []
        if lista:
            ttk.Label(self.corpo, text=lista["nome"], style="Titulo.TLabel", wraplength=460).grid(
                row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        else:
            self.en_nome = self.campo(0, "Nome da lista", ttk.Entry(self.corpo, width=48))
        self.origens = {} if lista else {self.VAZIA: None}
        for b in leads.buscas():
            if b["encontrados"]:
                local = ", ".join(t for t in (b["bairro"], b["cidade"]) if t)
                self.origens[f"{b['tipo']} em {local} - {b['uf']} · {data_br(b['criada_em'])} · nº {b['id']}"] = b["id"]
        self.origens[self.TODOS] = None
        self.cb = {}
        for n, (chave, rotulo, valores) in enumerate((("origem", "Busca", list(self.origens)), ("cidade", "Cidade", []),
                                                      ("categoria", "Categoria", []), ("nota", "Nota", list(self.NOTAS)),
                                                      ("site", "Site", list(self.SITES))), start=1):
            cb = self.cb[chave] = self.campo(n, rotulo, ttk.Combobox(self.corpo, values=valores, state="readonly", width=60))
            cb.bind("<<ComboboxSelected>>", lambda e, c=chave: self._carregar() if c == "origem" else self._contar())
        for chave, valor in (("origem", next(iter(self.origens))), ("nota", "Qualquer nota"), ("site", "Tanto faz")):
            self.cb[chave].set(valor)
        self.lb = ttk.Label(self.corpo, font=E.F_NEGRITO, wraplength=520)
        self.lb.grid(row=6, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.lb_fora = ttk.Label(self.corpo, style="Suave.TLabel", text=" ", wraplength=520)
        self.lb_fora.grid(row=7, column=0, columnspan=2, sticky="w")
        self._carregar()
        self.abrir(self.cb["origem"] if lista else self.en_nome)

    def _carregar(self):
        origem = self.cb["origem"].get()
        self.registros = [] if origem == self.VAZIA else leads.listar(self.origens[origem])
        for chave, todas, valores in (("cidade", "Todas as cidades", {f"{r['cidade']} - {r['uf']}" for r in self.registros}),
                                      ("categoria", "Todas as categorias", {r["categoria"] for r in self.registros} - {""})):
            self.cb[chave].configure(values=[todas, *sorted(valores, key=str.casefold)])
            self.cb[chave].current(0)
        self._contar()

    def _escolhidas(self) -> dict:
        cidade, categoria = (self.cb[c].get() if self.cb[c].current() > 0 else "" for c in ("cidade", "categoria"))
        return C.separar(C.filtrar(self.registros, cidade, categoria, self.NOTAS[self.cb["nota"].get()],
                                   self.SITES[self.cb["site"].get()]))

    def _contar(self):
        s, vazia = self._escolhidas(), self.cb["origem"].get() == self.VAZIA
        self.lb.configure(text="A lista começa vazia. Importe as buscas depois." if vazia else frase_entram(s))
        self.lb_fora.configure(text=frase_fora(s))
        self.bt.state(["!disabled" if s["entram"] or vazia else "disabled"])

    def confirmar(self):
        try:
            lista_id = self.lista["id"] if self.lista else C.criar(self.en_nome.get())
        except ValueError as exc:
            return E.erro(self, str(exc), self.title())
        entram = [r["id"] for r in self._escolhidas()["entram"]]
        self.app.avisar(frase_adicao(C.adicionar(lista_id, entram)) if entram else "Lista criada")
        self.lista_id = lista_id
        self.destroy()


class JanelaEscolherLista(Janela):
    """Leva empresas para uma lista existente ou nova. Digitar um nome novo cria a lista. sugestao: nome proposto."""

    def __init__(self, pai, app, registros, sugestao=""):
        super().__init__(pai, "Importar para lista de campanha", "Importar")
        self.app, self.listas = app, {l["nome"]: l["id"] for l in C.listas()}
        s = C.separar(registros)
        self.ids = [r["id"] for r in s["entram"]]
        ttk.Label(self.corpo, text=frase_entram(s), style="Titulo.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(self.corpo, text=frase_fora(s), style="Suave.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.cb = self.campo(2, "Lista", ttk.Combobox(self.corpo, values=list(self.listas), width=48))
        self.cb.set((sugestao[:1].upper() + sugestao[1:80]) or next(iter(self.listas), ""))
        ttk.Label(self.corpo, text="Use este nome, digite outro ou escolha uma lista que já existe.", style="Suave.TLabel").grid(
            row=3, column=0, columnspan=2, sticky="w")
        self.bt.state(["!disabled" if self.ids else "disabled"])
        self.abrir(self.cb)

    def confirmar(self):
        nome = " ".join(self.cb.get().split())
        lista_id = next((i for n, i in self.listas.items() if n.casefold() == nome.casefold()), None)
        try:
            lista_id = lista_id or C.criar(nome)
        except ValueError as exc:
            return E.erro(self, str(exc), self.title())
        frase = frase_adicao(C.adicionar(lista_id, self.ids))
        app = self.app
        app.avisar(frase)
        self.destroy()
        if E.messagebox.askyesno("Importar para lista de campanha", f"{frase}.\n\nAbrir a lista \"{nome}\" agora?", parent=app):
            app.tela("campanhas").abrir_lista(lista_id)


class JanelaAutorizacao(Janela):
    def __init__(self, pai, registros):
        super().__init__(pai, "Registrar autorização", "Registrar")
        self.numeros, self.registrou = [r["_numero"] for r in registros], False
        ttk.Label(self.corpo, text=registros[0]["nome"] if len(registros) == 1 else f"{len(registros)} empresas",
                  style="Titulo.TLabel", wraplength=440).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.cb = self.campo(1, "Como autorizou", ttk.Combobox(self.corpo, values=P.ORIGENS, state="readonly", width=34))
        self.en_data = self.campo(2, "Data", ttk.Entry(self.corpo))
        self.en_data.insert(0, f"{datetime.now():%d/%m/%Y}")
        self.en_obs = self.campo(3, "Observação", ttk.Entry(self.corpo))
        ttk.Label(self.corpo, text="Anote com quem falou. Isso comprova a autorização se alguém reclamar.",
                  style="Suave.TLabel").grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.abrir(self.cb)

    def confirmar(self):
        try:
            data = datetime.strptime(self.en_data.get().strip(), "%d/%m/%Y").date().isoformat()
        except ValueError:
            return E.erro(self, "Informe a data no formato dia/mês/ano.", self.title())
        try:
            P.registrar(self.numeros, P.AUTORIZOU, self.cb.get(), data, self.en_obs.get())
        except ValueError as exc:
            return E.erro(self, str(exc), self.title())
        self.registrou = True
        self.destroy()
