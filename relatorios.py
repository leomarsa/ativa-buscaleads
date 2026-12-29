"""Tela Relatórios: escolha do relatório e do período, números, gráfico, tabela e exportação. Os cálculos ficam em relatorios_dados.py."""
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont

import acesso
import database
import estilo as E
import exportacao
import paths
import relatorios_dados as R
import relatorios_saida
import ui_icons as UI
from busca import simplificar
from componentes import Card, cabecalho, painel, quebrar
from funil import encurtar
from responsive_layout import tooltip


class Grafico(tk.Canvas):
    """Barras horizontais. A altura acompanha a quantidade de itens."""

    LINHA = 23

    def __init__(self, pai):
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, height=10)
        self.escala, self.barras = UI.escala(self), []
        self.bind("<Configure>", lambda e: self._desenhar())

    def definir(self, barras):
        self.barras = barras
        self.configure(height=round(self.LINHA * self.escala * len(barras)))
        self._desenhar()

    def _desenhar(self):
        self.delete("all")
        larg, s = self.winfo_width(), self.escala
        if larg < 200 or not self.barras:
            return
        fonte, forte = tkfont.Font(self, E.F_NORMAL), tkfont.Font(self, E.F_NEGRITO)
        maior = max(n for _, n, _ in self.barras) or 1
        x0 = min(max(fonte.measure(nome) for nome, _, _ in self.barras), round(larg * .3)) + round(14 * s)
        x1 = larg - max(forte.measure(t) for _, _, t in self.barras) - round(14 * s)
        self._imagens = []              # o Tk apaga a imagem sem referência
        for i, (nome, n, texto) in enumerate(self.barras):
            y = self.LINHA * s * (i + .5)
            self.create_text(0, y, text=encurtar(nome, fonte, x0 - 14 * s), anchor="w", fill=E.TEXTO, font=E.F_NORMAL)
            cor = E.LARANJA_ATIVA if n else E.MARFIM_ESCURO
            self._imagens.append(UI.trilha(self, max(20, round(x1 - x0)), round(9 * s), n / maior, cor, E.MARFIM_ESCURO))
            self.create_image(x0, y, image=self._imagens[-1], anchor="w")
            self.create_text(larg, y, text=texto, anchor="e", fill=E.TEXTO, font=E.F_NEGRITO)


