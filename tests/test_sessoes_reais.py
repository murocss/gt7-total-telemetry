"""Conferências com as sessões reais do piloto (revisão de 09/11/2026).

Cada teste COPIA para uma pasta temporária as sessões que usa (`carregar`
pode migrar o banco) e é pulado se elas não estiverem em `sessoes/` — num
clone do GitHub, sem os dados, eles não rodam. O que o programa grava
(mapas, pistas, log) também vai para a pasta temporária.

Os números esperados são os medidos na revisão: se um deles mudar, ou o
código mudou de propósito (e o número aqui muda junto, com o porquê no
CHANGELOG), ou quebrou alguma coisa.
"""

import os
import random
import shutil
import statistics
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)

from gt7 import analysis as an, estrategia as est, limites, log, mapa  # noqa: E402
from gt7 import session as ses, tracks  # noqa: E402

# GT7_SESSOES_REAIS aponta outra pasta (só lida: as sessões são copiadas)
REAIS = os.environ.get("GT7_SESSOES_REAIS") or os.path.join(RAIZ, "sessoes")
TREINO_RA = "michelin_raceway_road_atlanta_20261025_101837.db"
CORRIDA_RA = "michelin_raceway_road_atlanta_20261026_214656.db"
MAPEAR_SUZUKA = "suzuka_circuit_20261108_200732.db"
SUZUKA = ["suzuka_circuit_20261103_121820.db", "suzuka_circuit_20261103_131722.db",
          "suzuka_circuit_20261103_145046.db", MAPEAR_SUZUKA]
UMA_POR_PISTA = ["autopolis_international_racing_course_20260909_182921.db",
                 TREINO_RA, MAPEAR_SUZUKA, "yas_marina_circuit_20261103_154657.db"]
SPA = ["spa_24h_layout_20261104_130448.db", "spa_24h_layout_20261104_130828.db",
       "spa_24h_layout_20261104_131858.db", "spa_24h_layout_20261104_133028.db",
       "spa_24h_layout_20261104_134053.db"]


