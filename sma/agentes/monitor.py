"""
Agente Monitor — governança e avaliação do SMA.

Objetivo: observar o sistema e medir desempenho, sem interferir nas decisões.
Recebe INFORMs (ontologia "monitoramento") de todos os agentes e calcula:
  * tempo-resposta por gravidade e % dentro da meta
  * tempo de espera na fila do Regulador
  * erro da estimativa de chegada (ETA prometido x real)
  * % de casos vermelhos atendidos por USA, vagas zero, mensagens trocadas

Também publica uma API web com o estado da simulação (/api/estado, /api/historico,
/api/controle), lida pelo painel interativo (painel.py).
Tipo: agente observador (reativo).
"""

import json
import random
from pathlib import Path
from statistics import mean

from aiohttp import web
from spade.behaviour import CyclicBehaviour

from .. import acl, config
from .base import AgenteBase

PAINEL_HTML = Path(__file__).resolve().parent.parent / "web" / "painel.html"


class AgenteMonitor(AgenteBase):
    def __init__(self, cidade, porta=config.PORTA_PAINEL, painel=True, estrategia="utilidade"):
        super().__init__("monitor", cidade)
        self.porta, self.painel, self.estrategia = porta, painel, estrategia
        self.chamados = {}
        self._runner = None
        # controle ao vivo (usado pelo painel interativo)
        self.pausado = False
        self._rng_manual = random.Random()      # local dos chamados digitados no painel (não mexe na seed)
        self.tick_seg = config.TICK_SEG
        self.fase = "iniciando"          # iniciando | rodando | finalizado

    # ------------------------------------------------------------------ coleta
    class Coletar(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if msg:
                self.agent.processar(acl.ler(msg))

    def processar(self, e: dict) -> None:
        ev, t = e.get("evento"), e.get("tick")
        c = self.chamados.setdefault(e.get("chamado"), {}) if "chamado" in e else None
        if ev == "chamado_aberto":
            c.update(id=e["chamado"], texto=e["texto"], gravidade=e["gravidade"],
                     especialidade=e["especialidade"], pos=e["pos"], aberto=e["aberto_em"],
                     triado=t, status="fila")
        elif ev == "despachado":
            c.update(despacho=t, ambulancia=e["ambulancia"], tipo=e["tipo"], eta=e["eta"],
                     propostas=e["propostas"], status="a caminho")
        elif ev == "preemptado":
            for k in ("despacho", "ambulancia", "tipo", "eta"):
                c.pop(k, None)
            c.update(status="fila", preemptado=c.get("preemptado", 0) + 1)
        elif ev == "chegada_local":
            c.update(chegada=t, status="no local")
        elif ev == "leito_alocado":
            c.update(hospital=e["hospital"], vaga_zero=e["vaga_zero"], status="transporte")
        elif ev == "entregue":
            c.update(entregue=t, status="concluído")

    # ------------------------------------------------------------------ métricas
    def metricas(self) -> dict:
        cs = [c for c in self.chamados.values() if "aberto" in c]
        por_grav = {}
        for g, meta in config.METAS_RESPOSTA.items():
            grupo = [c for c in cs if c["gravidade"] == g]
            atendidos = [c for c in grupo if "chegada" in c]
            tempos = [c["chegada"] - c["aberto"] for c in atendidos]
            por_grav[g] = {
                "chamados": len(grupo), "atendidos": len(atendidos), "meta": meta,
                "resposta_media": round(mean(tempos), 1) if tempos else None,
                "resposta_max": max(tempos) if tempos else None,
                "dentro_meta_pct": round(100 * sum(x <= meta for x in tempos) / len(tempos)) if tempos else None,
            }
        despachados = [c for c in cs if "despacho" in c]
        chegaram = [c for c in cs if "chegada" in c and "eta" in c]
        vermelhos = [c for c in despachados if c["gravidade"] == "vermelho"]
        return {
            "estrategia": self.estrategia,
            "total": len(cs),
            "na_fila": sum(1 for c in cs if c.get("status") == "fila"),
            "em_atendimento": sum(1 for c in cs if c.get("status") in ("a caminho", "no local", "transporte")),
            "concluidos": sum(1 for c in cs if "entregue" in c),
            "por_gravidade": por_grav,
            "espera_fila_media": round(mean(c["despacho"] - c["aberto"] for c in despachados), 1) if despachados else None,
            "erro_eta_medio": round(mean(abs((c["chegada"] - c["despacho"]) - c["eta"]) for c in chegaram), 1) if chegaram else None,
            "vermelho_com_usa_pct": round(100 * sum(c["tipo"] == "USA" for c in vermelhos) / len(vermelhos)) if vermelhos else None,
            "vagas_zero": sum(1 for c in cs if c.get("vaga_zero")),
            "preempcoes": sum(c.get("preemptado", 0) for c in cs),
            "mensagens": acl.sniffer.total,
            "mensagens_monitor": acl.sniffer.por_ontologia[acl.ONT_MONITOR],
            "mensagens_por_performativa": dict(acl.sniffer.contagem.most_common()),
        }

    def relatorio_texto(self) -> str:
        m = self.metricas()
        linhas = [
            "", "=" * 66,
            f" RELATÓRIO FINAL — estratégia '{m['estrategia']}' — {self.cidade.tick} min simulados",
            "=" * 66,
            f" Chamados: {m['total']}  | concluídos: {m['concluidos']}  | em atendimento: "
            f"{m['em_atendimento']}  | na fila: {m['na_fila']}",
            "",
            f" {'Gravidade':<10}{'Chamados':>9}{'Atend.':>8}{'Resp. média':>13}{'Máx':>6}{'Na meta':>10}",
        ]
        for g, d in m["por_gravidade"].items():
            rm = f"{d['resposta_media']} min" if d["resposta_media"] is not None else "-"
            dm = f"{d['dentro_meta_pct']}%" if d["dentro_meta_pct"] is not None else "-"
            linhas.append(f" {g:<10}{d['chamados']:>9}{d['atendidos']:>8}{rm:>13}"
                          f"{(d['resposta_max'] or '-'):>6}{dm:>10}   (meta ≤ {d['meta']} min)")
        linhas += [
            "",
            f" Espera média na fila do regulador : {m['espera_fila_media']} min",
            f" Erro médio da estimativa (ETA)    : {m['erro_eta_medio']} min",
            f" Vermelhos atendidos por USA       : {m['vermelho_com_usa_pct']}%",
            f" Vagas zero acionadas              : {m['vagas_zero']}",
            f" Renegociações (desvios p/ vermelho): {m['preempcoes']}",
            f" Mensagens ACL trocadas            : {m['mensagens']}",
            "   " + ", ".join(f"{k}={v}" for k, v in m["mensagens_por_performativa"].items()),
            "=" * 66,
        ]
        return "\n".join(linhas)

    def salvar(self, caminho: Path) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        dados = {"metricas": self.metricas(),
                 "chamados": sorted((c for c in self.chamados.values() if "id" in c), key=lambda c: c["id"])}
        caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------ painel web
    async def _estado(self, request):
        dados = {
            "mundo": self.cidade.snapshot(),
            "metricas": self.metricas(),
            "chamados": sorted((c for c in self.chamados.values() if "id" in c),
                               key=lambda c: -c["id"]),
            "mensagens": [r for r in acl.sniffer.registros if r["ont"] != acl.ONT_MONITOR][:40],
            "agentes": sorted({r["de"] for r in acl.sniffer.registros} | {r["para"] for r in acl.sniffer.registros}),
            "duracao": getattr(self, "duracao", None),
            "controle": {"pausado": self.pausado, "tick_seg": self.tick_seg, "fase": self.fase},
        }
        return web.json_response(dados)

    async def _historico(self, request):
        """Tudo o que aconteceu depois de 'dm' (mensagens) e 'da' (ações): o painel acumula."""
        dm, da = int(request.query.get("dm", 0)), int(request.query.get("da", 0))
        msgs = [r for r in acl.sniffer.registros if r["n"] > dm and r["ont"] != acl.ONT_MONITOR]
        acoes = [a for a in self.cidade.acoes if a["n"] > da]
        return web.json_response({"mensagens": list(reversed(msgs)), "acoes": acoes,
                                  "dm": acl.sniffer.total, "da": self.cidade._n_acoes})

    async def _controle(self, request):
        d = await request.json()
        acao = d.get("acao")
        if acao == "pausar":
            self.pausado = True
        elif acao == "continuar":
            self.pausado = False
        if "tick_seg" in d:
            self.tick_seg = max(0.02, min(3.0, float(d["tick_seg"])))
        return web.json_response({"pausado": self.pausado, "tick_seg": self.tick_seg})

    async def _ligacao(self, request):
        """Chamado digitado no painel: entra na linha telefônica como qualquer outra ligação."""
        d = await request.json()
        texto = " ".join(str(d.get("texto", "")).split())[:300]
        if len(texto) < 3:
            return web.json_response({"ok": False, "erro": "Escreva o relato da ligação."}, status=400)
        c = self.cidade
        pos = d.get("pos")
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            pos = (max(0, min(c.largura - 1, int(pos[0]))), max(0, min(c.altura - 1, int(pos[1]))))
        else:
            pos = (self._rng_manual.randrange(c.largura), self._rng_manual.randrange(c.altura))
        c._nova_ligacao(texto, pos)
        novo = c._prox_id - 1
        c.registrar_evento(f"Ligação feita pelo painel (chamado #{novo}) em {pos}: \"{texto}\"")
        return web.json_response({"ok": True, "id": novo, "pos": list(pos)})

    async def _pagina(self, request):
        return web.FileResponse(PAINEL_HTML)

    async def setup(self):
        self.add_behaviour(self.Coletar(), acl.template(acl.ONT_MONITOR))
        if self.painel:
            app = web.Application()
            app.router.add_get("/", self._pagina)
            app.router.add_static("/static", PAINEL_HTML.parent / "static")
            app.router.add_get("/api/estado", self._estado)
            app.router.add_post("/api/controle", self._controle)
            app.router.add_get("/api/historico", self._historico)
            app.router.add_post("/api/ligacao", self._ligacao)
            self._runner = web.AppRunner(app, access_log=None)
            await self._runner.setup()
            await web.TCPSite(self._runner, "localhost", self.porta).start()

    async def parar_painel(self):
        if self._runner:
            await self._runner.cleanup()
