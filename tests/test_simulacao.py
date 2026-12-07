"""
Teste de ponta a ponta: roda a simulação com todos os agentes e acompanha cada ligação
do relato até a entrega no hospital. Leva cerca de 20 s por cenário.
"""

import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from sma import config
from sma.agentes.triagem import classificar

RAIZ = Path(__file__).resolve().parent.parent


def rodar(seed: int, estrategia: str = "utilidade", duracao: int = 150, cidade: str = "normal") -> tuple:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cmd = [sys.executable, str(RAIZ / "tests" / "simulacao_instrumentada.py"), str(tmp / "obs.json"),
               "--sem-painel", "--silencioso", "--tick", "0.05", "--seed", str(seed),
               "--estrategia", estrategia, "--duracao", str(duracao), "--cidade", cidade]
        env = {**os.environ, "PYTHONUTF8": "1"}
        proc = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise AssertionError(f"simulação falhou:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
        obs = json.loads((tmp / "obs.json").read_text(encoding="utf-8"))
        rel = json.loads(next((tmp / "resultados").glob("*.json")).read_text(encoding="utf-8"))
        return obs, rel


def especialidades_do_cenario(cidade: str) -> dict:
    """Especialidades de cada hospital no cenário, sem deixar a configuração alterada."""
    if cidade == "grande":
        config.aplicar_cenario_grande()
    espec = {h["nome"]: h["especialidades"] for h in config.HOSPITAIS}
    importlib.reload(config)
    return espec


class TestSimulacaoCompleta(unittest.TestCase):
    CENARIOS = [(42, "utilidade", "normal"), (7, "simples", "normal"), (3, "utilidade", "grande")]

    @classmethod
    def setUpClass(cls):
        cls.resultados = {c: rodar(c[0], estrategia=c[1], cidade=c[2]) for c in cls.CENARIOS}

    def cenarios(self):
        for c, (obs, rel) in self.resultados.items():
            with self.subTest(cenario=c):
                yield c, obs, rel

    def test_cada_ligacao_vira_chamado_com_o_mesmo_texto_e_classificacao(self):
        for c, obs, rel in self.cenarios():
            chamados = {ch["id"]: ch for ch in rel["chamados"]}
            for lig in obs["ligacoes"]:
                if lig["tick"] >= rel["metricas"].get("duracao", 150) - 1:
                    continue                                     # ligou no último minuto
                self.assertIn(lig["id"], chamados, f"ligação #{lig['id']} não virou chamado")
                ch = chamados[lig["id"]]
                self.assertEqual(ch["texto"], lig["texto"], "texto alterado no caminho")
                self.assertEqual(list(ch["pos"]), lig["pos"])
                self.assertEqual((ch["gravidade"], ch["especialidade"]), classificar(lig["texto"]))

    def test_texto_chega_intacto_ao_regulador(self):
        for c, obs, rel in self.cenarios():
            textos = {l["id"]: l["texto"] for l in obs["ligacoes"]}
            pedidos = [m for m in obs["mensagens"] if m["de"] == "triagem" and m["perf"] == "request"]
            self.assertTrue(pedidos)
            for m in pedidos:
                self.assertEqual(m["para"], "regulador")
                self.assertEqual(m["conteudo"]["texto"], textos[m["conteudo"]["chamado"]])

    def test_entregas_vao_para_hospital_com_a_especialidade(self):
        for c, obs, rel in self.cenarios():
            espec = especialidades_do_cenario(c[2])
            entregues = [ch for ch in rel["chamados"] if "entregue" in ch]
            self.assertTrue(entregues, "nenhum paciente entregue")
            for ch in entregues:
                self.assertIn(ch["especialidade"], espec[ch["hospital"]],
                              f"#{ch['id']} ({ch['especialidade']}) foi para {ch['hospital']}")

    def test_linha_do_tempo_de_cada_chamado_esta_em_ordem(self):
        for c, obs, rel in self.cenarios():
            for ch in rel["chamados"]:
                tempos = [ch[k] for k in ("aberto", "despacho", "chegada", "entregue") if k in ch]
                self.assertEqual(tempos, sorted(tempos), f"#{ch['id']}: {tempos}")

    def test_cada_entrega_tem_mensagem_de_ambulancia_para_hospital(self):
        for c, obs, rel in self.cenarios():
            avisos = {(m["de"], m["para"], m["conteudo"].get("entrega")) for m in obs["mensagens"]
                      if m["ont"] == "missao" and m["para"].startswith("hosp_")}
            for ch in rel["chamados"]:
                if "entregue" in ch:
                    self.assertIn((ch["ambulancia"], ch["hospital"], ch["id"]), avisos,
                                  f"#{ch['id']}: sem aviso de entrega ao hospital")

    def test_nenhum_leito_reservado_duas_vezes(self):
        for c, obs, rel in self.cenarios():
            self.assertEqual(obs["capacidade"], [])

    def test_casos_graves_sao_despachados_antes_na_estrategia_utilidade(self):
        obs, rel = self.resultados[(42, "utilidade", "normal")]
        m = rel["metricas"]["por_gravidade"]
        self.assertLessEqual(m["vermelho"]["resposta_media"], m["verde"]["resposta_media"] + 15)


if __name__ == "__main__":
    unittest.main()