class TelaRelatorios(ttk.Frame):
    MAX_BARRAS = 8

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.res, self.intervalo = app, None, (None, None)
        self._ordem, self._desc, self._colunas = None, False, None
        self.relatorios = R.disponiveis()
        if not self.relatorios:
            ttk.Label(self, text="O seu perfil não dá acesso aos dados de nenhum relatório. Fale com o administrador.").pack(expand=True)
            return
        self.rel = next((r for r in self.relatorios if r.chave == database.obter_config("relatorio_aberto")), self.relatorios[0])
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        self._montar_topo()
        self._montar_lista()
        self._montar_corpo()
        self._mudou_relatorio()

    # ------------------------------------------------------------ estrutura
    def _montar_topo(self):
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        cabecalho(topo, "Relatórios", "Os números do seu trabalho, prontos para conferir, imprimir ou enviar.").pack(side="left")
        self.botoes = {}
        for ext, texto, estilo in (("pdf", "Exportar PDF", "Accent.TButton"), ("xlsx", "Exportar Excel", "TButton"), ("csv", "Exportar CSV", "TButton")):
            b = self.botoes[ext] = ttk.Button(topo, text=texto, style=estilo, command=lambda e=ext: self.exportar(e))
            if ext == "pdf":
                UI.botao(b, "baixar", E.BRANCO)
            b.pack(side="right", padx=(6, 0))

    def _montar_lista(self):
        lista = tk.Frame(self, bg=E.FUNDO)
        lista.grid(row=1, column=0, sticky="ns", padx=(0, 14))
        self.itens, grupo = {}, ""
        for r in self.relatorios:
            if r.grupo != grupo:
                tk.Label(lista, text=r.grupo, bg=E.FUNDO, fg=E.TEXTO_SUAVE, font=E.fonte_titulo(10), anchor="w").pack(
                    fill="x", padx=10, pady=(0 if not grupo else 12, 3))
                grupo = r.grupo
            b = self.itens[r.chave] = ttk.Button(lista, text=r.nome, style="Nav.TButton", cursor="hand2", width=22, command=lambda r=r: self.escolher(r))
            b.pack(fill="x", pady=1)
            tooltip(b, r.descricao)

    def _montar_corpo(self):
        corpo = ttk.Frame(self)
        corpo.grid(row=1, column=1, sticky="nsew")
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(3, weight=1)

        barra = ttk.Frame(corpo)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        self.v_periodo = tk.StringVar(self, "Últimos 30 dias")
        self.v_de, self.v_ate, self.v_agrupar = (tk.StringVar(self) for _ in range(3))
        self.f_periodo, self.f_datas, self.f_agrupar = (ttk.Frame(barra) for _ in range(3))
        ttk.Label(self.f_periodo, text="Período").pack(side="left", padx=(0, 6))
        self.cb_periodo = ttk.Combobox(self.f_periodo, textvariable=self.v_periodo, state="readonly", width=16)
        self.cb_periodo.pack(side="left")
        self.cb_periodo.bind("<<ComboboxSelected>>", lambda e: self._mudou_periodo())
        for texto, v in (("de", self.v_de), ("até", self.v_ate)):
            ttk.Label(self.f_datas, text=texto).pack(side="left", padx=6)
            campo = ttk.Entry(self.f_datas, textvariable=v, width=11)
            campo.pack(side="left")
            campo.bind("<Return>", lambda e: self.atualizar())
        ttk.Button(self.f_datas, text="Aplicar", command=self.atualizar).pack(side="left", padx=(6, 0))
        ttk.Label(self.f_agrupar, text="Agrupar por").pack(side="left", padx=(0, 6))
        self.cb_agrupar = ttk.Combobox(self.f_agrupar, textvariable=self.v_agrupar, state="readonly", width=16)
        self.cb_agrupar.pack(side="left")
        self.cb_agrupar.bind("<<ComboboxSelected>>", lambda e: self.atualizar())
        self.lb_periodo = ttk.Label(barra, style="Suave.TLabel")
        self.lb_periodo.pack(side="right")

        self.f_cards = ttk.Frame(corpo)
        self.f_cards.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.cards = []

        self.q_grafico = painel(corpo)
        self.q_grafico.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        self.lb_grafico = tk.Label(self.q_grafico, bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO, anchor="w")
        self.lb_grafico.pack(fill="x", padx=12, pady=(5, 2))
        self.grafico = Grafico(self.q_grafico)
        self.grafico.pack(fill="x", padx=12, pady=(0, 8))

        self.f_tabela = ttk.Frame(corpo)
        self.f_tabela.grid(row=3, column=0, sticky="nsew")
        self.f_tabela.columnconfigure(0, weight=1)
        self.f_tabela.rowconfigure(0, weight=1)
        self.lb_nota = quebrar(ttk.Label(corpo, style="Suave.TLabel"))
        self.lb_nota.grid(row=4, column=0, sticky="ew", pady=(4, 6))
        corpo.bind("<Configure>", lambda e: self._ajustar_grafico(e.height))

    # ------------------------------------------------------------ escolhas
    def escolher(self, rel):
        if rel is not self.rel:
            self.rel, self._ordem, self._desc = rel, None, False
            database.salvar_config("relatorio_aberto", rel.chave)
            self._mudou_relatorio()
            self.atualizar()

    def _mudou_relatorio(self):
        for chave, b in self.itens.items():
            b.state(["selected" if chave == self.rel.chave else "!selected"])
        self.cb_agrupar.configure(values=self.rel.agrupar)
        self.v_agrupar.set(self.rel.agrupar[0] if self.rel.agrupar else "")
        self.cb_periodo.configure(values=self.rel.periodos)
        if self.rel.periodos and self.v_periodo.get() not in self.rel.periodos:
            self.v_periodo.set("Últimos 30 dias" if self.rel.periodos is R.PERIODOS else self.rel.periodos[0])
        self._mostrar_filtros()

    def _mostrar_filtros(self):
        for f in (self.f_periodo, self.f_datas, self.f_agrupar):
            f.pack_forget()
        if self.rel.periodos:
            self.f_periodo.pack(side="left", padx=(0, 14))
            if self.v_periodo.get() == R.PERSONALIZADO:
                self.f_periodo.pack_configure(padx=0)
                self.f_datas.pack(side="left", padx=(0, 14))
        if self.rel.agrupar:
            self.f_agrupar.pack(side="left")

    def _mudou_periodo(self):
        """Ao escolher Personalizado, as datas começam com o período que estava na tela."""
        if self.v_periodo.get() == R.PERSONALIZADO:
            de, ate = self.intervalo if self.intervalo[0] else R.periodo("Últimos 30 dias")
            self.v_de.set(f"{de:%d/%m/%Y}")
            self.v_ate.set(f"{ate:%d/%m/%Y}")
        self._mostrar_filtros()
        self.atualizar()

    # ------------------------------------------------------------ dados
    def ao_mostrar(self):
        if self.relatorios:
            self.atualizar(avisar=False)

    def atualizar(self, avisar=True):
        try:
            personalizado = self.v_periodo.get() == R.PERSONALIZADO
            intervalo = R.ler_periodo(self.v_de.get(), self.v_ate.get()) if personalizado else R.periodo(self.v_periodo.get())
        except R.ErroRelatorio as exc:
            if avisar:                  # ao voltar para a tela, fica o último resultado
                E.erro(self, str(exc), "Período")
            return
        self.intervalo = intervalo
        self.res = self.rel.gerar(*intervalo, self.v_agrupar.get())
        self.lb_periodo.configure(text=self.texto_periodo())
        self._mostrar_cards()
        self.lb_grafico.configure(text=self.res.grafico)
        self._altura = None
        self._ajustar_grafico(self.f_tabela.master.winfo_height())
        self._mostrar_tabela()
        self.lb_nota.configure(text=self.res.nota)
        for b in self.botoes.values():
            b.state(["!disabled" if self.res.linhas and acesso.pode("relatorios.exportar") else "disabled"])

    def texto_periodo(self) -> str:
        return R.texto_periodo(*self.intervalo) if self.rel.periodos else "Situação de hoje"

    def _mostrar_cards(self):
        for c in self.cards:
            c.destroy()
        self.cards = []
        for i, (titulo, icone, valor, tipo, nota) in enumerate(self.res.cards):
            self.f_cards.columnconfigure(i, weight=1, uniform="card")
            c = Card(self.f_cards, titulo, icone, empilhado=True)
            c.definir(R.mostrar(valor, tipo), nota)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 4, 0 if i == len(self.res.cards) - 1 else 4))
            self.cards.append(c)

    def _ajustar_grafico(self, altura):
        """Em janela baixa o gráfico mostra menos barras, para a tabela continuar visível."""
        if self.res is None or altura < 50:
            return
        cabem = max(3, min(self.MAX_BARRAS, int((altura / UI.escala(self) - 375) // Grafico.LINHA)))
        if len(self.res.barras) <= 6:                   # etapas do funil: nenhuma pode faltar
            cabem = 6
        if cabem == getattr(self, "_altura", None):
            return
        self._altura = cabem
        if self.res.barras:
            self.q_grafico.grid()
            self.grafico.definir(self.res.barras[:cabem])
        else:
            self.q_grafico.grid_remove()

    def _mostrar_tabela(self):
        colunas = [(c.chave, c.titulo, c.largura, "w" if c.tipo == R.TEXTO else "center" if c.tipo == R.DATA else "e") for c in self.res.colunas]
        if colunas != self._colunas:
            for w in self.f_tabela.winfo_children():
                w.destroy()
            self._colunas = colunas
            q, self.tv = E.tabela_com_rolagem(self.f_tabela, colunas, 4, [c.chave for c in reversed(self.res.colunas) if c.ocultavel], selectmode="browse")
            q.grid(row=0, column=0, sticky="nsew")
            self.tv.tag_configure("total", background=E.MARFIM_ESCURO, font=E.F_NEGRITO)
            for c in self.res.colunas:
                self.tv.heading(c.chave, command=lambda c=c: self._ordenar(c))
            self.lb_vazio = tk.Label(self.tv, text="Nada registrado neste período. Escolha um período maior." if self.rel.periodos else
                                     "Nenhum item ativo no cadastro.", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)
        linhas = self.linhas()
        self.tv.delete(*self.tv.get_children())
        for c in self.res.colunas:
            self.tv.heading(c.chave, text=c.titulo + ((" ▼" if self._desc else " ▲") if c.chave == self._ordem else ""))
        for n, l in enumerate(linhas):
            self.tv.insert("", "end", values=[R.mostrar(l[c.chave], c.tipo) for c in self.res.colunas], tags=("impar" if n % 2 else "par",))
        if linhas and self.res.total:
            total = {self.res.colunas[0].chave: "Total", **self.res.total}
            self.tv.insert("", "end", values=[R.mostrar(total[c.chave], c.tipo) if c.chave in total else "" for c in self.res.colunas], tags=("total",))
        (self.lb_vazio.place_forget if linhas else lambda: self.lb_vazio.place(relx=.5, rely=.55, anchor="center"))()

    def linhas(self) -> list:
        """Na ordem da tela. Sem valor fica sempre no fim."""
        if self._ordem is None:
            return self.res.linhas
        cheias = [l for l in self.res.linhas if l[self._ordem] is not None]
        cheias.sort(key=lambda l: simplificar(l[self._ordem]) if isinstance(l[self._ordem], str) else l[self._ordem], reverse=self._desc)
        return cheias + [l for l in self.res.linhas if l[self._ordem] is None]

    def _ordenar(self, coluna):
        """O primeiro clique em um número mostra o maior antes."""
        self._desc = not self._desc if coluna.chave == self._ordem else coluna.tipo != R.TEXTO
        self._ordem = coluna.chave
        self._mostrar_tabela()

    # ------------------------------------------------------------ exportação
    def exportar(self, extensao):
        acesso.exigir("relatorios.exportar")
        titulo, pasta = "Exportar relatório", database.obter_config("pasta_exportacao")
        if not pasta or not paths.Path(pasta).is_dir():
            pasta = str(paths.subpasta("exports"))
        destino = filedialog.asksaveasfilename(
            parent=self, title=titulo, initialdir=pasta, defaultextension="." + extensao, initialfile=exportacao.nome_sugerido(self.rel.nome, extensao),
            filetypes=[{"pdf": ("PDF", "*.pdf"), "xlsx": ("Excel", "*.xlsx"), "csv": ("CSV", "*.csv")}[extensao]])
        if not destino:
            return
        self.res.linhas = self.linhas()
        try:
            relatorios_saida.exportar(self.rel, self.res, self.texto_periodo(), destino)
        except ImportError:
            return E.erro(self, "Falta uma biblioteca para gerar este arquivo. Execute instalar.bat e tente de novo.", titulo)
        except OSError as exc:
            return E.erro(self, f"Não foi possível gravar o arquivo. Se ele estiver aberto em outro programa, feche-o.\n\n{exc}", titulo)
        self.app.avisar(f"Relatório {self.rel.nome} exportado")
        if E.confirmar(self, titulo, f"Relatório salvo em:\n{destino}\n\nAbrir o arquivo agora?"):
            E.abrir_no_sistema(destino)
