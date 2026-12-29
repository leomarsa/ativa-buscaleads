"""Mascote do Copiloto IA: o robô no pé do menu. Flutua, pisca, acompanha o ponteiro e mostra balões com dados do programa."""
import math
import random
import time
import tkinter as tk
from datetime import date, datetime

import acesso
import agente_dados
import boas_vindas
import database
import disparos
import estilo as E
import funil_dados
import marketing_dados
import paths
import ui_icons as UI

QUADRO_MS, PARADO_MS = 50, 600
ALTURA_MAX, ALTURA_MIN, CABECA_MAX, CABECA_MIN = 96, 58, 42, 16         # em pixels a 96 dpi
FOLGA = 12                              # espaço para flutuar e para a sombra
DURACAO = 12                            # segundos de cada balão
CIANO = (0, 255, 255, 255)
OLHOS = ((163, 161), (273, 175))        # centro dos olhos em copiloto_visor.png
CABECA = (55, 0, 430, 302)              # recorte da cabeça na mesma imagem
CORPO = ((0, 226), (22, 231), (33, 246), (50, 264), (85, 282), (125, 290), (230, 298), (250, 302), (0, 302))     # mão e pescoço que sobram no recorte
PISCAR = ("meio", "fechado", "fechado", "meio")

DICAS = {
    "dashboard": "Aqui fica o que há para hoje. Clique na ação ao lado para resolver.",
    "agente": "Programe uma busca e eu monto a lista e preparo as boas-vindas. Só envio o que você aprovar.",
    "buscar": "Escolha o tipo de negócio e a cidade. Dá para repetir essa busca sozinho no Copiloto IA.",
    "fornecedores": "Use o botão direito em uma empresa para levar ao funil, à lista ou ao cadastro.",
    "funil": "Depois de cada conversa, registre o contato e marque a próxima ação.",
    "clientes": "Digite o CNPJ e clique em Buscar CNPJ para preencher a ficha.",
    "vendas": "Comece pelo orçamento. Quando o cliente aprovar, confirme, e ele vira pedido.",
    "produtos": "Com custo e preço preenchidos, a ficha mostra a margem.",
    "servicos": "Os serviços marcados para o funil aparecem ao abrir uma negociação.",
    "campanhas": "Só recebe campanha quem autorizou. Comece pelo primeiro contato.",
    "marketing": "Um material pronto pode virar campanha com um clique.",
    "whatsapp": "Clique em Testar conexão para conferir se está tudo certo.",
    "historico": "Dois cliques reabrem os resultados de uma busca.",
    "usuarios": "Cada pessoa entra com a própria senha e vê só o que o perfil dela permite.",
    "config": "Faça um backup de vez em quando, na aba Backup e migração.",
}


def novidades() -> list:
    """[(frase, tela)] com o que há para hoje, do mais importante para o menos."""
    hoje, r = date.today().isoformat(), []
    contatos = sum(1 for o in funil_dados.abertas() if o["acao_data"] and o["acao_data"] <= hoje)
    if contatos:
        r.append((f"Você tem {contatos} {'contato' if contatos == 1 else 'contatos'} do funil para fazer hoje.", "funil"))
    aprovar = boas_vindas.contagem()["Para aprovar"]
    if aprovar:
        r.append((f"{'Há 1 mensagem' if aprovar == 1 else f'Há {aprovar} mensagens'} de boas-vindas para você aprovar.", "agente"))
    campanha = disparos.em_andamento()
    if campanha:
        r.append((f"A campanha \"{campanha['nome']}\" está em andamento.", "campanhas"))
    t = agente_dados.primeira() if agente_dados.ligado() else None
    if t and t["proxima"][:10] <= hoje:
        r.append((f"Hoje às {t['proxima'][11:]} eu faço a tarefa \"{t['nome']}\".", "agente"))
    elif t:
        r.append((f"Minha próxima tarefa é em {t['proxima'][8:10]}/{t['proxima'][5:7]}, às {t['proxima'][11:]}: \"{t['nome']}\".", "agente"))
    else:
        r.append(("Posso fazer suas buscas sozinho. Quer programar uma tarefa?", "agente"))
    return [(frase, tela) for frase, tela in r if acesso.pode_tela(tela)]


