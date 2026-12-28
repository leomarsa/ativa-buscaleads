"""Tela Marketing: materiais promocionais para as campanhas e saudações para o primeiro contato."""
import shutil
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont

import arte
import disparos
import estilo as E
import imagens
import marketing_dados as M
import ui_icons as UI
from campanhas import qtd
from componentes import cabecalho, simplificar
from disparos_tela import Previa
from funil import encurtar

TITULO = "Marketing"
EXEMPLO = {"nome": "Farmácia Exemplo", "cidade": "Cuiabá", "categoria": "Farmácia"}
TODOS = "Todos os serviços"


class PreviaArte(Previa):
    """A prévia da campanha, com a imagem maior. Aceita também uma arte ainda não gravada."""

    PARTE = 0.38                    # da altura do balão para a imagem; o resto fica para o texto

    def __init__(self, pai):
        super().__init__(pai)
        self._mostrado, self._altura = None, 0
        self.tx.tag_configure("imagem", spacing3=6)
        self.tx.bind("<Configure>", self._mudou_altura)

    def _mudou_altura(self, ev):
        if abs(ev.height - self._altura) > 8:
            self._altura, self._nome_img = ev.height, ""
            if self._mostrado:
                super().mostrar(*self._mostrado)

    def mostrar(self, empresa, texto, imagem):
        self._mostrado = empresa, texto, imagem
        super().mostrar(empresa, texto, imagem)

    def _carregar(self, imagem):
        from PIL import Image, ImageTk
        try:
            img = Image.open(imagens.caminho(imagem)) if isinstance(imagem, str) else imagem.copy()
            with img:
                img.thumbnail((self._px, max(120, min(self._px, round(self._altura * self.PARTE)))))
                return ImageTk.PhotoImage(img, master=self)
        except OSError:
            return None


