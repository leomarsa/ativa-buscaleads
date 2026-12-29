"""Tela Início: indicadores, agenda da semana, vendas por mês, funil, leads novos e buscas recentes.

Os dados e as regras ficam em inicio_dados.py. Clima, hora e dólar vão no topo.
"""
import os
import time
import tkinter as tk
from datetime import date, datetime
from tkinter import font as tkfont
from tkinter import ttk
from zoneinfo import ZoneInfo

import acesso
import busca
import cofre
import database
import emitente
import estilo as E
import funil_dados
import indicadores
import inicio_dados
import leads
import ui_icons as UI
import vendas_dados
from campanhas import qtd
from componentes import dia_hora, painel, simplificar
from funil import encurtar
from funil_janelas import Ficha, JanelaContato
from painel_ui import AreaRolavel
from responsive_layout import tooltip
from sobre import Link
from tarefa import Tarefa
from vendas import inteiro
from vendas_janelas import JanelaReceber

DIAS = ("Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo")
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
PADROES = {"clima": "1", "hora": "1", "dolar": "1", "nome": "", "cidade": "", "uf": "", "fuso": "", "fonte_dolar": "awesomeapi",
           "int_clima": "30", "int_dolar": "15", "linhas": "8"}
LINHA = "#ECEAE4"
MAX_PENDENCIAS, LINHA_AGENDA = 40, 46
COLUNA_VAZIA, LARANJA_CLARO = "#F3F1EB", "#F8B48F"      # trilho das colunas e meses anteriores


def preferencias() -> dict:
    """Configurações da tela. Intervalos de clima e dólar em minutos."""
    return {k: database.obter_config("dashboard_" + k, v) for k, v in PADROES.items()}


def salvar_preferencias(valores: dict):
    database.salvar_configs({"dashboard_" + k: v for k, v in valores.items()})


def milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def resumido(centavos) -> str:
    """Valor curto para caber sobre a coluna: R$ 850, 12,5 mil, 1,2 mi."""
    r = round(centavos / 100)
    if r < 1000:
        return f"R$ {r}" if r else "0"
    n, nome = (r / 1e6, "mi") if r >= 999950 else (r / 1e3, "mil")
    return f"{n:.1f}".replace(".", ",").removesuffix(",0") + f" {nome}"


# ------------------------------------------------------------ peças
def texto(pai, conteudo="", fonte=E.F_NORMAL, cor=E.TEXTO, **kw):
    return tk.Label(pai, text=conteudo, font=fonte, fg=cor, bg=pai["bg"], bd=0, pady=0, anchor="w", justify="left", **kw)


class Cortado(tk.Label):
    """Rótulo de uma linha que termina em reticências quando falta largura."""

    def __init__(self, pai, conteudo, fonte, cor):
        super().__init__(pai, font=fonte, fg=cor, bg=pai["bg"], bd=0, pady=0, anchor="w", width=1)
        self._inteiro, self._fonte = conteudo, tkfont.Font(self, fonte)
        self.bind("<Configure>", lambda e: self._caber())

    def definir(self, conteudo, cor):
        self._inteiro = conteudo
        self.configure(fg=cor)
        self._caber()

    def _caber(self):
        self.configure(text=encurtar(self._inteiro, self._fonte, self.winfo_width() - 2))


def cartao(pai, titulo="", link="", acao=None):
    """(cartão, corpo, cabeçalho): título à esquerda e link à direita."""
    c = painel(pai)
    dentro = tk.Frame(c, bg=E.BRANCO)
    dentro.pack(fill="both", expand=True, padx=14, pady=(7, 8))
    cab = tk.Frame(dentro, bg=E.BRANCO)
    cab.pack(fill="x")
    if titulo:
        cab.titulo = texto(cab, titulo, E.F_TITULO)
        cab.titulo.pack(side="left")
    if link:
        Link(cab, link, acao, E.TERRACOTA, E.F_NEGRITO).pack(side="right")
    corpo = tk.Frame(dentro, bg=E.BRANCO)
    corpo.pack(fill="both", expand=True, pady=(4, 0))
    return c, corpo, cab


class Desenho(tk.Canvas):
    """Base dos gráficos: guarda os dados e redesenha quando a largura ou a altura mudam."""

    def __init__(self, pai, altura):
        self.escala, self.dados, self._imagens = UI.escala(pai), None, []       # o Tk apaga a imagem sem referência
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, width=100, height=round(altura * self.escala))
        self.bind("<Configure>", lambda e: self._redesenhar())

    def definir(self, dados):
        self.dados = dados
        self._redesenhar()

    def _redesenhar(self):
        self.delete("all")
        self._imagens = []
        if self.dados is not None and self.winfo_width() > 50:
            self._desenhar(self.winfo_width(), self.winfo_height(), self.escala)

    def _aviso(self, texto):
        self.create_text(self.winfo_width() / 2, self.winfo_height() / 2, text=texto, fill=E.TEXTO_SUAVE, font=E.F_NORMAL, width=self.winfo_width() - 20, justify="center")

    def bloco(self, x, y, larg, alt, raio, cor, ancora="nw"):
        """Retângulo arredondado."""
        from PIL import Image, ImageDraw, ImageTk
        larg, alt = max(1, round(larg)), max(1, round(alt))
        img = Image.new("RGBA", (larg * 4, alt * 4))
        ImageDraw.Draw(img).rounded_rectangle((0, 0, larg * 4 - 1, alt * 4 - 1), min(raio * 4, larg * 2, alt * 2), fill=cor)
        self._imagens.append(ImageTk.PhotoImage(img.resize((larg, alt), Image.Resampling.LANCZOS), master=self))
        self.create_image(round(x), round(y), image=self._imagens[-1], anchor=ancora)


