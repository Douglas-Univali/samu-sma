"""Mensagens FIPA-ACL: o conteúdo enviado é exatamente o conteúdo lido, e o Sniffer registra tudo."""

import json
import unittest

from sma import acl


class TestMensagens(unittest.TestCase):
    def test_criar_e_ler_preserva_conteudo_e_metadados(self):
        conteudo = {"chamado": 7, "texto": "Mulher desmaiou na rua e não responde",
                    "pos": [3, 4], "gravidade": "vermelho"}
        msg = acl.criar("regulador", acl.REQUEST, acl.ONT_CHAMADO, conteudo, "chamado-7", acl.PROTO_REQUEST)
        self.assertEqual(acl.ler(msg), conteudo)                 # acentos e listas intactos
        self.assertEqual(acl.perf(msg), acl.REQUEST)
        self.assertEqual(msg.get_metadata("ontology"), acl.ONT_CHAMADO)
        self.assertEqual(msg.thread, "chamado-7")

    def test_resumir_corta_textos_longos(self):
        r = acl.resumir({"texto": "x" * 300})
        self.assertLessEqual(len(r), 90)
        self.assertTrue(r.endswith("…"))


class TestSniffer(unittest.TestCase):
    def setUp(self):
        self.s = acl.Sniffer()
        self.s.verbose = False

    def test_registra_chamado_conteudo_e_contagens(self):
        self.s.registrar(5, "triagem", "regulador", acl.REQUEST, acl.ONT_CHAMADO,
                         {"chamado": 3, "pos": (1, 2)}, "chamado-3")
        r = self.s.registros[0]
        self.assertEqual((r["tick"], r["de"], r["para"], r["chamado"]), (5, "triagem", "regulador", 3))
        self.assertEqual(r["conteudo"]["pos"], [1, 2])          # tupla convertida para JSON
        self.assertEqual(self.s.total, 1)
        self.assertEqual(self.s.contagem[acl.REQUEST], 1)
        json.dumps(r)                                            # precisa ser serializável para o painel

    def test_mensagens_mais_novas_ficam_no_inicio(self):
        for i in range(3):
            self.s.registrar(i, "a", "b", acl.INFORM, acl.ONT_MISSAO, {"i": i}, None)
        self.assertEqual([r["conteudo"]["i"] for r in self.s.registros], [2, 1, 0])


if __name__ == "__main__":
    unittest.main()
