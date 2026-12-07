"""
Agente Regulador (médico regulador da central SAMU) — o coordenador do SMA.

Objetivos:
  1. Garantir que todo chamado receba uma ambulância, priorizando os mais graves.
  2. Escolher a ambulância de maior UTILIDADE (tempo estimado + tipo adequado).
  3. Garantir leito hospitalar com a especialidade certa para cada paciente.

Não possui sensores físicos: conhece o mundo SOMENTE pelas mensagens que recebe
(propostas das ambulâncias, propostas dos hospitais, avisos do DF).

Protocolos:
  * FIPA-Request    com a Triagem (REQUEST -> AGREE)
  * FIPA-Subscribe  com o DF (descobre ambulâncias e hospitais dinamicamente)
  * Contract Net    com as Ambulâncias (CFP -> PROPOSE/REFUSE -> ACCEPT/REJECT -> INFORM/FAILURE)
  * Contract Net    com os Hospitais (idem, para leitos) + "vaga zero" se ninguém tiver leito

Tipo: agente baseado em utilidade (escolhe a proposta que minimiza o custo).
"""

import asyncio
import heapq
import itertools
import time

from spade.behaviour import CyclicBehaviour, OneShotBehaviour

from .. import acl, config
from ..ambiente import manhattan
from .base import AgenteBase


