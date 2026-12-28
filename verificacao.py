"""Verificação de quais telefones têm WhatsApp, em lotes e com pausas. Nenhuma mensagem é enviada."""
import whatsapp_dados as D
from tarefa import Tarefa
from whatsapp_api import ErroEvolution

LOTE, PAUSA_S = 20, 4       # devagar, para não sobrecarregar o número conectado


class Verificacao:
    """ao_andar(feitos, total) a cada lote gravado; ao_terminar(erro ou None, cancelada) no fim. Use na thread principal."""

    def __init__(self, widget, numeros, ao_andar, ao_terminar):
        self.ao_andar, self.ao_terminar, self.total, self.feitos = ao_andar, ao_terminar, len(numeros), 0
        self.com_whatsapp, self._prontos = 0, []
        cliente, instancia = D.cliente(), D.obter("instancia")

        def trabalho(cancelar, progresso):
            if cliente.estado(instancia) != "open":
                raise ErroEvolution("O WhatsApp está desconectado. Conecte a instância na tela WhatsApp Connect.")
            for i in range(0, len(numeros), LOTE):
                if i and cancelar.wait(PAUSA_S) or cancelar.is_set():
                    return
                lote = numeros[i:i + LOTE]
                self._prontos.append((len(lote), cliente.verificar_numeros(instancia, lote)))
                progresso(None)

        self.tarefa = Tarefa(widget, trabalho, lambda _: self._gravar(), self._fim, self._falha)

    def cancelar(self):
        self.tarefa.cancelar.set()

    def _gravar(self):
        while self._prontos:
            n, resultado = self._prontos.pop(0)
            D.salvar_verificados(resultado)
            self.feitos += n
            self.com_whatsapp += sum(resultado.values())
        self.ao_andar(self.feitos, self.total)

    def _fim(self, _):
        self._gravar()
        self.ao_terminar(None, self.feitos < self.total)

    def _falha(self, exc):
        self._gravar()
        self.ao_terminar(exc, False)
