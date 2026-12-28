"""Relógio do Copiloto IA: no horário, busca as empresas e monta a lista. Uma tarefa por vez, só com o programa aberto."""
import time
from datetime import datetime

import agendador
import agente_dados as A
import busca
import database
import estilo as E
import paths
from tarefa import Tarefa

PASSO_MS = 15000
PRIMEIRO_MS = 8000              # deixa a janela abrir antes de começar uma tarefa atrasada
TRAVA = "agente"


class Agente:
    def __init__(self, app):
        self.app = app
        self.executando = None      # {"nome", "tarefa_id", "execucao_id", "inicio", "tarefa", "texto", "pct"}
        self.ouvintes = []          # funções sem argumentos, chamadas quando algo muda
        self.dono = False           # com o programa aberto duas vezes, só uma janela executa as tarefas
        self.erro_windows, self._registrado = "", None
        self._assumir()
        E.agendar(app, PRIMEIRO_MS, self._ciclo)

    def _assumir(self) -> bool:
        if not self.dono and paths.trancar(TRAVA):
            self.dono = True
            A.recuperar(datetime.now())
            self.sincronizar()
        return self.dono

    def recomecar(self):
        """Depois de importar um backup."""
        self.ouvintes.clear()
        if self.dono:
            A.recuperar(datetime.now())
            A.reagendar()
            self._registrado = None
            self.sincronizar()

    def encerrar(self):
        """Ao sair do programa."""
        if self.dono:
            paths.destrancar(TRAVA)
            self.dono = False

    def mudou(self):
        """Também chamado pela tela, depois de alterar uma tarefa ou uma opção."""
        self.sincronizar()
        for f in list(self.ouvintes):
            f()

    # ------------------------------------------------------------ relógio
    def _ciclo(self):
        try:
            self.passo()
        except Exception as exc:  # noqa: BLE001 - o relógio não pode parar
            self.app.registrar_erro(exc)
        E.agendar(self.app, PASSO_MS, self._ciclo)

    def passo(self, agora: datetime = None):
        if not self._assumir() or self.executando or not A.ligado() or self.app.tela("buscar").buscando:
            return
        agora = agora or datetime.now()
        t = A.vencida(agora)
        if t:
            self._executar(t, False, agora)

    # ------------------------------------------------------------ execução
    def executar_agora(self, tarefa_id: int):
        """Fora da agenda, que não muda. Levanta ValueError se não puder começar."""
        if not self._assumir():
            raise ValueError("O programa está aberto em outra janela, e é nela que o Copiloto trabalha.")
        if self.executando:
            raise ValueError(f"O Copiloto está executando a tarefa \"{self.executando['nome']}\". Espere ela terminar.")
        if self.app.tela("buscar").buscando:
            raise ValueError("Há uma busca em andamento. Espere terminar ou cancele antes.")
        self._executar(A.obter(tarefa_id), True, datetime.now())

    def cancelar(self):
        if self.executando:
            self.executando["tarefa"].cancelar.set()
            self.executando["texto"] = "Cancelando"

    def _executar(self, t, manual, agora):
        p = busca.Parametros(**t["parametros"])
        eid = A.comecar(t, manual, agora)
        self.executando = {"nome": t["nome"], "tarefa_id": t["id"], "execucao_id": eid, "inicio": time.monotonic(),
                           "texto": "Iniciando", "pct": 0}
        self.executando["tarefa"] = Tarefa(self.app, lambda cancelar, prog: busca.executar(p, cancelar, prog), self._progresso,
                                           lambda r: self._concluiu(t, r), self._falhou)
        self.app.avisar(f'Copiloto: tarefa "{t["nome"]}" iniciada')
        self.mudou()

    def _progresso(self, info):
        texto, pct = info
        self.executando.update(texto=texto, pct=max(self.executando["pct"], pct or 0))

    def _concluiu(self, t, r):
        try:
            d = A.guardar(t, self.executando["execucao_id"], r, int(time.monotonic() - self.executando["inicio"]), datetime.now())
        except Exception as exc:  # noqa: BLE001 - sem isto a tarefa ficaria "executando" para sempre
            return self._falhou(exc)
        if d["situacao"] == A.CANCELADA:
            return self._fim("cancelada", "")
        n, novas = d["encontrados"], d["novos"]
        fala = f"Terminei \"{t['nome']}\": {n} {'empresa' if n == 1 else 'empresas'}, {novas} {'nova' if novas == 1 else 'novas'}."
        if d["na_lista"]:
            fala += f" {d['na_lista']} na lista."
        if d["boas_vindas"]:
            fala += f" {d['boas_vindas']} para você aprovar."
        incompleta = d["situacao"] == A.INCOMPLETA
        self._fim("terminou incompleta" if incompleta else "concluída", f"{fala} {d['mensagem']}".strip() if incompleta else fala, not incompleta)

    def _falhou(self, exc):
        if not isinstance(exc, busca.ErroBusca):
            self.app.registrar_erro(exc)
        try:
            A.terminar(self.executando["execucao_id"], A.FALHOU, str(exc) or "Erro inesperado.", datetime.now())
        finally:
            self._fim("não foi concluída", f"Não consegui fazer \"{self.executando['nome']}\". O motivo está no Histórico.", False)

    def _fim(self, resultado, fala, alegre=True):
        nome, self.executando = self.executando["nome"], None
        self.app.avisar(f'Copiloto: tarefa "{nome}" {resultado}')
        if fala:
            self.app.mascote.dizer(fala, "agente", alegre)
        self.mudou()
        self.app.dados_alterados()

    # ------------------------------------------------------------ Agendador do Windows
    def sincronizar(self):
        """Deixa a tarefa do Windows no próximo horário. O problema, se houver, fica em erro_windows."""
        if not self.dono or not agendador.DISPONIVEL:
            return
        abrir = A.ligado() and database.obter_config("agente_abrir_sozinho") == "1"
        t = A.primeira() if abrir else None
        alvo = (t["proxima"], database.obter_config("agente_acordar") == "1") if t else ()
        if alvo == self._registrado:
            return
        try:
            if alvo:
                agendador.registrar(datetime.strptime(alvo[0], A.FORMATO), alvo[1])
            elif abrir or self._registrado or database.obter_config("agente_no_windows") == "1":
                agendador.remover()
            database.salvar_config("agente_no_windows", int(bool(alvo)))
            self._registrado, self.erro_windows = alvo, ""
        except agendador.ErroAgendador as exc:
            self.erro_windows = str(exc)
            self.app.registrar_erro(exc)
