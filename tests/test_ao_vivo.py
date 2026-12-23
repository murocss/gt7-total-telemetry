"""Combustível ao vivo (0.18.0): a conta de `gt7/ao_vivo.py` e o cartão do
Painel. A corrida real de 26/10 está em `test_sessoes_reais.py`."""

import json
import os
import shutil
import sys
import tempfile
import tkinter as tk
import types
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))

from gt7 import ao_vivo  # noqa: E402

PASSO = 3                   # 20 amostras por segundo, como a interface
QUADROS = 1200              # volta de 20 s


class Pista:
    """Manda voltas inteiras: 20 s, 1000 m, `consumo` litros cada."""

    def __init__(self, conta, tanque=50.0, total=0, capacidade=100.0):
        self.conta, self.fuel, self.total = conta, tanque, total
        self.capacidade, self.pid, self.carro = capacidade, 1000, 1

    def amostra(self, volta, vel=50.0, **flags):
        self.conta.alimentar({
            "lap_count": volta, "packet_id": self.pid, "fuel_level": self.fuel,
            "fuel_capacity": self.capacidade, "speed_mps": vel,
            "car_code": self.carro, "total_laps": self.total,
            "flags_decoded": dict({"car_on_track": True}, **flags)})

    def volta(self, numero, consumo=2.0, fracao=1.0, abastece=0.0):
        n = int(QUADROS * fracao / PASSO)
        for k in range(n):
            self.amostra(numero)
            self.pid += PASSO
            self.fuel -= consumo * fracao / n
            if abastece and k == n // 2:
                self.fuel += abastece


