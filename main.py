"""
SAMU-SMA — Sistema Multiagente para despacho de ambulâncias (simulação no terminal).

Uso:
    python main.py                                        # simulação com log das mensagens ACL
    python main.py --tick 0.3                             # mais rápido (segundos reais por minuto simulado)
    python main.py --estrategia simples                   # linha de base (fila por chegada + mais próxima)
    python main.py --cidade grande                        # cidade 30x30 com mais recursos
    python main.py --sem-painel --silencioso --tick 0.05  # execução rápida, só o relatório final

Para acompanhar visualmente, use o painel interativo:  python painel.py --abrir
"""

import argparse
import asyncio
import logging
import sys
import webbrowser
from pathlib import Path

import spade

from sma import acl, config
from sma.ambiente import Cidade
from sma.agentes.ambulancia import AgenteAmbulancia
from sma.agentes.df import AgenteDF
from sma.agentes.hospital import AgenteHospital
from sma.agentes.monitor import AgenteMonitor
from sma.agentes.regulador import AgenteRegulador
from sma.agentes.triagem import AgenteTriagem


def argumentos():
    p = argparse.ArgumentParser(description="SAMU-SMA: despacho de ambulâncias com agentes SPADE")
    p.add_argument("--duracao", type=int, default=config.DURACAO_TICKS, help="minutos simulados")
    p.add_argument("--tick", type=float, default=config.TICK_SEG, help="segundos reais por minuto simulado")
    p.add_argument("--seed", type=int, default=config.SEED)
    p.add_argument("--estrategia", choices=["utilidade", "simples"], default="utilidade")
    p.add_argument("--porta", type=int, default=config.PORTA_PAINEL)
    p.add_argument("--sem-painel", action="store_true", help="não sobe o painel web")
    p.add_argument("--abrir", action="store_true", help="abre o painel no navegador")
    p.add_argument("--silencioso", action="store_true", help="não imprime as mensagens ACL")
    p.add_argument("--espera-inicial", type=float, default=None,
                   help="segundos de pausa antes de começar (tempo para abrir o painel)")
    p.add_argument("--cidade", choices=["normal", "grande"], default="normal",
                   help="normal = 20x20 (cenário do relatório); grande = 30x30 com mais recursos")
    p.add_argument("--manter-painel", type=float, default=0,
                   help="segundos que o painel continua no ar depois do fim")
    return p.parse_args()


def silenciar_logs():
    for nome in ("spade", "SPADE", "slixmpp", "aiohttp", "asyncio", "pyjabber"):
        logging.getLogger(nome).setLevel(logging.CRITICAL)
    try:
        from loguru import logger
        logger.remove()
    except Exception:
        pass


async def iniciar(agente):
    await agente.start(auto_register=True)
    return agente


async def main(args):
    cidade = Cidade(seed=args.seed)
    acl.sniffer.verbose = not args.silencioso

    # Ordem importa: DF primeiro (páginas amarelas), depois quem se registra nele.
    df = await iniciar(AgenteDF(cidade))
    monitor = AgenteMonitor(cidade, porta=args.porta, painel=not args.sem_painel, estrategia=args.estrategia)
    monitor.duracao = args.duracao
    await iniciar(monitor)
    hospitais = [await iniciar(AgenteHospital(h["nome"], cidade)) for h in config.HOSPITAIS]
    ambulancias = [await iniciar(AgenteAmbulancia(a["nome"], a["tipo"], a["base"], cidade))
                   for a in config.AMBULANCIAS]
    regulador = await iniciar(AgenteRegulador(cidade, estrategia=args.estrategia))
    triagem = await iniciar(AgenteTriagem(cidade))
    agentes = [df, monitor, *hospitais, *ambulancias, regulador, triagem]

    if not args.sem_painel:
        url = f"http://localhost:{args.porta}"
        print(f"\n  Painel: {url}\n")
        if args.abrir:
            webbrowser.open(url)
    espera = args.espera_inicial if args.espera_inicial is not None else (0 if args.sem_painel else 3)
    await asyncio.sleep(max(espera, 1.0))       # dá tempo para registros/assinaturas no DF

    print(f"  {len(agentes)} agentes ativos | estratégia: {args.estrategia} | "
          f"{args.duracao} min simulados | 1 min = {args.tick}s\n")

    # ------------------------------------------------------------ relógio do ambiente
    monitor.tick_seg = args.tick
    monitor.fase = "rodando"
    while cidade.tick < args.duracao:
        await asyncio.sleep(monitor.tick_seg)
        if monitor.pausado:
            continue
        cidade.avancar()
        if cidade.tick == config.REFORCO["tick"]:
            r = config.REFORCO
            cidade.registrar_evento(f"Reforço: ambulância {r['nome']} entrou em serviço")
            agentes.append(await iniciar(AgenteAmbulancia(r["nome"], r["tipo"], r["base"], cidade)))

    monitor.fase = "finalizado"
    await asyncio.sleep(0.5)
    print(monitor.relatorio_texto())
    saida = Path("resultados") / f"relatorio_{args.estrategia}_seed{args.seed}.json"
    monitor.salvar(saida)
    print(f" Relatório salvo em {saida}\n")

    if args.manter_painel:                       # dá tempo do lançador ler o estado final
        await asyncio.sleep(args.manter_painel)
    await monitor.parar_painel()
    for a in agentes:
        await a.stop()


if __name__ == "__main__":
    args = argumentos()
    config.TICK_SEG = args.tick
    if args.cidade == "grande":
        config.aplicar_cenario_grande()
    config.CFP_TIMEOUT_SEG = max(0.6, min(config.CFP_TIMEOUT_SEG, args.tick * 3))
    silenciar_logs()
    try:
        spade.run(main(args), embedded_xmpp_server=True)
    except KeyboardInterrupt:
        sys.exit(0)
