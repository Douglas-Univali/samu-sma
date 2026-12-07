"""
Servidor do painel web interativo (usado por painel.py).

Fica no ar o tempo todo e serve a página. Cada "Iniciar simulação" sobe uma simulação nova
(main.py) em outro processo, com um painel interno numa porta própria; este servidor
repassa ao navegador o estado, o histórico e os comandos (pausar, velocidade, encerrar)
e guarda o último estado quando a simulação termina.

Rotas:
    GET  /                 página do painel
    GET  /static/...       CSS e JavaScript
    GET  /api/estado       estado atual (mundo, métricas, chamados)
    GET  /api/historico    mensagens e ações novas desde ?dm=&da=
    GET  /api/cenario      cidade vazia para mostrar antes de iniciar (?cidade=normal|grande)
    POST /api/rodar        inicia uma simulação ({tick, estrategia, seed, duracao, cidade})
    POST /api/controle     pausar, continuar ou mudar a velocidade
    POST /api/parar        encerra a simulação em andamento
    POST /api/ligacao      chamado digitado no painel ({texto, pos?}) entra na simulação em andamento
    POST /api/comparar     roda as duas estratégias com as mesmas seeds ({seeds, duracao, cidade})
    GET  /api/comparar     andamento e resultado da comparação
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

import aiohttp
from aiohttp import web

from .. import config

PASTA_WEB = Path(__file__).resolve().parent
RAIZ_PROJETO = PASTA_WEB.parent.parent
PAINEL_HTML = PASTA_WEB / "painel.html"
PORTA_BASE_SIMULACAO = 8090          # cada simulação usa uma porta entre 8090 e 8099


class ServidorPainel:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.porta_sim = PORTA_BASE_SIMULACAO
        self.ultimo_estado: dict | None = None
        self.sessao: aiohttp.ClientSession | None = None
        self.comparacao: dict = {"fase": "parada"}
        self._tarefa_comparar: asyncio.Task | None = None

    # ------------------------------------------------------------------ processo da simulação
    def simulando(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def encerrar_simulacao(self) -> None:
        if self.simulando():
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None

    async def _repassar(self, metodo: str, rota: str, **kwargs):
        """Chama a API do painel interno da simulação; devolve None se ela não responder."""
        url = f"http://localhost:{self.porta_sim}{rota}"
        try:
            async with self.sessao.request(metodo, url, timeout=aiohttp.ClientTimeout(total=3), **kwargs) as r:
                return await r.json()
        except Exception:
            return None

    # ------------------------------------------------------------------ rotas
    async def pagina(self, request):
        return web.FileResponse(PAINEL_HTML)

    async def estado(self, request):
        if self.simulando():
            dados = await self._repassar("GET", "/api/estado")
            if dados is not None:
                self.ultimo_estado = dados
        if self.ultimo_estado is None:
            return web.json_response({"ocioso": True, "simulando": self.simulando()})
        d = {**self.ultimo_estado, "simulando": self.simulando()}
        if not self.simulando():
            d["controle"] = {**d.get("controle", {}), "fase": "finalizado"}
        return web.json_response(d)

    async def historico(self, request):
        if not self.simulando():
            return web.json_response({"mensagens": [], "acoes": []})
        dados = await self._repassar("GET", f"/api/historico?{request.query_string}")
        return web.json_response(dados or {"mensagens": [], "acoes": []})

    async def cenario(self, request):
        cfg = importlib.reload(config)
        if request.query.get("cidade") == "grande":
            cfg.aplicar_cenario_grande()
        dados = {
            "tick": 0, "largura": cfg.LARGURA, "altura": cfg.ALTURA, "transito": [], "pacientes": [], "eventos": [],
            "veiculos": [{"nome": a["nome"], "tipo": a["tipo"], "pos": list(a["base"]), "base": list(a["base"]),
                          "status": "LIVRE", "alvo": None, "paciente": None, "km": 0} for a in cfg.AMBULANCIAS],
            "hospitais": [{"nome": h["nome"], "rotulo": h["rotulo"], "pos": list(h["pos"]), "total": h["leitos"],
                           "internados": 0, "reservas": 0, "vaga_zero": 0, "especialidades": h["especialidades"],
                           "internados_ids": [], "reservas_ids": []} for h in cfg.HOSPITAIS],
        }
        importlib.reload(config)                     # volta ao cenário padrão
        return web.json_response(dados)

    async def rodar(self, request):
        p = await request.json()
        if self.comparacao.get("fase") == "rodando":
            return web.json_response({"ok": False, "erro": "Aguarde a comparação terminar."}, status=409)
        self.encerrar_simulacao()
        self.ultimo_estado = None
        self.porta_sim = PORTA_BASE_SIMULACAO + (self.porta_sim - PORTA_BASE_SIMULACAO + 1) % 10
        cmd = [sys.executable, str(RAIZ_PROJETO / "main.py"), "--porta", str(self.porta_sim),
               "--silencioso", "--espera-inicial", "1", "--manter-painel", "3",
               "--tick", str(float(p.get("tick", config.TICK_SEG))),
               "--estrategia", "simples" if p.get("estrategia") == "simples" else "utilidade",
               "--seed", str(int(p.get("seed", config.SEED))),
               "--duracao", str(int(p.get("duracao", config.DURACAO_TICKS))),
               "--cidade", "grande" if p.get("cidade") == "grande" else "normal"]
        self.proc = subprocess.Popen(cmd, cwd=RAIZ_PROJETO, env={**os.environ, "PYTHONUTF8": "1"})
        return web.json_response({"ok": True})

    async def controle(self, request):
        if not self.simulando():
            return web.json_response({"ok": False})
        dados = await self._repassar("POST", "/api/controle", json=await request.json())
        return web.json_response(dados or {"ok": False})

    async def parar(self, request):
        self.encerrar_simulacao()
        return web.json_response({"ok": True})

    async def ligacao(self, request):
        if not self.simulando():
            return web.json_response({"ok": False, "erro": "Inicie a simulação antes de fazer uma ligação."}, status=409)
        corpo = await request.json()
        url = f"http://localhost:{self.porta_sim}/api/ligacao"
        try:
            async with self.sessao.post(url, json=corpo, timeout=aiohttp.ClientTimeout(total=3)) as r:
                return web.json_response(await r.json(), status=r.status)
        except Exception:
            return web.json_response({"ok": False, "erro": "A simulação não respondeu."}, status=502)

    # ------------------------------------------------------------------ comparação de estratégias
    async def _rodar_comparacao(self, seeds, duracao, cidade):
        estrategias = ("simples", "utilidade")
        total, feitos = len(seeds) * len(estrategias), 0
        res = {e: [] for e in estrategias}
        try:
            for seed in seeds:
                for est in estrategias:
                    self.comparacao.update(atual=f"{est} · seed {seed}", feitos=feitos, total=total)
                    proc = await asyncio.create_subprocess_exec(
                        sys.executable, str(RAIZ_PROJETO / "main.py"), "--sem-painel", "--silencioso",
                        "--estrategia", est, "--seed", str(seed), "--tick", "0.05", "--duracao", str(duracao),
                        "--cidade", cidade, cwd=RAIZ_PROJETO, env={**os.environ, "PYTHONUTF8": "1"},
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                    if await proc.wait() != 0:
                        raise RuntimeError(f"a execução {est} seed {seed} falhou")
                    arq = RAIZ_PROJETO / "resultados" / f"relatorio_{est}_seed{seed}.json"
                    res[est].append(json.loads(arq.read_text(encoding="utf-8"))["metricas"])
                    feitos += 1
            self.comparacao = {"fase": "pronta", "seeds": seeds, "duracao": duracao, "cidade": cidade,
                               "feitos": feitos, "total": total, "resultado": res}
        except asyncio.CancelledError:
            self.comparacao = {"fase": "parada"}
            raise
        except Exception as e:
            self.comparacao = {"fase": "erro", "erro": str(e)}

    async def comparar(self, request):
        if request.method == "GET":
            return web.json_response(self.comparacao)
        if self.comparacao.get("fase") == "rodando":
            return web.json_response(self.comparacao)
        p = await request.json()
        seeds = [int(x) for x in p.get("seeds", [1, 2, 3])][:5] or [1]
        duracao = max(30, min(600, int(p.get("duracao", config.DURACAO_TICKS))))
        cidade = "grande" if p.get("cidade") == "grande" else "normal"
        self.encerrar_simulacao()            # as duas usariam o mesmo servidor XMPP embutido
        self.comparacao = {"fase": "rodando", "feitos": 0, "total": len(seeds) * 2, "atual": "preparando"}
        self._tarefa_comparar = asyncio.create_task(self._rodar_comparacao(seeds, duracao, cidade))
        return web.json_response(self.comparacao)

    # ------------------------------------------------------------------ aplicação
    def criar_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self.pagina)
        app.router.add_static("/static", PASTA_WEB / "static")
        app.router.add_get("/api/estado", self.estado)
        app.router.add_get("/api/historico", self.historico)
        app.router.add_get("/api/cenario", self.cenario)
        app.router.add_post("/api/rodar", self.rodar)
        app.router.add_post("/api/controle", self.controle)
        app.router.add_post("/api/parar", self.parar)
        app.router.add_post("/api/ligacao", self.ligacao)
        app.router.add_get("/api/comparar", self.comparar)
        app.router.add_post("/api/comparar", self.comparar)
        return app


async def servir(porta: int = config.PORTA_PAINEL, abrir: bool = False) -> None:
    servidor = ServidorPainel()
    servidor.sessao = aiohttp.ClientSession()
    runner = web.AppRunner(servidor.criar_app(), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "localhost", porta).start()
    url = f"http://localhost:{porta}"
    print(f"\n  SAMU-SMA — painel em {url}   (Ctrl+C para sair)\n")
    if abrir:
        webbrowser.open(url)
    try:
        await asyncio.Event().wait()
    finally:
        servidor.encerrar_simulacao()
        await servidor.sessao.close()
        await runner.cleanup()
