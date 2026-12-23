"""Simulador de PS5 para testar a captura sem o console ligado.

Escuta o heartbeat na porta 33739 e responde com pacotes GT7 cifrados a 60 Hz.
O carro roda um circuito fechado com retas e curvas de raios diferentes, troca
marchas, freia nas curvas e esquenta os pneus do lado de fora — o suficiente
para exercitar detecção de voltas, mapa do traçado e a análise térmica.

Uso:
    python gt7_simulator.py                  # responde ao tipo pedido no heartbeat
    python gt7_simulator.py --type A         # força sempre o pacote A
    python gt7_simulator.py --sinais-teste   # preenche campos desconhecidos
"""

from __future__ import annotations

import argparse
import math
import random
import socket
import struct
import sys
import time

from gt7 import log
from gt7 import protocol as proto
from gt7 import trackgen

G = 9.81


class Config:
    """Tudo que dá para variar sem editar o arquivo. Ver --help."""

    def __init__(self, **kw):
        self.comprimento = kw.get("comprimento", 3430.0)
        self.elevacao = kw.get("elevacao", 12.0)
        self.aderencia = kw.get("aderencia", 1.45)
        self.vel_max_kmh = kw.get("vel_max_kmh", 281.0)
        self.carro = kw.get("carro", 1905)
        self.categoria = kw.get("categoria", "Gr.3")
        self.ambiente = kw.get("ambiente", 70.0)
        self.variacao = kw.get("variacao", 0.9)      # % de ritmo entre voltas
        self.consistencia = kw.get("consistencia", 0.6)  # % por curva
        self.erros = kw.get("erros", 0.0)            # chance de erro por volta
        self.degradacao = kw.get("degradacao", 0.0)  # % de aderência por volta
        self.boxes = kw.get("boxes", 0)              # para a cada N voltas
        self.tempo_box = kw.get("tempo_box", 26.0)
        self.saidas = kw.get("saidas", 0.0)          # chance de sair por volta
        self.balanco = kw.get("balanco", 0.0)        # -1 sub .. +1 sobre
        self.reinicia = kw.get("reinicia", 0)        # zera lap_count a cada N
        self.voltas = kw.get("voltas", 0)            # encerra após N (0 = sem fim)
        self.corrida = kw.get("corrida", 0)          # total de voltas no pacote
        self.consumo = kw.get("consumo", 0.006)      # L/s com o pé no fundo