class Barras(Desenho):
    """Linhas com nome, barra e quantidade: [(nome, n, cor)]. As que não cabem ficam de fora."""

    LINHA, MAIOR_LINHA = 22, 44

    def __init__(self, pai, linhas):
        super().__init__(pai, self.LINHA * linhas)

    def _desenhar(self, larg, alt, s):
        if not self.dados:
            return self._aviso("Faça uma busca para ver os números.")
        itens = self.dados[:max(1, int(alt / (self.LINHA * s)))]
        linha, maior, fonte = min(alt / len(itens), self.MAIOR_LINHA * s), max(n for _, n, _ in itens) or 1, tkfont.Font(self, E.F_NORMAL)
        x0 = min(max(fonte.measure(nome) for nome, _, _ in itens) + 14 * s, larg * .5)
        x1 = larg - tkfont.Font(self, E.F_NEGRITO).measure(milhar(maior)) - 14 * s
        for i, (nome, n, cor) in enumerate(itens):
            y = linha * (i + .5)
            self.create_text(0, y, text=encurtar(nome, fonte, x0 - 12 * s), anchor="w", fill=E.TEXTO, font=E.F_NORMAL)
            self._imagens.append(UI.trilha(self, max(10, round(x1 - x0)), round(8 * s), n / maior, cor if n else COLUNA_VAZIA, COLUNA_VAZIA))
            self.create_image(x0, y, image=self._imagens[-1], anchor="w")
            self.create_text(larg - 1, y, text=milhar(n), anchor="e", fill=E.TEXTO if n else E.TEXTO_SUAVE, font=E.F_NEGRITO if n else E.F_NORMAL)


class Colunas(Desenho):
    """Uma coluna por período: [(rótulo, valor, texto)]. A última é o período atual e fica em destaque."""

    def __init__(self, pai):
        super().__init__(pai, 96)

    def _desenhar(self, larg, alt, s):
        texto = tkfont.Font(self, E.F_PEQUENA).metrics("linespace")
        topo, base = texto + round(5 * s), alt - texto - round(5 * s)
        maior, cada, atual = max(v for _, v, _ in self.dados) or 1, larg / len(self.dados), len(self.dados) - 1
        coluna = min(cada * .5, 36 * s)
        for i, (rotulo, valor, escrito) in enumerate(self.dados):
            x, h = cada * (i + .5), (base - topo) * valor / maior
            self.bloco(x, base, coluna, base - topo, 6 * s, COLUNA_VAZIA, "s")
            if valor:
                self.bloco(x, base, coluna, max(h, 6 * s), 6 * s, E.LARANJA_ATIVA if i == atual else LARANJA_CLARO, "s")
            self.create_text(x, 0, text=escrito, anchor="n", fill=E.TEXTO if valor else E.TEXTO_SUAVE, font=E.F_NEGRITO_PEQUENA if valor else E.F_PEQUENA)
            self.create_text(x, alt, text=rotulo, anchor="s", fill=E.TEXTO if i == atual else E.TEXTO_SUAVE, font=E.F_NEGRITO_PEQUENA if i == atual else E.F_PEQUENA)


class Semana(Desenho):
    """Os próximos sete dias, com a quantidade de ações: [(data, n, há atraso)]. Um clique, ou as setas do teclado, escolhe o dia."""

    def __init__(self, pai, ao_mudar):
        super().__init__(pai, 52)
        self.escolhido, self.ao_mudar = 0, ao_mudar
        self.configure(cursor="hand2", takefocus=1)
        self.bind("<Button-1>", lambda e: self.escolher(int(e.x * 7 / max(1, self.winfo_width()))))
        self.bind("<Left>", lambda e: self.escolher(self.escolhido - 1))
        self.bind("<Right>", lambda e: self.escolher(self.escolhido + 1))
        for evento in ("<FocusIn>", "<FocusOut>"):
            self.bind(evento, lambda e: self._redesenhar())

    def escolher(self, n):
        self.escolhido = max(0, min(6, n))
        self._redesenhar()
        self.ao_mudar()

    def _desenhar(self, larg, alt, s):
        vao = 6 * s
        cada = (larg - 6 * vao) / 7
        for i, (dia, n, atraso) in enumerate(self.dados):
            d, x, aqui = date.fromisoformat(dia), i * (cada + vao), i == self.escolhido
            if aqui and self.focus_get() is self:
                self.bloco(x, 0, cada, alt, 8 * s, E.TERRACOTA)
                self.bloco(x + 2, 2, cada - 4, alt - 4, 7 * s, E.ITEM_ATIVO)
            else:
                self.bloco(x, 0, cada, alt, 8 * s, E.ITEM_ATIVO if aqui else E.LINHA_ALTERNADA)
            meio, y, fonte, pequena = x + cada / 2, alt * .67, E.fonte_titulo(14), tkfont.Font(self, E.F_NEGRITO_PEQUENA)
            self.create_text(meio, alt * .28, text="Hoje" if i == 0 else inicio_dados.SEMANA[d.weekday()], fill=E.TERRACOTA_ESCURO if aqui else E.TEXTO_SUAVE,
                             font=E.F_NEGRITO_PEQUENA if aqui else E.F_PEQUENA)
            if not n:
                self.create_text(meio, y, text=d.day, fill=E.TEXTO, font=fonte)
                continue
            escrito, lado, numero = str(n) if n < 100 else "99+", 17 * s, tkfont.Font(self, fonte).measure(str(d.day))
            selo = max(lado, pequena.measure(escrito) + 9 * s)
            x1 = meio - (numero + 5 * s + selo) / 2             # o número e a quantidade ficam centralizados juntos
            self.create_text(x1, y, text=d.day, fill=E.TEXTO, font=fonte, anchor="w")
            x1 += numero + 5 * s
            self.bloco(x1, y - lado / 2, selo, lado, lado / 2, E.NEGATIVO if atraso else E.TERRACOTA)
            self.create_text(x1 + selo / 2, y, text=escrito, fill=E.BRANCO, font=E.F_NEGRITO_PEQUENA)