class Galeria(ttk.Frame):
    """Miniaturas dos materiais. Escolhe o tamanho em que todas cabem; a barra só aparece quando nem no menor cabem."""

    MAIOR, MENOR, VAO = 230, 100, 12

    def __init__(self, pai, ao_escolher, ao_abrir, ao_menu):
        super().__init__(pai)
        self.ao_escolher, self.itens, self.atual = ao_escolher, [], None
        self._fontes_img, self._agendado = {}, None
        self.escala = max(1.0, self.winfo_fpixels("1i") / 96)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.cv = tk.Canvas(self, bg=E.FUNDO, highlightthickness=0, bd=0, width=200, height=120, takefocus=1)
        self.cv.grid(row=0, column=0, sticky="nsew")
        self.barra = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.barra.set)
        self.cv.bind("<Configure>", self._agendar)
        self.cv.bind("<Button-1>", lambda e: self._clicou(e, self.escolher))
        self.cv.bind("<Double-1>", lambda e: self._clicou(e, lambda mid: ao_abrir()))
        self.cv.bind("<Button-3>", lambda e: self._clicou(e, lambda mid: (self.escolher(mid), ao_menu(e))))
        self.cv.bind("<Return>", lambda e: ao_abrir())
        for tecla, passo in (("<Left>", -1), ("<Right>", 1)):
            self.cv.bind(tecla, lambda e, p=passo: self._andar(p))
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta / 120), "units") if self.barra.winfo_ismapped() else None)

    def definir(self, itens, atual):
        self.itens = itens
        ids = [m["id"] for m in itens]
        self.atual = atual if atual in ids else next(iter(ids), None)
        self.desenhar()
        self.ao_escolher()

    def escolher(self, mid):
        self.cv.focus_set()
        if mid != self.atual:
            self.atual = mid
            self.desenhar()
            self.ao_escolher()

    def _andar(self, passo):
        ids = [m["id"] for m in self.itens]
        if ids:
            self.escolher(ids[max(0, min(len(ids) - 1, ids.index(self.atual) + passo))])

    def _agendar(self, _):
        if self._agendado is None:
            self._agendado = E.agendar(self, 60, self.desenhar)

    def _clicou(self, ev, acao):
        x, y = self.cv.canvasx(ev.x), self.cv.canvasy(ev.y)
        for x1, y1, x2, y2, mid in self._areas:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return acao(mid)

    def _tamanho(self, largura, altura, legenda):
        """(colunas, lado da miniatura): o maior em que tudo cabe na altura, ou o menor, com barra."""
        vao, melhor = self.VAO, None
        for colunas in range(1, 13):
            lado = int((largura - 2 - vao * (colunas - 1)) / colunas) - 2 * vao
            if lado < self.MENOR * self.escala and melhor:
                break
            melhor = colunas, max(60, min(lado, int(self.MAIOR * self.escala)))
            linhas = -(-len(self.itens) // colunas)
            if linhas * (melhor[1] + legenda + 3 * vao) - vao + 2 <= altura:
                break
        return melhor

    def desenhar(self):
        self._agendado = None
        cv, L, A = self.cv, self.cv.winfo_width(), self.cv.winfo_height()
        cv.delete("all")
        self._areas, self._imagens = [], []
        if L < 60:
            return
        normal = tkfont.Font(cv, ttk.Style(cv).lookup(".", "font"))
        negrito, pequena = normal.copy(), normal.copy()
        negrito.configure(weight="bold")
        pequena.configure(size=max(8, abs(normal.cget("size")) - 1))
        self._fontes = normal, negrito, pequena         # o Tk apaga a fonte sem referência
        a1, a2, vao = negrito.metrics("linespace"), pequena.metrics("linespace"), self.VAO
        if not self.itens:
            cv.create_text(L / 2, A / 2, text="Nenhum material aqui. Use Novo material.", font=normal, fill=E.TEXTO_SUAVE)
        colunas, lado = self._tamanho(L, A, a1 + a2)
        largo, alto, fim = lado + 2 * vao, lado + a1 + a2 + 2 * vao, 0
        for n, m in enumerate(self.itens):
            x, y = 1 + n % colunas * (largo + vao), 1 + n // colunas * (alto + vao)
            sel = m["id"] == self.atual
            cv.create_rectangle(x, y, x + largo, y + alto, fill=E.BRANCO, outline=E.TERRACOTA if sel else E.BORDA, width=2 if sel else 1)
            img = self._miniatura(m["imagem"], lado)
            if img:
                cv.create_image(x + largo / 2, y + vao + lado / 2, image=img)
            else:
                cv.create_text(x + largo / 2, y + vao + lado / 2, text="Só texto", font=normal, fill=E.TEXTO_SUAVE)
            cv.create_text(x + vao, y + vao + lado + 5, text=encurtar(m["nome"], negrito, lado), font=negrito, fill=E.TEXTO, anchor="nw")
            cv.create_text(x + vao, y + vao + lado + 5 + a1, text=encurtar(m["servico"], pequena, lado), font=pequena, fill=E.TEXTO_SUAVE, anchor="nw")
            self._areas.append((x, y, x + largo, y + alto, m["id"]))
            fim = y + alto + 1
        cv.configure(scrollregion=(0, 0, L, max(fim, A)), yscrollincrement=40)
        if fim > A:
            self.barra.grid(row=0, column=1, sticky="ns")
        else:
            self.barra.grid_remove()
            cv.yview_moveto(0)

    def _miniatura(self, nome, lado):
        from PIL import Image, ImageTk
        if not nome:
            return None
        if nome not in self._fontes_img:
            try:
                with Image.open(imagens.caminho(nome)) as img:
                    img.thumbnail((540, 540))
                    self._fontes_img[nome] = img.copy()
            except OSError:
                return None
        img = self._fontes_img[nome].copy()
        img.thumbnail((lado, lado), Image.Resampling.LANCZOS)
        self._imagens.append(ImageTk.PhotoImage(img, master=self))
        return self._imagens[-1]


class Aba(ttk.Frame):
    """Filtro e botões em cima, itens à esquerda e a prévia do celular à direita."""

    USO, NOVO = "", ""

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.itens = app, {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        barra = ttk.Frame(self)
        barra.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        UI.botao(ttk.Button(barra, text=self.NOVO, style="Accent.TButton", command=self.novo), "novo", E.BRANCO).pack(
            side="left", padx=(0, 4))
        self.acoes = self._acoes()
        self.botoes = []
        for texto, acao in self.acoes:
            b = ttk.Button(barra, text=texto, command=acao, style="Perigo.TButton" if texto == "Excluir" else "TButton")
            b.pack(side="left", padx=(0, 4))
            self.botoes.append(b)
        self.v_servico = tk.StringVar(self, value=TODOS)
        self.cb = ttk.Combobox(barra, textvariable=self.v_servico, state="readonly", width=24)
        self.cb.pack(side="right")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.atualizar())
        self.lista = self._lista()
        self.lista.grid(row=1, column=0, sticky="nsew")
        self.previa = PreviaArte(self)
        self.previa.grid(row=1, column=1, sticky="ns", padx=(10, 0))
        self.lb = ttk.Label(self, text=self._ajuda(), style="Suave.TLabel")
        self.lb.grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))

    def atualizar(self, mid=None):
        todos = M.listar(self.USO)
        nomes = sorted({m["servico"] for m in todos} - {""}, key=simplificar)
        self.cb.configure(values=[TODOS, *nomes])
        novo = next((m for m in todos if m["id"] == mid), None)
        if self.v_servico.get() not in nomes or novo and novo["servico"] != self.v_servico.get():
            self.v_servico.set(TODOS)
        filtro = self.v_servico.get()
        self.itens = {m["id"]: m for m in todos if filtro in (TODOS, m["servico"])}
        self._mostrar(mid or self._id())

    def _escolheu(self):
        m = self.atual()
        for (texto, _), b in zip(self.acoes, self.botoes):
            b.state(["!disabled" if m and (texto != "Salvar imagem" or m["imagem"]) else "disabled"])
        self._previa(m)

    def atual(self):
        return self.itens.get(self._id())

    def _menu(self, ev):
        menu = tk.Menu(self, tearoff=0)
        for (texto, acao), b in zip(self.acoes, self.botoes):
            menu.add_command(label=texto, command=acao, state="normal" if b.instate(["!disabled"]) else "disabled")
        menu.tk_popup(ev.x_root, ev.y_root)

    def novo(self):
        self._editar(dict(M.VAZIO))

    def editar(self):
        if self.atual():
            self._editar(self.atual())

    def _editar(self, m):
        janela = self.JANELA(self, m)
        self.wait_window(janela)
        if janela.salvo and self.winfo_exists():
            self.atualizar(janela.salvo)

    def duplicar(self):
        self.atualizar(M.duplicar(self._id()))

    def excluir(self):
        m = self.atual()
        if E.confirmar(self, "Excluir", f'Excluir "{m["nome"]}"?\n\n{self.AVISO_EXCLUIR}'):
            M.excluir(m["id"])
            self.atualizar()


