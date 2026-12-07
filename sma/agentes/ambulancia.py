"""
Agente Ambulância (USA = suporte avançado | USB = suporte básico).

Objetivo: chegar à vítima o mais rápido possível, atendê-la e levá-la ao
hospital indicado pelo Regulador; depois voltar à base.

Sensores  : GPS (posição própria) e trânsito local (raio de 2 quadras)
Atuadores : mover-se, sinalizar status, embarcar/desembarcar paciente, mensagens
Tipo      : agente baseado em objetivos com modelo interno (máquina de estados).

Comportamentos:
  * ResponderCFP   (Cyclic) — participa do Contract Net: avalia se pode atender,
                    estima o tempo de chegada (ETA) e faz PROPOSE, ou REFUSE.
  * ReceberOrdens  (Cyclic) — recebe do Regulador o hospital de destino.
  * CicloMissao    (FSM)    — LIVRE -> A_CAMINHO -> NO_LOCAL -> AGUARDANDO_LEITO
                              -> TRANSPORTANDO -> LIVRE (retorna à base)
"""

import asyncio
import random
import time

from spade.behaviour import CyclicBehaviour, FSMBehaviour, OneShotBehaviour, State

from .. import acl, config
from ..ambiente import manhattan
from .base import AgenteBase

LIVRE, A_CAMINHO, NO_LOCAL, AGUARDANDO_LEITO, TRANSPORTANDO = (
    "LIVRE", "A_CAMINHO", "NO_LOCAL", "AGUARDANDO_LEITO", "TRANSPORTANDO")