class AgenteRegulador(AgenteBase):
    def __init__(self, cidade, estrategia: str = "utilidade"):
        super().__init__("regulador", cidade)
        self.estrategia = estrategia          # "utilidade" (SMA completo) | "simples" (baseline)
        self.fila = []                        # heap de chamados aguardando ambulância
        self._seq = itertools.count()
        self.ambulancias = {}                 # nome -> {tipo, base}   (vindo do DF)
        self.hospitais = {}                   # nome -> {pos, especialidades}
        self.chamados = {}                    # conhecimento do regulador sobre cada chamado
        self.ocupadas = set()                 # CRENÇA: ambulâncias que ele acredita estarem em missão
        self.ultimo_cfp = -999                # tick da última rodada de CFP

    # ------------------------------------------------------------------ fila de prioridade
    def enfileirar(self, chamado: dict) -> None:
        if self.estrategia == "utilidade":
            chave = (config.PRIORIDADE[chamado["gravidade"]], chamado["aberto_em"])
        else:                                  # baseline: ordem de chegada (FIFO)
            chave = (chamado["aberto_em"],)
        heapq.heappush(self.fila, (chave, next(self._seq), chamado))

    # ------------------------------------------------------------------ função de utilidade
    def custo(self, proposta: dict, chamado: dict) -> float:
        """Menor custo = melhor proposta."""
        custo = proposta["eta"]
        if self.estrategia == "simples":
            return custo                       # baseline: só a mais próxima
        if chamado["gravidade"] == "vermelho" and proposta["tipo"] == "USB":
            custo += config.PENALIDADE_USB_EM_VERMELHO
        if chamado["gravidade"] == "verde" and proposta["tipo"] == "USA":
            custo += config.PENALIDADE_USA_EM_VERDE
        if proposta.get("preempcao"):
            custo += config.PENALIDADE_PREEMPCAO
        return custo

    def permite_preempcao(self, chamado: dict) -> bool:
        return self.estrategia == "utilidade" and chamado["gravidade"] == "vermelho"

    @staticmethod
    def limpo(chamado: dict) -> dict:
        campos = ("chamado", "pos", "gravidade", "especialidade", "texto", "aberto_em")
        return {k: chamado[k] for k in campos}

    # ================================================================== COMPORTAMENTOS
    class AssinarDF(OneShotBehaviour):
        """Assina o DF para ser avisado sempre que ambulâncias/hospitais entrarem ou saírem."""
        async def run(self):
            for servico in ("ambulancia", "hospital"):
                await self.agent.enviar(self, "df", acl.SUBSCRIBE, acl.ONT_REGISTRO,
                                        {"servico": servico}, protocolo=acl.PROTO_SUBSCRIBE)

    class AtualizarDiretorio(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg or acl.perf(msg) != acl.INFORM:
                return
            c = acl.ler(msg)
            ag: AgenteRegulador = self.agent
            destino = ag.ambulancias if c["servico"] == "ambulancia" else ag.hospitais
            novos = set(c["agentes"]) - set(destino)
            destino.clear()
            destino.update(c["agentes"])
            if novos and ag.cidade.tick > 0:
                ag.cidade.registrar_evento(f"DF avisou: {', '.join(sorted(novos))} entrou no sistema")

    class ReceberChamados(CyclicBehaviour):
        """FIPA-Request: a Triagem pede atendimento; o Regulador concorda e enfileira."""
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg or acl.perf(msg) != acl.REQUEST:
                return
            ag: AgenteRegulador = self.agent
            c = acl.ler(msg)
            ag.chamados[c["chamado"]] = {**c, "status": "fila"}
            ag.enfileirar(ag.limpo(c))
            await ag.responder(self, msg, acl.AGREE, {"chamado": c["chamado"], "fila": len(ag.fila)})

    class Despacho(CyclicBehaviour):
        """Contract Net com as ambulâncias, um chamado por rodada, por ordem de prioridade."""
        rodada = 0

        async def run(self):
            ag: AgenteRegulador = self.agent
            # Modelo interno da frota: se acredita que todas estão ocupadas, só volta a
            # perguntar quando alguma avisar que concluiu (ou a cada 10 min, por segurança).
            acredita_livres = set(ag.ambulancias) - ag.ocupadas
            intervalo = 2 if ag.fila and ag.permite_preempcao(ag.fila[0][2]) else 10
            reprobe = ag.cidade.tick - ag.ultimo_cfp >= intervalo
            if not ag.fila or not ag.ambulancias or (not acredita_livres and not reprobe):
                await asyncio.sleep(0.05)
                return

            _, _, chamado = heapq.heappop(ag.fila)
            self.rodada += 1
            conv = f"desp-{chamado['chamado']}-{self.rodada}"
            participantes = list(ag.ambulancias)
            ag.ultimo_cfp = ag.cidade.tick

            # 1) CFP para todas as ambulâncias conhecidas
            for amb in participantes:
                await ag.enviar(self, amb, acl.CFP, acl.ONT_DESPACHO, {
                    "chamado": chamado["chamado"], "pos": chamado["pos"],
                    "gravidade": chamado["gravidade"],
                    "permite_preempcao": ag.permite_preempcao(chamado)}, conv, acl.PROTO_CNP)

            # 2) Coleta PROPOSE / REFUSE até todas responderem ou estourar o prazo
            propostas = await self.coletar(conv, len(participantes), {acl.PROPOSE, acl.REFUSE})
            validas = {n: c for n, (p, c) in propostas.items() if p == acl.PROPOSE}
            for n, (p, c) in propostas.items():          # atualiza a crença sobre a frota
                if p == acl.REFUSE and c.get("motivo", "").startswith("em missao"):
                    ag.ocupadas.add(n)
                elif p == acl.PROPOSE:
                    ag.ocupadas.discard(n)

            if not validas:                      # ninguém livre: volta para a fila
                ag.enfileirar(chamado)
                await asyncio.sleep(config.TICK_SEG)
                return

            # 3) Avaliação pela função de utilidade
            vencedor = min(validas, key=lambda n: ag.custo(validas[n], chamado))
            for amb in validas:
                if amb == vencedor:
                    await ag.enviar(self, amb, acl.ACCEPT, acl.ONT_DESPACHO, chamado, conv, acl.PROTO_CNP)
                else:
                    await ag.enviar(self, amb, acl.REJECT, acl.ONT_DESPACHO,
                                    {"chamado": chamado["chamado"], "motivo": f"escolhida {vencedor}"},
                                    conv, acl.PROTO_CNP)

            # 4) Confirmação do contratado (INFORM) ou falha (FAILURE)
            resp = await self.coletar(conv, 1, {acl.INFORM, acl.FAILURE})
            if resp.get(vencedor, (None,))[0] != acl.INFORM:
                ag.enfileirar(chamado)
                return

            p = validas[vencedor]
            ag.ocupadas.add(vencedor)
            if p.get("preempcao"):
                # Renegociação: o chamado verde que a ambulância abandonou volta para a fila
                antigo = ag.chamados[p["preempcao"]]
                antigo["status"] = "fila"
                ag.enfileirar(ag.limpo(antigo))
                ag.cidade.registrar_evento(f"{vencedor} desviada: #{p['preempcao']} (verde) -> "
                                           f"#{chamado['chamado']} (vermelho)")
                await ag.notificar_monitor(self, "preemptado", chamado=p["preempcao"], ambulancia=vencedor)
            ag.chamados[chamado["chamado"]].update(status="despachado", ambulancia=vencedor)
            await ag.notificar_monitor(self, "despachado", chamado=chamado["chamado"], ambulancia=vencedor,
                                       tipo=p["tipo"], eta=p["eta"], propostas=len(validas),
                                       recusas=len(propostas) - len(validas))

        async def coletar(self, conv, esperadas, performativas):
            respostas, prazo = {}, time.monotonic() + config.CFP_TIMEOUT_SEG
            while len(respostas) < esperadas and time.monotonic() < prazo:
                msg = await self.receive(timeout=max(0.01, prazo - time.monotonic()))
                if msg and msg.thread == conv and acl.perf(msg) in performativas:
                    respostas[acl.nome_de(msg.sender)] = (acl.perf(msg), acl.ler(msg))
            return respostas

    class AcompanharMissoes(CyclicBehaviour):
        """Recebe o andamento das missões; quando a ambulância pede leito, abre um CNP com hospitais."""
        async def run(self):
            msg = await self.receive(timeout=10)
            if not msg:
                return
            ag: AgenteRegulador = self.agent
            c = acl.ler(msg)
            info = ag.chamados.get(c.get("chamado"), {})
            if acl.perf(msg) == acl.REQUEST and c.get("pedido") == "leito":
                info["status"] = "aguardando_leito"
                conv = f"leito-{c['chamado']}"
                ag.add_behaviour(ag.AlocarLeito(c, acl.nome_de(msg.sender), msg.thread),
                                 acl.template(acl.ONT_LEITO, conversa=conv))
            elif acl.perf(msg) == acl.INFORM:
                info["status"] = c.get("situacao", info.get("status"))
                if c.get("situacao") == "concluido":
                    ag.ocupadas.discard(acl.nome_de(msg.sender))   # ambulância voltou a ficar livre

    class AlocarLeito(OneShotBehaviour):
        """Contract Net com os hospitais para um paciente específico (1 comportamento por paciente)."""
        def __init__(self, pedido, ambulancia, conversa_amb):
            super().__init__()
            self.pedido, self.ambulancia, self.conversa_amb = pedido, ambulancia, conversa_amb

        async def run(self):
            ag: AgenteRegulador = self.agent
            p = self.pedido
            conv = f"leito-{p['chamado']}"
            hospitais = list(ag.hospitais)
            for h in hospitais:
                await ag.enviar(self, h, acl.CFP, acl.ONT_LEITO, {
                    "chamado": p["chamado"], "especialidade": p["especialidade"],
                    "gravidade": p["gravidade"], "pos": p["pos"]}, conv, acl.PROTO_CNP)

            respostas, prazo = {}, time.monotonic() + config.CFP_TIMEOUT_SEG
            while len(respostas) < len(hospitais) and time.monotonic() < prazo:
                msg = await self.receive(timeout=max(0.01, prazo - time.monotonic()))
                if msg and acl.perf(msg) in (acl.PROPOSE, acl.REFUSE):
                    respostas[acl.nome_de(msg.sender)] = (acl.perf(msg), acl.ler(msg))
            validas = {h: c for h, (pf, c) in respostas.items() if pf == acl.PROPOSE}

            vaga_zero, escolhido = False, None
            # custo = distância + penalidade para hospital quase lotado
            ordem = sorted(validas, key=lambda h: validas[h]["distancia"] + 3 / validas[h]["livres"])
            for i, h in enumerate(ordem):
                await ag.enviar(self, h, acl.ACCEPT, acl.ONT_LEITO, {"chamado": p["chamado"],
                                "gravidade": p["gravidade"]}, conv, acl.PROTO_CNP)
                resp = await self.receive(timeout=config.CFP_TIMEOUT_SEG)    # INFORM ou FAILURE
                if resp and acl.perf(resp) == acl.FAILURE:
                    continue                      # leito foi ocupado por outro pedido: tenta o próximo
                escolhido = h
                for outro in ordem[i + 1:]:
                    await ag.enviar(self, outro, acl.REJECT, acl.ONT_LEITO, {"chamado": p["chamado"],
                                    "gravidade": p["gravidade"]}, conv, acl.PROTO_CNP)
                break
            if escolhido is None:
                # "Vaga zero": nenhum hospital com leito -> o mais próximo com a especialidade
                # é obrigado a receber (prática real da regulação no Brasil).
                vaga_zero = True
                aptos = [h for h, d in ag.hospitais.items() if p["especialidade"] in d["especialidades"]] \
                    or list(ag.hospitais)
                escolhido = min(aptos, key=lambda h: manhattan(tuple(ag.hospitais[h]["pos"]), tuple(p["pos"])))
                await ag.enviar(self, escolhido, acl.REQUEST, acl.ONT_LEITO,
                                {"pedido": "vaga_zero", "chamado": p["chamado"], "gravidade": p["gravidade"]},
                                conv, acl.PROTO_REQUEST)
                await self.receive(timeout=config.CFP_TIMEOUT_SEG)       # AGREE

            destino = ag.hospitais[escolhido]
            await ag.enviar(self, self.ambulancia, acl.INFORM, acl.ONT_MISSAO, {
                "chamado": p["chamado"], "hospital": escolhido, "pos": destino["pos"],
                "vaga_zero": vaga_zero}, self.conversa_amb, acl.PROTO_REQUEST)
            ag.chamados.get(p["chamado"], {}).update(status="transporte", hospital=escolhido)
            await ag.notificar_monitor(self, "leito_alocado", chamado=p["chamado"], hospital=escolhido,
                                       vaga_zero=vaga_zero, propostas=len(validas))

    async def setup(self):
        self.add_behaviour(self.AtualizarDiretorio(), acl.template(acl.ONT_REGISTRO))
        self.add_behaviour(self.AssinarDF(), acl.sem_mensagens())
        self.add_behaviour(self.ReceberChamados(), acl.template(acl.ONT_CHAMADO))
        self.add_behaviour(self.Despacho(), acl.template(acl.ONT_DESPACHO))
        self.add_behaviour(self.AcompanharMissoes(), acl.template(acl.ONT_MISSAO))