class Conta(unittest.TestCase):

    def setUp(self):
        self.c = ao_vivo.CombustivelAoVivo()

    def corrida(self, ultima, total=20, consumo=2.0, tanque=50.0):
        p = Pista(self.c, tanque, total)
        for v in range(0, ultima + 1):
            p.volta(v, consumo)
        p.amostra(ultima + 1)
        return p

    def test_antes_da_primeira_volta_limpa_so_mede(self):
        self.corrida(0)
        s = self.c.situacao(20)
        self.assertEqual(s["estado"], "medindo")
        self.assertIsNone(s["consumo"])
        self.assertIsNone(s["saldo"])

    def test_consumo_autonomia_e_saldo(self):
        self.corrida(5)                     # 6 voltas de 2 L: restam 38 L
        s = self.c.situacao()
        self.assertEqual((s["estado"], s["prova"], s["total"]),
                         ("medido", "jogo", 20))
        self.assertAlmostEqual(s["consumo"], 2.0, places=2)
        self.assertAlmostEqual(s["autonomia"], 19.0, places=1)
        self.assertAlmostEqual(s["restantes"], 15.0, places=1)
        self.assertAlmostEqual(s["saldo"], 8.0, places=1)
        self.assertEqual(s["folga"], "sobra")

    def test_falta_e_justo(self):
        self.corrida(5, tanque=40.0)        # 28 L para 15 voltas de 2 L
        s = self.c.situacao()
        self.assertAlmostEqual(s["saldo"], -2.0, places=1)
        self.assertEqual(s["folga"], "falta")
        self.c.zerar()
        self.corrida(5, tanque=42.5)
        self.assertEqual(self.c.situacao()["folga"], "justo")

    def test_no_meio_da_volta_o_saldo_nao_muda(self):
        p = self.corrida(5)
        antes = self.c.situacao()["saldo"]
        p.volta(6, fracao=0.5)
        s = self.c.situacao()
        self.assertAlmostEqual(s["restantes"], 14.5, places=1)
        self.assertAlmostEqual(s["saldo"], antes, places=1)

    def test_media_das_ultimas_acompanha_a_troca_de_mapa(self):
        p = Pista(self.c, 100.0, 40)
        for v in range(1, 11):
            p.volta(v, 2.0)
        for v in range(11, 11 + ao_vivo.VOLTAS_MEDIA):
            p.volta(v, 1.5)
        p.amostra(11 + ao_vivo.VOLTAS_MEDIA)
        self.assertAlmostEqual(self.c.situacao()["consumo"], 1.5, places=2)

    def test_volta_1_no_treino_e_saida_do_box(self):
        p = Pista(self.c)
        p.volta(0, fracao=0.1)
        p.volta(1, fracao=0.5)
        p.amostra(2)
        self.assertEqual(self.c.situacao()["estado"], "medindo")

    def test_pedaco_de_volta_no_meio_nao_entra(self):
        p = Pista(self.c)
        p.volta(1)
        p.volta(2)
        p.volta(3, fracao=0.5)
        p.amostra(4)
        s = self.c.situacao()
        self.assertEqual(s["n_voltas"], 1)
        self.assertAlmostEqual(s["consumo"], 2.0, places=2)

    def test_abastecer_nao_entra_na_media_e_vale_no_saldo(self):
        p = Pista(self.c, 50.0, 20)
        for v in range(0, 6):
            p.volta(v)
        p.volta(6, abastece=30.0)
        p.amostra(7)
        s = self.c.situacao()
        self.assertAlmostEqual(s["consumo"], 2.0, places=2)
        self.assertAlmostEqual(s["tanque"], 66.0, places=1)
        self.assertAlmostEqual(s["saldo"], 66.0 - 28.0, places=1)

    def test_conectar_no_meio_da_volta(self):
        p = Pista(self.c, total=20)
        p.volta(7, fracao=0.5)              # não vi a linha: não mede
        p.amostra(8)
        self.assertEqual(self.c.situacao()["estado"], "medindo")
        p.volta(8)
        p.amostra(9)
        self.assertEqual(self.c.situacao()["estado"], "medido")

    def test_buraco_na_telemetria_estraga_a_volta(self):
        p = Pista(self.c, total=20)
        p.volta(0)
        p.volta(1, fracao=0.5)
        p.pid += 300
        p.volta(1, fracao=0.5)
        p.amostra(2)
        self.assertEqual(self.c.situacao()["estado"], "medindo")

    def test_buraco_na_virada_estraga_as_duas(self):
        p = Pista(self.c, total=20)
        p.volta(0)
        p.volta(1)
        p.pid += 300
        p.volta(2)
        p.amostra(3)
        self.assertEqual(self.c.situacao()["estado"], "medindo")
        p.volta(3)
        p.amostra(4)
        self.assertEqual(self.c.situacao()["n_voltas"], 1)

    def test_consumo_desligado(self):
        self.corrida(3, consumo=0.0)
        s = self.c.situacao()
        self.assertEqual(s["estado"], "desligado")
        self.assertIsNone(s["saldo"])

    def test_contador_que_volta_ou_outro_carro_recomeca(self):
        p = self.corrida(5)
        p.pid += PASSO
        p.amostra(0)
        self.assertEqual(self.c.situacao()["estado"], "medindo")
        self.c.zerar()
        p = self.corrida(5)
        p.carro, p.pid = 2, p.pid + PASSO
        p.amostra(6)
        self.assertEqual(self.c.situacao()["estado"], "medindo")

    def test_pausa_menu_e_replay_nao_alimentam(self):
        p = self.corrida(5)
        antes = self.c.situacao()
        p.pid += PASSO
        p.fuel = 1.0
        p.amostra(6, paused=True)
        p.amostra(6, loading=True)
        p.amostra(-1)
        p.amostra(0, car_on_track=False)
        self.assertEqual(self.c.situacao(), antes)

    def test_prova_acabou(self):
        self.corrida(20)
        s = self.c.situacao()
        self.assertIsNone(s["restantes"])
        self.assertEqual(s["folga"], "")

    def test_prova_da_aba_so_quando_o_jogo_nao_manda(self):
        self.corrida(5, total=20)
        self.assertEqual(self.c.situacao(30)["total"], 20)
        self.c.zerar()
        self.corrida(5, total=0)
        self.assertEqual(self.c.situacao()["prova"], "")
        s = self.c.situacao(30)
        self.assertEqual((s["prova"], s["total"]), ("voltas", 30))
        self.assertAlmostEqual(s["restantes"], 25.0, places=1)

    def test_prova_por_tempo_acaba_na_passagem_depois_do_zero(self):
        # 5 voltas de 20 s desde a linha; prova de 150 s: na 8ª passagem
        # (160 s) o relógio já zerou
        self.corrida(5, total=0)
        s = self.c.situacao(prova_s=150.0)
        self.assertEqual(s["prova"], "tempo")
        self.assertAlmostEqual(s["restantes"], 3.0, places=1)
        # relógio zerado: só falta esta volta
        self.assertAlmostEqual(self.c.situacao(prova_s=60.0)["restantes"], 1.0,
                               places=1)

    def test_prova_por_tempo_sem_ver_a_largada(self):
        p = Pista(self.c)
        for v in (7, 8, 9):
            p.volta(v)
        p.amostra(10)
        s = self.c.situacao(prova_s=600.0)
        self.assertEqual(s["prova"], "tempo")
        self.assertIsNone(s["saldo"])
        self.assertIsNotNone(s["autonomia"])

    def test_eletrico_em_porcentagem(self):
        p = Pista(self.c, 100.0, 20, capacidade=0.0)
        for v in range(0, 3):
            p.volta(v)
        p.amostra(3)
        self.assertEqual(self.c.situacao()["unidade"], "%")

    def test_prova_da_estrategia(self):
        f = ao_vivo.prova_da_estrategia
        self.assertEqual(f({"tipo": "voltas", "voltas": "20"}), (20, 0.0))
        self.assertEqual(f({"tipo": "tempo", "duracao_min": "7,5"}), (0, 450.0))
        self.assertEqual(f({"voltas": "20"}), (20, 0.0))
        for ruim in (None, [], {}, {"voltas": "x"}, {"voltas": "-3"},
                     {"voltas": "nan"}, {"tipo": "tempo", "voltas": "20"}):
            self.assertEqual(f(ruim), (0, 0.0), ruim)


