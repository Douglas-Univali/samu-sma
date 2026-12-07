"""Leitura dos relatos pela Triagem: cada texto vira a gravidade e a especialidade certas."""

import unittest

from sma import config
from sma.agentes.triagem import classificar, normalizar

# Resultado esperado para cada ligação do cenário (revisado à mão).
ESPERADO = {
    "Homem de 58 anos com dor forte no peito e suor frio": ("vermelho", "cardio"),
    "Mulher desmaiou na rua e não responde": ("vermelho", "geral"),
    "Acidente de moto, vítima com sangramento intenso": ("vermelho", "trauma"),
    "Idosa caiu da escada e não consegue levantar": ("amarelo", "trauma"),
    "Criança com febre alta há dois dias": ("verde", "geral"),
    "Paciente com falta de ar e chiado no peito": ("amarelo", "geral"),
    "Corte profundo na mão com faca de cozinha": ("amarelo", "trauma"),
    "Pressão alta e dor de cabeça forte": ("amarelo", "cardio"),
    "Dor abdominal leve desde ontem": ("verde", "geral"),
    "Torção no tornozelo jogando futebol": ("verde", "trauma"),
    "Palpitações e tontura ao levantar": ("amarelo", "cardio"),
    "Atropelamento na avenida, vítima consciente": ("amarelo", "trauma"),
    "Colisão entre carro e moto na BR-101, vítima com sangramento intenso": ("vermelho", "trauma"),
}


class TestClassificacao(unittest.TestCase):
    def test_todos_os_textos_do_cenario_tem_resultado_esperado(self):
        textos = config.TEXTOS_LIGACOES + [e["texto"] for e in config.EVENTOS]
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertIn(texto, ESPERADO, "texto novo no cenário: inclua o resultado esperado")
                self.assertEqual(classificar(texto), ESPERADO[texto])

    def test_maiusculas_e_sem_acento_dao_o_mesmo_resultado(self):
        for texto, esperado in ESPERADO.items():
            with self.subTest(texto=texto):
                self.assertEqual(classificar(texto.upper()), esperado)
                self.assertEqual(classificar(normalizar(texto)), esperado)

    def test_texto_desconhecido_e_classificado_de_forma_conservadora(self):
        self.assertEqual(classificar("Pessoa passando mal em casa"), ("amarelo", "geral"))
        self.assertEqual(classificar(""), ("amarelo", "geral"))

    def test_regra_mais_grave_vence(self):
        # "desmaiou" (vermelho) e "caiu" (amarelo) no mesmo relato: vale o mais grave
        self.assertEqual(classificar("Caiu da bicicleta e desmaiou")[0], "vermelho")

    def test_normalizar(self):
        self.assertEqual(normalizar("Não RESPONDE, Palpitações"), "nao responde, palpitacoes")


if __name__ == "__main__":
    unittest.main()
