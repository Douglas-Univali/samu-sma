"""
Camada de comunicação FIPA-ACL sobre o SPADE.

Cada mensagem carrega:
  performative  -> ato de fala FIPA (request, inform, cfp, propose, ...)
  ontology      -> "assunto" da conversa; usado nos Templates para rotear a
                   mensagem ao comportamento certo dentro do agente
  protocol      -> protocolo de interação (fipa-request, fipa-contract-net, ...)
  thread        -> conversation-id; identifica uma negociação específica
  body          -> conteúdo em JSON

O Sniffer (inspirado no Sniffer Agent do JADE) registra todas as mensagens para
o painel, o terminal e as métricas.
"""

from __future__ import annotations

import json
import time
from collections import Counter, deque
from typing import Optional

from spade.message import Message
from spade.template import Template

from . import config

# ------------------------------------------------------------------ performativas FIPA
REQUEST = "request"
AGREE = "agree"
REFUSE = "refuse"
INFORM = "inform"
FAILURE = "failure"
QUERY_REF = "query-ref"
SUBSCRIBE = "subscribe"
CFP = "cfp"
PROPOSE = "propose"
ACCEPT = "accept-proposal"
REJECT = "reject-proposal"

# ------------------------------------------------------------------ ontologias do domínio
ONT_REGISTRO = "registro"          # páginas amarelas (DF)
ONT_CHAMADO = "chamado"            # triagem -> regulador
ONT_DESPACHO = "despacho"          # regulador <-> ambulâncias (Contract Net)
ONT_LEITO = "leito"                # regulador <-> hospitais (Contract Net)
ONT_MISSAO = "missao"              # andamento da missão (ambulância, regulador, hospital)
ONT_MONITOR = "monitoramento"      # eventos para o agente Monitor

PROTO_REQUEST = "fipa-request"
PROTO_CNP = "fipa-contract-net"
PROTO_SUBSCRIBE = "fipa-subscribe"


def jid(nome: str) -> str:
    return f"{nome}@{config.DOMINIO}"


def nome_de(remetente) -> str:
    """'usa1@localhost/abc' -> 'usa1'"""
    return str(remetente).split("@")[0]


def criar(para: str, performativa: str, ontologia: str, conteudo: dict,
          conversa: Optional[str] = None, protocolo: Optional[str] = None) -> Message:
    msg = Message(to=jid(para))
    msg.set_metadata("performative", performativa)
    msg.set_metadata("ontology", ontologia)
    msg.set_metadata("language", "json")
    if protocolo:
        msg.set_metadata("protocol", protocolo)
    if conversa:
        msg.thread = conversa
    msg.body = json.dumps(conteudo, ensure_ascii=False)
    return msg


def ler(msg: Message) -> dict:
    try:
        return json.loads(msg.body) if msg.body else {}
    except json.JSONDecodeError:
        return {"texto": msg.body}


def perf(msg: Message) -> str:
    return msg.get_metadata("performative")


def template(ontologia: str, performativa: Optional[str] = None, conversa: Optional[str] = None) -> Template:
    t = Template()
    t.set_metadata("ontology", ontologia)
    if performativa:
        t.set_metadata("performative", performativa)
    if conversa:
        t.thread = conversa
    return t


def sem_mensagens() -> Template:
    """Template que nunca casa: para comportamentos que só percebem/agem no ambiente.
    (No SPADE, um comportamento SEM template recebe TODAS as mensagens do agente.)"""
    return template("_interno")


# ------------------------------------------------------------------ Sniffer
CORES = {
    REQUEST: "\033[94m", AGREE: "\033[92m", REFUSE: "\033[91m", INFORM: "\033[37m",
    FAILURE: "\033[91m", QUERY_REF: "\033[96m", SUBSCRIBE: "\033[96m", CFP: "\033[93m",
    PROPOSE: "\033[95m", ACCEPT: "\033[92m", REJECT: "\033[90m",
}
RESET = "\033[0m"


class Sniffer:
    def __init__(self):
        self.registros = deque(maxlen=5000)
        self.contagem = Counter()
        self.por_ontologia = Counter()
        self.total = 0
        self.verbose = True
        self.ocultar_monitor = True   # não poluir o terminal com mensagens ao Monitor
        self.inicio = time.time()

    def registrar(self, tick: int, de: str, para: str, performativa: str,
                  ontologia: str, conteudo: dict, conversa: Optional[str]) -> None:
        self.total += 1
        self.contagem[performativa] += 1
        self.por_ontologia[ontologia] += 1
        resumo = resumir(conteudo)
        self.registros.appendleft({
            "n": self.total, "tick": tick, "de": de, "para": para, "perf": performativa,
            "ont": ontologia, "conversa": conversa, "resumo": resumo,
            "ts": time.time(),
            "chamado": conteudo.get("chamado") if isinstance(conteudo, dict) else None,
            "conteudo": _seguro(conteudo),
        })
        if self.verbose and not (self.ocultar_monitor and ontologia == ONT_MONITOR):
            cor = CORES.get(performativa, "")
            print(f"t={tick:03d} {de:>12} -> {para:<12} {cor}{performativa.upper():<16}{RESET}"
                  f" [{ontologia}] {resumo}")


def _seguro(v):
    """Converte o conteúdo da mensagem em algo serializável em JSON (para o painel)."""
    if isinstance(v, dict):
        return {str(k): _seguro(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [_seguro(x) for x in v]
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return str(v)


def resumir(conteudo: dict, limite: int = 90) -> str:
    partes = []
    for k, v in conteudo.items():
        if isinstance(v, (list, tuple)) and len(v) > 4:
            v = f"[{len(v)} itens]"
        partes.append(f"{k}={v}")
    txt = ", ".join(partes)
    return txt if len(txt) <= limite else txt[: limite - 1] + "…"


sniffer = Sniffer()
