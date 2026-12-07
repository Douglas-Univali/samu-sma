"""
Compara a estratégia do SMA ("utilidade": fila por gravidade + função de utilidade)
com uma linha de base ("simples": fila por ordem de chegada + ambulância mais próxima).

Uso:  python comparar.py            (3 seeds por estratégia, ~1 min no total)
      python comparar.py --seeds 1 2 3 4 5
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from statistics import mean

RAIZ = Path(__file__).resolve().parent


def rodar(estrategia, seed, tick, duracao):
    cmd = [sys.executable, str(RAIZ / "main.py"), "--sem-painel", "--silencioso", "--estrategia", estrategia,
           "--seed", str(seed), "--tick", str(tick), "--duracao", str(duracao)]
    subprocess.run(cmd, check=True, cwd=RAIZ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return json.loads((RAIZ / "resultados" / f"relatorio_{estrategia}_seed{seed}.json").read_text(encoding="utf-8"))["metricas"]


def media(valores):
    v = [x for x in valores if x is not None]
    return round(mean(v), 1) if v else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    p.add_argument("--tick", type=float, default=0.05)
    p.add_argument("--duracao", type=int, default=150)
    a = p.parse_args()

    res = {}
    for est in ("simples", "utilidade"):
        res[est] = []
        for s in a.seeds:
            print(f"  rodando {est:<10} seed={s} ...", flush=True)
            res[est].append(rodar(est, s, a.tick, a.duracao))

    linhas = [
        ("Resposta média VERMELHO (min)", lambda m: m["por_gravidade"]["vermelho"]["resposta_media"]),
        ("VERMELHO dentro da meta (%)", lambda m: m["por_gravidade"]["vermelho"]["dentro_meta_pct"]),
        ("Resposta média AMARELO (min)", lambda m: m["por_gravidade"]["amarelo"]["resposta_media"]),
        ("Resposta média VERDE (min)", lambda m: m["por_gravidade"]["verde"]["resposta_media"]),
        ("Vermelhos atendidos por USA (%)", lambda m: m["vermelho_com_usa_pct"]),
        ("Espera média na fila (min)", lambda m: m["espera_fila_media"]),
        ("Renegociações (preempções)", lambda m: m["preempcoes"]),
        ("Chamados concluídos", lambda m: m["concluidos"]),
        ("Mensagens ACL", lambda m: m["mensagens"]),
    ]
    print(f"\n  Média de {len(a.seeds)} execuções por estratégia\n")
    print(f"  {'Métrica':<34}{'simples':>10}{'utilidade':>12}")
    print("  " + "-" * 56)
    tabela = {}
    for nome, f in linhas:
        s, u = media(map(f, res["simples"])), media(map(f, res["utilidade"]))
        tabela[nome] = {"simples": s, "utilidade": u}
        print(f"  {nome:<34}{str(s):>10}{str(u):>12}")
    Path("resultados/comparacao.json").write_text(json.dumps(tabela, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n  Tabela salva em resultados/comparacao.json\n")


if __name__ == "__main__":
    main()
