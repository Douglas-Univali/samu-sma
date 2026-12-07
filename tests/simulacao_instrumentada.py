"""
Roda a simulação completa (main.py) observando o ambiente por dentro, para o teste de ponta a ponta.

Uso: python tests/simulacao_instrumentada.py SAIDA.json [argumentos do main.py]
Grava em SAIDA.json as ligações criadas, as mensagens trocadas e os problemas de capacidade.
"""

import atexit
import json
import runpy
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from sma import acl, ambiente  # noqa: E402

saida = Path(sys.argv.pop(1))
ligacoes, capacidade = [], []

_nova = ambiente.Cidade._nova_ligacao
def nova_ligacao(self, texto, pos):
    _nova(self, texto, pos)
    lig = self.linha_telefonica[-1]
    ligacoes.append({"id": lig.id, "texto": lig.texto, "pos": list(lig.pos), "tick": lig.tick})
ambiente.Cidade._nova_ligacao = nova_ligacao

_avancar = ambiente.Cidade.avancar
def avancar(self):
    _avancar(self)
    for h in self.hospitais.values():
        ocupados = len(h.internados) + len(h.reservas)
        if ocupados > h.total + h.vaga_zero:
            capacidade.append(f"t={self.tick} {h.nome}: {ocupados} ocupados para {h.total} leitos")
ambiente.Cidade.avancar = avancar


def gravar():
    msgs = [{k: r[k] for k in ("tick", "de", "para", "perf", "ont", "chamado", "conteudo")}
            for r in reversed(acl.sniffer.registros)]
    saida.write_text(json.dumps({"ligacoes": ligacoes, "capacidade": capacidade, "mensagens": msgs},
                                ensure_ascii=False), encoding="utf-8")
atexit.register(gravar)

sys.argv = [str(RAIZ / "main.py")] + sys.argv[1:]
runpy.run_path(str(RAIZ / "main.py"), run_name="__main__")