class Carro:
    """Modelo simples: segue a linha do circuito, limitado por aderência."""

    ADERENCIA_LON = 1.15 * G
    MARCHAS = (3.6, 2.5, 1.9, 1.5, 1.22, 1.0)

    # Erro pontual, sorteado com peso. A soma dos pesos é 1.
    # A cauda importa: uma sessão real não é uma gaussiana simétrica de tempos,
    # ela tem voltas normais e alguns desastres. Sem isso a "consistência" do
    # relatório mede uma distribuição que não existe na pista.
    ERROS = (
        (0.50, "freio",   (0.15, 0.45)),   # freia cedo demais, perde na entrada
        (0.28, "larga",   (0.30, 0.80)),   # abre a curva, perde na saída
        (0.15, "trava",   (0.50, 1.20)),   # trava a roda, tem de recompor
        (0.07, "escapada", (1.50, 3.50)),  # escapada feia
    )

    def __init__(self, cfg: Config = None, pista=None):
        self.cfg = cfg or Config()
        self.pista = pista or trackgen.sintetico(self.cfg.comprimento,
                                                 self.cfg.elevacao)
        # O traçado é parametrizado por comprimento de arco, então |dP/dθ| é
        # constante — não precisa de derivada numérica a cada passo.
        self.dpdth = self.pista.comprimento / (2 * math.pi)
        self.ADERENCIA_LAT = self.cfg.aderencia * G
        self.VEL_MAX = self.cfg.vel_max_kmh / 3.6
        self.TEMP_AMBIENTE = self.cfg.ambiente
        self.th = 0.0
        self.v = 30.0
        self.dist = 0.0
        self.volta = 1
        self.voltas_feitas = 0
        self.t_volta = 0.0
        self.ultima_volta_ms = -1
        self.melhor_volta_ms = -1
        self.temp = {r: 75.0 for r in ("fl", "fr", "rl", "rr")}
        self.acel = 0.0
        self.freio = 0.0
        self.a_lat = 0.0
        self.a_lon = 0.0
        self.marcha = 2
        self.rpm = 3000.0
        self.combustivel = 60.0
        self.na_zebra = False
        # estado dos eventos
        self.desgaste = 0.0        # fração de aderência perdida
        self.ritmo = 1.0           # multiplicador de velocidade nesta volta
        self.box_restante = 0.0    # segundos ainda parado nos boxes
        self.trocou_pneu = False
        self.fora_restante = 0.0   # segundos ainda fora da pista
        self.th_saida = None       # onde vai sair da pista nesta volta
        self.encerrar = False
        self.curvas_th = self._mapear_curvas()
        self.qualidade = {}        # índice da curva -> multiplicador da volta
        self.erro_volta = None     # (índice da curva, perda em s, tipo)
        self._erro_ativo = 0.0
        self._sortear_volta()

    def _mapear_curvas(self):
        """Onde estão as curvas, em theta. Base para variar curva a curva."""
        n = 240
        forte = [abs(self.pista.curvatura(2 * math.pi * i / n)) > 0.0035
                 for i in range(n)]
        curvas, ini = [], None
        for i in range(n + 1):
            aqui = forte[i % n] and i < n
            if aqui and ini is None:
                ini = i
            elif not aqui and ini is not None:
                if i - ini >= 2:
                    curvas.append((2 * math.pi * ini / n, 2 * math.pi * i / n))
                ini = None
        return curvas

    def _curva_em(self, th: float):
        """Índice da curva que contém theta, ou None se for reta."""
        for i, (a, b) in enumerate(self.curvas_th):
            if a <= th <= b:
                return i
        return None

    # ------------------------------------------------------------------
    def _sortear_volta(self):
        """Sorteia o ritmo, a execução de cada curva e um erro eventual.

        Três camadas, porque um piloto real varia em três escalas:

        - `variacao`: a volta inteira sai um pouco melhor ou pior (pneu,
          combustível, concentração);
        - `consistencia`: cada curva é executada com qualidade própria — é o
          que faz um setor ganhar enquanto outro perde. Com um multiplicador
          só para a volta toda, todos os micro-setores variavam na mesma
          proporção e a comparação não mostrava nada;
        - `erros`: de vez em quando algo dá errado, sorteado numa tabela com
          peso. É a cauda da distribuição, que uma gaussiana não produz.
        """
        self.ritmo = 1.0 + random.gauss(0.0, self.cfg.variacao / 100.0)
        self.ritmo = max(0.90, min(1.06, self.ritmo))

        sig = self.cfg.consistencia / 100.0
        self.qualidade = {}
        if sig > 0:
            for i in range(len(self.curvas_th)):
                q = 1.0 + random.gauss(0.0, sig)
                self.qualidade[i] = max(0.90, min(1.08, q))

        self.erro_volta = None
        if self.cfg.erros > 0 and random.random() < self.cfg.erros and self.curvas_th:
            r = random.random()
            acum = 0.0
            for peso, tipo, (lo, hi) in self.ERROS:
                acum += peso
                if r <= acum:
                    self.erro_volta = (random.randrange(len(self.curvas_th)),
                                       random.uniform(lo, hi), tipo)
                    break

        self.th_saida = None
        if self.cfg.saidas > 0 and random.random() < self.cfg.saidas:
            self.th_saida = random.uniform(0.4, 5.9)

    def _entrar_no_box(self):
        self.box_restante = self.cfg.tempo_box
        self.trocou_pneu = False

    @property
    def aderencia_lat(self) -> float:
        return self.ADERENCIA_LAT * (1.0 - self.desgaste)

    # ------------------------------------------------------------------
    def _vel_alvo(self, th: float) -> float:
        """Velocidade máxima suportada pela curvatura, olhando à frente."""
        alvo = self.VEL_MAX
        for adiante in (0.0, 0.02, 0.05, 0.09, 0.14, 0.20):
            k = self.pista.curvatura(th + adiante)
            if abs(k) > 1e-7:
                vc = math.sqrt(self.aderencia_lat / abs(k))
                alvo = min(alvo, vc * (1.0 + adiante * 5.0))
        alvo *= self.ritmo
        # execução desta curva em particular
        ic = self._curva_em(th % (2 * math.pi))
        if ic is not None:
            alvo *= self.qualidade.get(ic, 1.0)
            if self.erro_volta and self.erro_volta[0] == ic:
                # o erro custa tempo onde aconteceu, não espalhado pela volta
                alvo *= max(0.45, 1.0 - self.erro_volta[1] * 0.28)
        if self.fora_restante > 0:      # na grama não há o que segurar
            alvo = min(alvo, 22.0)
        if self.box_restante > 0:
            alvo = min(alvo, 11.0)      # pit lane: ~40 km/h e depois parado
        return max(3.0, alvo)

    def passo(self, dt: float):
        x, z = self.pista.ponto(self.th)
        dxn, dzn = self.pista.tangente(self.th)
        norma = self.dpdth
        dx, dz = dxn * norma, dzn * norma
        k = self.pista.curvatura(self.th)

        alvo = self._vel_alvo(self.th)
        if self.v < alvo - 0.5:
            a = min(self.ADERENCIA_LON, (alvo - self.v) * 1.5)
            self.acel, self.freio = min(1.0, a / self.ADERENCIA_LON), 0.0
        elif self.v > alvo + 0.5:
            a = -min(self.ADERENCIA_LON, (self.v - alvo) * 2.2)
            self.acel, self.freio = 0.0, min(1.0, -a / self.ADERENCIA_LON)
        else:
            a = 0.0
            self.acel, self.freio = 0.35, 0.0
        self.v = max(2.0, self.v + a * dt)
        # trava de aderência: a curva atual limita a velocidade, sem margem
        if abs(k) > 1e-7:
            self.v = min(self.v, math.sqrt(self.aderencia_lat / abs(k)))
        self.a_lon = a
        self.a_lat = -k * self.v * self.v      # + = curva à esquerda

        dth = self.v * dt / max(1e-6, norma)
        self.th += dth
        self.dist += self.v * dt
        self.t_volta += dt

        # ---- saída de pista ----
        if (self.th_saida is not None and self.fora_restante <= 0
                and self.th >= self.th_saida):
            self.fora_restante = random.uniform(1.2, 2.4)
            self.th_saida = None
        if self.fora_restante > 0:
            self.fora_restante = max(0.0, self.fora_restante - dt)

        # ---- boxes ----
        if self.box_restante > 0:
            self.box_restante = max(0.0, self.box_restante - dt)
            self.combustivel = min(100.0, self.combustivel + 2.0 * dt)
            # troca de pneu no meio da parada: queda simultânea nas quatro,
            # que é justamente o sinal que a detecção de boxes procura
            if not self.trocou_pneu and self.box_restante < self.cfg.tempo_box * 0.45:
                for r in self.temp:
                    self.temp[r] = self.TEMP_AMBIENTE + 4.0
                self.trocou_pneu = True
                self.desgaste = 0.0

        if self.th >= 2 * math.pi:
            self.th -= 2 * math.pi
            self.ultima_volta_ms = int(self.t_volta * 1000)
            if self.melhor_volta_ms < 0 or self.ultima_volta_ms < self.melhor_volta_ms:
                self.melhor_volta_ms = self.ultima_volta_ms
            self.volta += 1
            self.voltas_feitas += 1
            self.t_volta = 0.0
            self.dist = 0.0
            self.desgaste = min(0.35, self.desgaste
                                + self.cfg.degradacao / 100.0)
            if self.cfg.reinicia and self.voltas_feitas % self.cfg.reinicia == 0:
                self.volta = 1          # o GT7 faz isso ao voltar do menu
            if self.cfg.boxes and self.voltas_feitas % self.cfg.boxes == 0:
                self._entrar_no_box()
            if self.cfg.voltas and self.voltas_feitas >= self.cfg.voltas:
                self.encerrar = True
            self._sortear_volta()

        frac = self.v / self.VEL_MAX
        self.marcha = max(1, min(6, int(frac * 6) + 1))
        rel = self.MARCHAS[self.marcha - 1]
        self.rpm = max(900.0, min(8200.0, self.v * rel * 46.0))

        # temperatura: a roda do lado de fora da curva sofre mais
        lat = self.a_lat / G
        lon = self.a_lon / G
        for r in ("fl", "fr", "rl", "rr"):
            esquerda = r[1] == "l"
            dianteira = r[0] == "f"
            carga = 1.0 + (-lat if esquerda else lat) * 0.55
            carga *= 1.0 + (-lon if dianteira else lon) * 0.25
            carga = max(0.15, carga)
            trabalho = (abs(lat) * 0.9 + abs(lon) * 0.5) * carga
            aquece = trabalho * 11.0
            # pneu gasto trabalha mais quente: dá o que ver na aba térmica
            aquece *= 1.0 + self.desgaste * 1.6
            esfria = (self.temp[r] - self.TEMP_AMBIENTE) * (0.50 + self.v / 500.0)
            self.temp[r] = min(150.0, max(40.0, self.temp[r] + (aquece - esfria) * dt))

        if self.box_restante <= 0:
            self.combustivel = max(0.0, self.combustivel - self.acel
                                   * self.cfg.consumo * dt)
        self.na_zebra = abs(k) > 0.0016 and self.v > 25
        return x, z, dx, dz


