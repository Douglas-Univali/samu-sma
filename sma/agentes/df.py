"""
Agente DF (Directory Facilitator) — "páginas amarelas", como o DF do JADE.

Objetivo: permitir que agentes se encontrem sem endereços fixos no código.
  * REQUEST registrar   -> guarda o serviço oferecido e responde AGREE
  * QUERY-REF serviço   -> responde INFORM com a lista de provedores
  * SUBSCRIBE serviço   -> responde AGREE e passa a mandar INFORM a cada mudança
                           (é assim que o Regulador descobre a ambulância de reforço)

Tipo: agente reativo (só responde a mensagens).
"""

from collections import defaultdict

from spade.behaviour import CyclicBehaviour

from .. import acl
from .base import AgenteBase


class AgenteDF(AgenteBase):
    def __init__(self, cidade):
        super().__init__("df", cidade)
        self.servicos = defaultdict(dict)       # servico -> {agente: dados}
        self.assinantes = defaultdict(set)      # servico -> {agentes}

    class Atender(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg:
                return
            ag: AgenteDF = self.agent
            c = acl.ler(msg)
            remetente = acl.nome_de(msg.sender)
            p = acl.perf(msg)

            if p == acl.REQUEST and c.get("acao") == "registrar":
                ag.servicos[c["servico"]][remetente] = c.get("dados", {})
                await ag.responder(self, msg, acl.AGREE, {"registrado": remetente, "servico": c["servico"]})
                await self.notificar_assinantes(c["servico"])

            elif p == acl.REQUEST and c.get("acao") == "desregistrar":
                ag.servicos[c["servico"]].pop(remetente, None)
                await ag.responder(self, msg, acl.AGREE, {"removido": remetente})
                await self.notificar_assinantes(c["servico"])

            elif p == acl.QUERY_REF:
                await ag.responder(self, msg, acl.INFORM, self.listar(c["servico"]))

            elif p == acl.SUBSCRIBE:
                ag.assinantes[c["servico"]].add(remetente)
                await ag.responder(self, msg, acl.AGREE, {"assinatura": c["servico"]})
                await ag.enviar(self, remetente, acl.INFORM, acl.ONT_REGISTRO,
                                self.listar(c["servico"]), protocolo=acl.PROTO_SUBSCRIBE)
            else:
                await ag.responder(self, msg, acl.REFUSE, {"motivo": "acao desconhecida"})

        def listar(self, servico):
            return {"servico": servico, "agentes": self.agent.servicos.get(servico, {})}

        async def notificar_assinantes(self, servico):
            for assinante in self.agent.assinantes.get(servico, ()):
                await self.agent.enviar(self, assinante, acl.INFORM, acl.ONT_REGISTRO,
                                        self.listar(servico), protocolo=acl.PROTO_SUBSCRIBE)

    async def setup(self):
        self.add_behaviour(self.Atender(), acl.template(acl.ONT_REGISTRO))
