"""Contas feitas DURANTE a pilotagem, para o Painel.

Aqui só há conta: nada de tkinter (o app Android vai reescrever este núcleo;
a tela só mostra o que sai daqui). Também não depende de sessão aberta: vale
desde que haja telemetria chegando.

Quem alimenta é o ciclo da interface (20 vezes por segundo), não a thread de
rede: nada é chamado por pacote. A 20 Hz, a virada da volta é vista até 50 ms
atrasada, o que dá uns 0,003 L num carro que gasta 6 L por volta.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

# Voltas que entram na média: as últimas, para acompanhar troca de mapa de
# combustível ou de ritmo sem que uma volta só mande na conta.
VOLTAS_MEDIA = 3
# Volta mais curta que isto da mais longa é pedaço (saída do box): em Yas
# Marina, 16/11/2026, ela gastou 2,35 L contra 4,7 L de uma volta inteira.
FRACAO_INTEIRA = 0.97
SUBIU_L = 0.2               # o tanque subiu mais que isto: abasteceu
BURACO_PACOTES = 60         # 1 s sem amostra: a volta não serve de medida
# Sobra menor que isto (em voltas de consumo) é "justo": na corrida de
# 26/10/2026 a sobra prevista variou até 1,2 L (0,2 volta) em torno da real.
FOLGA_VOLTAS = 0.5
CONSUMO_MINIMO = 0.02       # L/volta; menos que isto é consumo desligado


class CombustivelAoVivo:
    """Consumo por volta, quanto o tanque dura e se dá para terminar.

    Volta limpa é a vista da linha à linha, sem abastecer, sem buraco na
    telemetria e do tamanho de uma volta inteira. A volta 1 fora de corrida
    fica de fora: na sala de treino ela começa na saída do box.
    """

    def __init__(self) -> None:
        self.zerar()

    def zerar(self) -> None:
        self._voltas: List[Tuple[float, float, float]] = []  # litros, m, s
        self._carro: Any = None
        self._volta: Optional[int] = None
        self._pid: Optional[int] = None
        self._fuel = 0.0
        self._capacidade = 0.0
        self._total = 0
        # estado da volta em andamento
        self._limpa = False         # vista desde a linha e sem problema
        self._fuel0 = 0.0
        self._pid0 = 0
        self._dist = 0.0
        # packet_id da linha na abertura da volta 1 (prova por tempo)
        self._pid_prova: Optional[int] = None

    # ---- entrada -------------------------------------------------------
    def alimentar(self, d: Dict[str, Any]) -> None:
        """Uma amostra. Repetida, pausada ou fora da pista não conta."""
        flags = d.get("flags_decoded", {})
        volta, pid = d["lap_count"], d["packet_id"]
        if (flags.get("paused") or flags.get("loading") or volta < 0
                or not flags.get("car_on_track") or pid == self._pid):
            return
        # Outro carro, contador de volta andando para trás (voltou ao menu,
        # largou a corrida) ou fluxo novo: pode ser outra pista, e o consumo
        # medido antes não vale mais.
        if self._volta is not None and (d.get("car_code") != self._carro
                                        or volta < self._volta
                                        or pid < self._pid):
            self.zerar()
        fuel = float(d["fuel_level"])
        primeira = self._volta is None
        dp = 0 if primeira else pid - self._pid
        if not primeira:
            self._dist += d["speed_mps"] * dp / 60.0
            if dp > BURACO_PACOTES or fuel > self._fuel + SUBIU_L:
                self._limpa = False
        self._total = int(d.get("total_laps", 0) or 0)

        if primeira or volta != self._volta:
            if (self._limpa and volta == self._volta + 1
                    and (self._volta > 1
                         or (self._volta == 1 and self._total > 0))):
                self._voltas.append((self._fuel0 - fuel, self._dist,
                                     (pid - self._pid0) / 60.0))
            # a virada só foi vista se a amostra de antes estava logo ali
            self._limpa = not primeira and dp <= BURACO_PACOTES
            self._fuel0, self._pid0, self._dist = fuel, pid, 0.0
            if volta == 1 and self._limpa:
                self._pid_prova = pid

        self._carro = d.get("car_code")
        self._volta, self._pid, self._fuel = volta, pid, fuel
        self._capacidade = float(d.get("fuel_capacity", 0) or 0)

    # ---- saída ---------------------------------------------------------
    def _limpas(self) -> List[Tuple[float, float, float]]:
        if not self._voltas:
            return []
        maior = max(v[1] for v in self._voltas)
        return [v for v in self._voltas if v[1] >= FRACAO_INTEIRA * maior]

    def situacao(self, prova_voltas: int = 0, prova_s: float = 0.0
                 ) -> Dict[str, Any]:
        """O que mostrar agora.

        `estado`: "medindo" (nenhuma volta limpa ainda), "desligado" (o
        tanque não baixa) ou "medido". O fim da prova vem do jogo, quando ele
        manda o total de voltas; senão, da prova informada (`prova_voltas` ou
        `prova_s`), e `prova` diz qual valeu: "jogo", "voltas", "tempo" ou "".
        `total` é o total de voltas usado (0 na prova por tempo).

        `saldo` são os litros que sobram na bandeirada (negativo: faltam, e é
        o que se tem de abastecer), ou None quando não se sabe quanto falta;
        `folga` resume: "sobra", "justo", "falta" ou "".
        """
        r: Dict[str, Any] = {
            "estado": "medindo", "total": 0,
            "unidade": "L" if self._capacidade > 0 else "%",
            "tanque": self._fuel, "consumo": None, "n_voltas": 0,
            "autonomia": None, "prova": "", "restantes": None, "saldo": None,
            "folga": ""}
        usadas = self._limpas()[-VOLTAS_MEDIA:]
        if not usadas:
            return r
        n = len(usadas)
        consumo = sum(v[0] for v in usadas) / n
        r["n_voltas"] = n
        if consumo < CONSUMO_MINIMO:
            r["estado"] = "desligado"
            return r
        r.update(estado="medido", consumo=consumo, autonomia=self._fuel / consumo)
        inteira = sum(v[1] for v in usadas) / n
        # quanto falta desta volta (1 = acabou de abrir)
        resto = max(0.0, 1.0 - self._dist / inteira) if inteira > 0 else 1.0
        if self._total > 0:
            r["prova"] = "jogo"
            r["total"] = self._total
            faltam = self._faltam_voltas(self._total, resto)
        elif prova_s > 0:
            r["prova"] = "tempo"
            faltam = self._faltam_tempo(prova_s, resto,
                                        sum(v[2] for v in usadas) / n)
        elif prova_voltas > 0:
            r["prova"] = "voltas"
            r["total"] = prova_voltas
            faltam = self._faltam_voltas(prova_voltas, resto)
        else:
            faltam = None
        if faltam is not None:
            r["restantes"] = faltam
            r["saldo"] = saldo = self._fuel - faltam * consumo
            r["folga"] = ("falta" if saldo < 0 else
                          "justo" if saldo < FOLGA_VOLTAS * consumo else "sobra")
        return r

    def _faltam_voltas(self, total: int, resto: float) -> Optional[float]:
        if self._volta is None or self._volta > total:
            return None                         # a prova já acabou
        return total - self._volta + resto

    def _faltam_tempo(self, prova_s: float, resto: float, volta_s: float
                      ) -> Optional[float]:
        """Como na estratégia: acaba na 1ª passagem depois do zero. Sem ter
        visto a volta 1 abrir, não dá para saber quanto tempo já correu."""
        if self._pid_prova is None or volta_s <= 0:
            return None
        relogio = prova_s - (self._pid - self._pid_prova) / 60.0
        depois = relogio - resto * volta_s      # no fim desta volta
        return resto + (math.ceil(depois / volta_s) if depois > 0 else 0)


def prova_da_estrategia(estado: Optional[Dict[str, Any]]) -> Tuple[int, float]:
    """(voltas, segundos) da prova guardada pela aba Estratégia; um dos dois
    é 0, e os dois quando não há prova ou o valor não se lê."""
    if not isinstance(estado, dict):
        return 0, 0.0
    por_tempo = estado.get("tipo") == "tempo"
    texto = str(estado.get("duracao_min" if por_tempo else "voltas") or "")
    try:
        valor = float(texto.replace(",", "."))
    except ValueError:
        return 0, 0.0
    if not math.isfinite(valor) or valor <= 0:
        return 0, 0.0
    return (0, valor * 60.0) if por_tempo else (int(valor), 0.0)