def build_packet(carro: Carro, packet_id: int, ptype: str,
                 sinais_teste: bool = False) -> bytes:
    """Monta um pacote a partir do estado do carro e devolve já cifrado."""
    size = proto.TYPE_TO_SIZE[ptype]
    buf = bytearray(size)

    def put(name, value):
        campo = proto.FIELD_BY_NAME[name]
        off = proto.FIELD_OFFSETS[ptype].get(name)
        if off is None:
            return
        struct.pack_into("<" + campo.code, buf, off, value)

    x, z, dx, dz = carro.passo(1 / 60.0)
    norma = math.hypot(dx, dz) or 1.0
    tx, tz = dx / norma, dz / norma
    v = carro.v

    put("magic", proto.PACKET_MAGIC)
    put("position_x", x)
    put("position_y", carro.pista.altura(carro.th))
    put("position_z", z)
    put("velocity_x", tx * v)
    put("velocity_y", 0.0)
    put("velocity_z", tz * v)
    put("rotation_pitch", -carro.a_lon / 60.0)
    put("rotation_yaw", math.atan2(tz, tx) / math.pi)
    put("rotation_roll", carro.a_lat / 90.0)
    put("orientation_north", 0.5 + 0.5 * tx)
    put("angular_velocity_x", 0.0)
    # A guinada sai do vínculo cinemático a_lat = V·ψ̇, com o sinal do GT7
    # real (oposto ao da aceleração lateral). O fator de balanço injeta
    # rotação a mais (sobre-esterço) ou a menos (sub-esterço) de propósito.
    # `sway` já sai invertido (convenção do GT7 real), então a guinada
    # cinemática ψ̇ = a_lat/V usa o a_lat SEM inverter de novo — inverter nos
    # dois lugares dobrava o desvio e o balanço saía em +31 °/s.
    put("angular_velocity_y",
        carro.a_lat / max(6.0, v) * (1.0 + carro.cfg.balanco))
    put("angular_velocity_z", 0.0)
    put("body_height", 0.082 + carro.a_lon / 900.0)
    put("engine_rpm", carro.rpm)
    put("fuel_level", carro.combustivel)
    put("fuel_capacity", 100.0)
    put("speed_mps", v)
    put("boost_raw", 1.0 + 0.55 * carro.acel)
    put("oil_pressure", 4.8 + carro.rpm / 9000.0)
    put("water_temp", 85.0)
    put("oil_temp", 110.0)
    raio = 0.33
    for r in ("fl", "fr", "rl", "rr"):
        put("tyre_temp_" + r, carro.temp[r])
        escorrega = 1.0 + (0.06 * carro.acel if r[0] == "r" else 0.0) \
                        - (0.09 * carro.freio)
        put("wheel_rps_" + r, v * escorrega / raio)
        put("tyre_radius_" + r, raio)
        put("susp_height_" + r,
            0.02 + carro.a_lat / 700.0 * (1 if r[1] == "l" else -1))
    put("packet_id", packet_id)
    put("lap_count", carro.volta)
    put("total_laps", carro.cfg.corrida)
    put("best_lap_ms", carro.melhor_volta_ms)
    put("last_lap_ms", carro.ultima_volta_ms)
    put("day_progression_ms", int((14 * 3600 + packet_id / 60) * 1000) % 86400000)
    put("race_start_position", -1)
    put("pre_race_num_cars", -1)
    put("rpm_alert_min", 6800)
    put("rpm_alert_max", 8000)
    put("calc_max_speed", 285)
    flags = (1 << 0) | (1 << 3) | (1 << 4)
    if carro.rpm > 6800:
        flags |= 1 << 5
    put("flags", flags)
    prox = carro.marcha + 1 if carro.marcha < 6 else 0
    put("gears_byte", carro.marcha | (prox << 4))
    put("throttle_raw", int(255 * carro.acel))
    put("brake_raw", int(255 * carro.freio))
    put("road_plane_x", 0.0)
    put("road_plane_y", 1.0)
    put("road_plane_z", 0.0)
    put("road_plane_distance", -8.0)
    put("clutch", 0.0)
    put("clutch_engagement", 1.0)
    put("rpm_after_clutch", carro.rpm)
    put("transmission_top_speed", 3.1)
    for i, rel in enumerate(Carro.MARCHAS + (0.0, 0.0)):
        put("gear_ratio_%d" % (i + 1), rel)
    put("car_code", carro.cfg.carro)

    if ptype in (proto.PACKET_B, proto.PACKET_TILDE, proto.PACKET_C):
        # O `sway` do GT7 real tem sinal OPOSTO ao da guinada e ao do volante
        # (medido na telemetria do PS5: sway~yaw −0,94 e sway~volante −0,85).
        # O simulador emitia com o mesmo sinal, então qualquer análise de
        # balanço validada aqui saía invertida no jogo de verdade.
        put("wheel_rotation", carro.a_lat / 5.0)
        put("steering_angular_velocity", 0.0)
        put("sway", -carro.a_lat)
        put("heave", 0.4 * math.sin(carro.th * 9))
        put("surge", carro.a_lon)

    if ptype in (proto.PACKET_TILDE, proto.PACKET_C):
        put("throttle_filtered", int(255 * carro.acel))
        put("brake_filtered", int(255 * carro.freio))
        for r in ("fl", "fr", "rl", "rr"):
            put("torque_vector_" + r, 120.0 * carro.acel - 90.0 * carro.freio)
        put("energy_recovery", carro.freio * 18.0)

    if ptype == proto.PACKET_C:
        # Letras como o jogo manda (FL FR RL RR): G é grama — não D, como a
        # documentação dizia e este simulador repetia, o que escondeu por um
        # mês que o programa nunca detectava saída de pista. Na zebra quem
        # pisa são as duas rodas DE UM LADO, o de dentro da curva.
        if carro.fora_restante > 0:
            put("surface_type", b"GGGG")      # quatro rodas na grama
        elif carro.na_zebra:
            put("surface_type", b"TCTC" if carro.a_lat > 0 else b"CTCT")
        else:
            put("surface_type", b"TTTT")
        put("current_lap_ms", int(carro.t_volta * 1000))
        put("wheel_steer_angle_l", carro.a_lat / 55.0)
        put("wheel_steer_angle_r", carro.a_lat / 55.0)
        put("wheel_base", 2.65)
        put("car_category", carro.cfg.categoria.encode("ascii", "replace")[:8])

    if sinais_teste:
        put("unknown_float_1", v / raio)
        put("unknown_float_2", -carro.rpm)
        put("unknown_float_3", random.gauss(0, 1))
        put("unknown_float_4", 42.0)

    return proto.encrypt(bytes(buf), ptype, iv1=random.getrandbits(32))