class _ComSessoesReais(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._orig = (log.DIR_LOGS, tracks.CONHECIDAS, tracks.PISTAS_USUARIO,
                      mapa.PASTA, limites.ARQUIVO, an.ARQ_ADERENCIA)
        log.DIR_LOGS = os.path.join(self.tmp, "logs")
        tracks.CONHECIDAS = os.path.join(self.tmp, "pistas_conhecidas.json")
        tracks.PISTAS_USUARIO = os.path.join(self.tmp, "pistas_usuario.json")
        tracks._usuario_cache = (None, [])
        mapa.PASTA = os.path.join(self.tmp, "mapas")
        limites.ARQUIVO = os.path.join(self.tmp, "limites.json")
        an.ARQ_ADERENCIA = os.path.join(self.tmp, "aderencia.json")

    def tearDown(self):
        (log.DIR_LOGS, tracks.CONHECIDAS, tracks.PISTAS_USUARIO, mapa.PASTA,
         limites.ARQUIVO, an.ARQ_ADERENCIA) = self._orig
        tracks._usuario_cache = (None, [])
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _abrir(self, *nomes):
        """Copia as sessões para a pasta temporária e as carrega."""
        faltam = [n for n in nomes if not os.path.exists(os.path.join(REAIS, n))]
        if faltam:
            self.skipTest("sem as sessões reais: %s" % ", ".join(faltam))
        saida = []
        for n in nomes:
            copia = os.path.join(self.tmp, n)
            shutil.copy2(os.path.join(REAIS, n), copia)
            saida.append(ses.carregar(copia))
        return saida


class CorridaDeRoadAtlanta(_ComSessoesReais):
    """Treino de 25/10 e corrida de 26/10/2026, Racing Soft."""

    def test_modelo_do_treino_preve_a_corrida_do_outro_dia(self):
        # Validação fora da amostra: o modelo de um dia contra as voltas do
        # outro. Na revisão: 24 voltas limpas, erro médio +0,50 s (0,58%,
        # a corrida foi um pouco mais lenta que o treino), RMSE 0,98 s.
        treino, corrida = self._abrir(TREINO_RA, CORRIDA_RA)
        m = est.modelos_das_sessoes([treino])["Racing Soft"]
        erros = []
        for st in an.segmentar_stints(corrida):
            for idade, v in enumerate(st["voltas"]):
                if v.tempo_ms <= 0 or any(f in ("box", "largada", "incompleta",
                                                "batida", "saida") for f in v.flags):
                    continue
                f = v.canal("fuel")
                erros.append(v.tempo_ms / 1000.0
                             - est.prever(m, idade, f[0] if f else 0.0))
        self.assertGreaterEqual(len(erros), 20)
        self.assertLess(abs(statistics.mean(erros)) / m["media_s"], 0.015)
        self.assertLess((sum(e * e for e in erros) / len(erros)) ** 0.5, 1.5)

    def test_stints_e_parada_medida(self):
        corrida, = self._abrir(CORRIDA_RA)
        self.assertEqual([an.rotulo_stint(st) for st in an.segmentar_stints(corrida)],
                         ["voltas 2 a 13", "voltas 14 a 27"])
        paradas = an.medir_paradas(corrida)
        self.assertEqual([(p["entrada"], p["volta"]) for p in paradas], [(13, 14)])
        # o que o piloto usava de cabeça: ~33 s
        self.assertAlmostEqual(paradas[0]["perda_s"], 33.4, delta=0.3)


@unittest.skipUnless(tracks.tracados(), "sem dados/tracados_gt_telemetry.json")
class CombustivelAoVivoNaCorrida(_ComSessoesReais):
    """A corrida de 26/10 passada amostra a amostra pela conta do Painel, a
    20 Hz, com o total de 27 voltas que o jogo manda (0.18.0)."""

    def test_depois_da_parada_preve_a_sobra_da_bandeirada(self):
        from gt7 import ao_vivo
        s, = self._abrir(CORRIDA_RA)
        I = ses.CHANNEL_IDX
        conta = ao_vivo.CombustivelAoVivo()
        saldos = {}
        final = None
        for v in s.voltas:
            if v.numero > 27 or (v.numero == 0 and saldos):
                continue
            for a in v.amostras[::3]:
                conta.alimentar({
                    "lap_count": v.numero, "packet_id": a[I["packet_id"]],
                    "fuel_level": a[I["fuel"]], "fuel_capacity": 100.0,
                    "speed_mps": a[I["speed_kmh"]] / 3.6, "car_code": 1,
                    "total_laps": 27, "flags_decoded": {"car_on_track": True}})
            saldos[v.numero] = conta.situacao()["saldo"]
            if v.numero == 27:
                final = v.canal("fuel")[-1]
        self.assertAlmostEqual(final, 2.77, places=2)
        # medido: de 2,51 a 3,98 L entre as voltas 14 e 27
        for n in range(14, 28):
            self.assertLess(abs(saldos[n] - final), 1.3, "volta %d" % n)
        # antes da parada, o que falta é o que se tem de abastecer
        self.assertLess(saldos[12], -50.0)


class ReconhecimentoDaPista(_ComSessoesReais):

    def test_cada_pista_reconhecida_pelas_voltas(self):
        for s in self._abrir(*UMA_POR_PISTA):
            cams = [an.tracado(v, passo=2) for v in s.voltas if not v.parcial and v.amostras]
            r = tracks.identificar_por_posicao(cams)
            with self.subTest(sessao=os.path.basename(s.caminho)):
                self.assertTrue(r and r[0].get("aceito"))
                self.assertEqual(tracks.normalizar_nome(r[0].get("nome_catalogo") or r[0]["nome"]),
                                 tracks.normalizar_nome(s.pista))

    def test_spa_de_04_11_e_o_tracado_normal(self):
        # gravadas com "Spa 24h" no campo, mas o carro andou no traçado
        # normal (0.15.0); com uma volta só, pode não decidir — nunca 24h
        for s in self._abrir(*SPA):
            cams = [an.tracado(v, passo=2) for v in s.voltas if not v.parcial and v.amostras]
            r = tracks.identificar_por_posicao(cams)
            with self.subTest(sessao=os.path.basename(s.caminho), voltas=len(cams)):
                if r and r[0].get("aceito"):
                    self.assertEqual(r[0]["nome"], "Circuit de Spa-Francorchamps")
                else:
                    self.assertLess(len(cams), 2)

    def test_volta_cortada_nao_vira_outra_pista(self):
        for s in self._abrir(*(UMA_POR_PISTA + SPA[1:2])):
            certa = tracks.normalizar_nome(s.pista_auto or s.pista)
            v = next(v for v in s.voltas if not v.parcial and v.amostras)
            cam = an.tracado(v, passo=2)
            for frac in (0.3, 0.6):
                r = tracks.identificar_por_posicao([cam[:int(len(cam) * frac)]])
                with self.subTest(sessao=os.path.basename(s.caminho), parte=frac):
                    if r and r[0].get("aceito"):
                        self.assertEqual(tracks.normalizar_nome(
                            r[0].get("nome_catalogo") or r[0]["nome"]), certa)


class MapaDeSuzuka(_ComSessoesReais):

    def test_a_ordem_das_sessoes_nao_muda_o_mapa(self):
        resumos = {}
        for s in self._abrir(*SUZUKA):
            resumos[mapa.chave_sessao(s)] = mapa.resumir_sessao(s)
        base = mapa.montar(resumos, pista="Suzuka Circuit")
        chaves = list(resumos)
        for semente in range(2):
            random.Random(semente).shuffle(chaves)
            m = mapa.montar({c: resumos[c] for c in chaves}, pista="Suzuka Circuit")
            for k in ("medida_esq", "medida_dir", "montada_esq", "montada_dir",
                      "interpolada_esq", "interpolada_dir"):
                self.assertAlmostEqual(m["estat"][k], base["estat"][k], places=9,
                                       msg="%s, ordem %d" % (k, semente))
            self.assertEqual(m.get("referencia_de"), base.get("referencia_de"))

    def test_mapear_limites_cerca_a_borda(self):
        # a sessão de "Mapear limites" de 08/11, sozinha: na revisão, 23% e
        # 11% de borda medida e mais 30% e 40% cercada pelos pneus (0.15.0)
        s, = self._abrir(MAPEAR_SUZUKA)
        e = mapa.montar({mapa.chave_sessao(s): mapa.resumir_sessao(s)},
                        pista="Suzuka Circuit")["estat"]
        self.assertGreater(e["montada_esq"], 0.2)
        self.assertGreater(e["montada_dir"], 0.2)
        self.assertGreater(e["medida_esq"] + e["montada_esq"], 0.4)


if __name__ == "__main__":
    unittest.main()
