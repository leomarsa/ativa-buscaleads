"""AtivaBuscaLEADs: busca de leads no Google Maps. Janela principal."""
import os
import sys
import tkinter as tk
import traceback
from datetime import datetime
from tkinter import messagebox, ttk

import busca
import campanhas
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
import paths
import sobre
import telas
import ui_icons as UI
import whatsapp
from carregamento import TelaCarregamento
from responsive_layout import ResponsiveLayoutManager, tooltip

VERSAO = "1.8.2"
LATERAL, LATERAL_ATIVO, LATERAL_HOVER = "#102B49", "#1D4961", "#193B56"
MENU = (("dashboard", "Dashboard", dashboard.TelaDashboard), ("buscar", "Buscar leads", telas.TelaBusca),
        ("fornecedores", "Meus leads", telas.TelaLeads), ("funil", "Funil", funil.TelaFunil),
        ("clientes", "Clientes", clientes.TelaClientes),
        ("campanhas", "Campanhas", campanhas.TelaCampanhas),
        ("whatsapp", "WhatsApp Connect", whatsapp.TelaWhatsApp),
        ("historico", "Histórico", telas.TelaHistorico), ("config", "Configurações", configuracoes.TelaConfig),
        ("info", "Sobre", None))              # abre em uma janela, sem trocar de tela