# Mais pacotes por vez quando o envio atrasa. No Windows o relógio do
# sistema anda de ~15,6 ms em ~15,6 ms: a um pacote por volta do laço, o
# simulador não passava de ~64 pacotes por segundo, e --hz 600 (para rodar a
# simulação 10x mais rápida em teste) dava os mesmos ~70.
RAJADA_MAX = 50


def _agenda(agora: float, proximo: float, periodo: float,
            rajada_max: int = RAJADA_MAX):
    """Quantos pacotes mandar agora e quando é o próximo envio.

    Atrasado menos de 1 s: manda os que devia ter mandado (até `rajada_max`)
    e segue o compasso. Mais de 1 s (cliente que sumiu e voltou, a espera do
    primeiro heartbeat): recomeça do agora, com um pacote só — sem despejar
    de uma vez o que não foi mandado.
    """
    atraso = agora - proximo
    if atraso < 0:
        return 0, proximo
    if atraso > 1.0:
        return 1, agora + periodo
    n = min(rajada_max, int(atraso / periodo) + 1)
    return n, proximo + n * periodo


def main() -> int:
    ap = argparse.ArgumentParser(description="Simulador de telemetria GT7")
    ap.add_argument("--type", default=None, choices=["A", "B", "~", "C"],
                    help="força um tipo de pacote (padrão: o pedido pelo heartbeat)")
    ap.add_argument("--hz", type=float, default=60.0, help="taxa de envio (padrão 60)")
    ap.add_argument("--port", type=int, default=proto.HEARTBEAT_PORT)
    ap.add_argument("--dest-port", type=int, default=proto.TELEMETRY_PORT)
    ap.add_argument("--sinais-teste", action="store_true",
                    help="preenche campos desconhecidos com sinais sintéticos")

    g = ap.add_argument_group("pista")
    g.add_argument("--pista", default="",
                   help="pista a simular: nome de circuito do jogo "
                        "(ex. \"Suzuka\"), arquivo .db de uma sessão gravada, "
                        "ou vazio para o circuito sintético")
    g.add_argument("--listar-pistas", action="store_true",
                   help="mostra as pistas disponíveis e sai")
    g.add_argument("--comprimento", type=float, default=3430.0,
                   help="comprimento do circuito sintético, em metros "
                        "(ignorado com --pista)")
    g.add_argument("--elevacao", type=float, default=12.0,
                   help="desnível do circuito sintético, em metros "
                        "(ignorado com --pista)")

    g = ap.add_argument_group("carro")
    g.add_argument("--carro", type=int, default=1905,
                   help="ID do carro (padrão 1905 = Nissan GT-R NISMO GT3 '13)")
    g.add_argument("--categoria", default="Gr.3",
                   help="categoria no pacote C (padrão Gr.3)")
    g.add_argument("--aderencia", type=float, default=1.45,
                   help="aderência lateral em G (padrão 1.45)")
    g.add_argument("--vel-max", type=float, default=281.0,
                   help="velocidade máxima em km/h (padrão 281)")
    g.add_argument("--ambiente", type=float, default=70.0,
                   help="temperatura de equilíbrio do pneu em °C (padrão 70)")

    g = ap.add_argument_group("comportamento da sessão")
    g.add_argument("--variacao", type=float, default=0.9,
                   help="deriva de ritmo da volta inteira, em %% (padrão 0.9; "
                        "0 deixa todas as voltas idênticas)")
    g.add_argument("--consistencia", type=float, default=0.6,
                   help="variação de execução curva a curva, em %% (padrão "
                        "0.6). É o que faz um setor ganhar e outro perder")
    g.add_argument("--erros", type=float, default=0.0,
                   help="chance de um erro pontual por volta, 0 a 1 (padrão "
                        "0). Sorteia entre erro de freio, abrir a curva, "
                        "travar a roda e escapada, com pesos")
    g.add_argument("--degradacao", type=float, default=0.0,
                   help="aderência perdida por volta, em %% (padrão 0)")
    g.add_argument("--boxes", type=int, default=0,
                   help="para nos boxes a cada N voltas (padrão 0 = nunca)")
    g.add_argument("--tempo-box", type=float, default=26.0,
                   help="duração da parada em segundos (padrão 26)")
    g.add_argument("--saidas", type=float, default=0.0,
                   help="chance de sair da pista por volta, 0 a 1 (padrão 0)")
    g.add_argument("--balanco", type=float, default=0.0,
                   help="-1 sub-esterço .. +1 sobre-esterço (padrão 0)")
    g.add_argument("--reinicia-voltas", type=int, default=0, dest="reinicia",
                   help="zera o contador de voltas a cada N, como o GT7 faz "
                        "ao voltar do menu (padrão 0)")
    g.add_argument("--voltas", type=int, default=0,
                   help="encerra após N voltas (padrão 0 = sem fim)")
    g.add_argument("--corrida", type=int, default=0,
                   help="manda este total de voltas no pacote, como numa "
                        "corrida (padrão 0 = treino); não encerra sozinho")
    g.add_argument("--consumo", type=float, default=0.006,
                   help="litros por segundo com o acelerador no fundo "
                        "(padrão 0.006)")
    g.add_argument("--semente", type=int, default=None,
                   help="semente do sorteio, para repetir a mesma sessão")
    args = ap.parse_args()
    log.configurar("simulador", console=True)

    if args.listar_pistas:
        gravadas = trackgen.sessoes_com_pista()
        if gravadas:
            print("Traçados REAIS (de sessões que você gravou):")
            vistos = set()
            for nome, cam in gravadas:
                if nome in vistos:
                    continue
                vistos.add(nome)
                print("  %-46s  --pista \"%s\"" % (nome, nome))
        print()
        print("Traçados do catálogo (forma sintética, assinatura real) — "
              "%d circuitos:" % len(trackgen.catalogo()))
        for l in trackgen.catalogo()[:12]:
            print("  %-46s %5s m, %2s curvas"
                  % (l.get("Name", ""), l.get("Length"), l.get("NumCorners")))
        print("  ... e os demais em dados/course.csv")
        return 0

    if args.semente is not None:
        random.seed(args.semente)

    cfg = Config(consistencia=args.consistencia, erros=args.erros,
                 comprimento=args.comprimento, elevacao=args.elevacao,
                 aderencia=args.aderencia, vel_max_kmh=args.vel_max,
                 carro=args.carro, categoria=args.categoria,
                 ambiente=args.ambiente, variacao=args.variacao,
                 degradacao=args.degradacao, boxes=args.boxes,
                 tempo_box=args.tempo_box, saidas=args.saidas,
                 balanco=args.balanco, reinicia=args.reinicia,
                 voltas=args.voltas, corrida=args.corrida,
                 consumo=args.consumo)

    try:
        pista = trackgen.resolver(args.pista, cfg.comprimento, cfg.elevacao)
    except Exception as exc:
        print("não consegui montar a pista: %s" % exc)
        return 2

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if sys.platform.startswith("win"):
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except (AttributeError, OSError):
            pass
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", args.port))

    print("Simulador GT7 escutando heartbeat em UDP %d..." % args.port)
    print("Aponte o programa de telemetria para 127.0.0.1 (Ctrl+C para sair)")

    carro = Carro(cfg, pista)
    print("  " + pista.resumo())
    print("  carro %d (%s), %.2f G, %.0f km/h"
          % (cfg.carro, cfg.categoria, cfg.aderencia, cfg.vel_max_kmh))
    extras = []
    if cfg.variacao:
        extras.append("ritmo ±%.1f%%" % cfg.variacao)
    if cfg.consistencia:
        extras.append("curvas ±%.1f%%" % cfg.consistencia)
    if cfg.erros:
        extras.append("erros %.0f%%/volta" % (cfg.erros * 100))
    if cfg.degradacao:
        extras.append("degradação %.1f%%/volta" % cfg.degradacao)
    if cfg.boxes:
        extras.append("box a cada %d voltas" % cfg.boxes)
    if cfg.saidas:
        extras.append("saídas %.0f%%" % (cfg.saidas * 100))
    if cfg.balanco:
        extras.append("balanço %+.2f" % cfg.balanco)
    if cfg.reinicia:
        extras.append("reinicia voltas a cada %d" % cfg.reinicia)
    if cfg.voltas:
        extras.append("encerra em %d voltas" % cfg.voltas)
    if extras:
        print("  " + " | ".join(extras))
    client_ip = None
    ptype = args.type or proto.PACKET_A
    packet_id = 0
    next_send = time.monotonic()
    period = 1.0 / args.hz
    last_hb = 0.0

    try:
        while True:
            sock.settimeout(max(0.0005, next_send - time.monotonic()))
            try:
                data, addr = sock.recvfrom(64)
                if data:
                    if client_ip is None:
                        # o compasso começa quando o cliente aparece, não
                        # quando o simulador abriu: sem isto, a espera pelo
                        # primeiro heartbeat virava uma rajada de recuperação
                        next_send = time.monotonic()
                    client_ip = addr[0]
                    ch = data[:1].decode("ascii", "replace")
                    if args.type is None and ch in proto.TYPE_TO_SIZE:
                        if ch != ptype:
                            print("heartbeat %r de %s -> enviando pacote %s"
                                  % (ch, client_ip, ch))
                        ptype = ch
                    last_hb = time.monotonic()
            except socket.timeout:
                pass
            except OSError:
                pass

            now = time.monotonic()
            if client_ip and now - last_hb < 20.0:
                n, next_send = _agenda(now, next_send, period)
                for _ in range(n):
                    packet_id += 1
                    pkt = build_packet(carro, packet_id, ptype,
                                       sinais_teste=args.sinais_teste)
                    sock.sendto(pkt, (client_ip, args.dest_port))
                    if packet_id % 600 == 0:
                        estado = ""
                        if carro.box_restante > 0:
                            estado = "  [BOX]"
                        elif carro.fora_restante > 0:
                            estado = "  [FORA DA PISTA]"
                        print("  volta %d | %5.1f km/h | pneus %s%s"
                              % (carro.volta, carro.v * 3.6,
                                 " ".join("%.0f" % carro.temp[r]
                                          for r in ("fl", "fr", "rl", "rr")),
                                 estado))
                    if carro.encerrar:
                        break
                if carro.encerrar:
                    print("\n%d voltas concluídas." % carro.voltas_feitas)
                    break
    except KeyboardInterrupt:
        print("\nSimulador encerrado.")
    finally:
        sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
