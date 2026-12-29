"""AtivaBuscaLEADs: busca de leads no Google Maps. Janela principal."""
import os
import sys
import tkinter as tk
import traceback
from datetime import datetime
from tkinter import messagebox, ttk

import acesso
import acesso_tela
import agente
import agente_tela
import busca
import campanhas
import catalogo
import clientes
import configuracoes
import creditos
import dashboard
import database
import estilo as E
import fila
import funil
import funil_dados
import leads
import marketing
import mascote
import paths
import relatorios
import sobre
import telas
import ui_icons as UI
import usuarios
import vendas
import whatsapp
from carregamento import TelaCarregamento
from responsive_layout import ResponsiveLayoutManager, tooltip

VERSAO = "1.19.0"
MENU = (("dashboard", "Dashboard", dashboard.TelaDashboard), ("agente", "Copiloto IA", agente_tela.TelaAgente),
        ("relatorios", "Relatórios", relatorios.TelaRelatorios),
        ("buscar", "Buscar leads", telas.TelaBusca),
        ("fornecedores", "Meus leads", telas.TelaLeads), ("funil", "Funil", funil.TelaFunil),
        ("clientes", "Clientes", clientes.TelaClientes),
        ("vendas", "Vendas", vendas.TelaVendas),
        ("produtos", "Produtos", catalogo.TelaProdutos), ("servicos", "Serviços", catalogo.TelaServicos),
        ("campanhas", "Campanhas", campanhas.TelaCampanhas), ("marketing", "Marketing", marketing.TelaMarketing),
        ("whatsapp", "WhatsApp Connect", whatsapp.TelaWhatsApp),
        ("historico", "Histórico", telas.TelaHistorico), ("config", "Configurações", configuracoes.TelaConfig),
        ("usuarios", "Usuários e perfis", usuarios.TelaUsuarios), ("info", "Sobre", None))              # abre em uma janela, sem trocar de tela
# Ordem do menu, seguindo o trabalho. O último grupo fica no pé do menu. "conta" é a pessoa conectada.
GRUPOS = (("", ("dashboard", "agente", "relatorios")), ("Captar", ("buscar", "fornecedores", "historico")), ("Vender", ("funil", "vendas", "clientes", "produtos", "servicos")),
          ("Divulgar", ("campanhas", "marketing")), ("Sistema", ("whatsapp", "config", "usuarios", "info", "conta", "sair")))