class App(tk.Tk):
    versao = VERSAO

    def __init__(self):
        super().__init__(className="AtivaBuscaLEADs")
        self.withdraw()
        self.title("AtivaBuscaLEADs")
        self._encerrando = False
        self._telas, self._aviso, self.layout = {}, None, None
        self._icone()
        carregando = TelaCarregamento(self, VERSAO)
        carregando.etapa("Aplicando o visual…", 5)
        E.aplicar_estilo(self)
        carregando.etapa("Abrindo o banco de dados…", 15)
        database.inicializar()
        self.fila = fila.Fila(self)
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
        for n, (chave, rotulo, _) in enumerate(MENU):
            carregando.etapa(f"Preparando {rotulo}…", 40 + 60 * n // len(MENU))
            if chave != "info":
                self.tela(chave)
        self._sobre = None
        carregando.etapa("Pronto", 100)
        self.mostrar("dashboard")
        self.dados_alterados()
        carregando.destroy()
        escala = max(1.0, self.winfo_fpixels("1i") / 96)        # abaixo disso, com o menu aberto, há textos cortados
        self.minsize(min(round(1160 * escala), self.winfo_screenwidth()), min(round(600 * escala), self.winfo_screenheight() - 60))
        self.geometry("1280x720")
        self.deiconify()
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
        lat = self._lateral = tk.Frame(self, bg=LATERAL, width=236)
        lat.grid(row=0, column=0, rowspan=2, sticky="ns")
        lat.pack_propagate(False)
        self._toggle = UI.icone(lat, "menu", "#C8D8E5", LATERAL, 18)
        self._toggle.pack(anchor="e", padx=10, pady=(8, 2))
        self._toggle.bind("<Button-1>", lambda e: self._alternar_lateral())
        tooltip(self._toggle, "Recolher ou expandir menu")
        self._marca = tk.Frame(lat, bg=LATERAL)
        self._marca.pack(fill="x", padx=(12, 4), pady=(5, 14))
        try:
            self._img_marca = tk.PhotoImage(master=self, file=str(paths.ASSETS / "marca_clara.png"))
            tk.Label(self._marca, image=self._img_marca, bg=LATERAL, bd=0).pack(side="left", padx=(0, 8))
        except tk.TclError:
            pass
        for texto, cor, fonte in (("ativa", E.BRANCO, (E.FONTE, 12, "bold")), ("BuscaLEADs", "#2EC4B6", (E.FONTE, 12))):
            tk.Label(self._marca, text=texto, fg=cor, bg=LATERAL, font=fonte, bd=0, padx=0).pack(side="left")
        self.nav = {chave: self._botao_nav(lat, chave, rotulo, lambda c=chave: self.mostrar(c)) for chave, rotulo, _ in MENU}
        tk.Frame(lat, bg="#2C4A6B", height=1).pack(fill="x", padx=16, pady=(10, 8))
        self.bt_sair = self._botao_nav(lat, "sair", "Sair", self.sair)

    def _botao_nav(self, pai, chave, rotulo, acao):
        f = tk.Frame(pai, bg=LATERAL, cursor="hand2")
        f.pack(fill="x", padx=8, pady=1)
        ic = UI.icone(f, chave, "#C8D8E5", LATERAL, 18)
        ic.pack(side="left", padx=(10, 9), pady=6)
        lb = tk.Label(f, text=rotulo, font=(E.FONTE, 10), fg="#D7E3EC", bg=LATERAL, anchor="w")
        lb.pack(side="left", fill="x", expand=True)

        def pintar(cor):
            for w in (f, ic, lb):
                w.configure(bg=cor)
            UI.desenhar(ic, chave, "#58DBBD" if cor == LATERAL_ATIVO else "#C8D8E5", 18)
            lb.configure(fg=E.BRANCO if cor == LATERAL_ATIVO else "#D7E3EC")

        for w in (f, ic, lb):
            w.bind("<Button-1>", lambda e: acao())
            w.bind("<Enter>", lambda e: pintar(LATERAL_HOVER) if f.cget("bg") != LATERAL_ATIVO else None)
            w.bind("<Leave>", lambda e: pintar(LATERAL) if f.cget("bg") != LATERAL_ATIVO else None)
        tooltip(ic, rotulo, lambda: self._lateral_recolhida)
        return {"pintar": pintar, "label": lb, "icon": ic}

    def _alternar_lateral(self):
        self._lateral_recolhida = not self._lateral_recolhida
        database.salvar_config("menu_recolhido", int(self._lateral_recolhida))
        self._atualizar_lateral()

    def _atualizar_lateral(self):
        """Também chamado por responsive_layout quando a densidade muda."""
        recolhida = self._lateral_recolhida
        if self.layout is None:         # primeira chamada, de dentro do próprio gestor: ajustado logo depois
            return
        largura = 56 if recolhida else (200 if self.layout.atual == "Compacto" else 236)
        self._lateral.configure(width=round(largura * max(1.0, self.winfo_fpixels("1i") / 96)))
        if recolhida:
            self._marca.pack_forget()
        elif not self._marca.winfo_manager():
            self._marca.pack(fill="x", padx=(12, 4), pady=(5, 14), after=self._toggle)
        for b in (*self.nav.values(), self.bt_sair):
            if recolhida:
                b["label"].pack_forget()
                b["icon"].pack_configure(padx=8)
            else:
                b["icon"].pack_configure(padx=(10, 9))
                b["label"].pack(side="left", fill="x", expand=True)

    def _montar_rodape(self):
        r = tk.Frame(self, bg=E.BRANCO, highlightbackground=E.BORDA, highlightthickness=1)
        r.grid(row=1, column=1, sticky="ew")
        tk.Label(r, text="●", fg=E.POSITIVO, bg=E.BRANCO, font=E.F_PEQUENA).pack(side="left", padx=(14, 4), pady=4)
        self.lb_rodape = tk.Label(r, text="", fg=E.POSITIVO, bg=E.BRANCO, font=E.F_PEQUENA)
        self.lb_rodape.pack(side="left")
        self.lb_dados = tk.Label(r, fg=E.TEXTO_SUAVE, bg=E.BRANCO, font=E.F_PEQUENA)
        self.lb_dados.pack(side="right", padx=14)
        credito = tk.Frame(r, bg=E.BRANCO)
        credito.pack(expand=True)
        tk.Label(credito, text="Desenvolvido por", fg=E.TEXTO_SUAVE, bg=E.BRANCO, font=E.F_PEQUENA).pack(side="left", padx=2, pady=4)
        sobre.Link(credito, creditos.DESENVOLVEDOR, lambda: self.mostrar("info"), "#102B49", (E.FONTE, 9, "bold")).pack(
            side="left", padx=2, pady=4)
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
        nova = self.tela(chave)
        for t in self._telas.values():
            if t is not nova:
                t.grid_remove()
        nova.grid()
        for k, b in self.nav.items():
            b["pintar"](LATERAL_ATIVO if k == chave else LATERAL)
        if hasattr(nova, "ao_mostrar"):
            nova.ao_mostrar()

    def abrir_sobre(self):
        self.nav["info"]["pintar"](LATERAL)
        self._sobre = self._sobre or sobre.JanelaSobre(self)
        self._sobre.abrir()

    def configurar(self, aba):
        self.mostrar("config")
        self.tela("config").abrir(aba)

    def ocupado(self) -> bool:
        return (self.tela("buscar").tarefa is not None or self.tela("whatsapp").ocupado or self.fila.ativa()
                or any(self.tela(t).lista.verificacao for t in ("buscar", "fornecedores", "campanhas")))

    def recarregar(self):
        """Refaz todas as telas depois que o banco foi trocado."""
        for t in self._telas.values():
            t.destroy()
        self._telas.clear()
        self.fila.recomecar()
        self.mostrar("dashboard")
        self.dados_alterados()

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
        for chave in ("dashboard", "fornecedores", "funil", "clientes", "campanhas", "historico"):
            aberta = self._telas.get(chave)
            if aberta is not None and aberta.winfo_ismapped():
                aberta.ao_mostrar()

    def backup(self):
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
        registrar(valor)
        if not self._encerrando:
            E.erro(self, f"Ocorreu um erro inesperado.\n\n{valor}\n\nOs detalhes foram salvos em:\n{paths.pasta_dados() / 'logs' / 'erros.log'}", "Erro")

    def sair(self):
        if self.tela("whatsapp").ocupado and not E.confirmar(self, "Sair", "Há uma operação do WhatsApp em andamento.\n\nSair mesmo assim?"):
            return
        if self.fila.ativa() and not E.confirmar(self, "Sair", "Há uma campanha em andamento. Com o programa fechado nada é enviado.\n\n"
                                                 "Ao abrir de novo, ela volta pausada para você retomar. Sair mesmo assim?"):
            return
        tarefa = self.tela("buscar").tarefa
        if tarefa is not None:
            if not E.confirmar(self, "Sair", "Há uma busca em andamento. Se sair agora, os resultados dela serão perdidos.\n\n"
                               "Sair mesmo assim?"):
                return
            tarefa = self._telas["buscar"].tarefa       # pode ter terminado enquanto a pergunta estava aberta
        self._encerrando = True
        self.withdraw()
        if tarefa is not None:
            tarefa.cancelar.set()
            tarefa.thread.join(busca.ESPERA_CANCELAR + 6)
        busca.parar_motor()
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
    try:
        app = App()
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
