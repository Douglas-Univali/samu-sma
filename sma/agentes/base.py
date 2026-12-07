"""Classe base de todos os agentes do SAMU-SMA (herda de spade.agent.Agent)."""

from __future__ import annotations

from typing import Optional

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour

from .. import acl, config
from ..ambiente import Cidade


class AgenteBase(Agent):
    def __init__(self, nome: str, cidade: Cidade):
        super().__init__(acl.jid(nome), config.SENHA_PADRAO)
        self.nome = nome
        self.cidade = cidade

    async def enviar(self, comportamento: CyclicBehaviour, para: str, performativa: str,
                     ontologia: str, conteudo: dict, conversa: Optional[str] = None,
                     protocolo: Optional[str] = None) -> None:
        """Envia uma mensagem FIPA-ACL e registra no Sniffer."""
        msg = acl.criar(para, performativa, ontologia, conteudo, conversa, protocolo)
        await comportamento.send(msg)
        acl.sniffer.registrar(self.cidade.tick, self.nome, para, performativa,
                              ontologia, conteudo, conversa)

    async def responder(self, comportamento, recebida, performativa: str, conteudo: dict) -> None:
        """Responde mantendo ontologia, protocolo e conversation-id da mensagem recebida."""
        await self.enviar(comportamento, acl.nome_de(recebida.sender), performativa,
                          recebida.get_metadata("ontology"), conteudo,
                          recebida.thread, recebida.get_metadata("protocol"))

    async def notificar_monitor(self, comportamento, evento: str, **dados) -> None:
        await self.enviar(comportamento, "monitor", acl.INFORM, acl.ONT_MONITOR,
                          {"evento": evento, "tick": self.cidade.tick, **dados})

    async def registrar_no_df(self, comportamento, servico: str, **dados) -> None:
        await self.enviar(comportamento, "df", acl.REQUEST, acl.ONT_REGISTRO,
                          {"acao": "registrar", "servico": servico, "dados": dados},
                          protocolo=acl.PROTO_REQUEST)