class AbaMateriais(Aba):
    USO, NOVO = M.MATERIAL, "Novo material"
    AVISO_EXCLUIR = "As campanhas que já usam este material continuam iguais."

    def _acoes(self):
        return (("Criar campanha", self.criar_campanha), ("Editar", self.editar), ("Duplicar", self.duplicar),
                ("Salvar imagem", self.salvar_imagem), ("Excluir", self.excluir))

    @staticmethod
    def _ajuda():
        return "Material com imagem vai só para empresas que autorizaram. Ele também aparece ao criar uma campanha."

    def _lista(self):
        self.galeria = Galeria(self, self._escolheu, self.editar, self._menu)
        return self.galeria

    def _id(self):
        return self.galeria.atual

    def _mostrar(self, mid):
        self.galeria.definir(list(self.itens.values()), mid)

    def _previa(self, m):
        self.previa.mostrar(EXEMPLO["nome"], disparos.montar(m["texto"], EXEMPLO) if m else "", m["imagem"] if m else "")

    def criar_campanha(self):
        self.app.mostrar("campanhas")
        self.app.tela("campanhas").criar_com(M.nova_campanha(self.atual()))

    def salvar_imagem(self):
        m = self.atual()
        nome = "".join("-" if c in '\\/:*?"<>|' else c for c in m["nome"])
        destino = filedialog.asksaveasfilename(parent=self, title="Salvar imagem", defaultextension=".jpg", initialfile=nome + ".jpg",
                                               filetypes=[("Imagem JPG", "*.jpg")])
        if destino:
            try:
                shutil.copyfile(imagens.caminho(m["imagem"]), destino)
            except OSError as exc:
                return E.erro(self, f"Não foi possível salvar a imagem.\n\n{exc}", "Salvar imagem")
            self.app.avisar("Imagem salva")


