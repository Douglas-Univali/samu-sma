"""
Agente Hospital.

Objetivo: receber pacientes compatíveis com suas especialidades sem ultrapassar
a capacidade — exceto em "vaga zero", quando a regulação obriga a admissão.

Sensor    : ocupação dos próprios leitos (internados + reservas)
Atuadores : reservar leito, internar paciente, dar alta, mensagens
Tipo      : agente reativo baseado em modelo (mantém o estado dos leitos).

Comportamentos:
  * Registrar         (OneShot)  — anuncia o serviço "hospital" no DF
  * ResponderLeito    (Cyclic)   — participante do Contract Net de leitos
  * ReceberPacientes  (Cyclic)   — ambulância avisa a entrega -> interna
  * Altas             (Periodic) — a cada tick verifica altas e libera leitos
"""

from spade.behaviour import CyclicBehaviour, OneShotBehaviour, PeriodicBehaviour

from .. import acl, config
from ..ambiente import manhattan
from .base import AgenteBase


class AgenteHospital(AgenteBase):
    def __init__(self, nome, cidade):
        super().__init__(nome, cidade)

    @property
    def leitos(self):
        return self.cidade.sensor_leitos(self.nome)                          # SENSOR

    class Registrar(OneShotBehaviour):
        async def run(self):
            h = self.agent.leitos
            await self.agent.registrar_no_df(self, "hospital", pos=list(h.pos),
                                             especialidades=h.especialidades, rotulo=h.rotulo)
            await self.receive(timeout=5)   # AGREE do DF

    class ResponderLeito(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg:
                return
            ag: AgenteHospital = self.agent
            c, p, h = acl.ler(msg), acl.perf(msg), ag.leitos

            if p == acl.CFP:
                if c["especialidade"] not in h.especialidades:
                    await ag.responder(self, msg, acl.REFUSE, {"chamado": c["chamado"],
                                       "motivo": f"sem {c['especialidade']}"})
                elif h.livres == 0:
                    await ag.responder(self, msg, acl.REFUSE, {"chamado": c["chamado"], "motivo": "lotado"})
                else:
                    await ag.responder(self, msg, acl.PROPOSE, {
                        "chamado": c["chamado"], "livres": h.livres,
                        "distancia": manhattan(h.pos, tuple(c["pos"]))})

            elif p == acl.ACCEPT and h.livres == 0:
                # Entre a proposta e o aceite outro paciente ocupou o leito: o participante do
                # Contract Net avisa FAILURE e o Regulador tenta o próximo hospital.
                await ag.responder(self, msg, acl.FAILURE, {"chamado": c["chamado"],
                                                            "motivo": "leito ocupado por outra reserva"})

            elif p == acl.ACCEPT:
                ag.cidade.atuador_reservar_leito(ag.nome, c["chamado"], c["gravidade"])   # ATUADOR
                await ag.responder(self, msg, acl.INFORM, {"chamado": c["chamado"], "reservado": True,
                                                           "livres": h.livres})
                await ag.notificar_monitor(self, "leitos", hospital=ag.nome, livres=h.livres)

            elif p == acl.REQUEST and c.get("pedido") == "vaga_zero":
                ag.cidade.atuador_reservar_leito(ag.nome, c["chamado"], c["gravidade"], vaga_zero=True)
                ag.cidade.registrar_evento(f"{h.rotulo}: VAGA ZERO para chamado #{c['chamado']}")
                await ag.responder(self, msg, acl.AGREE, {"chamado": c["chamado"], "vaga_zero": True})

    class ReceberPacientes(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg or acl.perf(msg) != acl.INFORM:
                return
            ag: AgenteHospital = self.agent
            c = acl.ler(msg)
            if "entrega" in c:
                alta = ag.cidade.atuador_internar(ag.nome, c["entrega"])                  # ATUADOR
                await ag.responder(self, msg, acl.INFORM, {"internado": c["entrega"], "alta_prevista": alta})
                await ag.notificar_monitor(self, "internado", hospital=ag.nome, chamado=c["entrega"])

    class Altas(PeriodicBehaviour):
        async def run(self):
            ag: AgenteHospital = self.agent
            altas = ag.cidade.atuador_dar_alta(ag.nome)                                 # ATUADOR
            if altas:
                await ag.notificar_monitor(self, "alta", hospital=ag.nome, chamados=altas,
                                           livres=ag.leitos.livres)

    async def setup(self):
        self.add_behaviour(self.Registrar(), acl.template(acl.ONT_REGISTRO))
        self.add_behaviour(self.ResponderLeito(), acl.template(acl.ONT_LEITO))
        self.add_behaviour(self.ReceberPacientes(), acl.template(acl.ONT_MISSAO))
        self.add_behaviour(self.Altas(period=config.TICK_SEG), acl.sem_mensagens())
