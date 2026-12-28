"""Trabalho em segundo plano sem travar a janela: a thread fala com o Tkinter por fila e after()."""
import queue
import threading

import estilo as E


class Tarefa:
    def __init__(self, widget, trabalho, ao_progresso, ao_concluir, ao_falhar):
        self.widget = widget
        self.cancelar = threading.Event()
        self._fila = queue.Queue()
        self._ao = {"progresso": ao_progresso, "ok": ao_concluir, "erro": ao_falhar}

        def rodar():
            try:
                self._fila.put(("ok", trabalho(self.cancelar, lambda info: self._fila.put(("progresso", info)))))
            except Exception as exc:  # noqa: BLE001 - mostrado na tela por ao_falhar
                self._fila.put(("erro", exc))

        self.thread = threading.Thread(target=rodar, daemon=True)
        self.thread.start()
        E.agendar(widget, 100, self._ler)

    def _ler(self):
        ultimo = None
        while True:
            try:
                tipo, valor = self._fila.get_nowait()
            except queue.Empty:
                break
            if tipo == "progresso":
                ultimo = valor
                continue
            self._ao[tipo](valor)
            return
        if ultimo is not None:
            self._ao["progresso"](ultimo)
        E.agendar(self.widget, 120, self._ler)
