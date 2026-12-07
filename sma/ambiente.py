"""
Ambiente do SMA: a cidade simulada.

O ambiente NÃO é um agente. Ele é o "mundo" compartilhado onde os agentes
percebem (sensores) e agem (atuadores). Cada agente só acessa o ambiente por
métodos de sensor/atuador que dizem respeito a ele mesmo — por isso o ambiente
é PARCIALMENTE OBSERVÁVEL para cada agente:

  * Triagem       -> só "ouve" a linha telefônica (fila de ligações).
  * Ambulância    -> só lê o próprio GPS e o trânsito ao seu redor.
  * Hospital      -> só lê a própria ocupação de leitos.
  * Regulador     -> não lê o ambiente; conhece o mundo apenas por mensagens.

Propriedades (Russell & Norvig): parcialmente observável, estocástico,
sequencial, dinâmico, discreto e multiagente (cooperativo).
"""

from __future__ import annotations

import random
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

from . import config

Pos = Tuple[int, int]  # (coluna x, linha y)


def manhattan(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


@dataclass
class Ligacao:
    """Uma ligação recebida pela central (dado bruto, ainda sem triagem)."""
    id: int
    texto: str
    pos: Pos
    tick: int


@dataclass
class Veiculo:
    nome: str
    tipo: str
    base: Pos
    pos: Pos
    status: str = "LIVRE"
    alvo: Optional[Pos] = None
    espera: int = 0                    # ticks restantes presos no trânsito
    paciente: Optional[int] = None     # id do chamado a bordo
    km: int = 0                        # células percorridas


@dataclass
class LeitosHospital:
    nome: str
    rotulo: str
    pos: Pos
    total: int
    especialidades: List[str]
    internados: Dict[int, int] = field(default_factory=dict)   # chamado -> tick da alta
    reservas: Dict[int, str] = field(default_factory=dict)     # chamado -> gravidade
    vaga_zero: int = 0                                          # admissões acima da capacidade

    @property
    def ocupados(self) -> int:
        return len(self.internados) + len(self.reservas)

    @property
    def livres(self) -> int:
        return max(0, self.total - self.ocupados)


class Cidade:
    """Estado do mundo + relógio + geração estocástica de ligações e trânsito."""

    def __init__(self, seed: int = config.SEED):
        # Geradores separados: os chamados e o trânsito são idênticos para a mesma seed,
        # independentemente das decisões dos agentes (comparações justas entre estratégias).
        self.rng = random.Random(seed)                       # chamados
        self.rng_transito = random.Random(seed * 7919 + 1)
        self.rng_hospital = random.Random(seed * 104729 + 2)
        self.largura = config.LARGURA
        self.altura = config.ALTURA
        self.tick = 0
        self._prox_id = 1

        self.linha_telefonica: Deque[Ligacao] = deque()
        self.pacientes_aguardando: Dict[int, Pos] = {}   # vítimas na rua
        self.veiculos: Dict[str, Veiculo] = {}
        self.hospitais: Dict[str, LeitosHospital] = {}
        self.transito: Dict[Pos, int] = {}               # célula -> fator (1 = livre)
        self.eventos_log: Deque[str] = deque(maxlen=12)
        # histórico de ações (sensores e atuadores) para o painel; não influencia os agentes
        self.acoes: Deque[dict] = deque(maxlen=5000)
        self._n_acoes = 0

        for h in config.HOSPITAIS:
            self.hospitais[h["nome"]] = LeitosHospital(
                h["nome"], h["rotulo"], tuple(h["pos"]), h["leitos"], list(h["especialidades"])
            )
        self._sortear_transito()

    # ------------------------------------------------------------ dinâmica do mundo
    def avancar(self) -> None:
        """Avança 1 tick: o mundo muda independentemente dos agentes (ambiente dinâmico)."""
        self.tick += 1

        if self.tick % config.ATUALIZA_TRANSITO_A_CADA == 0:
            self._sortear_transito()
            self.registrar_evento("Trânsito mudou na cidade")

        if self.rng.random() < config.TAXA_CHAMADOS:          # ambiente estocástico
            pos = (self.rng.randrange(self.largura), self.rng.randrange(self.altura))
            self._nova_ligacao(self.rng.choice(config.TEXTOS_LIGACOES), pos)

        for ev in config.EVENTOS:                               # eventos roteirizados
            if ev["tick"] == self.tick:
                self.registrar_evento(f"Acidente com {ev['vitimas']} vítimas em {ev['pos']}")
                for _ in range(ev["vitimas"]):
                    self._nova_ligacao(ev["texto"], tuple(ev["pos"]))

    def _nova_ligacao(self, texto: str, pos: Pos) -> None:
        lig = Ligacao(self._prox_id, texto, pos, self.tick)
        self._prox_id += 1
        self.linha_telefonica.append(lig)
        self.pacientes_aguardando[lig.id] = pos

    def _sortear_transito(self) -> None:
        self.transito = {}
        for _ in range(config.NUM_CONGESTIONAMENTOS):
            r = self.rng_transito
            cx, cy = r.randrange(self.largura), r.randrange(self.altura)
            raio = r.randint(2, 3)
            fator = r.choice([2, 3])
            for x in range(cx - raio, cx + raio + 1):
                for y in range(cy - raio, cy + raio + 1):
                    if 0 <= x < self.largura and 0 <= y < self.altura and manhattan((x, y), (cx, cy)) <= raio:
                        self.transito[(x, y)] = max(self.transito.get((x, y), 1), fator)

    def registrar_evento(self, texto: str) -> None:
        self.eventos_log.appendleft(f"t={self.tick:03d}  {texto}")
        self.registrar_acao("ambiente", "evento", texto)

    def registrar_acao(self, agente: str, tipo: str, texto: str, chamado=None) -> None:
        self._n_acoes += 1
        self.acoes.append({"n": self._n_acoes, "ts": time.time(), "tick": self.tick, "agente": agente,
                           "tipo": tipo, "texto": texto, "chamado": chamado})

    def fator_transito(self, pos: Pos) -> int:
        return self.transito.get(pos, 1)

    # ------------------------------------------------------------ registro de corpos
    def adicionar_veiculo(self, nome: str, tipo: str, base: Pos) -> None:
        self.veiculos[nome] = Veiculo(nome, tipo, tuple(base), tuple(base))

    # ============================================================ SENSORES
    def sensor_linha_telefonica(self) -> Optional[Ligacao]:
        """Triagem: atende a próxima ligação da fila (se houver)."""
        lig = self.linha_telefonica.popleft() if self.linha_telefonica else None
        if lig is not None:
            self.registrar_acao("triagem", "sensor", f"atendeu ligação: {getattr(lig, 'texto', lig)}",
                                getattr(lig, "id", None))
        return lig

    def sensor_gps(self, nome: str) -> Pos:
        """Ambulância: posição atual do próprio veículo."""
        return self.veiculos[nome].pos

    def sensor_transito_local(self, nome: str, raio: int = 2) -> Dict[Pos, int]:
        """Ambulância: percebe o trânsito apenas num raio pequeno ao redor dela."""
        x0, y0 = self.veiculos[nome].pos
        return {
            (x, y): self.fator_transito((x, y))
            for x in range(x0 - raio, x0 + raio + 1)
            for y in range(y0 - raio, y0 + raio + 1)
            if 0 <= x < self.largura and 0 <= y < self.altura
        }

    def sensor_leitos(self, hospital: str) -> LeitosHospital:
        """Hospital: estado dos próprios leitos."""
        return self.hospitais[hospital]

    # ============================================================ ATUADORES
    def atuador_mover(self, nome: str, alvo: Pos, mapa_transito: Dict[Pos, int]) -> bool:
        """
        Move a ambulância 1 célula em direção ao alvo. Entre os dois passos possíveis
        (horizontal / vertical) escolhe o de menor trânsito PERCEBIDO. Entrar numa
        célula congestionada custa (fator-1) ticks extras de espera.
        Retorna True quando o veículo está no alvo.
        """
        v = self.veiculos[nome]
        v.alvo = alvo
        if v.pos == alvo:
            return True
        if v.espera > 0:
            v.espera -= 1
            return False
        x, y = v.pos
        candidatos = []
        if alvo[0] != x:
            candidatos.append((x + (1 if alvo[0] > x else -1), y))
        if alvo[1] != y:
            candidatos.append((x, y + (1 if alvo[1] > y else -1)))
        prox = min(candidatos, key=lambda c: mapa_transito.get(c, 1))
        v.pos = prox
        v.km += 1
        v.espera = self.fator_transito(prox) - 1   # custo REAL (pode diferir do estimado)
        return v.pos == alvo

    def atuador_status(self, nome: str, status: str) -> None:
        """Ambulância: sinaliza seu estado (giroflex/rádio)."""
        if self.veiculos[nome].status != status:
            v = self.veiculos[nome]
            self.registrar_acao(nome, "atuador", f"mudou estado {v.status} → {status}", v.paciente)
        self.veiculos[nome].status = status

    def atuador_embarcar(self, nome: str, chamado: int) -> None:
        """Ambulância: coloca a vítima a bordo (ela sai da rua)."""
        self.pacientes_aguardando.pop(chamado, None)
        self.veiculos[nome].paciente = chamado
        self.registrar_acao(nome, "atuador", f"embarcou a vítima do chamado #{chamado}", chamado)

    def atuador_desembarcar(self, nome: str) -> Optional[int]:
        v = self.veiculos[nome]
        p, v.paciente = v.paciente, None
        self.registrar_acao(nome, "atuador", f"desembarcou a vítima do chamado #{p}", p)
        return p

    def atuador_reservar_leito(self, hospital: str, chamado: int, gravidade: str, vaga_zero=False) -> None:
        h = self.hospitais[hospital]
        h.reservas[chamado] = gravidade
        if vaga_zero:
            h.vaga_zero += 1
        self.registrar_acao(hospital, "atuador", f"reservou leito para o chamado #{chamado} ({gravidade})"
                            + (" — VAGA ZERO" if vaga_zero else ""), chamado)

    def atuador_internar(self, hospital: str, chamado: int) -> int:
        h = self.hospitais[hospital]
        h.reservas.pop(chamado, None)
        alta = self.tick + self.rng_hospital.randint(*config.TEMPO_INTERNACAO)
        h.internados[chamado] = alta
        self.registrar_acao(hospital, "atuador", f"internou o paciente do chamado #{chamado} (alta prevista t={alta})", chamado)
        return alta

    def atuador_dar_alta(self, hospital: str) -> List[int]:
        h = self.hospitais[hospital]
        altas = [c for c, t in h.internados.items() if t <= self.tick]
        for c in altas:
            del h.internados[c]
            self.registrar_acao(hospital, "atuador", f"deu alta ao paciente do chamado #{c}", c)
        return altas

    # ------------------------------------------------------------ painel
    def snapshot(self) -> dict:
        """Fotografia completa do mundo (usada apenas pelo painel de visualização)."""
        return {
            "tick": self.tick,
            "largura": self.largura,
            "altura": self.altura,
            "transito": [[x, y, f] for (x, y), f in self.transito.items()],
            "pacientes": [{"id": i, "pos": p} for i, p in self.pacientes_aguardando.items()],
            "veiculos": [
                {"nome": v.nome, "tipo": v.tipo, "pos": v.pos, "base": v.base, "status": v.status,
                 "alvo": v.alvo, "paciente": v.paciente, "km": v.km}
                for v in self.veiculos.values()
            ],
            "hospitais": [
                {"nome": h.nome, "rotulo": h.rotulo, "pos": h.pos, "total": h.total,
                 "internados": len(h.internados), "reservas": len(h.reservas),
                 "vaga_zero": h.vaga_zero, "especialidades": h.especialidades,
                 "internados_ids": sorted(h.internados), "reservas_ids": sorted(h.reservas)}
                for h in self.hospitais.values()
            ],
            "eventos": list(self.eventos_log),
        }