class Desenho:
    """Gera os quadros do robô no tamanho pedido e guarda os que já foram usados."""

    def __init__(self, raiz):
        from PIL import Image
        self.raiz, self.altura, self.cabeca, self._quadros = raiz, 0, False, {}
        self.imagens = {}
        for nome in ("copiloto", "copiloto_visor"):
            with Image.open(paths.ASSETS / f"{nome}.png") as img:
                self.imagens[nome] = img.convert("RGBA")

    def ajustar(self, altura: int, cabeca: bool):
        if (altura, cabeca) != (self.altura, self.cabeca):
            self.altura, self.cabeca = altura, cabeca
            self._quadros.clear()

    def quadro(self, olhos: str, olhar=(0, 0), quarto=0, giro=0):
        """olhos: sorriso, abertos, meio, fechado ou piscada. quarto: deslocamento vertical, em quartos de pixel."""
        if olhos == "sorriso":
            olhar = (0, 0)
        chave = olhos, olhar, quarto, giro
        if chave not in self._quadros:
            if len(self._quadros) > 400:
                self._quadros.clear()
            self._quadros[chave] = self._gerar(*chave)
        return self._quadros[chave]

    def _gerar(self, olhos, olhar, quarto, giro):
        from PIL import Image, ImageDraw, ImageTk
        img = self.imagens["copiloto"] if olhos == "sorriso" else self._com_olhos(olhos, olhar)
        if self.cabeca:
            img = img.crop(CABECA)
            ImageDraw.Draw(img).polygon(CORPO, fill=(0, 0, 0, 0))
        img = img.convert("RGBa")                               # sem isto a borda escurece ao reduzir
        if giro:                                                # com margem nos lados, para a inclinação não cortar as orelhas
            largo = Image.new("RGBa", (img.width + 80, img.height))
            largo.paste(img, (40, 0))
            img = largo.rotate(giro, Image.Resampling.BICUBIC, center=(largo.width / 2, largo.height * .9))
        k = img.height / self.altura
        folga = math.ceil(k)
        base = Image.new("RGBa", (img.width, img.height + 2 * folga))
        base.paste(img, (0, folga))
        topo = folga - quarto * k / 4
        img = base.resize((round(img.width / k), self.altura + 1), Image.Resampling.LANCZOS, box=(0, topo, img.width, min(base.height, topo + img.height + k)))
        return ImageTk.PhotoImage(img.convert("RGBA"), master=self.raiz)

    def _com_olhos(self, olhos, olhar):
        from PIL import Image, ImageDraw, ImageFilter
        img = self.imagens["copiloto_visor"].copy()
        luz = Image.new("RGBA", img.size, CIANO[:3] + (0,))
        for lado, (x, y) in enumerate(OLHOS):
            altura = {"abertos": 23, "meio": 11, "fechado": 4}.get(olhos, 4 if lado else 23)
            olho = Image.new("RGBA", (160, 160), CIANO[:3] + (0,))
            largura = 16 if altura > 4 else 25
            ImageDraw.Draw(olho).rounded_rectangle((80 - largura * 2, 80 - altura * 2, 80 + largura * 2, 80 + altura * 2), min(largura, altura) * 2, fill=CIANO)
            olho = olho.rotate(-8, Image.Resampling.BICUBIC).resize((80, 80), Image.Resampling.LANCZOS)
            luz.alpha_composite(olho, (x - 40 + olhar[0], y - 40 + olhar[1]))
        brilho = luz.filter(ImageFilter.GaussianBlur(7))
        brilho.putalpha(brilho.getchannel("A").point(lambda a: a * .55))
        img.alpha_composite(brilho)
        img.alpha_composite(luz)
        return img