class AgenteAmbulancia(AgenteBase):
    def __init__(self, nome, tipo, base, cidade):
        super().__init__(nome, cidade)
        self.tipo = tipo
        self.base = tuple(base)
        cidade.adicionar_veiculo(nome, tipo, base)      # "corpo" físico no ambiente
        self.missao = None               # chamado contratado (dict)
        self.hospital = None             # destino informado pelo Regulador
        self.proposta = None             # (conversa, instante) da proposta em aberto
        self.timer = 0
        self.rng = random.Random(nome)

    # ------------------------------------------------------------------ raciocínio local
    def pendente(self) -> bool:
        return bool(self.proposta) and time.monotonic() - self.proposta[1] < config.CFP_TIMEOUT_SEG * 2

    def disponivel(self) -> bool:
        return self.missao is None and not self.pendente()

    def pode_ceder(self) -> bool:
        """Aceita ser desviada só se vai para um caso VERDE e ainda não chegou na vítima."""
        return (self.missao is not None and self.missao["gravidade"] == "verde"
                and self.cidade.veiculos[self.nome].status == A_CAMINHO)

    def estimar_eta(self, alvo) -> int:
        """ETA = distância × trânsito médio PERCEBIDO ao redor (estimativa, não verdade)."""
        pos = self.cidade.sensor_gps(self.nome)                       # SENSOR
        mapa = self.cidade.sensor_transito_local(self.nome)           # SENSOR
        media = sum(mapa.values()) / len(mapa)
        return round(manhattan(pos, tuple(alvo)) * media) + self.cidade.veiculos[self.nome].espera

    async def esperar_tick(self):
        """Sincroniza o agente com o relógio do ambiente."""
        t = self.cidade.tick
        while self.cidade.tick == t:
            await asyncio.sleep(0.01)

    def mover(self, alvo) -> bool:
        mapa = self.cidade.sensor_transito_local(self.nome)           # SENSOR
        return self.cidade.atuador_mover(self.nome, tuple(alvo), mapa)  # ATUADOR

    # ================================================================== COMPORTAMENTOS
    class Registrar(OneShotBehaviour):
        async def run(self):
            ag = self.agent
            await ag.registrar_no_df(self, "ambulancia", tipo=ag.tipo, base=list(ag.base))
            await self.receive(timeout=5)   # AGREE do DF

    class ResponderCFP(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg:
                return
            ag: AgenteAmbulancia = self.agent
            c, p = acl.ler(msg), acl.perf(msg)

            if p == acl.CFP:
                if ag.disponivel():
                    eta = ag.estimar_eta(c["pos"])
                    ag.proposta = (msg.thread, time.monotonic(), None)
                    await ag.responder(self, msg, acl.PROPOSE, {
                        "chamado": c["chamado"], "eta": eta, "tipo": ag.tipo,
                        "pos": list(ag.cidade.sensor_gps(ag.nome))})
                elif c.get("permite_preempcao") and not ag.pendente() and ag.pode_ceder():
                    # Proposta condicional: "posso ir, mas abandono o chamado verde atual"
                    eta = ag.estimar_eta(c["pos"])
                    atual = ag.missao["chamado"]
                    ag.proposta = (msg.thread, time.monotonic(), atual)
                    await ag.responder(self, msg, acl.PROPOSE, {
                        "chamado": c["chamado"], "eta": eta, "tipo": ag.tipo,
                        "pos": list(ag.cidade.sensor_gps(ag.nome)), "preempcao": atual})
                else:
                    motivo = f"em missao #{ag.missao['chamado']}" if ag.missao else "proposta em aberto"
                    await ag.responder(self, msg, acl.REFUSE, {"chamado": c["chamado"], "motivo": motivo})

            elif p == acl.ACCEPT:
                minha = ag.proposta and ag.proposta[0] == msg.thread
                cedendo = minha and ag.proposta[2] is not None
                if minha and not cedendo and ag.missao is None:
                    ag.missao, ag.proposta = c, None
                    await ag.responder(self, msg, acl.INFORM, {"chamado": c["chamado"], "situacao": "a_caminho"})
                elif cedendo and ag.pode_ceder() and ag.missao["chamado"] == ag.proposta[2]:
                    abandonado = ag.missao["chamado"]
                    ag.missao, ag.proposta = c, None
                    await ag.responder(self, msg, acl.INFORM, {"chamado": c["chamado"], "situacao": "a_caminho",
                                                               "abandonou": abandonado})
                else:
                    await ag.responder(self, msg, acl.FAILURE, {"chamado": c["chamado"], "motivo": "indisponivel"})

            elif p == acl.REJECT:
                if ag.proposta and ag.proposta[0] == msg.thread:
                    ag.proposta = None

    class ReceberOrdens(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg:
                return
            c = acl.ler(msg)
            ag: AgenteAmbulancia = self.agent
            if acl.perf(msg) == acl.INFORM and "hospital" in c and ag.missao \
                    and c.get("chamado") == ag.missao["chamado"]:
                ag.hospital = c

    # ------------------------------------------------------------------ máquina de estados
    class Estado(State):
        async def run(self):
            await self.agent.esperar_tick()
            self.set_next_state(await self.passo(self.agent))

    class Livre(Estado):
        async def passo(self, ag):
            if ag.missao:
                ag.cidade.atuador_status(ag.nome, A_CAMINHO)
                return A_CAMINHO
            if ag.cidade.sensor_gps(ag.nome) != ag.base:
                ag.cidade.atuador_status(ag.nome, "RETORNANDO")      # livre para novos CFPs
                ag.mover(ag.base)
            else:
                ag.cidade.atuador_status(ag.nome, LIVRE)
            return LIVRE

    class ACaminho(Estado):
        async def passo(self, ag):
            if not ag.mover(ag.missao["pos"]):
                return A_CAMINHO
            ag.timer = ag.rng.randint(*config.TEMPO_NO_LOCAL)
            ag.cidade.atuador_status(ag.nome, NO_LOCAL)
            chamado = ag.missao["chamado"]
            await ag.enviar(self, "regulador", acl.INFORM, acl.ONT_MISSAO,
                            {"chamado": chamado, "situacao": "no_local"})
            await ag.notificar_monitor(self, "chegada_local", chamado=chamado, ambulancia=ag.nome)
            return NO_LOCAL

    class NoLocal(Estado):
        async def passo(self, ag):
            ag.timer -= 1
            if ag.timer > 0:
                return NO_LOCAL
            m = ag.missao
            ag.cidade.atuador_embarcar(ag.nome, m["chamado"])                # ATUADOR
            ag.cidade.atuador_status(ag.nome, AGUARDANDO_LEITO)
            await ag.enviar(self, "regulador", acl.REQUEST, acl.ONT_MISSAO, {
                "pedido": "leito", "chamado": m["chamado"], "especialidade": m["especialidade"],
                "gravidade": m["gravidade"], "pos": m["pos"]},
                conversa=f"missao-{m['chamado']}", protocolo=acl.PROTO_REQUEST)
            return AGUARDANDO_LEITO

    class AguardandoLeito(Estado):
        async def passo(self, ag):
            if ag.hospital:
                ag.cidade.atuador_status(ag.nome, TRANSPORTANDO)
                return TRANSPORTANDO
            return AGUARDANDO_LEITO

    class Transportando(Estado):
        async def passo(self, ag):
            if not ag.mover(ag.hospital["pos"]):
                return TRANSPORTANDO
            chamado = ag.cidade.atuador_desembarcar(ag.nome)                 # ATUADOR
            h = ag.hospital["hospital"]
            await ag.enviar(self, h, acl.INFORM, acl.ONT_MISSAO, {
                "entrega": chamado, "gravidade": ag.missao["gravidade"], "ambulancia": ag.nome})
            await ag.enviar(self, "regulador", acl.INFORM, acl.ONT_MISSAO,
                            {"chamado": chamado, "situacao": "concluido"})
            await ag.notificar_monitor(self, "entregue", chamado=chamado, ambulancia=ag.nome, hospital=h)
            ag.missao, ag.hospital = None, None
            return LIVRE

    async def setup(self):
        self.add_behaviour(self.Registrar(), acl.template(acl.ONT_REGISTRO))
        self.add_behaviour(self.ResponderCFP(), acl.template(acl.ONT_DESPACHO))
        self.add_behaviour(self.ReceberOrdens(), acl.template(acl.ONT_MISSAO))

        fsm = FSMBehaviour()
        estados = {LIVRE: self.Livre(), A_CAMINHO: self.ACaminho(), NO_LOCAL: self.NoLocal(),
                   AGUARDANDO_LEITO: self.AguardandoLeito(), TRANSPORTANDO: self.Transportando()}
        for nome, est in estados.items():
            fsm.add_state(nome, est, initial=(nome == LIVRE))
            fsm.add_transition(nome, nome)                 # permanecer no estado
        for origem, destino in [(LIVRE, A_CAMINHO), (A_CAMINHO, NO_LOCAL), (NO_LOCAL, AGUARDANDO_LEITO),
                                (AGUARDANDO_LEITO, TRANSPORTANDO), (TRANSPORTANDO, LIVRE)]:
            fsm.add_transition(origem, destino)
        self.add_behaviour(fsm, acl.sem_mensagens())