class Buscas(Desenho):
    """Buscas recentes em duas linhas cada, só as que cabem. Um clique abre a busca no Histórico."""

    LINHA = 42

    def __init__(self, pai, ao_abrir):
        super().__init__(pai, self.LINHA * 3)
        self.maximo, self.visiveis, self.ao_abrir = 8, [], ao_abrir
        self.bind("<Button-1>", self._clicar)
        self.bind("<Motion>", lambda e: self.configure(cursor="hand2" if self._em(e.y) else ""))

    def _em(self, y):
        i = int(y // (self.LINHA * self.escala))
        return self.visiveis[i] if 0 <= i < len(self.visiveis) else None

    def _clicar(self, ev):
        b = self._em(ev.y)
        if b:
            self.ao_abrir(b["id"])

    def _desenhar(self, larg, alt, s):
        linha = self.LINHA * s
        self.visiveis = self.dados[:min(self.maximo, max(1, int(alt / linha)))]
        if not self.dados:
            return self._aviso("Suas buscas aparecem aqui.")
        forte, pequena = tkfont.Font(self, E.F_NEGRITO), tkfont.Font(self, E.F_PEQUENA)
        for i, b in enumerate(self.visiveis):
            y = linha * i
            if i:
                self.create_line(0, y, larg, y, fill=LINHA)
            leads_, novos = qtd(b["encontrados"], "lead", "leads"), qtd(b["novos"], "novo", "novos")
            cabe = larg - max(forte.measure(leads_), pequena.measure(novos)) - 14 * s
            apoio = f"{b['cidade']}/{b['uf']}, {dia_hora(b['criada_em'])}" + ("" if b["situacao"] == "Concluída" else f", {b['situacao'].lower()}")
            tipo = b["tipo"][:1].upper() + b["tipo"][1:]
            for parte, texto_, texto2, fonte, fonte2, cor in ((.32, tipo, leads_, E.F_NEGRITO, E.F_NEGRITO, E.TEXTO), (.71, apoio, novos, E.F_PEQUENA, E.F_PEQUENA, E.TEXTO_SUAVE)):
                self.create_text(0, y + linha * parte, text=encurtar(texto_, forte if parte < .5 else pequena, cabe), anchor="w", fill=cor, font=fonte)
                self.create_text(larg - 1, y + linha * parte, text=texto2, anchor="e", fill=cor, font=fonte2)


class Indicador(ttk.Frame):
    """Cartão com ícone, nome, número grande e uma linha de apoio. Um clique abre a tela de onde vem o número."""

    def __init__(self, pai, nome, icone, abrir):
        super().__init__(pai, style="Cartao.TFrame", padding=E.FOLGA_CARTAO, cursor="hand2")
        f = tk.Frame(self, bg=E.BRANCO)
        f.pack(fill="both", expand=True, padx=12, pady=(7, 6))
        f.columnconfigure(0, weight=1)
        self.nome, self.apoio = Cortado(f, nome, E.F_NORMAL, E.TEXTO_SUAVE), Cortado(f, "", E.F_PEQUENA, E.TEXTO_SUAVE)
        self.valor = texto(f, "", E.fonte_titulo(20))
        self.nome.grid(row=0, column=0, sticky="ew")
        UI.selo(f, icone, E.TERRACOTA, E.SELECAO, E.BRANCO, 28).grid(row=0, column=1, sticky="ne")
        self.valor.grid(row=1, column=0, columnspan=2, sticky="w")
        self.apoio.grid(row=2, column=0, columnspan=2, sticky="ew")
        for w in (self, f, *f.winfo_children()):
            w.bind("<Button-1>", lambda e: abrir())
        f.bind("<Configure>", lambda e: self._caber(e.width))

    def _caber(self, largura):
        """Um número cortado enganaria: em cartão estreito, a letra diminui até caber."""
        tamanho = next((t for t in (20, 17, 14) if tkfont.Font(self, E.fonte_titulo(t)).measure(self.valor.cget("text")) <= largura), 11)
        self.valor.configure(font=E.fonte_titulo(tamanho))

    def definir(self, valor, apoio, zero=False, alerta=False):
        self.valor.configure(text=valor, fg=E.TEXTO_SUAVE if zero else E.TEXTO)
        if self.valor.master.winfo_width() > 1:
            self._caber(self.valor.master.winfo_width())
        self.apoio.definir(apoio, E.NEGATIVO if alerta else E.TEXTO_SUAVE)


class Abas(tk.Frame):
    """Abas para usar dentro de um cartão branco."""

    def __init__(self, pai, opcoes, ao_mudar):
        super().__init__(pai, bg=E.BRANCO)
        self.atual, self.ao_mudar, self.partes = opcoes[0][0], ao_mudar, {}
        for chave, nome in opcoes:
            f = tk.Frame(self, bg=E.BRANCO)
            f.pack(side="left", padx=(0, 14))
            lb = tk.Label(f, text=nome, bg=E.BRANCO, bd=0, cursor="hand2", takefocus=1, highlightthickness=1, highlightbackground=E.BRANCO, highlightcolor=E.TERRACOTA)
            lb.pack()
            traco = tk.Frame(f, height=2)
            traco.pack(fill="x", pady=(2, 0))
            self.partes[chave] = lb, traco
            for evento in ("<Button-1>", "<Return>", "<space>"):
                lb.bind(evento, lambda e, c=chave: self.escolher(c))
        self._pintar()

    def _pintar(self):
        for chave, (lb, traco) in self.partes.items():
            ativa = chave == self.atual
            lb.configure(font=E.F_NEGRITO if ativa else E.F_NORMAL, fg=E.TEXTO if ativa else E.TEXTO_SUAVE)
            traco.configure(bg=E.TERRACOTA if ativa else E.BRANCO)

    def escolher(self, chave):
        self.atual = chave
        self._pintar()
        self.ao_mudar()


class Ambiente(tk.Frame):
    """Clima ou dólar no topo: valor, uma linha de apoio e, ao passar o mouse, os detalhes. Um clique atualiza."""

    def __init__(self, pai, icone, atualizar):
        super().__init__(pai, bg=E.FUNDO, cursor="hand2")
        lado = round(24 * UI.escala(self))
        self.cv = tk.Canvas(self, width=lado + 4, height=lado + 4, bg=E.FUNDO, highlightthickness=0)
        self.cv.grid(row=0, column=0, rowspan=2, padx=(0, 6))
        self.icone(icone)
        self.valor, self.variacao = texto(self, "", E.fonte_titulo(13)), texto(self, "", E.F_PEQUENA)
        self.apoio = texto(self, "", E.F_PEQUENA, E.TEXTO_SUAVE)
        self.valor.grid(row=0, column=1, sticky="w")
        self.variacao.grid(row=0, column=2, sticky="w", padx=(5, 0))
        self.apoio.grid(row=1, column=1, columnspan=2, sticky="w")
        self.detalhe = ""
        for w in (self, *self.winfo_children()):
            w.bind("<Button-1>", lambda e: atualizar())
            tooltip(w, lambda: self.detalhe)

    def icone(self, nome):
        UI.desenhar(self.cv, nome, E.TEXTO_SUAVE, self.cv.winfo_reqwidth() - 4)


# ------------------------------------------------------------ tela
class TelaDashboard(ttk.Frame):
    INDICADORES = (("leads", "Leads salvos", "fornecedores", "fornecedores"), ("negociacoes", "Em negociação", "funil", "funil"), ("mes", "Vendas do mês", "lucro", "vendas"),
                   ("receber", "A receber", "moedas", "vendas"), ("orcamentos", "Orçamentos", "licitacoes", "vendas"))

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.recentes, self._pendencias, self._mostrado, self._dia, self.passos = app, [], None, None, None, []
        self._abas_tocadas = False
        self.so_ultima = False
        self.fontes = {k: {"dados": None, "erro": "", "quando": 0, "ocupada": False} for k in ("clima", "dolar")}
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        c = self.corpo = area.corpo
        c.columnconfigure(0, weight=7, uniform="lado")
        c.columnconfigure(1, weight=5, uniform="lado")
        self._montar_topo()
        self._montar_guia()
        self._montar_indicadores()
        self._montar_hoje()
        self._montar_vendas()
        self._montar_baixo()
        self._tique()

    # ------------------------------------------------------------ montagem
    def _montar_topo(self):
        topo = ttk.Frame(self.corpo)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        f = ttk.Frame(topo)
        f.pack(side="left")
        self.lb_saudacao = ttk.Label(f, font=E.F_PAGINA)
        self.lb_saudacao.pack(anchor="w")
        self.lb_data = ttk.Label(f, style="Suave.TLabel")
        self.lb_data.pack(anchor="w")
        self.bt_buscar = UI.botao(ttk.Button(topo, text="Buscar leads", style="Accent.TButton", command=lambda: self.app.mostrar("buscar")), "buscar", E.BRANCO)
        self.bt_buscar.pack(side="right", padx=(8, 0))
        self.bt_config = UI.botao(ttk.Button(topo, width=0, command=lambda: self.app.configurar("dashboard")), "config", E.TEXTO)
        tooltip(self.bt_config, "Configurar esta tela")
        if acesso.pode_tela("config"):
            self.bt_config.pack(side="right", padx=(8, 0))
        self.ambiente = {"dolar": Ambiente(topo, "dolar", lambda: self._consultar("dolar")), "clima": Ambiente(topo, "nuvem", lambda: self._consultar("clima"))}

    def _montar_guia(self):
        self.q_guia, corpo, cab = cartao(self.corpo, "Comece por aqui", "Ocultar", self._ocultar_guia)
        self.lb_guia = texto(cab, "", E.F_NORMAL, E.TEXTO_SUAVE)
        self.lb_guia.pack(side="left", padx=(10, 0))
        self.f_guia = corpo

    def _montar_indicadores(self):
        self.q_numeros = ttk.Frame(self.corpo)
        self.numeros = {k: Indicador(self.q_numeros, nome, icone, lambda t=tela: self.app.mostrar(t)) for k, nome, icone, tela in self.INDICADORES}

    def _montar_hoje(self):
        self.q_hoje, corpo, cab = cartao(self.corpo, "Agenda")
        self.lb_total = texto(cab, "", E.F_NORMAL, E.TEXTO_SUAVE)
        self.lb_total.pack(side="right")
        self.semana = Semana(corpo, lambda: self._mostrar_lista())
        self.semana.pack(fill="x", pady=(0, 4))
        self.lista = AreaRolavel(corpo, E.BRANCO)
        self.lista.canvas.configure(width=200, height=round(130 * UI.escala(self)))
        self.lista.pack(fill="both", expand=True)
        self.lista.corpo.columnconfigure(0, weight=1)
        self.lista.bind("<Configure>", lambda e: self._mostrar_lista(), add="+")

    def _montar_vendas(self):
        self.q_vendas, corpo, cab = cartao(self.corpo, "Vendas por mês", "Abrir vendas", lambda: self.app.mostrar("vendas"))
        self.lb_vendas = cab.titulo
        self.lb_seis = texto(corpo, "", E.F_PEQUENA, E.TEXTO_SUAVE)
        self.lb_seis.pack(anchor="w")
        self.f_meta = tk.Frame(corpo, bg=E.BRANCO)
        self.f_meta.pack(side="bottom", fill="x")
        tk.Frame(self.f_meta, bg=LINHA, height=1).pack(fill="x", pady=(8, 6))
        linha = tk.Frame(self.f_meta, bg=E.BRANCO)
        linha.pack(fill="x")
        self.lb_meta = texto(linha, "", E.F_NORMAL)
        self.lb_meta.pack(side="left")
        self.lb_pct = texto(linha, "", E.F_NEGRITO)
        self.lk_meta = Link(linha, "Definir meta", lambda: self._ir("metas"), E.TERRACOTA, E.F_NEGRITO)
        self.barra_meta = ttk.Progressbar(self.f_meta, style="Progresso.Horizontal.TProgressbar", maximum=100)
        self.meses = Colunas(corpo)
        self.meses.pack(fill="both", expand=True, pady=(8, 0))

    def _montar_baixo(self):
        self.q_baixo = ttk.Frame(self.corpo)
        self.q_baixo.rowconfigure(0, weight=1)
        self.q_caminho, corpo, _ = cartao(self.q_baixo, "Funil", "Abrir funil", lambda: self.app.mostrar("funil"))
        self.etapas = Barras(corpo, len(funil_dados.ETAPAS) + 1)
        self.etapas.pack(fill="both", expand=True)
        self.q_leads, corpo, cab = cartao(self.q_baixo, "Leads novos")
        texto(cab, "por semana", E.F_NORMAL, E.TEXTO_SUAVE).pack(side="right")
        self.semanas = Colunas(corpo)
        self.semanas.pack(fill="both", expand=True, pady=(4, 0))
        self.q_listas, corpo, cab = cartao(self.q_baixo)
        self.abas = Abas(cab, (("buscas", "Buscas"), ("cidades", "Cidades"), ("categorias", "Categorias")), self._trocar_aba)
        self.abas.pack(side="left")
        self.lk_lado = Link(cab, "", self._lado, E.TERRACOTA, E.F_NEGRITO)
        cab.bind("<Configure>", lambda e: self._ajustar_link())
        tooltip(self.lk_lado, lambda: "Abrir o Histórico" if self.abas.atual == "buscas" else "Contar os leads de todas as buscas" if self.so_ultima else "Contar só os leads da última busca")
        self.buscas, self.ranking = Buscas(corpo, self._abrir_busca), Barras(corpo, 6)

    def _distribuir(self):
        """Mostra os quadros que o perfil alcança. Os da mesma linha dividem a largura."""
        c, guia = self.corpo, bool(self.passos)
        agenda = not guia and any(acesso.pode_tela(t) for t in ("funil", "vendas", "agente"))
        vendas = not guia and acesso.pode_tela("vendas")
        funil = acesso.pode_tela("funil")
        captar = acesso.pode_tela("historico")
        for q in (self.q_guia, self.q_numeros, self.q_hoje, self.q_vendas, self.q_baixo):
            q.grid_forget()
        if guia:
            self.q_guia.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(0, 10))
        else:
            self._em_linha(self.q_numeros, [self.numeros[k] for k, _, _, tela in self.INDICADORES if acesso.pode_tela(tela)], "numeros")
            self.q_numeros.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        if agenda:
            self.q_hoje.grid(row=2, column=0, columnspan=1 if vendas else 2, sticky="nsew", pady=(0, 10), padx=(0, 10 if vendas else 0))
        if vendas:
            self.q_vendas.grid(row=2, column=1, sticky="nsew", pady=(0, 10))
        baixo = [q for q, sim in ((self.q_caminho, funil), (self.q_leads, captar), (self.q_listas, captar)) if sim]
        if baixo:
            self._em_linha(self.q_baixo, baixo, "baixo")
            self.q_baixo.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(0, 10))
        c.rowconfigure(2, weight=3 if agenda else 2 if guia else 0)
        c.rowconfigure(3, weight=2 if baixo else 0)
        # um botão principal por vez: no guia, ele fica no passo da vez
        if acesso.pode_tela("buscar") and not guia:
            if not self.bt_buscar.winfo_manager():
                self.bt_buscar.pack(side="right", padx=(8, 0), before=next((w for w in self.bt_buscar.master.pack_slaves() if w is not self.lb_saudacao.master), None))
        else:
            self.bt_buscar.pack_forget()
        for k in ("dolar", "clima"):
            self.ambiente[k].pack_forget()
        for k in ("dolar", "clima"):
            if self.pref[k] == "1":
                self.ambiente[k].pack(side="right", padx=(18, 6))

    @staticmethod
    def _em_linha(pai, quadros, grupo):
        """Põe os quadros lado a lado, com a mesma largura."""
        for q in pai.winfo_children():
            q.grid_forget()
        for i in range(pai.grid_size()[0]):
            pai.columnconfigure(i, weight=0, uniform="")
        for i, q in enumerate(quadros):
            pai.columnconfigure(i, weight=1, uniform=grupo)
            q.grid(row=0, column=i, sticky="nsew", padx=(10 if i else 0, 0))

    # ------------------------------------------------------------ dados do banco
    def ao_mostrar(self):
        self.empresa, self.pref, self._dia = emitente.obter(), preferencias(), date.today()
        self.passos = inicio_dados.passos()
        self._distribuir()
        if self.passos:
            self._mostrar_guia()
        else:
            self._mostrar_pendencias()
        if acesso.pode_tela("vendas"):
            self._mostrar_vendas()
        if acesso.pode_tela("funil"):
            self.etapas.definir([(nome, n, E.POSITIVO if nome.startswith("Ganhas") else E.LARANJA_ATIVA) for nome, n in inicio_dados.caminho()])
            g = inicio_dados.negociacoes()
            self.numeros["negociacoes"].definir(milhar(g["n"]), f"{qtd(g['atrasadas'], 'ação atrasada', 'ações atrasadas')}" if g["atrasadas"] else
                                                f"{inteiro(g['valor'])} estimados" if g["valor"] else "Nenhuma ação atrasada" if g["n"] else "Nenhuma empresa no funil",
                                                not g["n"], bool(g["atrasadas"]))
        if acesso.pode_tela("historico"):
            semanas, total = inicio_dados.leads_por_semana(), leads.totais()["leads"]
            self.semanas.definir([(dia, n, milhar(n)) for dia, n in semanas])
            self.numeros["leads"].definir(milhar(total), f"{qtd(semanas[-1][1], 'novo', 'novos')} em 7 dias", not total)
            self.recentes = leads.buscas()
            if not self._abas_tocadas:                      # com poucas buscas, as categorias dizem mais
                self.abas.atual = "categorias" if 0 < len(self.recentes) < 3 else "buscas"
                self.abas._pintar()
            self._mostrar_aba()
        self._saudar()
        local = self._local()
        if self.fontes["clima"].get("origem") != local:      # a cidade mudou
            self.fontes["clima"].update(dados=None, erro="", quando=0, origem=local)
        if self.fontes["dolar"].get("origem") != self.pref["fonte_dolar"]:
            self.fontes["dolar"].update(quando=0, origem=self.pref["fonte_dolar"])
        for k in self.fontes:
            self._mostrar_fonte(k)
        self._consultar_vencidas()

    def _mostrar_guia(self):
        for w in self.f_guia.winfo_children():
            w.destroy()
        feitos, da_vez = sum(p["feito"] for p in self.passos), next((p for p in self.passos if not p["feito"]), None)
        self.lb_guia.configure(text=f"{feitos} de {len(self.passos)} passos feitos")
        self.f_guia.columnconfigure(1, weight=1)
        for i in range(self.f_guia.grid_size()[1]):
            self.f_guia.rowconfigure(i, weight=0, uniform="")
        lado = round(38 * UI.escala(self))
        for i, p in enumerate(self.passos):
            self.f_guia.rowconfigure(2 * i + 1, weight=1, uniform="passo")
            tk.Frame(self.f_guia, bg=LINHA, height=1).grid(row=2 * i, column=0, columnspan=3, sticky="ew")
            if p["feito"]:
                UI.icone(self.f_guia, "ok", E.POSITIVO, E.BRANCO, 21).grid(row=2 * i + 1, column=0)
            else:
                texto(self.f_guia, str(i + 1), E.fonte_titulo(16), E.TERRACOTA).grid(row=2 * i + 1, column=0)
            self.f_guia.columnconfigure(0, minsize=lado)
            f = tk.Frame(self.f_guia, bg=E.BRANCO)
            f.grid(row=2 * i + 1, column=1, sticky="ew", padx=(8, 12), pady=7)
            Cortado(f, p["titulo"], E.F_NEGRITO, E.TEXTO).pack(fill="x")
            Cortado(f, p["detalhe"], E.F_PEQUENA, E.TEXTO_SUAVE).pack(fill="x")
            abrir = lambda t=p["tipo"]: self._ir(t)     # noqa: E731
            if p["feito"]:
                w = texto(self.f_guia, "Feito", E.F_NORMAL, E.TEXTO_SUAVE)
            elif p is da_vez:
                w = ttk.Button(self.f_guia, text=p["botao"], style="Accent.TButton", command=abrir)
            else:
                w = Link(self.f_guia, p["botao"], abrir, E.TERRACOTA, E.F_NEGRITO)
            w.grid(row=2 * i + 1, column=2, sticky="e")

    def _ocultar_guia(self):
        inicio_dados.ocultar_passos()
        self.ao_mostrar()

    def _mostrar_pendencias(self):
        self._pendencias, self._sugestoes = inicio_dados.pendencias(), inicio_dados.sugestoes()
        p = self._pendencias
        self.lb_total.configure(text=f"{qtd(p['total'], 'ação', 'ações')} para hoje" if p["total"] else "Nada pendente para hoje")
        self.semana.definir(p["dias"])
        self._mostrar_lista()

    def _mostrar_lista(self):
        """As ações do dia escolhido. Em Hoje, o espaço que sobra mostra os próximos dias e depois as sugestões."""
        if self._pendencias is None:
            return
        s, p, dia = UI.escala(self), self._pendencias, self.semana.escolhido
        cabem = self.lista.winfo_height() / (LINHA_AGENDA * s)
        grupos = []
        if dia:
            data = p["dias"][dia][0]
            grupos.append(("", [i for i in p["proximos"] if i["dia"] == data]))
        else:
            grupos.append(("", p["itens"][:MAX_PENDENCIAS]))
            usado = len(grupos[0][1]) or 1
            for titulo, itens in (("Próximos dias", p["proximos"]), ("Sugestões", self._sugestoes)):
                sobra = int(cabem - usado - .6)
                if itens and sobra > 0:
                    grupos.append((titulo, itens[:sobra]))
                    usado += .6 + len(itens[:sobra])
        if (dia, p["total"], grupos) == self._mostrado:
            return
        self._mostrado = dia, p["total"], grupos
        pai, linha = self.lista.corpo, 0
        for w in pai.winfo_children():
            w.destroy()
        for titulo, itens in grupos:
            if titulo:
                texto(pai, titulo, E.F_NEGRITO_PEQUENA, E.TEXTO_SUAVE).grid(row=linha, column=0, sticky="sw", pady=(round(7 * s), round(2 * s)))
                linha += 1
            for item in itens:
                self._linha(pai, item).grid(row=linha, column=0, sticky="nsew")
                linha += 1
            if not itens:
                f = tk.Frame(pai, bg=E.BRANCO, height=round(LINHA_AGENDA * s))
                f.grid(row=linha, column=0, sticky="ew")
                f.pack_propagate(False)
                UI.selo(f, "ok", E.POSITIVO, E.FUNDO_POSITIVO, E.BRANCO, 30).pack(side="left", padx=(0, 12))
                texto(f, "Nada marcado para este dia" if dia else "Tudo em dia por aqui", E.F_NEGRITO).pack(side="left")
                linha += 1
        resto = len(p["itens"]) - MAX_PENDENCIAS
        if not dia and resto > 0:
            texto(pai, f"Mais {resto}. Resolva as primeiras para ver as próximas.", E.F_PEQUENA, E.TEXTO_SUAVE).grid(row=linha, column=0, sticky="w", pady=6)
        self.lista._agendar_ajuste()

    def _linha(self, pai, item):
        """Uma ação da agenda ou uma sugestão (sem data)."""
        s, sugestao, tarde = UI.escala(self), "quando" not in item, item.get("dias", 0) > 0
        f = tk.Frame(pai, bg=E.BRANCO, height=round(LINHA_AGENDA * s))
        f.grid_propagate(False)
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)
        cor, fundo = (E.NEGATIVO, E.FUNDO_NEGATIVO) if tarde else (E.TEXTO_SUAVE, COLUNA_VAZIA) if sugestao else (E.TERRACOTA, E.SELECAO)
        UI.selo(f, item["icone"], cor, fundo, E.BRANCO, 30).grid(row=0, column=0, padx=(0, 12))
        meio = tk.Frame(f, bg=E.BRANCO)
        meio.grid(row=0, column=1, sticky="ew")
        Cortado(meio, item["titulo"], E.F_NEGRITO, E.TEXTO).pack(fill="x")
        Cortado(meio, item["detalhe"], E.F_PEQUENA, E.TEXTO_SUAVE).pack(fill="x")
        if not sugestao:
            texto(f, item["quando"], E.F_NEGRITO_PEQUENA if tarde else E.F_PEQUENA, E.NEGATIVO if tarde else E.TEXTO_SUAVE).grid(row=0, column=2, sticky="e", padx=(12, 0))
        f.link = Link(f, item["botao"], lambda: self._ir(item["tipo"], item.get("alvo")), E.TERRACOTA, E.F_NEGRITO)
        f.link.sugestao = sugestao
        f.link.configure(anchor="e")
        f.link.grid(row=0, column=3, sticky="e", padx=(12, 2))
        f.columnconfigure(3, minsize=round(130 * s))
        tk.Frame(f, bg=LINHA, height=1).place(relx=0, rely=1, anchor="sw", relwidth=1)
        return f

    def _mostrar_vendas(self):
        v, mes = inicio_dados.vendas_do_mes(), MESES[self._dia.month - 1]
        self.lb_vendas.configure(text="Vendas por mês" if v["todos"] else "Minhas vendas por mês")
        soma, (nome, anterior) = sum(n for _, n in v["meses"]), v["meses"][-2]
        self.lb_seis.configure(text=f"{inteiro(soma)} nos últimos {len(v['meses'])} meses" if soma else f"Nenhuma venda nos últimos {len(v['meses'])} meses")
        self.meses.definir([(m, n, resumido(n)) for m, n in v["meses"]])
        self.numeros["mes"].definir(inteiro(v["mes"]["valor"]), qtd(v["mes"]["n"], "venda", "vendas") + (f", {inteiro(anterior)} em {nome.lower()}" if anterior else ""), not v["mes"]["valor"])
        self.numeros["receber"].definir(inteiro(v["receber"]["valor"]), f"{inteiro(v['atrasado'])} em atraso" if v["atrasado"] else "Nada em atraso", not v["receber"]["valor"], bool(v["atrasado"]))
        self.numeros["orcamentos"].definir(inteiro(v["orcamentos"]["valor"]), f"{v['orcamentos']['n']} em aberto", not v["orcamentos"]["n"])
        for w in (self.lb_pct, self.lk_meta, self.barra_meta):
            w.pack_forget()
        if v["meta"]:
            pct = 100 * v["mes"]["valor"] / v["meta"]
            self.lb_meta.configure(text=f"Meta de {mes}: {inteiro(v['meta'])}", fg=E.TEXTO)
            self.lb_pct.configure(text=f"{int(pct)}%", fg=E.POSITIVO if pct >= 100 else E.TEXTO)
            self.lb_pct.pack(side="right")
            self.barra_meta.configure(value=min(100, pct))
            self.barra_meta.pack(fill="x", pady=(5, 2))
        else:
            self.lb_meta.configure(text=f"Sem meta para {mes}", fg=E.TEXTO_SUAVE)
            if acesso.pode("valores.custo") and vendas_dados.vendedores():
                self.lk_meta.pack(side="right")

    def _trocar_aba(self):
        self._abas_tocadas = True
        self._mostrar_aba()

    def _mostrar_aba(self):
        aba = self.abas.atual
        self.lk_lado.configure(text="Histórico" if aba == "buscas" else "Todas" if self.so_ultima else "Última")
        self._ajustar_link()
        self.ranking.pack_forget()
        self.buscas.pack_forget()
        if aba == "buscas":
            self.buscas.maximo = int(self.pref["linhas"])
            self.buscas.definir(self.recentes)
            return self.buscas.pack(fill="both", expand=True)
        self.ranking.pack(fill="both", expand=True)
        ultima = next((b["id"] for b in self.recentes if b["encontrados"]), None) if self.so_ultima else None
        self.ranking.definir([(nome, n, E.LARANJA_ATIVA) for nome, n in leads.ranking(ultima)[aba]])

    def _ajustar_link(self):
        """O link ao lado das abas só aparece quando cabe e quando muda alguma coisa."""
        cabe = self.abas.master.winfo_width() >= self.abas.winfo_reqwidth() + self.lk_lado.winfo_reqwidth()
        if cabe and (self.abas.atual == "buscas" or len(self.recentes) > 1):
            self.lk_lado.pack(side="right", anchor="n")
        else:
            self.lk_lado.pack_forget()

    def _lado(self):
        if self.abas.atual == "buscas":
            return self.app.mostrar("historico")
        self.so_ultima = not self.so_ultima
        self._mostrar_aba()

    def _abrir_busca(self, busca_id):
        acesso.exigir("leads.usar")
        historico = self.app.tela("historico")
        historico.ao_mostrar()
        historico.tv.selection_set(str(busca_id))
        historico.ver()

    # ------------------------------------------------------------ atalhos
    def _ir(self, tipo, alvo=None):
        """Abre o que resolve a pendência. Contato, ficha e recebimento abrem aqui mesmo, sem trocar de tela."""
        try:
            if tipo == "contato":
                o = funil_dados.obter(alvo)
                if not o["desfecho"]:
                    return self._janela(JanelaContato, o)
            elif tipo == "ficha":
                return Ficha(self, self.app, funil_dados.obter(alvo))
            elif tipo == "receber":
                return self._janela(JanelaReceber, alvo, alvo["cliente"], alvo["numero_pedido"])
            elif tipo == "pedido":
                vendas_dados.obter(alvo)                    # avisa se ele não existe mais, antes de trocar de tela
                self.app.mostrar("vendas")
                return self.app.tela("vendas").abrir(alvo)
            elif tipo in ("aprovar", "respostas"):
                self.app.mostrar("agente")
                return self.app.tela("agente").nb.select(1 if tipo == "aprovar" else 2)
            elif tipo == "metas":
                self.app.mostrar("vendas")
                t = self.app.tela("vendas")
                return t.nb.select(t.vendedores)
            elif tipo == "emitente":
                return self.app.configurar("emitente")
            else:
                return self.app.mostrar(tipo)
        except (funil_dados.ErroFunil, vendas_dados.ErroVenda) as exc:
            E.erro(self, str(exc), "Início")
        self.app.dados_alterados()

    def _janela(self, classe, *args):
        j = classe(self, *args)
        self.wait_window(j)
        if j.mudou:
            self.app.dados_alterados()

    # ------------------------------------------------------------ hora, clima e dólar
    def _agora(self) -> datetime:
        fuso = self.pref["fuso"]
        return datetime.now(ZoneInfo(fuso)) if fuso else datetime.now().astimezone()

    def _saudar(self):
        agora = self._agora()
        saudacao = "Bom dia" if 5 <= agora.hour < 12 else "Boa tarde" if 12 <= agora.hour < 18 else "Boa noite"
        u = acesso.usuario()
        nome = u["nome"].split()[0] if u else self.pref["nome"] or os.environ.get("USERNAME", "")
        self.lb_saudacao.configure(text=f"{saudacao}{', ' + nome if nome else ''}")
        hora = f", {agora:%H:%M}" if self.pref["hora"] == "1" else ""
        self.lb_data.configure(text=f"{DIAS[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]} de {agora.year}{hora}")

    def _tique(self):
        if self.winfo_ismapped():
            if self._dia != date.today():
                self.ao_mostrar()                           # virou o dia com o programa aberto
            self._saudar()
            self._consultar_vencidas()
        E.agendar(self, 5000, self._tique)

    def _local(self) -> tuple:
        """(nome, latitude, longitude): cidade escolhida, sede do emitente ou Cuiabá."""
        e, p = self.empresa, self.pref
        if not p["cidade"] and e["municipio"] and e["uf"] and e["latitude"] and e["longitude"]:
            return f"{e['municipio']}/{e['uf']}", float(e["latitude"]), float(e["longitude"])
        for cidade, uf in ((p["cidade"], p["uf"]), (e["municipio"], e["uf"])):
            for nome, _, lat, lon in busca.municipios().get(uf, {"cidades": []})["cidades"]:
                if simplificar(nome) == simplificar(cidade) and lat is not None:
                    return f"{nome}/{uf}", lat, lon
        return "Cuiabá/MT", -15.596, -56.097

    def _consultar_vencidas(self):
        for k, f in self.fontes.items():
            if self.pref[k] == "1" and time.time() - f["quando"] > int(self.pref["int_" + k]) * 60:
                self._consultar(k)

    def _consultar(self, k):
        f = self.fontes[k]
        if f["ocupada"]:
            return
        origem = f["origem"]
        f.update(ocupada=True, quando=time.time())
        self.ambiente[k].apoio.configure(text="Atualizando…")

        def fim(dados, erro):
            f["ocupada"] = False
            if f["origem"] != origem:                       # a configuração mudou durante a consulta
                return self._consultar(k)
            if dados:
                f["dados"] = {**dados, "hora": f"{datetime.now():%H:%M}"}
            f["erro"] = erro
            self._mostrar_fonte(k)

        if k == "clima":
            def trabalho(*_):
                return indicadores.clima(*origem[1:])
        else:
            chave = cofre.obter(cofre.AWESOMEAPI)

            def trabalho(*_):
                return indicadores.dolar(origem, chave)
        Tarefa(self, trabalho, None, lambda d: fim(d, ""), lambda exc: fim(None, str(exc)))

    def _mostrar_fonte(self, k):
        f, a = self.fontes[k], self.ambiente[k]
        d, cidade = f["dados"], self.fontes["clima"]["origem"][0]
        nome = f"Clima em {cidade}" if k == "clima" else d["titulo"] if d else "Dólar (USD/BRL)"
        a.valor.configure(text=d["valor"] if d else "—")
        apoio = cidade.split("/")[0] + (f", máx {d['maxima']}" if d else "") if k == "clima" else d["curto"] if d else "Dólar"
        a.apoio.configure(text=apoio + (" · sem conexão" if f["erro"] and not d else ""))
        a.detalhe = "\n".join(t for t in (nome, d and d["detalhe"], f["erro"] and f"Falha ao atualizar. {f['erro']}", d and f"{d['fonte']}, às {d['hora']}",
                                          "Clique para atualizar") if t)
        if k == "clima":
            a.icone("nuvem" if not d else "lua" if d["desenho"] == "sol" and not d["dia"] else d["desenho"])
        else:
            v = d and d["variacao"]
            a.variacao.configure(text="" if v is None else f"{'▲' if v > 0 else '▼' if v < 0 else '■'} {indicadores.num(abs(v))}%",
                                 fg=E.POSITIVO if (v or 0) > 0 else E.NEGATIVO if (v or 0) < 0 else E.TEXTO_SUAVE)
