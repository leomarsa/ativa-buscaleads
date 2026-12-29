"""Acesso à internet: a consulta, o monitor usado pelas telas e o indicador de Buscar leads."""
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import requests

import estilo as E
import ui_icons as UI
from responsive_layout import tooltip
from tarefa import Tarefa

CONECTADA, SEM_GOOGLE, SEM_INTERNET = "conectada", "sem_google", "sem_internet"
GOOGLE = "https://www.google.com/generate_204"                      # responde 204, sem conteúdo
OUTRA = "http://www.msftconnecttest.com/connecttest.txt"            # o endereço que o próprio Windows usa para isso
INTERVALO, INTERVALO_SEM = 30, 10                                   # segundos entre as consultas
#            texto, cor, estilo do cartão, ícone
VISUAL = {
    "": ("Verificando a internet…", E.TEXTO_SUAVE, E.BRANCO, "Cartao.TFrame", "site"),
    CONECTADA: ("Internet conectada", E.POSITIVO, E.FUNDO_POSITIVO, "CartaoPositivo.TFrame", "site"),
    SEM_GOOGLE: ("Internet conectada, mas o Google não responde", E.AMBAR, E.BRANCO, "Cartao.TFrame", "alerta"),
    SEM_INTERNET: ("Sem internet", E.NEGATIVO, E.FUNDO_NEGATIVO, "CartaoNegativo.TFrame", "erro"),
}


def verificar() -> str:
    """Consulta de verdade: estar no Wi-Fi não basta, e a página de login de uma rede não conta como internet."""
    def responde(url, certa):
        try:
            return certa(requests.get(url, timeout=(4, 6), allow_redirects=False, headers={"User-Agent": "AtivaBuscaLEADs"}))
        except requests.RequestException:
            return False
    if responde(GOOGLE, lambda r: r.status_code == 204):
        return CONECTADA
    return SEM_GOOGLE if responde(OUTRA, lambda r: r.status_code == 200 and "Microsoft Connect Test" in r.text) else SEM_INTERNET


class Monitor:
    """O estado da internet para o programa todo, em app.internet. Não trava a tela: a consulta roda em segundo plano.

    estado: "" enquanto não se sabe, ou CONECTADA, SEM_GOOGLE e SEM_INTERNET.
    acompanhar(widget, funcao): chama funcao(estado) agora e depois de cada consulta. Enquanto o widget está à vista, consulta sozinho.
    conferir(depois): consulta agora, por exemplo em ao_mostrar. depois é opcional e recebe o estado, uma vez.
    """

    def __init__(self, app):
        self.app, self.estado, self.quando = app, "", None
        self.tarefa, self._proxima, self._depois, self._ouvintes = None, None, [], {}

    @property
    def ligada(self) -> bool:
        """Há internet, mesmo que o Google não responda. Falso enquanto não se sabe."""
        return self.estado in (CONECTADA, SEM_GOOGLE)

    def acompanhar(self, widget, funcao):
        self._ouvintes[widget] = funcao
        widget.bind("<Destroy>", lambda e: self._ouvintes.pop(widget, None) if e.widget is widget else None, add="+")
        funcao(self.estado)

    def conferir(self, depois=None):
        if depois and depois not in self._depois:
            self._depois.append(depois)
        if self.tarefa is None:
            if self._proxima:
                self.app.after_cancel(self._proxima)
                self._proxima = None
            self.tarefa = Tarefa(self.app, lambda cancelar, prog: verificar(), None, self._soube, lambda exc: self._soube(SEM_INTERNET))

    def _soube(self, estado):
        self.tarefa, self.estado, self.quando = None, estado, datetime.now()
        self._agendar()
        avisar, self._depois = [*self._ouvintes.values(), *self._depois], []
        for funcao in avisar:
            funcao(estado)

    def _agendar(self):
        self._proxima = E.agendar(self.app, round(1000 * (INTERVALO_SEM if self.estado == SEM_INTERNET else INTERVALO)), self._na_hora)

    def _na_hora(self):
        self._proxima = None
        if any(w.winfo_viewable() for w in self._ouvintes):
            self.conferir()
        else:                           # nenhuma tela que precisa disso está aberta, ou a janela está minimizada
            self._agendar()


class IndicadorInternet(ttk.Frame):
    """Mostra se o computador tem internet. Um clique consulta na hora."""

    def __init__(self, pai, monitor):
        super().__init__(pai, style="Cartao.TFrame", padding=(10, 4), cursor="hand2")
        self.monitor = monitor
        self.icone, self.texto = tk.Label(self, bd=0), tk.Label(self, bd=0, font=E.F_NEGRITO_PEQUENA)
        self.icone.pack(side="left", padx=(0, 6))
        self.texto.pack(side="left")
        for w in (self, self.icone, self.texto):
            w.bind("<Button-1>", lambda e: monitor.conferir())
        tooltip(self, self._dica)
        monitor.acompanhar(self, self._pintar)

    def _dica(self):
        quando = f"Verificado às {self.monitor.quando:%H:%M:%S}. " if self.monitor.quando else ""
        falta = "Confira o Wi-Fi, o cabo de rede ou o login da rede.\n" if self.monitor.estado == SEM_INTERNET else ""
        return f"{falta}{quando}Clique para verificar agora."

    def _pintar(self, estado):
        texto, cor, fundo, estilo, desenho = VISUAL[estado]
        self.configure(style=estilo)
        self.icone.configure(image=UI.imagem(self, desenho, cor, round(15 * UI.escala(self))), bg=fundo)
        self.texto.configure(text=texto, fg=cor, bg=fundo)