class Mascote(tk.Canvas):
    """Ocupa a sobra do menu, entre os grupos: diminui, mostra só a cabeça ou some, sem empurrar os itens."""

    def __init__(self, pai, app):
        super().__init__(pai, bg=E.FUNDO, width=1, height=1, highlightthickness=0, bd=0)
        self.app, self.desenho = app, Desenho(app)
        self.balao, self._resta, self._clique, self._saudou = None, 0, 0, False
        self._inicio = self._antes = time.monotonic()
        self._piscar, self._passo_piscar = self._inicio + 3, None
        self._sorrir_ate = self._piscada_ate = self._acenar_ate = 0
        self._sobre, self._mostrado, self.tamanho = False, None, 0
        self._sombra = self.create_oval(0, 0, 0, 0, fill="#E6E2D8", outline="", state="hidden")
        self._robo = self.create_image(0, 0, anchor="n", state="hidden")
        self.tag_bind(self._robo, "<Enter>", lambda e: self._entrou(True))
        self.tag_bind(self._robo, "<Leave>", lambda e: self._entrou(False))
        self.tag_bind(self._robo, "<Button-1>", lambda e: self.clicar())
        self.tag_bind(self._robo, "<Button-3>", self._menu)
        self.bind("<Configure>", lambda e: self._ajustar())
        E.agendar(self, PARADO_MS, self._animar)

    # ------------------------------------------------------------ tamanho
    def visivel(self) -> bool:
        return database.obter_config("mascote", "1") == "1"

    def atualizar(self):
        """Depois de mudar a opção em Configurações."""
        self._ajustar()
        if not self.visivel():
            self.fechar_balao()

    def _ajustar(self):
        s, larg = UI.escala(self), self.winfo_width()
        livre = self.winfo_height() / s - 2 * FOLGA
        recolhido = larg < 100 * s
        if not self.visivel():
            altura = 0
        elif livre >= ALTURA_MIN and not recolhido:
            altura = min(ALTURA_MAX, livre)
        else:
            altura = min(CABECA_MAX, livre + 2 * FOLGA - 4)
            altura = altura if altura >= CABECA_MIN else 0
        self.tamanho = round(altura * s)
        for item in (self._robo, self._sombra):
            self.itemconfigure(item, state="normal" if self.tamanho else "hidden")
        if self.tamanho:
            self.desenho.ajustar(self.tamanho, altura <= CABECA_MAX)
            self._mostrado = None
            self._desenhar()
        self._por_balao()

    # ------------------------------------------------------------ animação
    def _animar(self):
        agora = time.monotonic()
        passou, self._antes = agora - self._antes, agora
        visivel = self.winfo_viewable() and self.app.state() != "iconic"
        if visivel:
            if not self._saudou:
                self._saudou = True
                E.agendar(self, 900, self.saudar)
            if self.balao:
                self._resta -= passou
                if self._resta <= 0:
                    self.fechar_balao()
            if self.tamanho:
                self._desenhar()
        E.agendar(self, QUADRO_MS if visivel and self.tamanho else PARADO_MS, self._animar)

    def _desenhar(self):
        agora, s = time.monotonic(), UI.escala(self)
        onda = math.sin((agora - self._inicio) * 2 * math.pi / 3.8)
        amplitude = (3 if self.tamanho > CABECA_MAX * s else 1.5 if self.tamanho > 30 * s else .5) * s
        quartos = round((onda + 1) * amplitude * 4)                  # em quartos de pixel, para flutuar sem tremer
        giro = round(4 * math.sin((self._acenar_ate - agora) * 9)) if agora < self._acenar_ate else 0
        estado = self._olhos(agora), self._olhar(agora), quartos, giro
        if estado == self._mostrado:
            return
        self._mostrado = estado
        olhos, olhar, _, _ = estado
        self.itemconfigure(self._robo, image=self.desenho.quadro(olhos, olhar, quartos % 4, giro))
        x, base = self.winfo_width() / 2, self._base()
        self.coords(self._robo, x, base - self.tamanho - round(2 * amplitude) + quartos // 4)
        meia = self.tamanho * (.17 + .05 * onda)                     # a sombra encolhe quando o robô sobe
        self.coords(self._sombra, x - meia, base + 1 * s, x + meia, base + 5 * s)

    def _base(self) -> int:
        """Onde fica o chão do robô, para o conjunto ficar no meio da sobra do menu."""
        return (self.winfo_height() + self.tamanho) // 2 + round(1 * UI.escala(self))

    def _olhos(self, agora) -> str:
        if agora < self._piscada_ate:
            return "piscada"
        if self._passo_piscar is None and agora >= self._piscar:
            self._passo_piscar = 0
        if self._passo_piscar is not None:
            self._passo_piscar += 1
            if self._passo_piscar <= len(PISCAR):
                return PISCAR[self._passo_piscar - 1]
            self._passo_piscar, self._piscar = None, agora + random.uniform(2.5, 6)
        return "sorriso" if self._sobre or agora < self._sorrir_ate else "abertos"

    def _olhar(self, agora) -> tuple:
        if self.app.agente.executando or self.app.tela_buscando():   # trabalhando: percorre de um lado a outro
            return round(2 * math.sin((agora - self._inicio) * 2.6)) * 7, 4
        x, y = self.winfo_pointerxy()
        if x < 0:
            return 0, 0
        dx, dy = x - self.winfo_rootx() - self.winfo_width() / 2, y - self.winfo_rooty() - self.winfo_height() / 2
        d = max(1, math.hypot(dx, dy))
        forca = min(1, d / 250)
        return round(2 * forca * dx / d) * 7, round(2 * forca * dy / d) * 6

    def _entrou(self, sim):
        self._sobre = sim
        self.configure(cursor="hand2" if sim else "")

    # ------------------------------------------------------------ conversa
    def saudar(self):
        frase, tela = (novidades() or [("Que bom ter você aqui.", None)])[0]
        self._acenar_ate = time.monotonic() + 1.4
        self.dizer(f"{marketing_dados.periodo(datetime.now().hour)}! {frase}", tela)

    def clicar(self):
        """Cada clique mostra a próxima novidade e, no fim, uma dica da tela aberta."""
        self._piscada_ate = time.monotonic() + .35
        frases = novidades()
        if self.app.tela_atual in DICAS:
            frases.append((DICAS[self.app.tela_atual], None))
        self.dizer(*(frases or [("Clique em um item do menu para começar.", None)])[self._clique % max(1, len(frases))])
        self._clique += 1

    def dizer(self, frase: str, tela: str = None, alegre=True):
        """Balão à direita do robô. Clicar nele abre a tela indicada."""
        if not self.visivel() or not self.tamanho or self.app.entrada:
            return
        self.fechar_balao()
        if alegre:
            self._sorrir_ate = time.monotonic() + 2.5
        s = UI.escala(self)
        b = self.balao = tk.Frame(self.app, bg=E.BRANCO, highlightthickness=1, highlightbackground=E.BORDA_CAMPO)
        x = tk.Label(b, text="×", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, cursor="hand2", padx=4, pady=0)
        x.pack(side="right", anchor="n", padx=(0, 2))
        x.bind("<Button-1>", lambda e: self.fechar_balao())
        partes = [tk.Label(b, text=frase, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL, justify="left", wraplength=round(250 * s))]
        tela = tela if tela and acesso.pode_tela(tela) else None
        if tela:
            nome = self.app.nome_da_tela(tela)
            partes.append(tk.Label(b, text=f"Abrir {nome}", bg=E.BRANCO, fg=E.TERRACOTA, font=E.F_NEGRITO_PEQUENA))
        for n, lb in enumerate(partes):
            lb.pack(anchor="w", padx=(12, 4), pady=(7 if n == 0 else 0, 8 if n == len(partes) - 1 else 2))
        for w in (b, *partes):
            w.bind("<Button-1>", lambda e: self._abrir(tela))
            if tela:
                w.configure(cursor="hand2")
        self._resta = DURACAO
        self._por_balao()

    def _por_balao(self):
        if not self.balao:
            return
        if not self.tamanho:
            return self.fechar_balao()
        s = UI.escala(self)
        lat = self.master
        direita = lat.winfo_rootx() - self.app.winfo_rootx() + lat.winfo_width()
        meio = self.winfo_rooty() - self.app.winfo_rooty() + self._base() - self.tamanho // 2
        # começa junto do robô, ainda dentro do menu, para cobrir o mínimo da tela. Só com a cabeça não há espaço: cobriria os itens
        x = direita - round(6 * s) if self.desenho.cabeca else min(direita - round(6 * s), direita - lat.winfo_width() // 2 + round(self.tamanho * .5) + round(4 * s))
        self.balao.place(x=x, y=meio, anchor="w")
        self.balao.lift()

    def _abrir(self, tela):
        self.fechar_balao()
        if tela:
            self.app.mostrar(tela)

    def fechar_balao(self):
        if self.balao:
            self.balao.destroy()
            self.balao = None

    def _menu(self, ev):
        m = tk.Menu(self, tearoff=0)
        if acesso.pode_tela("agente"):
            m.add_command(label="Abrir Copiloto IA", command=lambda: self._abrir("agente"))
        m.add_command(label="Ocultar o robô", command=self.ocultar)
        m.tk_popup(ev.x_root, ev.y_root)

    def ocultar(self):
        database.salvar_config("mascote", "0")
        self.atualizar()
        self.app.avisar("Robô oculto. Para mostrar de novo: Configurações > Geral")


def imagem(pai, altura: int, olhos="sorriso"):
    """O robô parado, para telas vazias. altura a 96 dpi."""
    d = Desenho(pai._root())
    d.ajustar(round(altura * UI.escala(pai)), False)
    return d.quadro(olhos)