class NoPainel(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        try:
            tk.Tk().destroy()
        except tk.TclError as exc:
            raise unittest.SkipTest("sem display: %s" % exc)
        import gt7_monitor
        cls.gm = gt7_monitor

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._cfg = self.gm.CONFIG_PATH
        self.gm.CONFIG_PATH = os.path.join(self.tmp, "c.json")
        with open(self.gm.CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump({"pista": "Suzuka Circuit"}, fh)
        self.app = self.gm.App()
        self.app.withdraw()
        self.app.update()

    def tearDown(self):
        import ui_inventario
        ui_inventario.fechar(self.app)
        self.gm.CONFIG_PATH = self._cfg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _textos(self):
        self.app._update_combustivel()
        return {k: w.cget("text") for k, w in self.app.comb_labels.items()}

    def test_do_medindo_ao_saldo(self):
        self.assertEqual(set(self._textos().values()), {"-"})
        self.assertIn("medindo", self.app.lbl_comb_nota.cget("text"))
        p = Pista(self.app.combustivel, 40.0, 20)
        for v in range(0, 6):
            p.volta(v)
        p.amostra(6)
        self.assertEqual(self._textos(), {
            "consumo": "2.00 L", "autonomia": "14.0 voltas",
            "restantes": "15.0 voltas", "saldo": "faltam 2.0 L"})
        self.assertEqual(self.app.comb_labels["saldo"].cget("foreground"),
                         self.gm.RED)
        self.assertIn("(do jogo)", self.app.lbl_comb_nota.cget("text"))

    def test_prova_calculada_na_aba_estrategia(self):
        p = Pista(self.app.combustivel, 60.0)
        for v in range(0, 6):
            p.volta(v)
        p.amostra(6)
        self.assertEqual(self._textos()["saldo"], "-")
        self.gm.gravar_estrategia("Suzuka Circuit", {"tipo": "voltas",
                                                     "voltas": "20"})
        self.app._aba_mudou()                       # voltou da Estratégia
        self.assertEqual(self._textos()["saldo"], "sobram 18.0 L")
        self.assertIn("aba Estratégia", self.app.lbl_comb_nota.cget("text"))

    def test_tudo_cabe_na_janela_minima(self):
        """O cartão novo, numa linha própria, jogava os pneus para fora."""
        self.app.combustivel.zerar()
        self.app.geometry("1000x700")
        self.app.deiconify()
        self.app.update()
        self.app.comb_labels["saldo"].definir("faltam 100.0 L")
        self.app.comb_labels["autonomia"].definir("100.0 voltas")
        pneus = self.app.tyre_labels["fl"][0].cv
        comb = self.app.lbl_comb_nota.cv
        for cv in (pneus, comb):
            itens = list(cv.find_withtag("rotulo"))
            itens += [w.item for w in self.app.comb_labels.values()
                      if w.cv is cv]
            for item in itens:
                self.assertLessEqual(cv.bbox(item)[2], cv.winfo_width(),
                                     cv.itemcget(item, "text"))
        # e, na janela padrão, a altura chega até o último pneu
        self.app.geometry("1240x840")
        self.app.update()
        self.assertLessEqual(self.app.tab_dash.winfo_reqheight(),
                             self.app.tab_dash.winfo_height())

    def test_mede_em_outra_aba_e_com_a_tela_congelada(self):
        vistos = []
        self.app.combustivel = types.SimpleNamespace(
            alimentar=vistos.append)
        self.app.client = types.SimpleNamespace(snapshot=lambda: {
            "state": "conectado", "detected_type": "C", "packets_received": 1,
            "packets_decoded": 1, "packets_lost": 0, "decode_errors": 0,
            "heartbeats_sent": 1, "heartbeat_char": "C", "rate": 60.0,
            "last_error": "", "data": {"x": 1}, "raw": b"", "plain": b""})
        self.app.nb.select(self.app.tab_sessao)
        self.app._update()
        self.app.var_freeze.set(True)
        self.app._update()
        self.app.client = None
        self.assertEqual(len(vistos), 2)


if __name__ == "__main__":
    unittest.main()