class App(tk.Tk):
    versao = VERSAO

    def __init__(self, minimizado=False):
        super().__init__(className="AtivaBuscaLEADs")
        self.withdraw()
        self.title("AtivaBuscaLEADs")
        self._encerrando = False
        self._telas, self._aviso, self.layout, self.tela_atual = {}, None, None, ""
        self.entrada = None             # tela de entrada, enquanto ninguém entrou
        self._icone()
        carregando = TelaCarregamento(self, VERSAO)
        carregando.etapa("Aplicando o visual…", 5)
        E.aplicar_estilo(self)
        carregando.etapa("Abrindo o banco de dados…", 15)
        database.inicializar()
        self.fila = fila.Fila(self)
        self.agente = agente.Agente(self)
        self._lateral_recolhida = database.obter_config("menu_recolhido") == "1"
        carregando.etapa("Montando a interface…", 30)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._montar_lateral()
        self.area = ttk.Frame(self, padding=(10, 8, 10, 0))
        self.area.grid(row=0, column=1, sticky="nsew")
        self.area.columnconfigure(0, weight=1)
        self.area.rowconfigure(0, weight=1)
        self._montar_rodape()
        self.layout = ResponsiveLayoutManager(self, database.obter_config("densidade", "Automático"),
                                              lambda modo: database.salvar_config("densidade", modo))
        self._atualizar_lateral()
        self.protocol("WM_DELETE_WINDOW", self.sair)
        self._sobre = None
        if acesso.ativo():              # as telas são montadas depois da entrada, com as permissões de quem entrou
            self.bloquear()
        else:
            for n, (chave, rotulo, _) in enumerate(MENU):
                carregando.etapa(f"Preparando {rotulo}…", 40 + 60 * n // len(MENU))
                if chave != "info":
                    self.tela(chave)
            self.liberar()
        carregando.etapa("Pronto", 100)
        carregando.destroy()
        escala = max(1.0, self.winfo_fpixels("1i") / 96)        # abaixo disso, com o menu aberto, há textos cortados
        self.minsize(min(round(1160 * escala), self.winfo_screenwidth()), min(round(600 * escala), self.winfo_screenheight() - 60))
        self.geometry("1280x720")
        if minimizado:                  # aberto pelo Agendador do Windows: ocupa a tela só quando a pessoa clicar
            self._ao_restaurar = self.bind("<Map>", self._restaurou)
            self.iconify()
        else:
            self.deiconify()
            self._ampliar()

    def _restaurou(self, ev):
        if ev.widget is self:
            self.unbind("<Map>", self._ao_restaurar)
            self.after_idle(self._ampliar)

    def _ampliar(self):
        try:
            self.state("zoomed")
        except tk.TclError:             # fora do Windows
            pass

    def _icone(self):
        try:
            if sys.platform == "win32":
                self.iconbitmap(default=str(paths.ASSETS / "icone.ico"))
            else:
                self._img_icone = tk.PhotoImage(master=self, file=str(paths.ASSETS / "icone.png"))
                self.iconphoto(True, self._img_icone)
        except tk.TclError:
            pass                        # sem o ícone o programa funciona igual

    # ------------------------------------------------------------ estrutura
    def _montar_lateral(self):
        lat = self._lateral = tk.Frame(self, bg=E.FUNDO, width=236)
        lat.grid(row=0, column=0, rowspan=2, sticky="ns")
        lat.pack_propagate(False)
        tk.Frame(lat, bg=E.BORDA, width=1).place(relx=1, rely=0, relheight=1, anchor="ne")
        topo = tk.Frame(lat, bg=E.FUNDO)
        topo.pack(fill="x", padx=(12, 9), pady=(12, 10))
        self._img_marca = UI.marca(self, round(28 * UI.escala(self)))
        self._marca = tk.Label(topo, image=self._img_marca, bg=E.FUNDO, bd=0)
        self._nome = tk.Frame(topo, bg=E.FUNDO)
        self._partes_nome = [tk.Label(self._nome, text=texto, fg=E.MARINHO, bg=E.FUNDO, bd=0, padx=0) for texto in ("ativa", "BuscaLEADs")]
        for lb in self._partes_nome:
            lb.pack(side="left")
        self._toggle = UI.icone(topo, "menu", E.TEXTO_SUAVE, E.FUNDO, 17)
        self._toggle.configure(cursor="hand2")
        self._toggle.bind("<Button-1>", lambda e: self._alternar_lateral())
        tooltip(self._toggle, "Recolher ou expandir menu")
        rotulos = {chave: rotulo for chave, rotulo, _ in MENU} | {"conta": "Conta", "sair": "Sair"}
        self.nav, self._titulos, self._grupos = {}, [], []
        for titulo, chaves in GRUPOS:
            grupo = tk.Frame(lat, bg=E.FUNDO)
            self._grupos.append((grupo, chaves))
            if titulo:
                linha = tk.Frame(grupo, bg=E.BORDA, height=1)
                self._titulos.append((tk.Label(grupo, text=titulo, fg=E.TEXTO_SUAVE, bg=E.FUNDO, bd=0, anchor="w"), linha))
            for chave in chaves:
                self.nav[chave] = self._botao_nav(grupo, chave, rotulos[chave], {"sair": self.sair, "conta": self._menu_conta}.get(chave) or (lambda c=chave: self.mostrar(c)))
        self.mascote = mascote.Mascote(lat, self)
        self._com_titulos = None
        self._montar_menu()
        lat.bind("<Configure>", lambda e: self._ajustar_titulos())

    def _montar_menu(self):
        """Mostra só os itens que a pessoa conectada pode abrir."""
        u = acesso.usuario()
        self.nav["conta"].rotulo = u["nome"].split()[0][:18] if u else "Conta"
        for grupo, chaves in self._grupos:
            grupo.pack_forget()
            for chave in chaves:
                self.nav[chave].pack_forget()
            visiveis = [c for c in chaves if (u is not None if c == "conta" else acesso.pode_tela(c))]
            for chave in visiveis:
                self.nav[chave].pack(fill="x", pady=1)
            if visiveis:
                ultimo = grupo is self._grupos[-1][0]
                grupo.pack(side="bottom" if ultimo else "top", fill="x", padx=8, pady=(0, 8 if ultimo else 0))
        self.mascote.pack_forget()
        self.mascote.pack(fill="both", expand=True, padx=1)     # fica com a sobra entre os grupos
        self._atualizar_lateral()

    def _botao_nav(self, pai, chave, rotulo, acao):
        lado = round(18 * UI.escala(self))
        b = ttk.Button(pai, style="Nav.TButton", compound="left", command=acao, cursor="hand2",
                       image=(UI.imagem(self, chave, E.TEXTO_SUAVE, lado), "selected", UI.imagem(self, chave, E.TERRACOTA, lado)))
        b.rotulo = rotulo
        tooltip(b, rotulo, lambda: self._lateral_recolhida)
        return b

    def _alternar_lateral(self):
        self._lateral_recolhida = not self._lateral_recolhida
        database.salvar_config("menu_recolhido", int(self._lateral_recolhida))
        self._atualizar_lateral()

    def _atualizar_lateral(self):
        """Também chamado por responsive_layout quando a densidade muda."""
        recolhida = self._lateral_recolhida
        if self.layout is None:         # primeira chamada, de dentro do próprio gestor: ajustado logo depois
            return
        compacto, escala = self.layout.atual == "Compacto", UI.escala(self)
        largura = 58 if recolhida else 204 if compacto else 240
        self._lateral.configure(width=round(largura * escala))
        lado, acima, abaixo = {"Compacto": (14, 8, 0), "Normal": (22, 14, 2)}.get(self.layout.atual, (28, 18, 4))
        self.area.configure(padding=(lado, acima, lado, abaixo))
        for w in (self._marca, self._nome, self._toggle):
            w.pack_forget()
        if recolhida:
            self._marca.pack(pady=(0, 10))
            self._toggle.pack()
        else:
            for lb, fonte in zip(self._partes_nome, (E.FONTE_TITULO, E.FONTE_LEVE)):
                lb.configure(font=(fonte, 12 if compacto else 15))
            self._marca.pack(side="left", padx=(0, 7))
            self._nome.pack(side="left")
            self._toggle.pack(side="right")
        fonte, folga = {"Compacto": (10, 4), "Normal": (10, 6)}.get(self.layout.atual, (11, 8))
        st = ttk.Style(self)
        self._folga = self._folga_max = folga
        st.configure("Nav.TButton", font=E.fonte(fonte), padding=(10, folga), anchor="center" if recolhida else "w")
        st.map("Nav.TButton", font=[("selected", E.fonte(fonte, "bold"))])
        for b in self.nav.values():
            b.configure(text="" if recolhida else "   " + b.rotulo)
        for titulo, _ in self._titulos:
            titulo.configure(font=E.fonte_titulo(fonte))
        self._com_titulos = None
        self.after_idle(self._ajustar_titulos)

    def _ajustar_titulos(self):
        """Nomes dos grupos no menu aberto; linhas no menu recolhido ou quando a janela é baixa demais para os nomes.
        Os itens ficam mais juntos quando é preciso, para nenhum sumir e o mascote ter lugar."""
        altura = self._lateral.winfo_height()
        if altura <= 1 or self.layout is None:
            return
        escala = UI.escala(self)
        topo, base = round((8 if self.layout.atual == "Compacto" else 14) * escala), round(3 * escala)
        itens = [b.winfo_reqheight() + 2 - 2 * self._folga for b in self.nav.values() if b.winfo_manager()]        # altura sem a folga
        titulos = [par for par in self._titulos if par[0].master.winfo_manager()]
        nomes = sum(t.winfo_reqheight() + topo + base for t, _ in titulos)
        marca = self._marca.master.winfo_reqheight() + 30       # com as margens do topo e do pé
        maior, robo = self._folga_max, round(30 * escala) if self.mascote.visivel() else 0
        opcoes = [(True, 6, f, nomes) for f in range(maior, maior - 3, -1)] if not self._lateral_recolhida else []
        opcoes += [(False, vao, f, len(titulos) * (2 * vao + 1) * escala) for vao, f in [(6, f) for f in range(maior, 0, -1)] + [(1, 1), (1, 0)]]
        cabe = [o for o in opcoes if marca + sum(itens) + 2 * o[2] * len(itens) + o[3] + robo <= altura]
        com_titulos, vao, folga, _ = (cabe or opcoes[-1:])[0]
        if (com_titulos, vao, folga) == self._com_titulos:
            return
        self._com_titulos = com_titulos, vao, folga
        if folga != self._folga:
            self._folga = folga
            ttk.Style(self).configure("Nav.TButton", padding=(10, folga))
        for titulo, linha in titulos:
            primeiro = next(b for b in titulo.master.pack_slaves() if isinstance(b, ttk.Button))
            sai, entra = (linha, titulo) if com_titulos else (titulo, linha)
            sai.pack_forget()
            entra.pack(fill="x", padx=round(10 * escala), pady=(topo, base) if com_titulos else round(vao * escala), before=primeiro)

    def _montar_rodape(self):
        r = self._rodape = tk.Frame(self, bg=E.FUNDO)
        r.grid(row=1, column=1, sticky="ew")
        tk.Frame(r, bg=E.BORDA, height=1).pack(fill="x")
        tk.Label(r, text="●", fg=E.POSITIVO, bg=E.FUNDO, font=E.F_PEQUENA).pack(side="left", padx=(16, 5), pady=3)
        self.lb_rodape = tk.Label(r, text="", fg=E.TEXTO_SUAVE, bg=E.FUNDO, font=E.F_PEQUENA)
        self.lb_rodape.pack(side="left")
        self.lb_dados = tk.Label(r, fg=E.TEXTO_SUAVE, bg=E.FUNDO, font=E.F_PEQUENA)
        self.lb_dados.pack(side="right", padx=16)
        credito = tk.Frame(r, bg=E.FUNDO)
        credito.pack(expand=True)
        tk.Label(credito, text="Desenvolvido por", fg=E.TEXTO_SUAVE, bg=E.FUNDO, font=E.F_PEQUENA).pack(side="left", padx=2, pady=3)
        sobre.Link(credito, creditos.DESENVOLVEDOR, lambda: self.mostrar("info"), E.NOITE, E.F_NEGRITO_PEQUENA).pack(side="left", padx=2, pady=3)
        self._partes_rodape = ()
        r.bind("<Configure>", lambda e: self._ajustar_rodape(e.width))
        self._rodape_padrao()

    def _ajustar_rodape(self, largura):
        """Em janela estreita, saem do rodapé o caminho e depois o tamanho do banco."""
        partes = self._partes_rodape[0 if largura > 1250 else 1:]
        self.lb_dados.configure(text="  ·  ".join(partes if largura > 900 else partes[:1] + partes[-1:]))

    def _rodape_padrao(self):
        self._aviso = None
        self.lb_rodape.configure(text="Banco conectado · SQLite local")

    # ------------------------------------------------------------ usado pelas telas
    def tela(self, chave):
        if chave not in self._telas:
            classe = next(c for k, _, c in MENU if k == chave)
            t = self._telas[chave] = classe(self.area, self)
            t.grid(row=0, column=0, sticky="nsew")
            t.grid_remove()
        return self._telas[chave]

    def mostrar(self, chave):
        if chave == "info":
            return self.abrir_sobre()
        if chave in acesso.TELAS:
            acesso.exigir(acesso.TELAS[chave])
        nova = self.tela(chave)
        self.tela_atual = chave
        for t in self._telas.values():
            if t is not nova:
                t.grid_remove()
        nova.grid()
        for k, b in self.nav.items():
            b.state(["selected" if k == chave else "!selected"])
        if hasattr(nova, "ao_mostrar"):
            nova.ao_mostrar()

    @staticmethod
    def nome_da_tela(chave) -> str:
        return next(rotulo for k, rotulo, _ in MENU if k == chave)

    def tela_buscando(self) -> bool:
        return "buscar" in self._telas and self._telas["buscar"].buscando

    # ------------------------------------------------------------ entrada e troca de usuário
    def bloquear(self):
        """Fecha as telas e pede o usuário e a senha. O Copiloto e os envios já liberados continuam."""
        acesso.sair()
        self._descartar_telas()
        if self._sobre:
            self._sobre.fechar()
        self.mascote.fechar_balao()
        if self.entrada:
            self.entrada.destroy()
        self.entrada = acesso_tela.TelaEntrada(self, self.liberar)
        self.entrada.grid(row=0, column=0, rowspan=2, columnspan=2, sticky="nsew")
        for w in (self._lateral, self.area, self._rodape):
            w.grid_remove()

    def liberar(self):
        """Depois da entrada, ou direto quando não há usuários cadastrados."""
        if self.entrada:
            for w in (self._lateral, self.area, self._rodape):
                w.grid()
            self.entrada.destroy()
            self.entrada = None
            self._descartar_telas()
        self._montar_menu()
        self.mostrar("dashboard")
        self.dados_alterados()

    def _descartar_telas(self):
        for t in self._telas.values():
            t.destroy()
        self._telas.clear()
        self.fila.ouvintes.clear()
        self.agente.ouvintes.clear()

    def conta_mudou(self):
        """Depois de mudar o cadastro de quem está conectado, ou de cadastrar o primeiro administrador."""
        self._montar_menu()

    def trocar_usuario(self):
        if self._trabalhando() or self.fila.ocupada:
            return E.info(self, "Há uma busca, uma verificação ou um envio em andamento. Espere terminar para trocar de usuário.", "Trocar de usuário")
        self.bloquear()

    def _menu_conta(self):
        u, b = acesso.usuario(), self.nav["conta"]
        m = tk.Menu(self, tearoff=0)
        m.add_command(label=f"{u['nome']} · {u['perfil']}", state="disabled")
        m.add_separator()
        m.add_command(label="Trocar senha…", command=lambda: acesso_tela.JanelaSenha(self))
        m.add_command(label="Trocar de usuário", command=self.trocar_usuario)
        m.tk_popup(b.winfo_rootx() + b.winfo_width() // 2, b.winfo_rooty())

    def abrir_sobre(self):
        self._sobre = self._sobre or sobre.JanelaSobre(self)
        self._sobre.abrir()

    def configurar(self, aba):
        self.mostrar("config")
        self.tela("config").abrir(aba)

    def ocupado(self) -> bool:
        return self._trabalhando() or self.fila.ativa() or self.agente.executando is not None

    def _trabalhando(self) -> bool:
        """Se alguma tela aberta espera o fim de uma operação."""
        abertas = self._telas
        return bool(self.tela_buscando() or "whatsapp" in abertas and abertas["whatsapp"].ocupado
                    or any(abertas[t].lista.verificacao for t in ("buscar", "fornecedores", "campanhas") if t in abertas))

    def recarregar(self):
        """Refaz todas as telas depois que o banco foi trocado."""
        self._descartar_telas()
        self.fila.recomecar()
        self.agente.recomecar()
        if acesso.ativo():
            self.bloquear()             # os usuários podem ser outros
        else:
            acesso.sair()
            self.liberar()

    def avisar(self, texto):
        self.lb_rodape.configure(text=texto)
        if self._aviso:
            self.after_cancel(self._aviso)
        self._aviso = self.after(6000, self._rodape_padrao)

    def dados_alterados(self):
        t = leads.totais()
        banco = paths.banco()
        self._partes_rodape = (str(banco), f"{t['leads']} leads · {funil_dados.total_abertas()} no funil", f"{banco.stat().st_size // 1024} KB",
                               f"atualizado às {datetime.now():%H:%M:%S}")
        self._ajustar_rodape(self.lb_dados.master.winfo_width())
        for chave in ("dashboard", "agente", "relatorios", "fornecedores", "funil", "vendas", "clientes", "produtos", "servicos", "campanhas", "historico", "usuarios"):
            aberta = self._telas.get(chave)
            if aberta is not None and aberta.winfo_ismapped():
                aberta.ao_mostrar()

    def backup(self):
        acesso.exigir("sistema.backup")
        try:
            destino = database.fazer_backup()
        except Exception as exc:  # noqa: BLE001
            self.registrar_erro(exc)
            return E.erro(self, f"Não foi possível fazer o backup.\n\n{exc}", "Backup")
        E.info(self, f"Backup salvo em:\n{destino}", "Backup")

    # ------------------------------------------------------------ erros e saída
    def registrar_erro(self, exc):
        registrar(exc)

    def report_callback_exception(self, tipo, valor, tb):
        if isinstance(valor, acesso.SemPermissao):
            return E.info(self, str(valor), "Acesso restrito")
        registrar(valor)
        if not self._encerrando:
            E.erro(self, f"Ocorreu um erro inesperado.\n\n{valor}\n\nOs detalhes foram salvos em:\n{paths.pasta_dados() / 'logs' / 'erros.log'}", "Erro")

    def sair(self):
        if "whatsapp" in self._telas and self._telas["whatsapp"].ocupado and not E.confirmar(self, "Sair", "Há uma operação do WhatsApp em andamento.\n\nSair mesmo assim?"):
            return
        if self.fila.ativa() and not E.confirmar(self, "Sair", "Há mensagens na fila de envio. Com o programa fechado nada é enviado.\n\n"
                                                 "Ao abrir de novo, a campanha volta pausada e as boas-vindas voltam para você aprovar. Sair mesmo assim?"):
            return
        tarefa = self._telas["buscar"].tarefa if "buscar" in self._telas else None
        if tarefa is not None:
            if not E.confirmar(self, "Sair", "Há uma busca em andamento. Se sair agora, os resultados dela serão perdidos.\n\n"
                               "Sair mesmo assim?"):
                return
            tarefa = self._telas["buscar"].tarefa       # pode ter terminado enquanto a pergunta estava aberta
        if self.agente.executando:
            if not E.confirmar(self, "Sair", f"O Copiloto está executando a tarefa \"{self.agente.executando['nome']}\". Se sair agora, os "
                               "resultados dela serão perdidos.\n\nUma tarefa da agenda recomeça quando o programa for aberto de novo. "
                               "Sair mesmo assim?"):
                return
            tarefa = self.agente.executando["tarefa"] if self.agente.executando else None
        self._encerrando = True
        self.withdraw()
        if tarefa is not None:
            tarefa.cancelar.set()
            tarefa.thread.join(busca.ESPERA_CANCELAR + 6)
        busca.parar_motor()
        self.agente.encerrar()
        database.fechar()
        self.destroy()


def registrar(exc):
    try:
        with open(paths.subpasta("logs") / "erros.log", "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] v{VERSAO}\n")
            f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except OSError:
        pass


def main():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # textos nítidos em telas com escala
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AtivaSolucoes.AtivaBuscaLEADs")
        except (AttributeError, OSError):
            pass
    paths.registrar_mutex()
    os.chdir(paths.RAIZ)
    pelo_agente = "--agente" in sys.argv[1:]
    if pelo_agente and not paths.trancar(agente.TRAVA):
        return 0                        # o programa já está aberto e o Copiloto trabalha nele
    try:
        app = App(minimizado=pelo_agente)
    except Exception as exc:  # noqa: BLE001 - pythonw não tem console: mostra em janela
        registrar(exc)
        raiz = tk.Tk()
        raiz.withdraw()
        messagebox.showerror("AtivaBuscaLEADs", f"O programa não pôde ser aberto.\n\n{exc}", parent=raiz)
        raiz.destroy()
        return 1
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
