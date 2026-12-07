"""Ambiente: sensores, atuadores, leitos e o histórico de ações usado pelo painel."""

import json
import unittest

from sma import config
from sma.ambiente import Cidade


class TestCidade(unittest.TestCase):
    def setUp(self):
        self.cidade = Cidade(seed=42)

    def test_linha_telefonica_entrega_o_texto_sem_alteracao(self):
        for _ in range(60):
            self.cidade.avancar()
        lig = self.cidade.sensor_linha_telefonica()
        self.assertIsNotNone(lig, "em 60 minutos deve haver ao menos uma ligação")
        self.assertIn(lig.texto, config.TEXTOS_LIGACOES + [e["texto"] for e in config.EVENTOS])
        acao = self.cidade.acoes[-1]
        self.assertEqual((acao["agente"], acao["tipo"], acao["chamado"]), ("triagem", "sensor", lig.id))
        self.assertIn(lig.texto, acao["texto"])

    def test_evento_roteirizado_gera_varias_vitimas_no_mesmo_ponto(self):
        ev = config.EVENTOS[0]
        while self.cidade.tick < ev["tick"]:
            self.cidade.avancar()
        ligacoes = [l for l in self.cidade.linha_telefonica if l.texto == ev["texto"]]
        self.assertEqual(len(ligacoes), ev["vitimas"])
        self.assertTrue(all(tuple(l.pos) == tuple(ev["pos"]) for l in ligacoes))

    def test_ciclo_do_leito_reserva_internacao_e_alta(self):
        h = next(iter(self.cidade.hospitais))
        leitos = self.cidade.hospitais[h]
        livres = leitos.livres
        self.cidade.atuador_reservar_leito(h, 99, "vermelho")
        self.assertEqual(leitos.livres, livres - 1)
        alta = self.cidade.atuador_internar(h, 99)
        self.assertEqual(leitos.livres, livres - 1)
        self.cidade.tick = alta
        self.assertEqual(self.cidade.atuador_dar_alta(h), [99])
        self.assertEqual(leitos.livres, livres)

    def test_snapshot_e_serializavel_e_mostra_pacientes_por_hospital(self):
        h = next(iter(self.cidade.hospitais))
        self.cidade.atuador_reservar_leito(h, 5, "amarelo")
        snap = self.cidade.snapshot()
        json.dumps(snap)
        hosp = next(x for x in snap["hospitais"] if x["nome"] == h)
        self.assertEqual(hosp["reservas_ids"], [5])


if __name__ == "__main__":
    unittest.main()
