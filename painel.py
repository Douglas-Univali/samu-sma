"""
SAMU-SMA — painel web interativo.

Uso:
    python painel.py              # painel em http://localhost:8080
    python painel.py --abrir      # e já abre no navegador
    python painel.py --porta 9000

No painel: iniciar, pausar, reiniciar e encerrar a simulação, mudar a velocidade,
voltar no tempo, ver o histórico de cada agente e trocar o cenário.
"""

import argparse
import asyncio

from sma import config
from sma.web.servidor import servir


def main() -> None:
    p = argparse.ArgumentParser(description="Painel web interativo do SAMU-SMA")
    p.add_argument("--porta", type=int, default=config.PORTA_PAINEL, help="porta do painel (padrão 8080)")
    p.add_argument("--abrir", action="store_true", help="abre o painel no navegador")
    a = p.parse_args()
    try:
        asyncio.run(servir(a.porta, a.abrir))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
