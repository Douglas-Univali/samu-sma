"""
Agente de Triagem (atendente da central 192).

Objetivo: transformar cada ligação em um chamado classificado por gravidade
(vermelho / amarelo / verde — inspirado no Protocolo de Manchester) e pela
especialidade necessária (cardio / trauma / geral).

Sensor  : linha telefônica (fila de ligações do ambiente)
Atuador : envio de mensagens (REQUEST ao Regulador, INFORM ao Monitor)
Tipo    : agente reativo simples — regras condição-ação sobre o texto da ligação.
"""

import unicodedata

from spade.behaviour import CyclicBehaviour, PeriodicBehaviour

from .. import acl, config
from .base import AgenteBase

# Regras condição -> ação, avaliadas em ordem (da mais grave para a mais leve).
REGRAS_GRAVIDADE = [
    ("vermelho", ("dor forte no peito", "não responde", "desmaiou", "inconsciente",
                  "sangramento intenso", "ferragens")),
    ("amarelo", ("falta de ar", "pressão alta", "palpitações", "caiu", "queda",
                 "corte profundo", "atropelamento")),
    ("verde", ("febre", "dor abdominal leve", "torção")),
]
REGRAS_ESPECIALIDADE = [
    ("cardio", ("dor forte no peito", "palpitações", "pressão alta")),
    ("trauma", ("acidente", "colisão", "sangramento", "caiu", "queda", "corte",
                "torção", "atropelamento", "ferragens")),
]


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para o relato casar com as regras mesmo escrito de outro jeito."""
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    return "".join(ch for ch in sem_acento if unicodedata.category(ch) != "Mn")


def _primeira_regra(regras, texto, padrao):
    for rotulo, palavras in regras:
        if any(normalizar(p) in texto for p in palavras):
            return rotulo
    return padrao


def classificar(texto: str) -> tuple:
    """Retorna (gravidade, especialidade). Na dúvida: amarelo/geral (conservador)."""
    t = normalizar(texto)
    return (_primeira_regra(REGRAS_GRAVIDADE, t, "amarelo"),
            _primeira_regra(REGRAS_ESPECIALIDADE, t, "geral"))


class AgenteTriagem(AgenteBase):
    def __init__(self, cidade):
        super().__init__("triagem", cidade)

    class OuvirLinha(PeriodicBehaviour):
        """Percebe o ambiente (sensor) e age (mensagens) a cada meio tick."""
        async def run(self):
            ag: AgenteTriagem = self.agent
            ligacao = ag.cidade.sensor_linha_telefonica()          # SENSOR
            if not ligacao:
                return
            gravidade, especialidade = classificar(ligacao.texto)
            chamado = {
                "chamado": ligacao.id, "pos": list(ligacao.pos), "gravidade": gravidade,
                "especialidade": especialidade, "texto": ligacao.texto, "aberto_em": ligacao.tick,
            }
            await ag.enviar(self, "regulador", acl.REQUEST, acl.ONT_CHAMADO, chamado,
                            conversa=f"chamado-{ligacao.id}", protocolo=acl.PROTO_REQUEST)
            await ag.notificar_monitor(self, "chamado_aberto", **chamado)

    class ReceberRespostas(CyclicBehaviour):
        async def run(self):
            await self.receive(timeout=10)   # AGREE do regulador (registrado no sniffer)

    async def setup(self):
        self.add_behaviour(self.OuvirLinha(period=config.TICK_SEG / 2), acl.sem_mensagens())
        self.add_behaviour(self.ReceberRespostas(), acl.template(acl.ONT_CHAMADO))