class AbaSaudacoes(Aba):
    USO, NOVO = M.SAUDACAO, "Nova saudação"
    AVISO_EXCLUIR = "As mensagens já enviadas continuam no histórico."

    def _acoes(self):
        return (("Editar", self.editar), ("Duplicar", self.duplicar), ("Copiar texto", self.copiar), ("Excluir", self.excluir))

    @staticmethod
    def _ajuda():
        return "Para usar, abra uma empresa em Primeiro contato ou Enviar WhatsApp e escolha a saudação. O envio é um por vez."

    def _lista(self):
        q, self.tv = E.tabela_com_rolagem(self, (("nome", "Saudação", 230, "w"), ("servico", "Serviço", 150, "w"),
                                                 ("texto", "Texto", 420, "w")), selectmode="browse")
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._escolheu())
        self.tv.bind("<Double-1>", lambda e: self.editar() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<Button-3>", self._menu_linha)
        return q

    def _menu_linha(self, ev):
        iid = self.tv.identify_row(ev.y)
        if iid:
            self.tv.selection_set(iid)
            self._escolheu()
            self._menu(ev)

    def _id(self):
        return next((int(i) for i in self.tv.selection()), None)

    def _mostrar(self, mid):
        self.tv.delete(*self.tv.get_children())
        for n, m in enumerate(self.itens.values()):
            meio = m["texto"].split("\n\n")
            self.tv.insert("", "end", iid=str(m["id"]), tags=("impar" if n % 2 else "par",), values=(
                m["nome"], m["servico"], " ".join((meio[1] if len(meio) > 2 else m["texto"]).split())))
        mid = mid if mid in self.itens else next(iter(self.itens), None)
        if mid:
            self.tv.selection_set(str(mid))
            self.tv.see(str(mid))
        self._escolheu()

    def _previa(self, m):
        self.previa.mostrar(EXEMPLO["nome"], exemplo_saudacao(m["texto"]) if m else "", "")

    def copiar(self):
        self.clipboard_clear()
        self.clipboard_append(self.atual()["texto"])
        self.app.avisar("Texto copiado")


def exemplo_saudacao(texto: str) -> str:
    """Texto com a empresa de exemplo; com algum problema, o texto como foi escrito."""
    try:
        return M.montar_saudacao(texto, EXEMPLO)
    except ValueError:
        return texto


class TelaMarketing(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        cabecalho(self, TITULO, "Artes e textos prontos para as campanhas, e saudações para o primeiro contato.").grid(
            row=0, column=0, sticky="ew", pady=(0, 6))
        self.nb = ttk.Notebook(self)
        self.nb.grid(row=1, column=0, sticky="nsew")
        M.preparar()
        self.materiais, self.saudacoes = AbaMateriais(self.nb, app), AbaSaudacoes(self.nb, app)
        for titulo, aba in (("Materiais", self.materiais), ("Saudações", self.saudacoes)):
            aba.configure(padding=(0, 9, 0, 0))
            self.nb.add(aba, text=titulo)

    def ao_mostrar(self):
        M.preparar()
        self.materiais.atualizar()
        self.saudacoes.atualizar()


# ------------------------------------------------------------ janelas
class Editor(tk.Toplevel):
    """Formulário à esquerda e prévia à direita. salvo: id do item gravado, ou None."""

    CAMPOS_TEXTO = ()

    def __init__(self, pai, titulo, m, altura):
        super().__init__(pai, bg=E.FUNDO)
        self.m, self.salvo, self._agendado = m, None, None
        self.title(titulo)
        self.transient(pai.winfo_toplevel())
        self.resizable(False, False)
        f = ttk.Frame(self, padding=(14, 12))
        f.pack(fill="both", expand=True)
        pe = ttk.Frame(f)
        pe.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Button(pe, text="Salvar", style="Accent.TButton", command=self.salvar).pack(side="right")
        ttk.Button(pe, text="Cancelar", command=self.fechar).pack(side="right", padx=6)
        self.lb_pe = ttk.Label(pe, style="Suave.TLabel")
        self.lb_pe.pack(side="left")
        self.previa = PreviaArte(f)
        self.previa.pack(side="right", fill="y", padx=(12, 0))
        self.q = ttk.Frame(f)
        self.q.pack(side="left", fill="both", expand=True)
        self.q.columnconfigure(1, weight=1)
        self.en_nome = self.linha(0, "Nome", ttk.Entry(self.q, width=54))
        self.en_nome.insert(0, m["nome"])
        self.cb_servico = self.linha(1, "Serviço", ttk.Combobox(self.q, values=M.servicos(), width=52))
        self.cb_servico.set(m["servico"])
        self.montar()
        t = self.linha(20, "Mensagem", ttk.Frame(self.q))
        campos = ttk.Frame(t)
        campos.pack(fill="x", pady=(0, 4))
        for n, (rotulo, acao) in enumerate([*((f"+ {r}", lambda c=c: self.inserir("{" + c + "}")) for r, c in self.CAMPOS_TEXTO),
                                            ("Negrito", lambda: self.envolver("*"))]):
            ttk.Button(campos, text=rotulo, style="Mini.TButton", command=acao).grid(row=0, column=n, padx=(0, 4))
        self.tx = E.area_texto(t, width=54, height=altura, undo=True)
        self.tx.pack(fill="x")
        self.tx.insert("1.0", m["texto"])
        self.tx.edit_reset()
        self.tx.edit_modified(False)
        self.tx.bind("<<Modified>>", self._digitou)
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind("<Escape>", lambda e: self.fechar())
        self._inicial = self.digitado()
        self.mostrar()
        E.centralizar(self, pai.winfo_toplevel())
        self.grab_set()
        self.en_nome.focus_set()

    def linha(self, n, rotulo, widget):
        ttk.Label(self.q, text=rotulo).grid(row=n, column=0, sticky="nw", padx=(0, 12), pady=6)
        widget.grid(row=n, column=1, sticky="ew", pady=4)
        return widget

    def digitado(self) -> dict:
        return {**self.m, "nome": self.en_nome.get().strip(), "servico": self.cb_servico.get().strip(),
                "texto": self.tx.get("1.0", "end").strip()}

    def inserir(self, texto):
        self.tx.insert("insert", texto)
        self.tx.focus_set()

    def envolver(self, marca):
        if self.tx.tag_ranges("sel"):
            inicio, fim = self.tx.index("sel.first"), self.tx.index("sel.last")
            self.tx.insert(fim, marca)
            self.tx.insert(inicio, marca)
        else:
            self.tx.insert("insert", marca * 2)
            self.tx.mark_set("insert", "insert-1c")
        self.tx.focus_set()

    def _digitou(self, _):
        if self.tx.edit_modified():
            self.tx.edit_modified(False)
            self.mudou()

    def mudou(self, *_):
        """Atualiza a prévia quando a pessoa para de digitar."""
        if self._agendado is None:
            self._agendado = E.agendar(self, 250, self.mostrar)

    def fechar(self):
        if self.digitado() == self._inicial or E.confirmar(self, self.title(), "Fechar sem salvar as mudanças?"):
            self.destroy()

    def gravar(self, funcao, m):
        try:
            self.salvo = funcao(m)
        except ValueError as exc:
            return E.erro(self, str(exc), self.title())
        self.destroy()


class JanelaMaterial(Editor):
    CAMPOS_TEXTO = (("nome", "nome"), ("cidade", "cidade"), ("categoria", "categoria"))
    ARTE, IMAGEM = "arte", "imagem"

    def __init__(self, pai, m):
        self.foto, self.imagem = m["foto"], "" if m["chamada"] else m["imagem"]
        super().__init__(pai, "Editar material" if m["id"] else "Novo material", m, 7)

    def montar(self):
        m = self.m
        tipo = self.linha(2, "Imagem", ttk.Frame(self.q))
        self.v_tipo = tk.StringVar(self, value=self.ARTE if m["chamada"] or not m["id"] else self.IMAGEM)
        for texto, valor in (("Criar arte com a marca", self.ARTE), ("Usar uma imagem pronta", self.IMAGEM)):
            ttk.Radiobutton(tipo, text=texto, value=valor, variable=self.v_tipo, command=self._trocou_tipo).pack(side="left", padx=(0, 14))
        self.v = {k: tk.StringVar(self, value=m[k]) for k in ("chamada", "apoio")}
        self.campos_arte = [self.linha(3, "Chamada", ttk.Entry(self.q, textvariable=self.v["chamada"])),
                            self.linha(4, "Texto de apoio", ttk.Entry(self.q, textvariable=self.v["apoio"]))]
        f = self.linha(5, "Figura e cor", ttk.Frame(self.q))
        self.cb_figura = ttk.Combobox(f, values=list(arte.FIGURAS), state="readonly", width=20)
        self.cb_cor = ttk.Combobox(f, values=list(arte.CORES), state="readonly", width=12)
        self.cb_figura.set(m["figura"] or next(iter(arte.FIGURAS)))
        self.cb_cor.set(m["cor"] or next(iter(arte.CORES)))
        for cb in (self.cb_figura, self.cb_cor):
            cb.pack(side="left", padx=(0, 6))
            cb.bind("<<ComboboxSelected>>", self.mudou)
        f = self.linha(6, "Arquivo", ttk.Frame(self.q))
        self.bt_arquivo = ttk.Button(f, style="Mini.TButton", command=self._escolher)
        self.bt_retirar = ttk.Button(f, text="Retirar", style="Mini.TButton", command=lambda: self._definir(""))
        for b in (self.bt_arquivo, self.bt_retirar):
            b.pack(side="left", padx=(0, 6))
        self.lb_arquivo = ttk.Label(f, style="Suave.TLabel")
        self.lb_arquivo.pack(side="left")
        for v in self.v.values():
            v.trace_add("write", self.mudou)
        for evento in ("<KeyRelease>", "<<ComboboxSelected>>"):
            self.cb_servico.bind(evento, self.mudou)

    def _com_arte(self):
        return self.v_tipo.get() == self.ARTE

    def _trocou_tipo(self):
        self.mostrar()

    def _escolher(self):
        arquivo = filedialog.askopenfilename(parent=self, title="Escolher imagem", filetypes=[("Imagens", "*.jpg *.jpeg *.png")])
        if arquivo:
            try:
                self._definir(imagens.guardar(arquivo))
            except ValueError as exc:
                E.erro(self, str(exc), "Imagem")

    def _definir(self, nome):
        if self._com_arte():
            self.foto = nome
        else:
            self.imagem = nome
        self.mostrar()

    def digitado(self):
        m = super().digitado()
        if self._com_arte():
            return {**m, "chamada": self.v["chamada"].get().strip(), "apoio": self.v["apoio"].get().strip(),
                    "figura": self.cb_figura.get(), "cor": self.cb_cor.get(), "foto": self.foto}
        return {**m, "chamada": "", "apoio": "", "figura": "", "cor": "", "foto": "", "imagem": self.imagem}

    def mostrar(self):
        self._agendado = None
        m, com_arte = self.digitado(), self._com_arte()
        for w in self.campos_arte:
            w.state(["!disabled" if com_arte else "disabled"])
        for cb, ativo in ((self.cb_figura, com_arte and not self.foto), (self.cb_cor, com_arte)):
            cb.configure(state="readonly" if ativo else "disabled")
        nome = self.foto if com_arte else self.imagem
        self.bt_arquivo.configure(text="Escolher foto" if com_arte else "Escolher imagem")
        self.bt_retirar.state(["!disabled" if nome else "disabled"])
        self.lb_arquivo.configure(text=("Foto no lugar da figura" if com_arte else "Imagem escolhida") if nome else
                                  "Opcional. Entra no lugar da figura." if com_arte else "JPG ou PNG")
        imagem, aviso = m["imagem"] if not com_arte else "", ""
        if com_arte:
            try:
                imagem = M.desenhar({**m, "chamada": m["chamada"] or "Sua chamada aqui", "servico": m["servico"] or "Serviço"})
            except (ValueError, OSError) as exc:
                aviso = str(exc)
        texto = disparos.montar(m["texto"], EXEMPLO)
        self.previa.mostrar(EXEMPLO["nome"], texto, imagem)
        maximo = disparos.LIMITE_LEGENDA
        self.lb_pe.configure(text=aviso or f"{len(texto)} de {maximo} caracteres. A identificação e o SAIR entram sozinhos.",
                             foreground=E.NEGATIVO if aviso or len(texto) > maximo else E.TEXTO_SUAVE)

    def salvar(self):
        m = self.digitado()
        if self._com_arte() and not m["chamada"]:
            return E.erro(self, "Escreva a chamada da arte ou escolha Usar uma imagem pronta.", self.title())
        self.gravar(M.salvar_material, m)


class JanelaSaudacao(Editor):
    CAMPOS_TEXTO = (("saudação", "saudacao"), ("nome", "nome"), ("minha empresa", "empresa"), ("cidade", "cidade"),
                    ("categoria", "categoria"))

    def __init__(self, pai, m):
        novo = {**m, "texto": M.MODELO_SAUDACAO} if not m["id"] else m
        super().__init__(pai, "Editar saudação" if m["id"] else "Nova saudação", novo, 11)

    def montar(self):
        ttk.Label(self.q, text="Curta, diz quem é e pede licença para continuar. O campo {saudacao}\nvira Bom dia, Boa tarde ou Boa noite, conforme a hora.",
                  style="Suave.TLabel", wraplength=560, justify="left").grid(row=2, column=1, sticky="w")

    def mostrar(self):
        self._agendado = None
        texto, erro = self.digitado()["texto"], ""
        try:
            pronto = M.montar_saudacao(texto, EXEMPLO)
        except ValueError as exc:
            pronto, erro = texto, str(exc)
        self.previa.mostrar(EXEMPLO["nome"], pronto, "")
        self.lb_pe.configure(text=erro or f"{qtd(len(pronto), 'caractere', 'caracteres')}. Prefira um texto curto.", wraplength=520,
                             foreground=E.NEGATIVO if erro else E.TEXTO_SUAVE)

    def salvar(self):
        m = self.digitado()
        if m["texto"] and not M.oferece_saida(m["texto"]) and E.confirmar(
                self, self.title(), "O texto não diz como parar de receber mensagens.\n\nIncluir esta frase no fim?\n\n" + M.PEDIDO_SAIR):
            m["texto"] += "\n\n" + M.PEDIDO_SAIR
        self.gravar(M.salvar_saudacao, m)


AbaMateriais.JANELA, AbaSaudacoes.JANELA = JanelaMaterial, JanelaSaudacao
