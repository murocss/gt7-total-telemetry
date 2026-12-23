"""Telemetria do Gran Turismo 7 (PS4/PS5) - programa principal.

Executar:
    python gt7_monitor.py
    python gt7_monitor.py --ip 192.168.0.10 --type auto

Abas:
    Painel          - leitura ao vivo (velocidade, RPM, marcha, pedais, pneus)
    Sessao          - abrir/encerrar sessao, escolher voltas, importar/exportar
    Relatorio       - relatorio da sessao inteira, aqui dentro
    Voltas          - relatorio de uma volta especifica
    Comparar        - duas sessoes sobrepostas (mesma pista)
    Todos os campos - todos os campos do pacote, com offset e unidade
    Bruto           - hex do pacote cifrado e decifrado + estatisticas
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, Optional, Tuple

from gt7 import __version__
from gt7 import ai
from gt7 import analysis as an
from gt7 import ao_vivo
from gt7 import cars
from gt7 import limites
from gt7 import log
from gt7 import mapa
from gt7 import protocol as proto
from gt7 import report as rep
from gt7 import session as ses
from gt7 import tema
from gt7 import tkcharts as tc
from gt7 import tracks
from gt7 import ui_report
from gt7.client import GT7Client

_reg = log.obter("monitor")

# compostos de pneu do GT7 (o protocolo não informa: é você quem escolhe)
PNEUS = ses.PNEUS
MAPAS_COMBUSTIVEL = ses.MAPAS_COMBUSTIVEL

# --------------------------------------------------------------------------
# aparencia: cores e fontes vêm do tema (gt7/tema.py); os nomes curtos de
# sempre continuam valendo aqui
# --------------------------------------------------------------------------
BG = tema.FUNDO
PANEL = tema.SUPERFICIE
PANEL2 = tema.SUPERFICIE2
FG = tema.TEXTO
MUTED = tema.MUDO
RED = tema.ERRO
GREEN = tema.OK
YELLOW = tema.AVISO
BLUE = tema.ACENTO

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gt7_config.json")
SESSION_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessoes")

UI_HZ = 20  # atualizacoes de tela por segundo


def load_config() -> Dict[str, Any]:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        _reg.warning("config nao lida (%s): comecando com os padroes", exc)
        return {}


def save_config(cfg: Dict[str, Any]) -> None:
    """Atualiza só as chaves passadas; o resto do arquivo fica como estava.

    Antes gravava `cfg` por cima: conectar apagava a pista salva e trocar o
    tipo de pacote apagava o IP.
    """
    atual = load_config() if os.path.exists(CONFIG_PATH) else {}
    atual.update(cfg)
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump(atual, fh, indent=2)
    except OSError as exc:
        # Sem isto o IP some a cada abertura e nao ha pista do motivo.
        _reg.error("nao foi possivel gravar %s: %s", CONFIG_PATH, exc)


def ler_estrategia(pista: str) -> Optional[Dict[str, Any]]:
    """O que foi digitado na aba Estratégia para esta pista, se houver."""
    return (load_config().get("estrategia") or {}).get(pista or "")


def gravar_estrategia(pista: str, estado: Dict[str, Any]) -> None:
    por_pista = dict(load_config().get("estrategia") or {})
    por_pista[pista or ""] = estado
    save_config({"estrategia": por_pista})


def _voltas_inteiras(sessao) -> list:
    """As voltas da linha à linha, com amostras: de onde sai o traçado."""
    return [v for v in sessao.voltas
            if v.amostras and v.distancia_m > 300
            and not v.parcial and "incompleta" not in v.flags]


def _volta_tipica(voltas: list):
    """A volta de comprimento mais perto da mediana (None sem voltas)."""
    if not voltas:
        return None
    dists = sorted(v.distancia_m for v in voltas)
    mediana = dists[len(dists) // 2]
    return min(voltas, key=lambda v: abs(v.distancia_m - mediana))


def format_value(field: proto.Field, value: Any) -> str:
    if isinstance(value, (bytes, bytearray)):
        txt = value.decode("ascii", "replace").replace("\x00", ".")
        return "%s  (%s)" % (value.hex(" ").upper(), txt)
    if isinstance(value, float):
        if abs(value) >= 10000 or (value != 0 and abs(value) < 0.001):
            return "%.6g" % value
        return "%.4f" % value
    if field.name == "flags":
        return "0x%04X  (%s)" % (value, format(value, "012b"))
    if field.name == "magic":
        return "0x%08X" % (value & 0xFFFFFFFF)
    return str(value)


# --------------------------------------------------------------------------
# widgets auxiliares
# --------------------------------------------------------------------------
class Bar(tk.Canvas):
    """Barra fina: trilho, preenchimento e o valor à direita.

    A barra é esticada para ocupar o cartão (`pack(fill="x")`), então o
    desenho usa a largura REAL, atualizada a cada mudança de tamanho. Com a
    largura pedida na criação (380 px), 100% de acelerador enchia só 380 de
    571 px na janela padrão — e perto da metade com ela maximizada. Só mexe
    no canvas quando o valor muda.
    """

    LARGURA_VALOR = 48      # espaço do número à direita do trilho
    ESPESSURA = 8

    def __init__(self, master, width=240, height=18, color=GREEN, maximum=100.0):
        super().__init__(master, width=width, height=height, bg=PANEL,
                         highlightthickness=0, bd=0)
        self._cw, self._ch = width, height
        self._max = maximum
        self._frac = 0.0
        self._ultimo = None
        self._color = color
        self._trilho = self.create_rectangle(0, 0, 0, 0, fill=PANEL2, width=0)
        self._rect = self.create_rectangle(0, 0, 0, 0, fill=color, width=0)
        self._text = self.create_text(width, height // 2, anchor="e",
                                      fill=tema.TEXTO2, font=tema.fn(9), text="")
        self._desenhar()
        self.bind("<Configure>", self._redimensionar)

    def _trilho_xy(self):
        y0 = (self._ch - self.ESPESSURA) / 2.0
        return 0, y0, max(1, self._cw - self.LARGURA_VALOR), y0 + self.ESPESSURA

    def _desenhar(self) -> None:
        x0, y0, x1, y1 = self._trilho_xy()
        self.coords(self._trilho, x0, y0, x1, y1)
        self.coords(self._rect, x0, y0, x0 + (x1 - x0) * self._frac, y1)
        self.coords(self._text, self._cw, self._ch // 2)

    def _redimensionar(self, ev) -> None:
        self._cw, self._ch = ev.width, ev.height
        self._desenhar()

    def set(self, value: float, text: Optional[str] = None, color: Optional[str] = None):
        frac = 0.0 if self._max <= 0 else max(0.0, min(1.0, value / self._max))
        texto = text if text is not None else "%.0f" % value
        if (frac, texto, color) == self._ultimo:
            return
        self._ultimo = (frac, texto, color)
        self._frac = frac
        x0, y0, x1, y1 = self._trilho_xy()
        self.coords(self._rect, x0, y0, x0 + (x1 - x0) * frac, y1)
        if color and color != self._color:
            self._color = color
            self.itemconfigure(self._rect, fill=color)
        self.itemconfigure(self._text, text=texto)


def pedal(barra: "Bar", pct: float) -> None:
    """Pedal no Painel: a barra anda em passos de 1%, iguais ao número.

    No replay o GT7 manda o pedal no fundo alternando 254 e 255 (99,6 e
    100%) a cada pacote; ao vivo é 255 estável, com o mesmo controle. O
    número arredondava os dois para "100%", mas a barra usava o valor exato
    e tremia ~4 px (medido em 13/11/2026). Com o valor arredondado, barra e
    número nunca discordam."""
    texto = "%.0f" % pct
    barra.set(float(texto), texto + "%")


class RpmBar(tk.Canvas):
    """Conta-giros em segmentos, como as luzes de troca de marcha: verde
    até o alerta, âmbar até o limitador, vermelho depois; a faixa de alerta
    apagada fica num vermelho escuro. Desenha com a largura real (era 520 px
    fixos numa barra de 641) e só repinta os segmentos que mudam."""

    LARGURA_VALOR = 104

    def __init__(self, master, width=520, height=24):
        super().__init__(master, width=width, height=height, bg=PANEL,
                         highlightthickness=0, bd=0)
        self._cw, self._ch = width, height
        self._ultimo = (0.0, 0, 0)
        self._segs: list = []
        self._cores: list = []
        self._texto_atual = ""
        self._text = self.create_text(width, height // 2, anchor="e", fill=FG,
                                      font=tema.fn(11, "bold"), text="0 rpm")
        self._criar_segmentos()
        self.bind("<Configure>", self._redimensionar)

    def _criar_segmentos(self) -> None:
        for sid in self._segs:
            self.delete(sid)
        util = max(60, self._cw - self.LARGURA_VALOR)
        n = max(12, int(util // 11))
        passo = util / float(n)
        self._segs = [self.create_rectangle(i * passo, 4, i * passo + passo - 3,
                                            self._ch - 4, fill=PANEL2, width=0)
                      for i in range(n)]
        self._cores = [PANEL2] * n

    def _redimensionar(self, ev) -> None:
        self._cw, self._ch = ev.width, ev.height
        self.coords(self._text, self._cw, self._ch // 2)
        self._criar_segmentos()
        self.set(*self._ultimo)

    def set(self, rpm: float, alert_min: int, alert_max: int):
        self._ultimo = (rpm, alert_min, alert_max)
        top = max(float(alert_max or 0), rpm, 1000.0) * 1.05
        n = len(self._segs)
        acesos = int(round(n * max(0.0, min(1.0, rpm / top))))
        for i in range(n):
            rpm_i = (i + 0.5) / n * top
            alerta = bool(alert_min) and rpm_i >= alert_min
            if i < acesos:
                if alert_max and rpm_i >= alert_max:
                    cor = RED
                elif alerta:
                    cor = YELLOW
                else:
                    cor = GREEN
            else:
                cor = tema.ZONA_ALERTA if alerta else PANEL2
            if self._cores[i] != cor:
                self._cores[i] = cor
                self.itemconfigure(self._segs[i], fill=cor)
        texto = "%.0f rpm" % rpm
        if texto != self._texto_atual:
            self._texto_atual = texto
            self.itemconfigure(self._text, text=texto)


class Texto:
    """Um valor do Painel: texto de um canvas que só é reescrito quando muda
    (reescrever os 45 valores a cada atualização é que pesava). Responde a
    `cget("text")` como os rótulos que substituiu."""

    __slots__ = ("cv", "item", "_atual")

    def __init__(self, cv: tk.Canvas, item: int):
        self.cv, self.item, self._atual = cv, item, None

    def definir(self, texto: str, cor: Optional[str] = None) -> None:
        chave = (texto, cor)
        if chave == self._atual:
            return
        self._atual = chave
        if cor is None:
            self.cv.itemconfigure(self.item, text=texto)
        else:
            self.cv.itemconfigure(self.item, text=texto, fill=cor)

    def cget(self, opcao: str) -> str:
        return self.cv.itemcget(self.item, "fill" if opcao == "foreground" else opcao)


class Cartao(tk.Canvas):
    """Um cartão do Painel num canvas só: o fundo de cantos redondos, o
    título, os rótulos e os valores como textos do canvas, e as barras
    embutidas.

    Eram 121 widgets no Painel — no Windows, cada um é uma janela, e trocar
    para a aba redesenhava todas, perto de 1 ms cada (197 ms por troca). Um
    texto de canvas custa uma fração disso. Montagem de cima para baixo:
    `self.y` é a altura já ocupada.
    """

    MX, MY = 16, 14             # margens internas
    RAIO = 8

    def __init__(self, master, titulo: str):
        super().__init__(master, bg=BG, highlightthickness=0, bd=0,
                         width=1, height=1)
        self._embutidos = []      # (item, x): esticam até a margem direita
        self._a_direita = []      # (item, distância da borda direita, y)
        self._largos = []         # textos que quebram na margem direita
        # fundo: dois retângulos em cruz, quatro bordas de 1 px, quatro cantos
        self._fundo = [self.create_rectangle(0, 0, 0, 0, fill=PANEL, width=0)
                       for _ in range(2)]
        self._bordas = [self.create_rectangle(0, 0, 0, 0, fill=tema.LINHA, width=0)
                        for _ in range(4)]
        self._cantos = [self.create_image(0, 0, anchor="nw", image=img)
                        for img in tema.cantos(self, self.RAIO, PANEL, tema.LINHA, BG)]
        self.y = self.MY
        self.rotulo(self.MX, self.y, titulo.upper(), tema.f(8, "bold"))
        self.y += self.linha(tema.f(8, "bold")) + 8
        self.bind("<Configure>", self._redimensionar)

    # medidas
    def linha(self, fonte) -> int:
        return tema.fonte(self, fonte).metrics("linespace")

    def largura(self, fonte, texto: str) -> int:
        return tema.fonte(self, fonte).measure(texto)

    def colunas(self, fonte, n: int) -> int:
        """Largura de `n` caracteres, como o `width=` de um rótulo."""
        return n * tema.fonte(self, fonte).measure("0")

    # conteúdo
    def rotulo(self, x, y, texto: str, fonte=None, cor: str = MUTED,
               ancora: str = "nw") -> int:
        """Texto fixo (etiqueta "rotulo": o inventário da interface lê)."""
        return self.create_text(x, y, text=texto, anchor=ancora, fill=cor,
                                font=fonte or tema.f(9), tags=("rotulo",))

    def valor(self, x, y, fonte, cor: str = FG, ancora: str = "nw",
              texto: str = "-") -> Texto:
        return Texto(self, self.create_text(x, y, text=texto, anchor=ancora,
                                            fill=cor, font=fonte))

    def embutir(self, widget: tk.Widget, x: int, y: int, altura: int) -> None:
        """Põe uma barra no cartão, esticada até a margem direita."""
        item = self.create_window(x, y, window=widget, anchor="nw", height=altura,
                                  width=max(1, int(self.cget("width")) - x - self.MX))
        self._embutidos.append((item, x))

    def prender_a_direita(self, item: int, distancia: int, y: float) -> None:
        self._a_direita.append((item, distancia, y))

    def quebrar(self, item: int) -> None:
        """Texto comprido: quebra a linha na margem direita do cartão."""
        self._largos.append(item)

    def fechar(self, largura: int) -> None:
        """Fim da montagem: pede o tamanho do conteúdo."""
        self.configure(width=largura, height=self.y + self.MY)

    def _redimensionar(self, ev) -> None:
        W, H, r = ev.width, ev.height, self.RAIO
        self.coords(self._fundo[0], r, 0, W - r, H)
        self.coords(self._fundo[1], 0, r, W, H - r)
        for item, xy in zip(self._bordas, ((r, 0, W - r, 1), (r, H - 1, W - r, H),
                                           (0, r, 1, H - r), (W - 1, r, W, H - r))):
            self.coords(item, *xy)
        for item, xy in zip(self._cantos, ((0, 0), (W - r, 0), (0, H - r),
                                           (W - r, H - r))):
            self.coords(item, *xy)
        for item, x in self._embutidos:
            self.itemconfigure(item, width=max(1, W - x - self.MX))
        for item in self._largos:
            self.itemconfigure(item, width=max(1, W - 2 * self.MX))
        for item, distancia, y in self._a_direita:
            self.coords(item, W - distancia, y)


class Led:
    """Indicador redondo on/off de uma flag, desenhado no cartão (era um
    canvas por flag: 12 janelas a mais para redesenhar a cada troca de aba).
    Ocupa 196 x 22 px a partir de (x, y)."""

    LARGURA, ALTURA = 196, 22

    def __init__(self, cv: tk.Canvas, x: int, y: int, label: str):
        self.cv = cv
        self._estado = None
        self._dot = cv.create_image(x + 8, y + 11, tags=("led",),
                                    image=tema.ponto(cv, tema.LINHA_FORTE, sobre=PANEL))
        cv.create_text(x + 20, y + 11, anchor="w", fill=MUTED, text=label,
                       font=tema.f(9), tags=("rotulo",))

    def set(self, on: bool, color: str = GREEN):
        if (on, color) == self._estado:
            return
        self._estado = (on, color)
        self.cv.itemconfigure(self._dot, image=tema.ponto(
            self.cv, color if on else tema.LINHA_FORTE, sobre=PANEL))


# --------------------------------------------------------------------------
# aplicacao
# --------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self, ip: str = "", ptype: str = "auto"):
        super().__init__()
        self.title("GT7 Telemetria %s - Monitor de Validação" % __version__)
        self.geometry("1240x840")
        self.minsize(1000, 700)
        self.configure(bg=BG)

        cfg = load_config()
        self.var_ip = tk.StringVar(value=ip or cfg.get("ip", ""))
        self.var_type = tk.StringVar(value=ptype or cfg.get("packet_type", "auto"))
        self.var_freeze = tk.BooleanVar(value=False)
        self.var_record = tk.BooleanVar(value=False)

        self.client: Optional[GT7Client] = None
        self._rows: Dict[str, str] = {}       # nome do campo -> id no treeview
        self._row_cache: Dict[str, str] = {}  # nome do campo -> ultimo texto
        self._tree_type: Optional[str] = None
        self._csv_file = None
        self._csv_writer = None
        self._csv_lock = threading.Lock()
        self._csv_fields: list = []
        self._csv_rows = 0
        self._last_raw_update = 0.0
        self._last_tree_update = 0.0

        # sessão
        self.recorder: Optional[ses.SessionRecorder] = None
        self.sessao: Optional[ses.Session] = None
        self.var_pista = tk.StringVar(value=cfg.get("pista", ""))
        self.var_notas = tk.StringVar(value="")
        self.var_modo = tk.StringVar(value="Sessão completa")
        self._paineis_sujos = False
        # combustível ao vivo: vale sem sessão aberta
        self.combustivel = ao_vivo.CombustivelAoVivo()
        self._prova_guardada: Optional[tuple] = None    # (pista, voltas, s)

        self._build_style()
        self._build_topbar()
        self._build_notebook()
        self._build_statusbar()

        # O Tk engole o que estoura dentro de um callback; aqui ele passa
        # a cair no arquivo de log em vez de num stderr que ninguem le.
        log.instalar_hook_tk(self)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(int(1000 / UI_HZ), self._tick)

    # ---------------------------------------------------------------- estilo
    def _build_style(self):
        tema.aplicar(self)

    # --------------------------------------------------------------- topbar
    def _build_topbar(self):
        bar = ttk.Frame(self, padding=(16, 12, 16, 8))
        bar.pack(fill="x")

        ttk.Label(bar, text="GT7 Telemetria", style="Marca.TLabel").pack(side="left")
        ttk.Label(bar, text=__version__, style="Versao.TLabel").pack(
            side="left", padx=(6, 24), pady=(3, 0))
        ttk.Label(bar, text="IP do PlayStation:", style="Mudo.TLabel").pack(side="left")
        ent = ttk.Entry(bar, textvariable=self.var_ip, width=16)
        ent.pack(side="left", padx=(6, 14))
        ent.bind("<Return>", lambda _e: self._toggle_connection())

        ttk.Label(bar, text="Pacote:", style="Mudo.TLabel").pack(side="left")
        cb = ttk.Combobox(bar, textvariable=self.var_type, width=6, state="readonly",
                          values=["auto", "A", "B", "~", "C"])
        cb.pack(side="left", padx=(6, 14))
        cb.bind("<<ComboboxSelected>>", self._trocar_tipo)

        self.btn_conn = ttk.Button(bar, text="Conectar", style="Accent.TButton",
                                   command=self._toggle_connection)
        self.btn_conn.pack(side="left")

        ttk.Checkbutton(bar, text="Congelar tela", variable=self.var_freeze).pack(
            side="left", padx=(20, 0))
        ttk.Checkbutton(bar, text="Gravar CSV", variable=self.var_record,
                        command=self._toggle_record).pack(side="left", padx=(14, 0))

        self.lbl_state = ttk.Label(bar, text="● parado", style="Estado.TLabel")
        self.lbl_state.pack(side="right")

    # ------------------------------------------------------------- notebook
    def _build_notebook(self):
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=16, pady=(0, 4))
        self.tab_dash = ttk.Frame(nb, padding=(0, 12, 0, 0))
        self.tab_sessao = ttk.Frame(nb, padding=(0, 12, 0, 0))
        self.tab_rel = ttk.Frame(nb, padding=(0, 10, 0, 0))
        self.tab_voltas = ttk.Frame(nb, padding=(0, 10, 0, 0))
        self.tab_comp = ttk.Frame(nb, padding=(0, 10, 0, 0))
        self.tab_estr = ttk.Frame(nb, padding=(0, 10, 0, 0))
        self.tab_all = ttk.Frame(nb, padding=(0, 12, 0, 0))
        self.tab_raw = ttk.Frame(nb, padding=(0, 12, 0, 0))
        nb.add(self.tab_dash, text="Painel")
        nb.add(self.tab_sessao, text="Sessão")
        nb.add(self.tab_rel, text="Relatório")
        nb.add(self.tab_voltas, text="Voltas")
        nb.add(self.tab_comp, text="Comparar")
        nb.add(self.tab_estr, text="Estratégia")
        nb.add(self.tab_all, text="Todos os campos")
        nb.add(self.tab_raw, text="Bruto / hex")
        nb.enable_traversal()  # Ctrl+Tab alterna as abas
        self.nb = nb
        # Montar os gráficos custa caro. Em vez de remontar a cada clique,
        # marcamos como "sujo" e só remontamos quando a aba aparece.
        nb.bind("<<NotebookTabChanged>>", self._aba_mudou)
        self._build_dashboard(self.tab_dash)
        self._build_sessao(self.tab_sessao)

        self.painel_sessao = ui_report.PainelSessao(self.tab_rel)
        self.painel_sessao.pack(fill="both", expand=True)
        self.painel_estr = ui_report.PainelEstrategia(
            self.tab_estr, ses.listar_sessoes, ses.carregar,
            ler_preferencias=ler_estrategia,
            gravar_preferencias=gravar_estrategia,
            abrir_stints=self._abrir_stints)
        self.painel_estr.pack(fill="both", expand=True)
        self.painel_voltas = ui_report.PainelVoltas(self.tab_voltas)
        self.painel_voltas.pack(fill="both", expand=True)
        self.painel_comp = ui_report.PainelComparar(
            self.tab_comp, ses.listar_sessoes, ses.carregar)
        self.painel_comp.pack(fill="both", expand=True)

        self._build_all_fields(self.tab_all)
        self._build_raw(self.tab_raw)

    def _build_dashboard(self, root):
        """Cinco cartões, cada um um canvas (ver `Cartao`). As medidas
        repetem as dos rótulos de antes: largura em caracteres da fonte,
        2 px acima e abaixo de cada linha."""
        root.columnconfigure(0, weight=3)
        root.columnconfigure(1, weight=2)
        root.rowconfigure(2, weight=1)
        mudo, valor = tema.f(9), tema.fn(10)
        # altura de uma linha de rótulo: a fonte + os 4 px de borda e folga
        # que o rótulo do ttk tinha
        alt = max(tema.fonte(root, f).metrics("linespace") for f in (mudo, valor)) + 4

        # --- velocidade / marcha -------------------------------------------
        cv = Cartao(root, "Velocidade e marcha")
        cv.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 10))
        x, grande = cv.MX, tema.fd(44)
        fg_, fm = tema.fonte(cv, grande), tema.fonte(cv, mudo)
        # números alinhados pela linha de base; a velocidade encosta à direita
        # numa caixa de 3 dígitos (o "km/h" não dança quando ela muda)
        base = cv.y + fg_.metrics("ascent")
        y_peq = base + fm.metrics("descent")
        x_vel = x + fg_.measure("888")
        self.lbl_speed = cv.valor(x_vel, cv.y, grande, ancora="ne", texto="0")
        cv.rotulo(x_vel + 6, y_peq, "km/h", ancora="sw")
        larg_marcha = max(fg_.measure(c) for c in "NR8")
        d_marcha = cv.MX + 10
        self.lbl_gear = cv.valor(0, cv.y, grande, cor=BLUE, ancora="n", texto="N")
        cv.prender_a_direita(self.lbl_gear.item, d_marcha + larg_marcha // 2, cv.y)
        d_rot = d_marcha + larg_marcha + 8
        cv.prender_a_direita(cv.rotulo(0, y_peq, "marcha", ancora="se"), d_rot, y_peq)
        largura = x_vel + 6 + fm.measure("km/h") + 40 + d_rot + fm.measure("marcha")
        cv.y += fg_.metrics("linespace") + 10

        self.rpm_bar = RpmBar(cv)
        cv.embutir(self.rpm_bar, x, cv.y, 24)
        cv.y += 24 + 4
        self.lbl_rpm_info = cv.valor(x, cv.y, mudo, cor=MUTED, texto="")
        cv.y += cv.linha(mudo)

        col = cv.colunas(mudo, 11)
        alt_b = max(18, alt)
        for label, attr, color in (("Acelerador", "bar_thr", GREEN),
                                   ("Freio", "bar_brk", RED),
                                   ("Embreagem", "bar_clu", BLUE)):
            cv.y += 3
            cv.rotulo(x, cv.y + alt_b / 2, label, ancora="w")
            bar = Bar(cv, width=380, color=color)
            cv.embutir(bar, x + col, cv.y + (alt_b - 18) // 2, 18)
            setattr(self, attr, bar)
            cv.y += alt_b + 3
        cv.fechar(max(largura, x + 520 + cv.MX, x + col + 380 + cv.MX))

        # --- corrida --------------------------------------------------------
        cv = Cartao(root, "Corrida")
        cv.grid(row=0, column=1, sticky="nsew", pady=(0, 10))
        col = cv.colunas(mudo, 13)
        self.race_labels = {}
        for key, text in (("lap", "Volta"), ("cur", "Volta atual"),
                          ("last", "Última volta"), ("best", "Melhor volta"),
                          ("pos", "Posição"), ("tod", "Hora na pista")):
            cv.y += 2
            cv.rotulo(cv.MX, cv.y + alt / 2, text, ancora="w")
            self.race_labels[key] = cv.valor(cv.MX + col, cv.y + alt / 2, valor,
                                             ancora="w")
            cv.y += alt + 2
        cv.fechar(cv.MX + col + cv.colunas(valor, 16) + cv.MX)

        # --- motor ----------------------------------------------------------
        cv = Cartao(root, "Motor e combustível")
        cv.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(0, 10))
        col = cv.colunas(mudo, 13)
        celula = col + cv.colunas(valor, 24) + 24
        self.eng_labels = {}
        items = (("fuel", "Combustível"), ("boost", "Turbo"),
                 ("oilp", "Pressão óleo"), ("oilt", "Temp. óleo"),
                 ("watt", "Temp. água"), ("ride", "Altura"),
                 ("power", "Powertrain"), ("cat", "Categoria"))
        topo = cv.y
        for i, (key, text) in enumerate(items):
            r, c = divmod(i, 2)
            yc = topo + r * (alt + 4) + 2 + alt / 2
            xc = cv.MX + c * celula
            cv.rotulo(xc, yc, text, ancora="w")
            self.eng_labels[key] = cv.valor(xc + col, yc, valor, ancora="w")
        cv.y = topo + 4 * (alt + 4) + 8
        carro = tema.ft(12)
        alt_c = max(cv.linha(mudo), cv.linha(carro)) + 4
        cv.rotulo(cv.MX, cv.y + alt_c / 2, "Carro", ancora="w")
        self.eng_labels["car"] = cv.valor(cv.MX + col, cv.y + alt_c / 2, carro,
                                          cor=tema.AVISO, ancora="w")
        cv.y += alt_c
        cv.fechar(cv.MX + 2 * celula + cv.MX)

        # --- flags ----------------------------------------------------------
        cv = Cartao(root, "Flags do simulador")
        cv.grid(row=1, column=1, sticky="nsew", pady=(0, 10))
        self.leds = {}
        for i, (_bit, name, label) in enumerate(proto.FLAGS):
            self.leds[name] = Led(cv, cv.MX + (i // 6) * Led.LARGURA,
                                  cv.y + (i % 6) * Led.ALTURA, label)
        colunas = (len(proto.FLAGS) + 5) // 6
        cv.y += min(6, len(proto.FLAGS)) * Led.ALTURA
        cv.fechar(cv.MX + colunas * Led.LARGURA + cv.MX)

        # --- combustível ao vivo ---------------------------------------------
        # ao lado dos pneus: numa linha própria, eles saíam da janela padrão.
        # Números grandes: é para ler de relance, pilotando
        cv = Cartao(root, "Combustível ao vivo")
        cv.grid(row=2, column=1, sticky="nsew")
        medio = tema.fd(18)
        larg = cv.largura(medio, "faltam 100.0 L") + 16
        self.comb_labels = {}
        for i, (key, text) in enumerate((("saldo", "Para terminar"),
                                         ("autonomia", "O tanque dura"),
                                         ("consumo", "Consumo por volta"),
                                         ("restantes", "Até a bandeirada"))):
            r, c = divmod(i, 2)
            xc = cv.MX + c * larg
            yc = cv.y + r * (cv.linha(mudo) + cv.linha(medio) + 4)
            cv.rotulo(xc, yc, text)
            self.comb_labels[key] = cv.valor(xc, yc + cv.linha(mudo), medio)
        cv.y += 2 * (cv.linha(mudo) + cv.linha(medio) + 4)
        self.lbl_comb_nota = cv.valor(cv.MX, cv.y, mudo, cor=MUTED, texto="")
        cv.quebrar(self.lbl_comb_nota.item)
        cv.y += 2 * cv.linha(mudo)
        cv.fechar(cv.MX + 2 * larg + cv.MX - 16)

        # --- pneus ----------------------------------------------------------
        cv = Cartao(root, "Pneus e rodas")
        cv.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        titulo = tema.f(8, "bold")
        headers = ("", "Temp. (°C)", "Vel. sup. (km/h)", "Slip ratio",
                   "Susp. (mm)", "Raio (m)", "Piso")
        names = (("fl", "Diant. esquerdo"), ("fr", "Diant. direito"),
                 ("rl", "Tras. esquerdo"), ("rr", "Tras. direito"))
        # a mais larga de cada coluna + 10 px de cada lado; 6 caracteres de
        # valor ("100.0") para caber também na janela mínima (1000 px)
        largs = [max(cv.largura(mudo, n) for _k, n in names)]
        largs += [max(cv.largura(titulo, h), cv.colunas(valor, 6)) for h in headers[1:]]
        xs, x = [], cv.MX - 10
        for lg in largs:
            xs.append(x + 10)
            x += lg + 20
        for c, h in enumerate(headers):
            if h:
                cv.rotulo(xs[c], cv.y, h, titulo)
        cv.y += cv.linha(titulo) + 6
        self.tyre_labels = {}
        for key, label in names:
            yc = cv.y + 2 + alt / 2
            cv.rotulo(xs[0], yc, label, ancora="w")
            self.tyre_labels[key] = [cv.valor(xs[c], yc, valor, ancora="w")
                                     for c in range(1, len(headers))]
            cv.y += alt + 4
        cv.fechar(x - 10 + cv.MX)

    # ---------------------------------------------------------------- sessão
    def _build_sessao(self, root):
        topo = ttk.Frame(root)
        topo.pack(fill="x", pady=(0, 8))
        ttk.Label(topo, text="Pista:").grid(row=0, column=0, sticky="w")
        self.cb_pista = ttk.Combobox(topo, textvariable=self.var_pista, width=26,
                                     values=tracks.nomes())
        self.cb_pista.grid(row=0, column=1, padx=(6, 6))
        # pista que não está na lista (lançada depois da base): ganha nome e
        # traçado, e passa a ser reconhecida pela posição
        ttk.Button(topo, text="Nova pista...", command=self._abrir_pistas_novas
                   ).grid(row=0, column=2, padx=(0, 6), sticky="w")
        # sessão gravada com a pista errada: grava a do campo nela (0.16.0)
        ttk.Button(topo, text="Corrigir pista da sessão",
                   command=self._corrigir_pista
                   ).grid(row=0, column=3, padx=(0, 14), sticky="w")
        # O pneu saiu daqui: uma sessão tem vários stints e cada um pode ter
        # composto diferente. Agora é rótulo por volta, no menu de botão
        # direito da lista de voltas.
        ttk.Label(topo, text="Notas:").grid(row=0, column=4, sticky="w")
        ttk.Entry(topo, textvariable=self.var_notas).grid(
            row=0, column=5, padx=(6, 0), sticky="ew")
        topo.columnconfigure(5, weight=1)
        ttk.Label(topo, text="Capturar:").grid(row=1, column=0, sticky="w",
                                               pady=(6, 0))
        ttk.Combobox(topo, textvariable=self.var_modo, width=24, state="readonly",
                     values=["Sessão completa", "Uma volta só",
                             "Mapear limites"]).grid(
            row=1, column=1, padx=(6, 14), pady=(6, 0), sticky="w")
        ttk.Label(topo, foreground=MUTED,
                  text="\"Uma volta só\" encerra sozinho quando a primeira volta "
                       "inteira fechar — útil para volta de referência de um "
                       "replay. \"Mapear limites\": voltas devagar rente às "
                       "bordas, para medir os limites da pista.").grid(row=1, column=2, columnspan=4,
                                          sticky="w", pady=(6, 0))

        # Dois grupos: o que mexe na sessão, e o que analisa pista e pneus.
        # Numa fileira só, os 12 botões passavam da janela no tamanho mínimo.
        botoes = ttk.Frame(root)
        botoes.pack(fill="x", pady=(4, 6))
        ttk.Label(botoes, text="SESSÃO", style="Mudo.TLabel", width=14,
                  font=tema.f(8, "bold")).pack(side="left")
        self.btn_sessao = ttk.Button(botoes, text="Abrir sessão", style="Accent.TButton",
                                     command=self._toggle_sessao)
        self.btn_sessao.pack(side="left")
        for texto, cmd in (("Abrir sessão salva...", self._abrir_sessao_salva),
                           ("Importar...", self._importar_sessao),
                           ("Exportar...", self._exportar_sessao),
                           ("Salvar CSV...", self._salvar_csv),
                           ("Relatório em HTML", self._gerar_relatorio)):
            ttk.Button(botoes, text=texto, command=cmd).pack(side="left", padx=(6, 0))
        ttk.Button(botoes, text="Excluir todas",
                   command=lambda: self._marcar_todas(False)).pack(side="right")
        ttk.Button(botoes, text="Incluir todas",
                   command=lambda: self._marcar_todas(True)).pack(side="right", padx=6)

        botoes2 = ttk.Frame(root)
        botoes2.pack(fill="x", pady=(0, 10))
        ttk.Label(botoes2, text="PISTA E PNEUS", style="Mudo.TLabel", width=14,
                  font=tema.f(8, "bold")).pack(side="left")
        for i, (texto, cmd) in enumerate((
                ("Pneus / stints...", self._abrir_stints),
                ("Mapa da pista...", self._abrir_mapa),
                ("Limites da comunidade", self._importar_limites))):
            ttk.Button(botoes2, text=texto, command=cmd).pack(
                side="left", padx=(0 if i == 0 else 6, 0))

        self.lbl_sessao = ttk.Label(
            root, foreground=MUTED,
            text="Nenhuma sessão aberta. Conecte, entre na pista e clique em "
                 "Abrir sessão.  ·  Duplo clique inclui/exclui uma volta; "
                 "botão direito marca box, batida, saída de pista...")
        self.lbl_sessao.pack(anchor="w", pady=(0, 6))

        cols = ("tempo", "dist", "vmax", "vmed", "fora", "temps", "marcas",
                "incluir")
        self.tree_voltas = ttk.Treeview(root, columns=cols, show="tree headings",
                                        height=15)
        self.tree_voltas.heading("#0", text="Volta")
        self.tree_voltas.column("#0", width=140, anchor="w")
        for c, t, w in (("tempo", "Tempo", 100), ("dist", "Distância", 95),
                        ("vmax", "Vel. máx", 85), ("vmed", "Vel. média", 90),
                        ("fora", "Fora", 60),
                        ("temps", "Pneus DE / DD / TE / TD (°C)", 200),
                        ("marcas", "Marcações", 150),
                        ("incluir", "No relatório", 95)):
            self.tree_voltas.heading(c, text=t)
            self.tree_voltas.column(c, width=w, anchor="w")
        vs = ttk.Scrollbar(root, orient="vertical", command=self.tree_voltas.yview)
        self.tree_voltas.configure(yscrollcommand=vs.set)
        self.tree_voltas.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree_voltas.bind("<Double-1>", self._toggle_inclusao)
        self.tree_voltas.bind("<space>", self._toggle_inclusao)
        self.tree_voltas.bind("<Button-3>", self._menu_volta)
        self.menu_volta = tema.menu(self)
        for chave, rotulo in ses.FLAGS_VOLTA.items():
            self.menu_volta.add_command(
                label="Marcar: " + rotulo,
                command=lambda c=chave: self._marcar_volta(c))
        self.menu_volta.add_separator()
        sub = tema.menu(self.menu_volta)
        for nome in PNEUS:
            sub.add_command(label=nome,
                            command=lambda p=nome: self._marcar_pneu(p))
        sub.add_separator()
        sub.add_command(label="(sem rótulo)", command=lambda: self._marcar_pneu(""))
        self.menu_volta.add_cascade(label="Pneu do stint", menu=sub)
        self.menu_volta.add_separator()
        self.menu_volta.add_command(label="Limpar marcações",
                                    command=lambda: self._marcar_volta(None))
        self.menu_volta.add_command(label="Anotar...", command=self._anotar_volta)
        self.menu_volta.add_command(label="Salvar CSV desta volta...",
                                    command=lambda: self._salvar_csv("voltas"))
        self.tree_voltas.tag_configure("fora", foreground=MUTED)
        self.tree_voltas.tag_configure("melhor", foreground=GREEN)

    def _toggle_sessao(self):
        # `concluido`: parou sozinho (uma volta só, replay que voltou). Sem
        # ele aqui, o fechamento automático caía no "abrir sessão" e trocava
        # a sessão gravada por uma nova, vazia.
        if self.recorder and (self.recorder.ativo or self.recorder.concluido):
            rec = self.recorder
            self.sessao = rec.encerrar()
            self.recorder = None
            _reg.info("sessao encerrada: %d volta(s) capturada(s)%s",
                      len(self.sessao.voltas),
                      ", %d pacote(s) ignorado(s)" % rec.pacotes_ignorados
                      if rec.pacotes_ignorados else "")
            self.btn_sessao.configure(text="Abrir sessão")
            motivo = (" · parou sozinho: " + rec.motivo_fim) if rec.motivo_fim else ""
            if not self.sessao.voltas:
                self.lbl_sessao.configure(
                    text="Sessão encerrada sem nenhuma volta completa%s%s."
                         % (motivo, " · último pacote ignorado: " + rec.espera
                            if rec.espera else ""))
            else:
                self._detectar_pista(self.sessao)
                self._marcar_boxes(self.sessao,
                                   mapeando=getattr(self, "_mapeando", False))
                if getattr(self, "_mapeando", False):
                    # volta devagar rente à borda não é volta de corrida
                    for v in self.sessao.voltas:
                        if "mapeamento" not in v.flags:
                            v.flags.append("mapeamento")
                        v.incluida = False
                caminho = ses.salvar(self.sessao)
                self._aprender_pista(self.sessao,
                                    avisar=getattr(self, "_mapeando", False))
                self.lbl_sessao.configure(
                    text="Sessão encerrada · %d voltas%s · salva em %s%s"
                         % (len(self.sessao.voltas),
                            " de replay" if rec.replay else "",
                            os.path.basename(caminho), motivo))
            self._atualizar_lista_voltas()
            self._atualizar_paineis()
            return

        if not self.client:
            messagebox.showwarning(
                "Sem conexão", "Conecte ao PlayStation antes de abrir a sessão.")
            return
        cfg = load_config()
        cfg.update({"pista": self.var_pista.get()})
        save_config(cfg)
        modo = ("volta_unica" if self.var_modo.get().startswith("Uma")
                else "sessao")
        self._mapeando = self.var_modo.get().startswith("Mapear")
        if self._mapeando:
            messagebox.showinfo(
                "Mapear limites",
                "Ande devagar (60 a 100 km/h) com o carro MONTADO na borda da "
                "ESQUERDA: as rodas da esquerda fora (na grama, ou além da "
                "zebra) e as da direita dentro. Faça uma volta assim, e outra "
                "montado na borda da DIREITA.\n\nOnde o carro fica montado, a "
                "borda fica cercada entre os pneus; cada vez que um pneu troca "
                "de piso (asfalto, zebra, grama), o ponto vira borda medida. "
                "Mais devagar nas curvas serve; abaixo de ~20 km/h os pneus "
                "deixam de marcar. As voltas "
                "desta sessão ficam fora dos relatórios e da estratégia; os "
                "pontos se somam aos de outras sessões da mesma pista.")
        self.recorder = ses.SessionRecorder(self.var_pista.get().strip(), "",
                                            self.var_notas.get().strip(),
                                            modo=modo)
        self.recorder.iniciar()
        _reg.info("sessao aberta: pista=%r modo=%s",
                  self.var_pista.get().strip() or "(nao informada)", modo)
        self.sessao = None
        self.btn_sessao.configure(text="Encerrar sessão")
        self.tree_voltas.delete(*self.tree_voltas.get_children())

    def _aprender_pista(self, sessao, avisar: bool = False) -> None:
        """Soma a sessão ao mapa acumulado da pista, em segundo plano.

        Toda sessão contribui, não só as de mapeamento: a faixa que as
        voltas usaram e as bordas que os pneus cruzaram (ver `gt7/mapa.py`).
        Abrir de novo a mesma sessão não refaz nada. Na primeira vez de uma
        pista, junta também as outras sessões gravadas dela.
        """
        pista = (sessao.pista or sessao.pista_auto or "").strip()
        if not pista:
            if avisar:
                messagebox.showwarning(
                    "Mapear limites", "Informe a pista da sessão: o mapa é "
                    "guardado por pista.")
            return
        primeira = not mapa.existe(pista)

        def progresso(i, total, nome):
            self.after(0, lambda: self.lbl_status.configure(
                text="Montando o mapa de %s com as sessões gravadas (%d de %d)..."
                     % (pista, i + 1, total)))

        def trabalho():
            try:
                if primeira:
                    mapa.varrer(pista, progresso=progresso)
                # a sessão aberta pode não estar na pasta, ou ter marcação nova
                m = mapa.contribuir(pista, sessao)
            except Exception:
                _reg.exception("falha ao somar a sessão ao mapa de %s", pista)
                m = {}
            self.after(0, lambda: self._mapa_atualizado(pista, m, avisar))

        threading.Thread(target=trabalho, daemon=True).start()

    def _mapa_atualizado(self, pista: str, m: dict, avisar: bool) -> None:
        if m.get("referencia"):
            e = m["estat"]
            self.lbl_status.configure(
                text="Mapa de %s: %d sessão(ões), borda medida ou importada em "
                     "%.0f%% / %.0f%% da volta (esq/dir)"
                     % (pista, len(m["sessoes"]),
                        100 * (e["medida_esq"] + e.get("importada_esq", 0)),
                        100 * (e["medida_dir"] + e.get("importada_dir", 0))))
        self._atualizar_paineis()
        if avisar:
            corr = mapa.corredor(pista)
            messagebox.showinfo(
                "Mapa de %s" % pista,
                mapa.resumo_texto(corr) if corr else
                "A sessão não teve volta inteira para entrar no mapa.")

    def _importar_limites(self) -> None:
        """Baixa as bordas da pista levantadas pela comunidade (CC0).

        Só a pista da sessão aberta (ou a digitada), em segundo plano: a
        interface não pode travar esperando a rede.
        """
        pista = ((self.sessao.pista or self.sessao.pista_auto)
                 if self.sessao else self.var_pista.get()).strip()
        if not pista:
            messagebox.showinfo("Limites da comunidade",
                                "Informe a pista ou abra uma sessão primeiro.")
            return
        self.lbl_sessao.configure(text="Baixando os limites de %s..." % pista)

        def trabalho():
            try:
                r = limites.importar_comunidade(pista)
                if r.get("novos"):
                    mapa.remontar(pista)      # entra onde não há medida própria
            except Exception as exc:
                _reg.exception("falha ao importar os limites de %s", pista)
                r = {"erro": "%s: %s" % (type(exc).__name__, exc)}
            self.after(0, lambda: self._limites_importados(pista, r))

        threading.Thread(target=trabalho, daemon=True).start()

    def _limites_importados(self, pista: str, r: dict) -> None:
        self.lbl_sessao.configure(text="")
        if "erro" in r:
            messagebox.showerror("Limites da comunidade",
                                 "Não consegui baixar: %s" % r["erro"])
            return
        if not r["achou"]:
            messagebox.showinfo(
                "Limites da comunidade",
                "Ainda não há levantamento de \"%s\".\n\nUse Capturar → "
                "\"Mapear limites\" para medir com os seus pneus. Pistas "
                "disponíveis hoje:\n%s" % (pista, ", ".join(r["disponiveis"])))
            return
        messagebox.showinfo(
            "Limites da comunidade",
            "%s: %d pontos de borda (%d novos), levantados em %d volta(s), "
            "atualizado em %s.\n\nFonte: gt7-datalogger-track-data (domínio "
            "público, CC0). As suas sessões continuam somando pontos."
            % (r["nome"], r["importados"], r["novos"], r["voltas"],
               r["atualizado"][:10]))
        self._atualizar_paineis()

    def _abrir_mapa(self):
        """O mapa acumulado da pista: quanto é medido, que sessões entraram
        e quais ficaram de fora (e por quê)."""
        pista = ((self.sessao.pista or self.sessao.pista_auto)
                 if self.sessao else self.var_pista.get()).strip()
        if not pista:
            messagebox.showinfo("Mapa da pista",
                                "Informe a pista ou abra uma sessão primeiro.")
            return
        jan = tk.Toplevel(self)
        jan.title("Mapa da pista — %s" % pista)
        jan.configure(bg=BG)
        jan.geometry("980x780")
        ttk.Label(jan, text=pista, font=tema.ft(13)).pack(
            anchor="w", padx=14, pady=(12, 2))
        texto = ttk.Label(jan, foreground=MUTED, wraplength=940, justify="left")
        texto.pack(anchor="w", padx=14, pady=(0, 8))
        desenho = tc.MapaPista(jan, titulo="Voltas que passaram em cada ponto",
                               altura=400, unidade=" voltas")
        desenho.pack(fill="x", padx=14)
        cols = ("data", "carro", "voltas", "situacao")
        lista = ttk.Treeview(jan, columns=cols, show="headings", height=7)
        for c, t, w in (("data", "Sessão", 150), ("carro", "Carro", 190),
                        ("voltas", "Voltas: livres / restritas / fora", 210),
                        ("situacao", "No mapa", 370)):
            lista.heading(c, text=t)
            lista.column(c, width=w, anchor="w")
        lista.pack(fill="both", expand=True, padx=14, pady=(10, 6))
        rodape = ttk.Frame(jan)
        rodape.pack(fill="x", padx=14, pady=(0, 12))
        aviso = ttk.Label(rodape, foreground=MUTED, text="")
        aviso.pack(side="left")

        def mostrar():
            d = mapa.ler(pista)
            m = d.get("mapa") or {}
            corr = mapa.corredor(pista)
            if corr:
                desenho.plotar(corr["referencia"], m["voltas_por_ponto"],
                               tc.RAMPA_SEQ, corr)
                texto.configure(
                    text=mapa.resumo_texto(corr) + " Traço claro na borda: "
                         "medida pelos pneus ou por levantamento importado; "
                         "sem traço, estimada.")
            else:
                desenho.delete("all")
                texto.configure(
                    text="Ainda não há mapa de %s. Ele se forma sozinho com as "
                         "sessões gravadas desta pista; \"Recalcular\" junta as "
                         "que já estão na pasta sessoes/." % pista)
            lista.delete(*lista.get_children())
            usadas = set(m.get("sessoes", []))
            divergentes = m.get("divergentes", {})
            for chave, r in sorted(d["sessoes"].items(), reverse=True):
                v = r["voltas"]
                if chave == m.get("referencia_de"):
                    sit = "usada — dela vem a linha de referência"
                elif chave in usadas:
                    sit = "usada"
                elif chave in divergentes:
                    sit = "fora: " + divergentes[chave]
                elif not r.get("linha"):
                    sit = "fora: nenhuma volta inteira sem box"
                else:
                    sit = "fora"
                lista.insert("", "end", iid=chave, values=(
                    chave[:16].replace("T", " "), r.get("carro") or "?",
                    "%d / %d / %d" % (v["livres"], v["restritas"],
                                      len(v["descartadas"])), sit))

        def recalcular():
            aviso.configure(text="Juntando as sessões gravadas de %s..." % pista)

            def progresso(i, total, nome):
                self.after(0, lambda: aviso.configure(
                    text="Sessão %d de %d: %s" % (i + 1, total, nome)))

            def trabalho():
                erro = ""
                try:
                    mapa.varrer(pista, progresso=progresso)
                    if self.sessao and (self.sessao.pista or self.sessao.pista_auto
                                        or "").strip() == pista:
                        mapa.contribuir(pista, self.sessao)
                except Exception as exc:
                    _reg.exception("falha ao recalcular o mapa de %s", pista)
                    erro = "%s: %s" % (type(exc).__name__, exc)
                self.after(0, lambda: pronto(erro))

            def pronto(erro):
                self._atualizar_paineis()
                if not jan.winfo_exists():
                    return
                aviso.configure(text=("Não consegui recalcular: " + erro)
                                if erro else "Mapa recalculado.")
                mostrar()

            threading.Thread(target=trabalho, daemon=True).start()

        def tirar():
            sel = lista.selection()
            if not sel:
                aviso.configure(text="Escolha uma sessão na lista.")
                return
            if not messagebox.askyesno(
                    "Mapa da pista",
                    "Tirar a sessão de %s do mapa?\n\nO arquivo da sessão não é "
                    "apagado; \"Recalcular\" a traz de volta se ela ainda estiver "
                    "na pasta sessoes/." % sel[0][:16].replace("T", " "),
                    parent=jan):
                return
            try:
                mapa.remover_sessao(pista, sel[0])
            except Exception:
                _reg.exception("falha ao tirar %s do mapa de %s", sel[0], pista)
                aviso.configure(text="Não consegui tirar a sessão (veja o log).")
                return
            mostrar()
            self._atualizar_paineis()

        ttk.Button(rodape, text="Fechar", command=jan.destroy).pack(side="right")
        ttk.Button(rodape, text="Tirar sessão do mapa",
                   command=tirar).pack(side="right", padx=6)
        ttk.Button(rodape, text="Recalcular com todas as sessões",
                   command=recalcular).pack(side="right")
        mostrar()

    def _atualizar_lista_voltas(self):
        self.tree_voltas.delete(*self.tree_voltas.get_children())
        if not self.sessao:
            return
        melhor = self.sessao.melhor_volta
        ordens = an.ordens_se_repetem(self.sessao.voltas)
        for v in self.sessao.voltas:
            st = an.estatisticas_volta(v)
            if not st:
                continue
            tags = []
            if not v.incluida or v.parcial:
                tags.append("fora")
            elif melhor and v is melhor:
                tags.append("melhor")
            temps = " / ".join("%.0f" % st["temp_%s_med" % r] for r in an.RODAS)
            rot = (an.nome_volta(v, ordens, maiuscula=True)
                   + ("  (parcial)" if v.parcial else ""))
            self.tree_voltas.insert(
                "", "end", iid=str(id(v)), text=rot, tags=tags,
                values=(st["tempo_str"], "%.0f m" % st["distancia_m"],
                        "%.1f" % st["vel_max"], "%.1f" % st["vel_media"],
                        st["amostras_fora"] or "-", temps,
                        v.rotulo_flags() or "-",
                        "sim" if v.incluida and not v.parcial else "não"))

    # As abas que montam relatório. Cada uma é montada só quando está à
    # vista: abrir uma sessão montava as três de uma vez, 1,5 a 2,8 s com as
    # sessões reais, para mostrar uma (revisão de 09/11/2026).
    _PAINEIS = ("Relatório", "Voltas", "Estratégia")

    @property
    def _paineis_sujos(self) -> bool:
        return bool(getattr(self, "_sujos", None))

    @_paineis_sujos.setter
    def _paineis_sujos(self, valor: bool) -> None:
        self._sujos = set(self._PAINEIS) if valor else set()

    def _atualizar_paineis(self):
        """Marca as abas de relatório para remontar quando forem abertas.

        Remontar na hora deixava a interface travada a cada clique numa volta:
        são dezenas de gráficos redesenhados para uma mudança que talvez nem
        esteja visível.
        """
        self._paineis_sujos = True
        try:
            aba = self.nb.tab(self.nb.select(), "text")
        except Exception:
            return
        if aba in ("Relatório", "Voltas"):
            self._remontar_paineis()

    def _aba_mudou(self, _evt=None):
        self._prova_guardada = None     # a prova pode ter mudado na Estratégia
        try:
            aba = self.nb.tab(self.nb.select(), "text")
        except Exception:
            return
        if aba in getattr(self, "_sujos", ()):
            self._remontar_paineis()

    def _remontar_paineis(self):
        """Monta a aba de relatório que está à vista, se ela está suja; as
        outras continuam sujas até serem abertas."""
        try:
            aba = self.nb.tab(self.nb.select(), "text")
        except Exception:
            return
        if aba not in getattr(self, "_sujos", ()):
            return
        self._sujos.discard(aba)
        painel = {"Relatório": self.painel_sessao, "Voltas": self.painel_voltas,
                  "Estratégia": self.painel_estr}[aba]
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            painel.mostrar(self.sessao)
        except Exception as exc:
            self.lbl_status.configure(text="Erro ao montar o relatório: %s: %s"
                                           % (type(exc).__name__, exc))
        finally:
            self.configure(cursor="")

    def _detectar_pista(self, sessao) -> None:
        """Reconhece a pista: pela posição (traçados da base e as pistas que
        você adicionou), senão pelo comprimento, curvas e reta do catálogo.
        A pista do campo é conferida contra a posição; nome que não está na
        lista vira pista nova, com o traçado desta sessão."""
        # Só voltas inteiras. Fragmentos de `lap_count` reiniciado e voltas
        # de entrada no box puxavam a média de 4573 m para 3693 m — 19% de
        # erro, e como `identificar` descarta candidatos fora de 6%, a pista
        # certa era eliminada antes de ser considerada.
        voltas = [v for v in sessao.voltas
                  if v.amostras and v.distancia_m > 300
                  and not v.parcial and "incompleta" not in v.flags]
        if len(voltas) < 2:
            voltas = [v for v in sessao.voltas
                      if v.amostras and v.distancia_m > 300]
        if not voltas:
            return
        # Mediana das voltas, não média nem uma volta só: a volta mais longa
        # (que era a escolhida) costuma ser a do incidente — em Road Atlanta,
        # 25/10, a volta 7 com 26 "curvas" fez a pista sair como Willow
        # Springs — e uma volta de saída não marcada como parcial derrubava a
        # média do comprimento.
        med = tracks.medir_voltas(voltas)
        comp, curvas = med["comprimento_m"], med["curvas"]
        # o traçado vem da volta mais típica: a de comprimento mais perto da
        # mediana
        ref = min(voltas, key=lambda v: abs(v.distancia_m - comp))
        pontos = an.tracado(ref, passo=2)
        # Primeiro pela POSIÇÃO, contra os traçados de referência: acerta os
        # 85 traçados que a base tem (Road Atlanta inclusive, que pelo
        # comprimento e pelas curvas saía como Willow Springs) e as pistas
        # que você adicionou.
        caminhos = [an.tracado(v, passo=2) for v in voltas]
        candidatos = []
        try:
            candidatos = tracks.identificar_por_posicao(caminhos)
        except Exception:
            _reg.exception("falha ao identificar a pista pela posição")
        for c in candidatos:
            c["nome"] = c.get("nome_catalogo") or c["nome"]
        pela_posicao = (candidatos[0] if candidatos and candidatos[0].get("aceito")
                        else None)
        # Pista fora da base (ou nota baixa): pelo comprimento, curvas, reta
        # e desnível contra o catálogo, como antes. A reta mais longa e o
        # desnível valem 0,48 da confiança — sem passá-los, `identificar`
        # decide só por comprimento e curvas, o que confundia Autopolis com
        # Deep Forest.
        if not candidatos or candidatos[0]["confianca"] < 0.8:
            try:
                candidatos = tracks.identificar(
                    comp, curvas, pontos,
                    reta_maior=med.get("reta_maior", 0.0),
                    desnivel=med.get("desnivel", 0.0))
            except Exception:
                _reg.exception("falha ao identificar a pista "
                               "(%.0f m, %d curvas)", comp, curvas)
                candidatos = []
        if candidatos:
            melhor = candidatos[0]
            _reg.info("pista reconhecida: %s (%.0f%%) — %s", melhor["nome"],
                      melhor["confianca"] * 100, melhor["motivo"])
            sessao.pista_auto = melhor["nome"]
            sessao.pista_confianca = melhor["confianca"]
        else:
            _reg.info("pista nao reconhecida: %.0f m, %d curvas, "
                      "reta maior %.0f m", comp, curvas,
                      med.get("reta_maior", 0.0))

        if sessao.pista and self._conferir_pista_informada(
                sessao, pela_posicao, caminhos, med, pontos):
            return
        if not candidatos:
            return
        melhor = candidatos[0]
        if melhor.get("aceito"):
            # Pela posição, com folga sobre o segundo e no sentido certo: não
            # há o que perguntar. (Variantes quase iguais — com e sem chicane
            # — não passam na folga e caem na pergunta abaixo.)
            sessao.pista = melhor["nome"]
            self.var_pista.set(melhor["nome"])
            tracks.registrar(melhor["nome"], comp, curvas, pontos)
            self.lbl_status.configure(text="Pista reconhecida pela posição: %s"
                                           % melhor["nome"])
            return
        opcoes = "\n".join("  %s (%.0f%%) — %s" % (c["nome"], c["confianca"] * 100,
                                                   c["motivo"])
                           for c in candidatos[:3])
        if messagebox.askyesno(
                "Pista reconhecida",
                "Pela telemetria: %s m de volta e %d curvas.\n\n"
                "Palpites:\n%s\n\nUsar \"%s\" como pista desta sessão?\n\n"
                "Se não for nenhuma delas e a pista não estiver na lista, "
                "responda Não e use \"Nova pista...\" na aba Sessão: o "
                "traçado desta sessão fica guardado com o nome que você der."
                % (round(comp), curvas, opcoes, melhor["nome"])):
            sessao.pista = melhor["nome"]
            self.var_pista.set(melhor["nome"])
            tracks.registrar(melhor["nome"], comp, curvas, pontos)

    def _conferir_pista_informada(self, sessao, pela_posicao, caminhos,
                                  med, pontos) -> bool:
        """A pista do campo contra a posição do carro.

        True: a sessão fica com uma pista (a informada ou a que a posição
        achou). False: o piloto tirou a informada, e o reconhecimento segue
        como se o campo estivesse vazio.

        O campo guarda a pista da última sessão. Indo para outra pista sem
        trocá-lo, a sessão nova ficava com o nome errado e `registrar`
        sobrescrevia a assinatura da pista certa com a desta (até a 0.12.1).
        """
        informada = sessao.pista.strip()
        alvo = tracks.normalizar_nome(informada)
        comp, curvas = med["comprimento_m"], med["curvas"]
        if pela_posicao is not None:
            outra = pela_posicao["nome"]
            if tracks.normalizar_nome(outra) != alvo and messagebox.askyesno(
                    "Pista diferente",
                    "Você informou \"%s\", mas pela posição do carro esta "
                    "sessão é \"%s\" (%s).\n\nUsar \"%s\"?"
                    % (informada, outra, pela_posicao["motivo"], outra)):
                if tracks.sem_tracado(informada):
                    # nome criado para uma pista que já estava na lista
                    # (digitou "SUGO", e a base tem a Sugo): sai da lista
                    try:
                        tracks.remover_pista(informada)
                        self._atualizar_nomes_pista()
                    except OSError:
                        # o erro de gravação já foi para o log
                        _reg.warning("\"%s\" ficou na lista de pistas novas",
                                     informada)
                sessao.pista = outra
                self.var_pista.set(outra)
                tracks.registrar(outra, comp, curvas, pontos)
                return True
            # A posição confirma a informada, ou o piloto ficou com ela. Se
            # ela é uma pista nova sem traçado, não aprende o desta sessão:
            # seria a cópia de "outra", e as duas deixariam de ser
            # reconhecidas sozinhas (nenhuma com folga sobre a outra).
            tracks.registrar(informada, comp, curvas, pontos)
            return True
        frac = tracks.no_tracado(informada, caminhos)
        if frac is not None and frac < 0.5:
            if messagebox.askyesno(
                    "Pista diferente",
                    "Você informou \"%s\", mas só %.0f%% das voltas passam pelo "
                    "traçado dela. O campo Pista pode ter ficado com a pista "
                    "da sessão anterior.\n\nTirar \"%s\" desta sessão? Se for "
                    "uma pista que não está na lista, use \"Nova pista...\" "
                    "depois, com a sessão aberta."
                    % (informada, 100 * frac, informada)):
                sessao.pista = ""
                self.var_pista.set("")
                return False
        elif frac is None and not tracks.na_base(informada):
            # Nome que não está na base e ainda sem traçado: pista nova. Se
            # foi adicionada em "Nova pista...", aprende sem perguntar; se o
            # nome foi só digitado no campo, pergunta (pode ser engano).
            if tracks.e_do_usuario(informada) or messagebox.askyesno(
                    "Pista nova",
                    "\"%s\" não está na lista de pistas.\n\nGuardar como pista "
                    "nova? O traçado desta sessão fica guardado e, nas "
                    "próximas, a pista é reconhecida sozinha pela posição, "
                    "com este nome." % informada):
                self._guardar_tracado(sessao, informada)
        tracks.registrar(informada, comp, curvas, pontos)
        return True

    def _corrigir_pista(self) -> bool:
        """Grava a pista do campo na sessão gravada que está aberta (0.16.0).

        O programa não troca sozinho o nome gravado numa sessão: as 4 de Spa
        de 04/11/2026 ficaram como "Spa 24h Layout" sendo do traçado normal,
        e não havia como corrigi-las. Aqui o piloto escolhe o nome certo no
        campo Pista e confirma; a sessão sai do mapa da pista antiga e entra
        no da nova. O nome do arquivo não muda (só o que está dentro dele).
        True se gravou."""
        titulo = "Corrigir pista da sessão"
        s = self.sessao
        if s is None or not getattr(s, "caminho", None) or (
                self.recorder is not None and self.recorder.ativo):
            messagebox.showinfo(titulo, "Abra a sessão gravada que está com a "
                                "pista errada (\"Abrir sessão salva...\"), "
                                "escolha no campo Pista o nome certo e clique "
                                "aqui de novo.")
            return False
        nome = self.var_pista.get().strip()
        antigo = (s.pista or "").strip()
        if not nome:
            messagebox.showinfo(titulo, "Escolha no campo Pista o nome certo "
                                "desta sessão.")
            return False
        if tracks.normalizar_nome(nome) == tracks.normalizar_nome(antigo):
            messagebox.showinfo(titulo, "A sessão já está gravada como \"%s\". "
                                "Escolha no campo Pista o nome certo e clique "
                                "aqui de novo." % antigo)
            return False
        da_lista = {tracks.normalizar_nome(n): n for n in tracks.nomes()}
        if tracks.normalizar_nome(nome) not in da_lista:
            messagebox.showwarning(titulo, "\"%s\" não está na lista de pistas. "
                                   "Se for uma pista nova, use \"Nova "
                                   "pista...\" com esta sessão aberta." % nome)
            return False
        nome = da_lista[tracks.normalizar_nome(nome)]
        # o que a posição do carro diz, para o piloto decidir sabendo
        confere = ""
        try:
            inteiras = _voltas_inteiras(s)
            cand = (tracks.identificar_por_posicao(
                [an.tracado(v, passo=2) for v in inteiras]) if inteiras else [])
            if cand and cand[0].get("aceito"):
                achada = cand[0].get("nome_catalogo") or cand[0]["nome"]
                if tracks.normalizar_nome(achada) == tracks.normalizar_nome(nome):
                    confere = "\n\nA posição do carro confirma: é %s." % nome
                else:
                    confere = ("\n\nAtenção: pela posição do carro, as voltas "
                               "são de \"%s\" (%s)." % (achada, cand[0]["motivo"]))
        except Exception:
            _reg.exception("falha ao conferir a pista pela posição")
        if not messagebox.askyesno(
                titulo,
                "Trocar a pista desta sessão de \"%s\" para \"%s\"?\n\n"
                "Grava no arquivo da sessão, que sai do mapa de \"%s\" e entra "
                "no de \"%s\". O nome do arquivo continua o mesmo.%s"
                % (antigo or "(sem pista)", nome, antigo or "(sem pista)", nome,
                   confere)):
            return False
        if not ses.atualizar_metadados(s.caminho, pista=nome):
            messagebox.showerror(titulo, "Não consegui gravar a pista no arquivo "
                                 "da sessão (veja o log).")
            return False
        _reg.info("pista da sessao %s corrigida: %r -> %r",
                  os.path.basename(s.caminho), antigo, nome)
        s.pista = nome
        self.var_pista.set(nome)
        if antigo and mapa.existe(antigo):
            chave = mapa.chave_sessao(s)

            def tirar():
                try:
                    mapa.remover_sessao(antigo, chave)
                except Exception:
                    _reg.exception("falha ao tirar %s do mapa de %s", chave, antigo)

            threading.Thread(target=tirar, daemon=True).start()
        self._aprender_pista(s)
        self.lbl_status.configure(text="Sessão corrigida: agora é de %s." % nome)
        self._atualizar_paineis()
        return True

    def _guardar_tracado(self, sessao, nome: str) -> bool:
        """Guarda `nome` como pista nova, com o traçado da volta inteira mais
        típica da sessão (sem volta inteira, só o nome)."""
        inteiras = _voltas_inteiras(sessao)
        ref = _volta_tipica(inteiras)
        try:
            p = tracks.adicionar_pista(
                nome, an.tracado(ref, passo=2) if ref else None,
                comprimento_m=ref.distancia_m if ref else 0.0,
                sessao=os.path.basename(sessao.caminho or "")
                or sessao.nome_padrao(), substituir=True)
        except ValueError as exc:
            messagebox.showwarning("Pista nova", str(exc))
            return False
        except OSError as exc:
            messagebox.showerror("Pista nova",
                                 "A pista não ficou guardada: %s" % exc)
            return False
        self._atualizar_nomes_pista()
        self.lbl_status.configure(
            text=("Pista nova \"%s\" guardada com o traçado desta sessão: nas "
                  "próximas ela é reconhecida sozinha." % p["nome"]) if ref else
                 ("Pista nova \"%s\" na lista; o traçado vem da primeira sessão "
                  "com uma volta inteira." % p["nome"]))
        return True

    def _atualizar_nomes_pista(self) -> None:
        cb = getattr(self, "cb_pista", None)
        if cb is not None:
            cb.configure(values=tracks.nomes())

    def _abrir_pistas_novas(self):
        """Pista que não está na lista (lançada depois da base do programa).

        O piloto dá o nome; o traçado sai de uma volta inteira — da sessão
        aberta, ou da primeira gravada com esse nome no campo Pista — e daí
        em diante a pista é reconhecida pela posição, com esse nome.
        """
        jan = tk.Toplevel(self)
        jan.title("Nova pista")
        jan.configure(bg=BG)
        jan.geometry("820x560")
        ttk.Label(jan, text="Nova pista", font=tema.ft(13)).pack(
            anchor="w", padx=14, pady=(12, 2))
        ttk.Label(jan, foreground=MUTED, wraplength=780, justify="left",
                  text="Para a pista que não está na lista (lançada depois da "
                       "base do programa). Dê um nome: o traçado é guardado de "
                       "uma volta inteira e, daí em diante, a pista é "
                       "reconhecida sozinha pela posição do carro, com esse "
                       "nome — e o mapa da pista se forma como nas outras."
                  ).pack(anchor="w", padx=14, pady=(0, 10))

        # de onde vem o traçado: a sessão aberta, se tiver volta inteira e
        # não for de uma pista que a posição já reconhece
        fonte, inteiras = None, []
        s = self.sessao
        if s is None:
            origem = ("Sem sessão aberta: o traçado é guardado ao encerrar a "
                      "primeira sessão gravada com este nome no campo Pista.")
        else:
            inteiras = _voltas_inteiras(s)
            reconhecida = None
            if inteiras:
                try:
                    r = tracks.identificar_por_posicao(
                        [an.tracado(v, passo=2) for v in inteiras])
                    if r and r[0].get("aceito"):
                        reconhecida = r[0].get("nome_catalogo") or r[0]["nome"]
                except Exception:
                    _reg.exception("falha ao identificar a pista pela posição")
            if not inteiras:
                origem = ("A sessão aberta não tem volta inteira: o traçado "
                          "vem da primeira sessão gravada com este nome.")
            elif reconhecida:
                origem = ("A sessão aberta é de \"%s\" (reconhecida pela "
                          "posição): o traçado da pista nova vem da primeira "
                          "sessão gravada com o nome dela." % reconhecida)
            else:
                fonte = s
                origem = ("O traçado sai da sessão aberta (%s · %d volta(s) "
                          "inteira(s), %.0f m)."
                          % (os.path.basename(s.caminho or "") or "sem arquivo",
                             len(inteiras), _volta_tipica(inteiras).distancia_m))

        linha = ttk.Frame(jan)
        linha.pack(fill="x", padx=14)
        ttk.Label(linha, text="Nome:").pack(side="left")
        sugestao = ""
        for n in ((fonte.pista if fonte else ""), self.var_pista.get()):
            n = (n or "").strip()
            if n and not tracks.na_lista(n):
                sugestao = n
                break
        var_nome = tk.StringVar(value=sugestao)
        campo = ttk.Entry(linha, textvariable=var_nome, width=40)
        campo.pack(side="left", padx=(6, 8))
        var_usar = tk.BooleanVar(value=fonte is not None)
        ttk.Checkbutton(jan, text="Usar as voltas da sessão aberta",
                        variable=var_usar,
                        state="normal" if fonte else "disabled").pack(
            anchor="w", padx=14, pady=(8, 0))
        ttk.Label(jan, foreground=MUTED, wraplength=780, justify="left",
                  text=origem).pack(anchor="w", padx=14, pady=(2, 10))

        cols = ("pista", "tracado", "criada")
        lista = ttk.Treeview(jan, columns=cols, show="headings", height=8)
        for c, t, w in (("pista", "Pistas adicionadas por você", 230),
                        ("tracado", "Traçado", 420),
                        ("criada", "Adicionada em", 130)):
            lista.heading(c, text=t)
            lista.column(c, width=w, anchor="w")
        lista.pack(fill="both", expand=True, padx=14)
        rodape = ttk.Frame(jan)
        rodape.pack(fill="x", padx=14, pady=(6, 12))
        aviso = ttk.Label(rodape, foreground=MUTED, text="", wraplength=600,
                          justify="left")

        def mostrar():
            lista.delete(*lista.get_children())
            for nome, p in sorted(tracks.pistas_usuario().items()):
                if p.get("celulas"):
                    tr = "%.0f m, de %s" % (p.get("comprimento", 0),
                                            p.get("sessao") or "?")
                else:
                    tr = "ainda não: vem da primeira sessão com este nome"
                lista.insert("", "end", iid=nome, values=(
                    nome, tr, (p.get("criada_em") or "")[:16].replace("T", " ")))

        def adicionar():
            nome = " ".join(var_nome.get().split())
            if not nome:
                aviso.configure(text="Dê um nome à pista.")
                return
            usar = fonte is not None and var_usar.get()
            ja = tracks.na_lista(nome)
            if ja and not tracks.e_do_usuario(ja):
                messagebox.showinfo("Nova pista",
                                    "\"%s\" já está na lista: escolha no campo "
                                    "Pista." % ja, parent=jan)
                return
            if ja:
                if not usar:
                    messagebox.showinfo("Nova pista",
                                        "\"%s\" já foi adicionada." % ja,
                                        parent=jan)
                    return
                if tracks.tracado_de(ja) and not messagebox.askyesno(
                        "Nova pista", "\"%s\" já tem traçado. Trocar pelo da "
                        "sessão aberta?" % ja, parent=jan):
                    return
                nome = ja
            else:
                perto = tracks.parecidas(nome)
                if perto and not messagebox.askyesno(
                        "Nova pista",
                        "Já está na lista: %s.\n\nÉ outra pista? Adicionar "
                        "\"%s\" mesmo assim?" % (", ".join(perto[:3]), nome),
                        parent=jan):
                    return
            ref = _volta_tipica(inteiras) if usar else None
            try:
                p = tracks.adicionar_pista(
                    nome, an.tracado(ref, passo=2) if ref else None,
                    comprimento_m=ref.distancia_m if ref else 0.0,
                    sessao=os.path.basename(fonte.caminho or "") if ref else "",
                    substituir=True)
            except ValueError as exc:
                messagebox.showwarning("Nova pista", str(exc), parent=jan)
                return
            except OSError as exc:
                messagebox.showerror("Nova pista", "A pista não ficou "
                                     "guardada: %s" % exc, parent=jan)
                return
            nome = p["nome"]
            self.var_pista.set(nome)
            self._atualizar_nomes_pista()
            if ref:
                fonte.pista = nome
                if fonte.caminho:
                    ses.atualizar_metadados(fonte.caminho, pista=nome)
                med = tracks.medir_voltas(inteiras)
                tracks.registrar(nome, med["comprimento_m"], med["curvas"],
                                 an.tracado(ref, passo=2))
                self._aprender_pista(fonte)
                self._atualizar_paineis()
                aviso.configure(text="\"%s\" adicionada com o traçado da sessão "
                                     "aberta, que passa a ser desta pista. Nas "
                                     "próximas sessões ela é reconhecida "
                                     "sozinha." % nome)
            else:
                aviso.configure(text="\"%s\" adicionada e já escolhida no campo "
                                     "Pista: o traçado é guardado ao encerrar a "
                                     "primeira sessão nela." % nome)
            mostrar()

        def remover():
            sel = lista.selection()
            if not sel:
                aviso.configure(text="Escolha na lista a pista a remover.")
                return
            nome = sel[0]
            if not messagebox.askyesno(
                    "Remover pista",
                    "Tirar \"%s\" da lista? O programa deixa de reconhecê-la "
                    "pela posição. As sessões gravadas e o mapa dela "
                    "continuam, e o traçado fica guardado em \"removidas\" "
                    "no arquivo dados/pistas_usuario.json." % nome, parent=jan):
                return
            try:
                tracks.remover_pista(nome)
            except OSError as exc:
                messagebox.showerror("Remover pista", str(exc), parent=jan)
                return
            self._atualizar_nomes_pista()
            aviso.configure(text="\"%s\" saiu da lista." % nome)
            mostrar()

        ttk.Button(linha, text="Adicionar", style="Accent.TButton",
                   command=adicionar).pack(side="left")
        ttk.Button(rodape, text="Remover da lista", command=remover).pack(
            side="right")
        aviso.pack(side="left", fill="x", expand=True)
        campo.bind("<Return>", lambda e: adicionar())
        campo.focus_set()
        mostrar()

    def _exportar_sessao(self):
        if not self.sessao:
            messagebox.showinfo("Sem sessão", "Abra ou grave uma sessão antes.")
            return
        destino = filedialog.asksaveasfilename(
            title="Exportar sessão", defaultextension=".gt7db",
            initialfile=self.sessao.nome_padrao() + ".gt7db",
            filetypes=[("Sessão GT7", "*.gt7db"), ("Todos", "*.*")])
        if not destino:
            return
        try:
            caminho = ses.exportar(self.sessao, destino)
        except OSError as exc:
            messagebox.showerror("Exportar", str(exc))
            return
        self.lbl_sessao.configure(text="Sessão exportada para %s" % caminho)

    def _salvar_csv(self, escolha: Optional[str] = None):
        """CSV com as amostras da sessão aberta, ou só das voltas selecionadas
        na lista. O "Gravar CSV" da barra continua gravando TUDO o que chega,
        pacote inteiro — é o de investigar o protocolo; este é o de analisar
        uma sessão ou volta que já está gravada."""
        if not self.sessao or not self.sessao.voltas:
            messagebox.showinfo("Salvar CSV", "Abra ou grave uma sessão antes.")
            return
        selecionadas = [v for v in (self._volta_do_item(i)
                                    for i in self.tree_voltas.selection())
                        if v is not None]
        if escolha is None:
            escolha = self._perguntar_csv(selecionadas)
            if escolha is None:
                return
        voltas = selecionadas if escolha == "voltas" else None
        if escolha == "voltas" and not voltas:
            messagebox.showinfo("Salvar CSV", "Selecione uma volta na lista.")
            return
        nome = self.sessao.nome_padrao()
        if voltas:
            nome += "_V" + "-".join(str(v.numero) for v in voltas[:6])
        destino = filedialog.asksaveasfilename(
            title="Salvar CSV", defaultextension=".csv", initialfile=nome + ".csv",
            initialdir=SESSION_DIR,
            filetypes=[("CSV (separado por ;)", "*.csv"), ("Todos", "*.*")])
        if not destino:
            return
        sessao = self.sessao
        self.lbl_sessao.configure(text="Salvando o CSV em %s..." % destino)

        def trabalho():
            n, erro = 0, ""
            try:
                n = ses.exportar_csv(sessao, destino, voltas)
            except (OSError, ValueError) as exc:
                _reg.error("falha ao salvar o CSV em %s: %s", destino, exc)
                erro = str(exc)
            try:
                self.after(0, lambda: self._csv_salvo(destino, voltas, n, erro))
            except (RuntimeError, tk.TclError):
                pass        # programa fechado no meio: o arquivo já está salvo

        # Em segundo plano: a corrida de 26/10 inteira (160.911 amostras,
        # 92 MB) levava 6 s com a janela travada. Não é daemon: fechar o
        # programa no meio espera o arquivo terminar, sem deixar .tmp.
        threading.Thread(target=trabalho, name="salvar-csv").start()

    def _csv_salvo(self, destino: str, voltas, n: int, erro: str) -> None:
        if erro:
            self.lbl_sessao.configure(text="O CSV não foi salvo.")
            messagebox.showerror("Salvar CSV", "Não consegui salvar: %s" % erro)
            return
        self.lbl_sessao.configure(
            text="CSV salvo: %s · %d amostras em %s"
                 % ("%d volta(s)" % len(voltas) if voltas else "sessão inteira",
                    n, destino))

    def _perguntar_csv(self, selecionadas) -> Optional[str]:
        """Sessão inteira ou só as voltas selecionadas? Sem seleção, não
        pergunta: é a sessão inteira."""
        if not selecionadas:
            return "sessao"
        resposta = {"v": None}
        jan = tk.Toplevel(self)
        jan.title("Salvar CSV")
        jan.configure(bg=BG)
        jan.transient(self)
        jan.resizable(False, False)
        ttk.Label(jan, text="O que salvar em CSV?",
                  font=tema.ft(11)).pack(anchor="w", padx=14,
                                                     pady=(12, 8))

        def escolher(valor):
            resposta["v"] = valor
            jan.destroy()

        ordens = an.ordens_se_repetem(self.sessao.voltas) if self.sessao else {}
        nomes = ", ".join(an.nome_volta(v, ordens, curto=True) for v in selecionadas[:8])
        if len(selecionadas) > 8:
            nomes += "..."
        ttk.Button(jan, text="Volta(s) selecionada(s): %s" % nomes,
                   command=lambda: escolher("voltas")).pack(fill="x", padx=14,
                                                            pady=2)
        ttk.Button(jan, text="Sessão inteira (%d voltas)" % len(self.sessao.voltas),
                   command=lambda: escolher("sessao")).pack(fill="x", padx=14,
                                                            pady=2)
        ttk.Button(jan, text="Cancelar", command=jan.destroy).pack(
            anchor="e", padx=14, pady=(8, 12))
        jan.grab_set()
        self.wait_window(jan)
        return resposta["v"]

    def _importar_sessao(self):
        origem = filedialog.askopenfilename(
            title="Importar sessão",
            filetypes=[("Sessão GT7", "*.gt7db *.db"), ("Todos", "*.*")])
        if not origem:
            return
        try:
            caminho = ses.importar(origem)
            self.sessao = ses.carregar(caminho)
            self._aprender_pista(self.sessao)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Importar", str(exc))
            return
        self.var_pista.set(self.sessao.pista)
        self.var_notas.set(self.sessao.notas)
        self.lbl_sessao.configure(
            text="Sessão importada: %s · %d voltas"
                 % (os.path.basename(caminho), len(self.sessao.voltas)))
        self._atualizar_lista_voltas()
        self._atualizar_paineis()
        self.painel_comp.recarregar()

    def _volta_do_item(self, iid):
        for v in (self.sessao.voltas if self.sessao else []):
            if str(id(v)) == iid:
                return v
        return None

    def _toggle_inclusao(self, _evt=None):
        sel = self.tree_voltas.selection()
        if not sel or not self.sessao:
            return
        for iid in sel:
            v = self._volta_do_item(iid)
            if v is None:
                continue
            if v.parcial and not v.incluida:
                # deixa incluir uma parcial, mas ela continua marcada como tal
                v.parcial = False
            v.incluida = not v.incluida
        self._salvar_inclusao()
        self._atualizar_lista_voltas()
        self._atualizar_paineis()

    def _menu_volta(self, evt):
        iid = self.tree_voltas.identify_row(evt.y)
        if iid:
            self.tree_voltas.selection_set(iid)
            self._rotular_menu(self._volta_do_item(iid))
            self.menu_volta.tk_popup(evt.x_root, evt.y_root)

    def _rotular_menu(self, v) -> None:
        """Cada item alterna: se a volta já tem a marcação, ele a TIRA.

        O rótulo dizia "Marcar" nos dois casos, e na corrida de 26/10/2026 o
        box que o programa tinha detectado na volta 14 sumiu assim.
        """
        for i, (chave, rotulo) in enumerate(ses.FLAGS_VOLTA.items()):
            tem = v is not None and chave in v.flags
            self.menu_volta.entryconfigure(
                i, label=("Desmarcar: " if tem else "Marcar: ") + rotulo)

    def _marcar_volta(self, flag):
        """Põe ou tira uma marcação nas voltas selecionadas."""
        if not self.sessao:
            return
        for iid in self.tree_voltas.selection():
            v = self._volta_do_item(iid)
            if v is None:
                continue
            if flag is None:
                v.flags = []
            elif flag in v.flags:
                v.flags.remove(flag)
            else:
                v.flags.append(flag)
            # uma volta com problema sai do relatório por padrão
            if flag in ses.FLAGS_TIRAM and flag in v.flags:
                v.incluida = False
        self._salvar_inclusao()
        self._atualizar_lista_voltas()
        self._atualizar_paineis()

    def _marcar_pneu(self, composto: str):
        """Rotula o composto das voltas selecionadas (um stint por composto).

        Serve para o programa aprender quanto G lateral ESTE carro sustenta
        nesta pista com cada pneu. É a única forma de separar Racing Hard de
        Racing Soft num carro de corrida: a tabela genérica de aderência
        responde "Racing Soft" para qualquer coisa acima de 1,40 G, e um GT3
        passa de 2 G com qualquer composto.
        """
        if not self.sessao:
            return
        for iid in self.tree_voltas.selection():
            v = self._volta_do_item(iid)
            if v is not None:
                v.pneu = composto
        self._salvar_inclusao()
        n = an.aprender_aderencia(self.sessao)
        if n:
            self.lbl_sessao.configure(
                text="Referência de aderência atualizada (%d composto(s) "
                     "para %s em %s)."
                     % (n, self.sessao.car_name or "?",
                        self.sessao.pista or self.sessao.pista_auto or "?"))
        self._atualizar_lista_voltas()
        self._atualizar_paineis()

    def _abrir_stints(self):
        """Mostra os jogos de pneus da sessão e deixa rotular cada um.

        O programa acha os stints sozinho pela queda de temperatura (pneu novo
        entra frio) e por parada de box. O palpite de composto sai da
        aderência; rotular um stint ensina a referência deste carro nesta
        pista, que é o que permite separar compostos de corrida depois.
        """
        if not self.sessao:
            messagebox.showinfo("Stints", "Abra ou carregue uma sessão antes.")
            return
        itens = an.identificar_composto(self.sessao)
        if not itens:
            messagebox.showinfo("Stints",
                                "Nenhum stint com voltas completas nesta sessão.")
            return

        jan = tk.Toplevel(self)
        jan.title("Pneus por stint — %s" % (self.sessao.pista
                                            or self.sessao.pista_auto or "sessão"))
        jan.configure(bg=BG)
        jan.geometry("880x%d" % min(760, 250 + 118 * len(itens)))

        cab = "%s · %s" % (self.sessao.car_name or "carro não identificado",
                           self.sessao.pista or self.sessao.pista_auto
                           or "pista não identificada")
        ttk.Label(jan, text=cab, font=tema.ft(13)).pack(
            anchor="w", padx=14, pady=(12, 2))
        ttk.Label(jan, foreground=MUTED, wraplength=840, justify="left",
                  text="Stints achados pela queda de temperatura dos pneus e "
                       "pelas paradas de box. Rotule o composto e o mapa de "
                       "combustível de cada um: o programa guarda quanto G "
                       "lateral este carro sustenta nesta pista com aquele pneu "
                       "e usa isso nas próximas sessões; a estratégia usa o "
                       "pneu e o mapa de cada stint."
                  ).pack(anchor="w", padx=14, pady=(0, 6))

        # O pacote não diz o mapa de combustível: o piloto marca o que usou.
        # Um só para a sessão inteira (o caso comum) preenche todos os
        # stints; cada stint ainda pode ter o seu (0.16.0).
        linha_mapa = ttk.Frame(jan)
        linha_mapa.pack(fill="x", padx=14, pady=(0, 8))
        ttk.Label(linha_mapa, text="Mapa de combustível da sessão:").pack(side="left")
        marcados = {it.get("mapa") for it in itens if it.get("mapa")}
        var_sessao = tk.StringVar(value=str(marcados.pop()) if len(marcados) == 1
                                  else "")
        cb_sessao = ttk.Combobox(linha_mapa, textvariable=var_sessao, width=4,
                                 values=MAPAS_COMBUSTIVEL, state="readonly")
        cb_sessao.pack(side="left", padx=(6, 8))
        ttk.Label(linha_mapa, foreground=MUTED, wraplength=640, justify="left",
                  text="preenche todos os stints. Sem marcar, a estratégia "
                       "considera o mapa 1, o padrão do jogo.").pack(side="left")

        vars_ = []
        for it in itens:
            i = it["impressao"]
            quadro = ttk.LabelFrame(
                jan, text="Stint %d — %s (%d voltas)"
                          % (it["n"], it.get("rotulo", ""), it["n_voltas"]))
            quadro.pack(fill="x", padx=14, pady=5)

            linha = "teto %.2f G · trabalho %.0f °C · pico %.0f °C · %s" % (
                i["g_teto"], i["temp_trabalho"], i["temp_pico"],
                ("ganhando ritmo ainda" if i.get("aquecendo")
                 else "degradação %+.3f G/volta" % i["degradacao_g_por_volta"]))
            # consumo ligado ou desligado na sala, pelo tanque (0.17.0)
            consumo = an.consumo_do_stint(
                [self.sessao.voltas[p] for p in it.get("posicoes", [])
                 if 0 <= p < len(self.sessao.voltas)])
            if consumo is not None:
                linha += (" · combustível %s L/volta" % ("%.2f" % consumo).replace(".", ",")
                          if consumo > 0 else
                          " · consumo DESLIGADO (o tanque não baixou)")
            ttk.Label(quadro, text=linha, foreground=MUTED).grid(
                row=0, column=0, columnspan=3, sticky="w", padx=8, pady=(4, 0))

            palpite = "palpite: %s (%s, %.0f%% de confiança)" % (
                it["palpite"], it["base"], it["confianca"] * 100)
            if it.get("relativo"):
                palpite += " · " + it["relativo"]
            ttk.Label(quadro, text=palpite, wraplength=820,
                      justify="left").grid(row=1, column=0, columnspan=3,
                                           sticky="w", padx=8)

            ttk.Label(quadro, text="Pneu deste stint:").grid(
                row=2, column=0, sticky="w", padx=8, pady=(4, 8))
            var = tk.StringVar(value=it["rotulado"])
            ttk.Combobox(quadro, textvariable=var, values=[""] + PNEUS,
                         width=20, state="readonly").grid(row=2, column=1,
                                                          sticky="w", pady=(4, 8))
            if it["rotulado"]:
                ttk.Label(quadro, text="já rotulado", foreground=GREEN).grid(
                    row=2, column=2, sticky="w", padx=8)
            ttk.Label(quadro, text="Mapa de combustível:").grid(
                row=3, column=0, sticky="w", padx=8, pady=(0, 8))
            var_mapa = tk.StringVar(value=str(it["mapa"]) if it.get("mapa") else "")
            ttk.Combobox(quadro, textvariable=var_mapa, width=4,
                         values=MAPAS_COMBUSTIVEL, state="readonly").grid(
                row=3, column=1, sticky="w", pady=(0, 8))
            vars_.append((it, var, var_mapa))

        def mapa_da_sessao(_e=None):
            for _it, _var, var_mapa in vars_:
                var_mapa.set(var_sessao.get())

        cb_sessao.bind("<<ComboboxSelected>>", mapa_da_sessao)

        rodape = ttk.Frame(jan)
        rodape.pack(fill="x", padx=14, pady=(8, 12))
        aviso = ttk.Label(rodape, foreground=MUTED, wraplength=560,
                          justify="left", text="")
        aviso.pack(side="left")

        def aplicar():
            n_rot = 0
            for it, var, var_mapa in vars_:
                composto = var.get().strip()
                mapa_st = int(var_mapa.get()) if var_mapa.get().strip() else None
                # por posição, não por intervalo de número: o `lap_count`
                # reinicia e o mesmo número aparece em stints diferentes
                for pos in it.get("posicoes", []):
                    if 0 <= pos < len(self.sessao.voltas):
                        self.sessao.voltas[pos].pneu = composto
                        self.sessao.voltas[pos].mapa = mapa_st
                if composto:
                    n_rot += 1
            self._salvar_inclusao()
            aprendidos = an.aprender_aderencia(self.sessao)
            aviso.configure(
                text="%d stint(s) rotulado(s); %d referência(s) de aderência "
                     "guardada(s)." % (n_rot, aprendidos))
            self._atualizar_lista_voltas()
            self._atualizar_paineis()

        ttk.Button(rodape, text="Fechar", command=jan.destroy).pack(side="right")
        ttk.Button(rodape, text="Aplicar", command=aplicar).pack(side="right",
                                                                 padx=(0, 8))

    def _anotar_volta(self):
        sel = self.tree_voltas.selection()
        if not sel or not self.sessao:
            return
        v = self._volta_do_item(sel[0])
        if v is None:
            return
        janela = tk.Toplevel(self)
        janela.title("Anotação da %s"
                     % an.nome_volta(v, an.ordens_se_repetem(self.sessao.voltas)))
        janela.configure(bg=BG)
        janela.geometry("520x150")
        ttk.Label(janela, text="O que aconteceu nesta volta?").pack(
            anchor="w", padx=12, pady=(12, 4))
        var = tk.StringVar(value=v.nota)
        ent = ttk.Entry(janela, textvariable=var, width=70)
        ent.pack(fill="x", padx=12)
        ent.focus_set()

        def salvar():
            v.nota = var.get().strip()
            self._salvar_inclusao()
            self._atualizar_lista_voltas()
            janela.destroy()

        ttk.Button(janela, text="Salvar", command=salvar).pack(pady=12)
        ent.bind("<Return>", lambda _e: salvar())

    def _marcar_boxes(self, sessao, mapeando: bool = False):
        """Marca automaticamente as voltas com sinal de parada nos boxes.

        Em "Mapear limites" a volta é devagar de propósito: o trecho lento
        sozinho não é box. Marcada, ela virava "restrita" no mapa e a sessão
        de mapeamento inteira ficava de fora. Reabastecer ou trocar pneu
        continua sendo box (o pit lane não pode entrar no mapa).
        """
        try:
            for b in an.detectar_boxes(sessao):
                if mapeando and b.get("so_lento"):
                    continue
                v = b["lap"]
                if "box" not in v.flags:
                    v.flags.append("box")
                    v.nota = (v.nota + " " if v.nota else "") + \
                             "detectado: " + ", ".join(b["sinais"])
                    v.incluida = False
        except Exception:
            _reg.exception("falha ao marcar voltas de box")

    def _marcar_todas(self, valor: bool):
        """Inclui ou exclui todas as voltas inteiras.

        "Incluir todas" volta ao conjunto padrão: as voltas limpas dentro e as
        com marcação de problema (box, largada, gravação incompleta...) fora.
        Antes incluía tudo, e na corrida de 26/10/2026 a volta 1 (tempo com a
        largada), a de entrada no box e a da parada estavam na média. Para
        incluir uma delas mesmo assim, duplo clique nela.
        """
        if not self.sessao:
            return
        mantidas = 0
        for v in self.sessao.voltas:
            if v.parcial:
                continue
            if valor and any(f in ses.FLAGS_TIRAM for f in v.flags):
                # volta o padrão: fora, mesmo que tenha sido reincluída antes
                v.incluida = False
                mantidas += 1
                continue
            v.incluida = valor
        if mantidas:
            self.lbl_sessao.configure(
                text="%d volta(s) com marcação de problema continuam fora — "
                     "duplo clique numa delas para incluir." % mantidas)
        self._salvar_inclusao()
        self._atualizar_lista_voltas()
        self._atualizar_paineis()

    def _salvar_inclusao(self):
        if self.sessao and self.sessao.caminho and os.path.exists(self.sessao.caminho):
            ses.atualizar_voltas(self.sessao.caminho, self.sessao.voltas)

    def _gerar_relatorio(self):
        if not self.sessao:
            messagebox.showinfo("Sem sessão",
                                "Encerre uma sessão ou abra uma sessão salva.")
            return
        self.lbl_sessao.configure(text="Gerando o relatório em HTML...")
        sessao = self.sessao

        def trabalho():
            try:
                caminho = rep.gerar(sessao)
            except Exception as exc:
                _reg.exception("falha ao gerar o relatorio HTML")
                self.after(0, lambda: self.lbl_sessao.configure(
                    text="Falha ao gerar o relatório: %s" % exc))
                return
            self.after(0, lambda: self._relatorio_pronto(caminho))

        threading.Thread(target=trabalho, daemon=True).start()

    def _relatorio_pronto(self, caminho: str):
        self.lbl_sessao.configure(text="Relatório gerado: %s" % caminho)
        webbrowser.open("file://" + os.path.abspath(caminho))

    def _abrir_sessao_salva(self):
        sessoes = ses.listar_sessoes()
        if not sessoes:
            messagebox.showinfo("Nenhuma sessão", "Não há sessões gravadas ainda.")
            return
        janela = tk.Toplevel(self)
        janela.title("Abrir sessão salva")
        janela.configure(bg=BG)
        janela.geometry("620x340")
        lista = tk.Listbox(janela, bg=PANEL, fg=FG, selectbackground=tema.ACENTO_FUNDO,
                           selectforeground=FG, activestyle="none",
                           borderwidth=0, highlightthickness=0,
                           font=tema.fn(10))
        lista.pack(fill="both", expand=True, padx=10, pady=10)
        for s in sessoes:
            lista.insert("end", "%s · %s · %s · %d voltas"
                         % (s["criada_em"][:16].replace("T", " "),
                            s["pista"] or "sem pista", s["car_name"] or "?",
                            s["voltas"]))

        def abrir():
            sel = lista.curselection()
            if not sel:
                return
            self.sessao = ses.carregar(sessoes[sel[0]]["caminho"])
            self._aprender_pista(self.sessao)
            self.var_pista.set(self.sessao.pista)
            self.var_notas.set(self.sessao.notas)
            self.lbl_sessao.configure(
                text="Sessão carregada: %s · %d voltas"
                     % (os.path.basename(self.sessao.caminho),
                        len(self.sessao.voltas)))
            self._atualizar_lista_voltas()
            self._atualizar_paineis()
            janela.destroy()

        ttk.Button(janela, text="Abrir", command=abrir).pack(pady=(0, 12))
        lista.bind("<Double-1>", lambda _e: abrir())

    def _build_all_fields(self, root):
        top = ttk.Frame(root)
        top.pack(fill="x", pady=(0, 6))
        self.lbl_fields_info = ttk.Label(top, text="Aguardando pacotes...",
                                         foreground=MUTED)
        self.lbl_fields_info.pack(side="left")
        ttk.Button(top, text="Exportar pacote atual (JSON)",
                   command=self._export_json).pack(side="right")

        cols = ("valor", "unidade", "offset", "obs")
        self.tree = ttk.Treeview(root, columns=cols, show="tree headings")
        self.tree.heading("#0", text="Campo")
        self.tree.column("#0", width=300, anchor="w")
        for col, text, width, anchor in (("valor", "Valor", 260, "w"),
                                         ("unidade", "Unidade", 90, "w"),
                                         ("offset", "Offset", 80, "w"),
                                         ("obs", "Observação", 320, "w")):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor=anchor)
        vs = ttk.Scrollbar(root, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree.tag_configure("group", background=PANEL2, foreground=tema.TEXTO2,
                                font=tema.f(9, "bold"))
        self.tree.tag_configure("derived", foreground=BLUE)

    def _build_raw(self, root):
        info = ttk.Frame(root)
        info.pack(fill="x", pady=(0, 6))
        self.lbl_raw_info = ttk.Label(info, text="", foreground=MUTED,
                                      font=tema.fn(9))
        self.lbl_raw_info.pack(side="left")
        self.txt_raw = tk.Text(root, bg=PANEL, fg=tema.TEXTO2, insertbackground=FG,
                               font=tema.fn(9), borderwidth=0, padx=12, pady=10,
                               highlightthickness=0, wrap="none",
                               selectbackground=tema.ACENTO_FUNDO)
        vs = ttk.Scrollbar(root, orient="vertical", command=self.txt_raw.yview)
        self.txt_raw.configure(yscrollcommand=vs.set)
        self.txt_raw.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")

    def _build_statusbar(self):
        ttk.Separator(self).pack(fill="x")
        bar = ttk.Frame(self, padding=(16, 6))
        bar.pack(fill="x")
        self.lbl_status = ttk.Label(bar, text="Pronto.", style="Status.TLabel")
        self.lbl_status.pack(side="left")
        self.lbl_backend = ttk.Label(
            bar, style="Status.TLabel",
            text="Salsa20: %s  |  UDP %d/%d  |  %d carros na base"
                 % (proto.SALSA20_BACKEND, proto.TELEMETRY_PORT, proto.HEARTBEAT_PORT,
                    cars.count()))
        self.lbl_backend.pack(side="right")
        # Um registro que só existe no disco não serve a quem não sabe que
        # ele existe: o botão é o que transforma o log em algo usável.
        if log.ativo():
            ttk.Button(bar, text="Log", width=5,
                       command=self._mostrar_log).pack(side="right", padx=(0, 10))

    def _mostrar_log(self):
        """Últimas linhas do registro, com o caminho do arquivo."""
        jan = tk.Toplevel(self)
        jan.title("Registro de execução — %s" % log.caminho())
        jan.geometry("980x560")
        jan.configure(bg=BG)

        # O rodapé vai primeiro: o Text abaixo leva expand=True e, empacotado
        # antes, tomaria a altura toda e empurraria os botões para fora.
        rod = ttk.Frame(jan, padding=(8, 6))
        rod.pack(side="bottom", fill="x")

        txt = tk.Text(jan, bg=PANEL, fg=tema.TEXTO2, insertbackground=FG,
                      font=tema.fn(9), wrap="none", relief="flat", borderwidth=0,
                      highlightthickness=0, padx=12, pady=10,
                      selectbackground=tema.ACENTO_FUNDO)
        rol = ttk.Scrollbar(jan, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=rol.set)
        rol.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True, padx=8, pady=8)

        def recarregar():
            txt.delete("1.0", "end")
            txt.insert("1.0", log.ler_recente(400))
            txt.see("end")

        recarregar()
        ttk.Button(rod, text="Abrir a pasta",
                   command=lambda: webbrowser.open(log.DIR_LOGS)).pack(side="left")
        ttk.Button(rod, text="Atualizar",
                   command=recarregar).pack(side="left", padx=6)

    # ----------------------------------------------------------- conexao
    def _toggle_connection(self):
        if self.client:
            self.client.stop()
            self.client = None
            self.btn_conn.configure(text="Conectar")
            self.lbl_state.configure(text="● parado", foreground=MUTED)
            return

        ip = self.var_ip.get().strip()
        if not ip:
            messagebox.showwarning("IP obrigatório",
                                   "Informe o IP do PlayStation na mesma rede.")
            return
        save_config({"ip": ip, "packet_type": self.var_type.get()})
        self.combustivel.zerar()
        self.client = GT7Client(ip, packet_type=self.var_type.get(),
                                on_packet=self._on_packet)
        self.client.start()
        self.btn_conn.configure(text="Desconectar")

    def _trocar_tipo(self, _evento=None) -> None:
        """Aplica o tipo escolhido na hora, sem precisar reconectar."""
        tipo = self.var_type.get()
        save_config({"packet_type": tipo})
        if self.client is None:
            return
        self.client.definir_tipo(tipo)
        if tipo == "auto":
            self._avisar("procurando o formato que o console responde...")
        else:
            self._avisar("pedindo pacote %s — se nada chegar em alguns "
                         "segundos, o console não envia esse formato agora."
                         % tipo)

    def _avisar(self, texto: str) -> None:
        rot = getattr(self, "lbl_status_tipo", None)
        if rot is not None:
            rot.configure(text=texto)

    def _on_packet(self, data: Dict[str, Any]) -> None:
        """Chamado na thread de rede: alimenta a sessão e o CSV."""
        rec = self.recorder
        if rec is not None:
            rec.alimentar(data)
        if self._csv_writer is None:
            return
        with self._csv_lock:
            if self._csv_writer is None:
                return
            self._csv_writer.writerow([
                data.get(k) if not isinstance(data.get(k), (bytes, bytearray))
                else data[k].hex() for k in self._csv_fields
            ])
            self._csv_rows += 1

    # ------------------------------------------------------------- gravacao
    def _toggle_record(self):
        if self.var_record.get():
            if not self.client or not self.client.latest:
                self.var_record.set(False)
                messagebox.showinfo("Sem dados",
                                    "Conecte e receba ao menos um pacote antes de gravar.")
                return
            data = self.client.latest
            os.makedirs(SESSION_DIR, exist_ok=True)
            path = os.path.join(
                SESSION_DIR,
                "sessao_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M%S"))
            fields = [f.name for f in proto.LAYOUTS[data["packet_type"]]]
            fields += [k for k in sorted(data) if k not in fields
                       and k not in ("flags_decoded",)]
            with self._csv_lock:
                self._csv_file = open(path, "w", newline="", encoding="utf-8")
                self._csv_writer = csv.writer(self._csv_file, delimiter=";")
                self._csv_writer.writerow(fields)
                self._csv_fields = fields
                self._csv_rows = 0
            self._csv_path = path
            self.lbl_status.configure(text="Gravando em %s" % path)
        else:
            with self._csv_lock:
                writer, fh = self._csv_writer, self._csv_file
                self._csv_writer = None
                self._csv_file = None
            if fh:
                fh.close()
                self.lbl_status.configure(
                    text="Gravação encerrada: %d linhas em %s"
                         % (self._csv_rows, getattr(self, "_csv_path", "?")))

    def _export_json(self):
        if not self.client or not self.client.latest:
            messagebox.showinfo("Sem dados", "Nenhum pacote recebido ainda.")
            return
        data = dict(self.client.latest)
        for k, v in list(data.items()):
            if isinstance(v, (bytes, bytearray)):
                data[k] = v.hex()
        os.makedirs(SESSION_DIR, exist_ok=True)
        path = os.path.join(SESSION_DIR,
                            "pacote_%s.json" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        self.lbl_status.configure(text="Pacote exportado para %s" % path)

    # ------------------------------------------------------------ atualizacao
    def _tick(self):
        try:
            self._update()
        except Exception as exc:  # nunca deixa a UI morrer
            self.lbl_status.configure(text="Erro na UI: %s: %s"
                                           % (type(exc).__name__, exc))
            # Limitado: o tick roda 20x por segundo e um erro em _update
            # costuma repetir em todos eles.
            log.limitar(_reg, "monitor.tick", logging.ERROR,
                        "erro no ciclo da interface: %s: %s\n%s",
                        type(exc).__name__, exc, traceback.format_exc())
        self.after(int(1000 / UI_HZ), self._tick)

    def _update(self):
        if not self.client:
            return
        snap = self.client.snapshot()

        state = snap["state"]
        colors = {"conectado": GREEN, "aguardando": YELLOW, "sem dados": YELLOW,
                  "erro": RED, "parado": MUTED}
        extra = ""
        if snap["detected_type"]:
            extra = "  pacote %s (%d B)" % (snap["detected_type"],
                                            proto.TYPE_TO_SIZE[snap["detected_type"]])
        self.lbl_state.configure(text="● %s%s" % (state, extra),
                                 foreground=colors.get(state, MUTED))
        self.lbl_status.configure(
            text="recebidos %d | decodificados %d | perdidos %d | erros %d | "
                 "heartbeats %d ('%s') | %.1f Hz%s"
                 % (snap["packets_received"], snap["packets_decoded"],
                    snap["packets_lost"], snap["decode_errors"],
                    snap["heartbeats_sent"], snap["heartbeat_char"], snap["rate"],
                    ("  |  " + snap["last_error"]) if snap["last_error"] else ""))

        if self.recorder and not self.recorder.ativo and self.recorder.concluido:
            self._toggle_sessao()          # parou sozinho: fecha e salva
        elif self.recorder and self.recorder.ativo:
            r = self.recorder.resumo()
            if r["espera"]:
                self.lbl_sessao.configure(
                    text="GRAVANDO · aguardando: %s · %d voltas fechadas"
                         % (r["espera"], r["voltas"]), foreground=YELLOW)
            else:
                self.lbl_sessao.configure(
                    text="GRAVANDO%s · volta %s · %d voltas fechadas · %.0f m "
                         "nesta volta"
                         % (" REPLAY" if r["replay"] else "",
                            r["volta_atual"] if r["volta_atual"] is not None
                            else "-", r["voltas"], r["dist_atual"]),
                    foreground=GREEN)

        data = snap["data"]
        if data:
            # em qualquer aba e com a tela congelada: a volta não espera
            self.combustivel.alimentar(data)
        if not data or self.var_freeze.get():
            return

        # Só a aba que está na tela. O Painel custava 22 ms por atualização,
        # 20 vezes por segundo, mesmo escondido atrás de outra aba.
        aba = self._aba_visivel()
        if aba == "Painel":
            self._update_dashboard(data)
        elif aba == "Todos os campos":
            # A tabela inteira se redesenha a cada mudança (~30 ms aqui): 20
            # vezes por segundo ocupava 64% do tempo da interface e deixava a
            # troca de aba arrastada. 5 por segundo ainda se lê ao vivo.
            now = time.monotonic()
            if now - self._last_tree_update >= 0.2:
                self._last_tree_update = now
                self._update_tree(data)
        elif aba == "Bruto / hex":
            now = time.monotonic()
            if now - self._last_raw_update > 0.5:
                self._last_raw_update = now
                self._update_raw(snap)

    def _aba_visivel(self) -> str:
        try:
            return self.nb.tab(self.nb.select(), "text")
        except tk.TclError:
            return ""

    @staticmethod
    def _txt(w: Texto, texto: str, cor: Optional[str] = None) -> None:
        """Valor do Painel: só é reescrito quando o texto (ou a cor) muda."""
        w.definir(texto, cor)

    def _update_dashboard(self, d: Dict[str, Any]):
        t = self._txt
        t(self.lbl_speed, "%.0f" % d["speed_kmh"])
        gear = d["current_gear"]
        t(self.lbl_gear, "N" if gear == 0 else ("R" if gear == 15 else str(gear)))
        self.rpm_bar.set(d["engine_rpm"], d["rpm_alert_min"], d["rpm_alert_max"])
        t(self.lbl_rpm_info,
          "alerta %d rpm · limitador %d rpm · marcha sugerida %s · "
          "vel. máx. calculada %d km/h"
          % (d["rpm_alert_min"], d["rpm_alert_max"],
             "-" if d["suggested_gear"] in (0, 15) else d["suggested_gear"],
             d["calc_max_speed"]))

        pedal(self.bar_thr, d["throttle_pct"])
        pedal(self.bar_brk, d["brake_pct"])
        pedal(self.bar_clu, d["clutch"] * 100)

        r = self.race_labels
        t(r["lap"], "%d / %s" % (d["lap_count"],
                                 d["total_laps"] if d["total_laps"] > 0 else "-"))
        t(r["cur"], d.get("current_lap_str", "n/d (pacote C)"))
        t(r["last"], d["last_lap_str"])
        t(r["best"], d["best_lap_str"])
        t(r["pos"], "%s / %s" % (d["race_start_position"], d["pre_race_num_cars"]))
        t(r["tod"], d["time_of_day_str"])

        e = self.eng_labels
        t(e["fuel"], "%.1f L de %.0f L (%.0f%%)" % (d["fuel_level"], d["fuel_capacity"],
                                                    d["fuel_pct"]))
        t(e["boost"], "%.1f kPa" % d["boost_kpa"])
        t(e["oilp"], "%.2f bar" % d["oil_pressure"])
        t(e["oilt"], "%.1f °C" % d["oil_temp"])
        t(e["watt"], "%.1f °C" % d["water_temp"])
        t(e["ride"], "%.1f mm" % d["ride_height_mm"])
        t(e["power"], d["powertrain"])
        t(e["car"], d["car_name"])
        t(e["cat"], "%s (id %d)" % (d.get("car_category_str", "-") or "-", d["car_code"]))

        for name, on in d["flags_decoded"].items():
            led = self.leds.get(name)
            if led:
                color = RED if name in ("rev_limiter_alert", "paused") else GREEN
                led.set(on, color)

        surfaces = d.get("surface_type_str", "")
        for i, w in enumerate(("fl", "fr", "rl", "rr")):
            cells = self.tyre_labels[w]
            temp = d["tyre_temp_" + w]
            t(cells[0], "%.1f" % temp,
              RED if temp > 100 else (YELLOW if temp > 90 else FG))
            t(cells[1], "%.1f" % d["tyre_speed_%s_kmh" % w])
            slip = d["slip_ratio_%s" % w]
            t(cells[2], "%.3f" % slip, YELLOW if abs(slip - 1) > 0.08 else FG)
            t(cells[3], "%.1f" % (d["susp_height_" + w] * 1000))
            t(cells[4], "%.3f" % d["tyre_radius_" + w])
            t(cells[5], surfaces[i] if i < len(surfaces) else "-")

        self._update_combustivel()

    def _prova_informada(self) -> Tuple[int, float]:
        """A prova guardada pela aba Estratégia para a pista do campo. Relida
        ao trocar de aba ou de pista, não a cada atualização."""
        pista = self.var_pista.get().strip()
        if self._prova_guardada is None or self._prova_guardada[0] != pista:
            self._prova_guardada = (pista,) + ao_vivo.prova_da_estrategia(
                ler_estrategia(pista))
        return self._prova_guardada[1:]

    def _update_combustivel(self) -> None:
        voltas, segundos = self._prova_informada()
        s = self.combustivel.situacao(voltas, segundos)
        t, c, un = self._txt, self.comb_labels, s["unidade"]
        t(c["consumo"], "-" if s["consumo"] is None
          else "%.2f %s" % (s["consumo"], un))
        t(c["autonomia"], "-" if s["autonomia"] is None
          else "%.1f voltas" % s["autonomia"])
        t(c["restantes"], "-" if s["restantes"] is None
          else "%.1f voltas" % s["restantes"])
        if s["saldo"] is None:
            t(c["saldo"], "-", FG)
        else:
            t(c["saldo"], "%s %.1f %s" % ("faltam" if s["saldo"] < 0 else "sobram",
                                          abs(s["saldo"]), un),
              {"falta": RED, "justo": YELLOW, "sobra": GREEN}[s["folga"]])
        if s["estado"] == "medindo":
            nota = ("medindo: feche uma volta inteira sem abastecer (a volta 1 "
                    "só conta em corrida)")
        elif s["estado"] == "desligado":
            nota = "o tanque não está baixando: consumo desligado"
        else:
            nota = ("média das últimas %d voltas limpas" % s["n_voltas"]
                    if s["n_voltas"] > 1 else "medido em 1 volta só")
            if s["prova"] == "jogo":
                nota += " · prova de %d voltas (do jogo)" % s["total"]
            elif s["prova"] == "voltas":
                nota += " · prova de %d voltas (da aba Estratégia)" % s["total"]
            elif s["prova"] == "tempo":
                nota += " · prova de %g min (da aba Estratégia)" % (segundos / 60.0)
                if s["restantes"] is None:
                    nota += ", mas não vi a volta 1 abrir"
            else:
                nota += " · sem prova: calcule uma na aba Estratégia"
        t(self.lbl_comb_nota, nota)

    def _update_tree(self, d: Dict[str, Any]):
        ptype = d["packet_type"]
        if ptype != self._tree_type:
            self._rebuild_tree(ptype)
        offsets = proto.FIELD_OFFSETS[ptype]
        for name, iid in self._rows.items():
            if name in offsets:
                field = proto.FIELD_BY_NAME[name]
                txt = format_value(field, d[name])
            else:  # campo derivado
                val = d.get(name)
                txt = ("%.4f" % val) if isinstance(val, float) else str(val)
            if self._row_cache.get(name) != txt:
                self._row_cache[name] = txt
                self.tree.set(iid, "valor", txt)

    def _rebuild_tree(self, ptype: str):
        self.tree.delete(*self.tree.get_children())
        self._rows.clear()
        self._row_cache.clear()
        self._tree_type = ptype
        offsets = proto.FIELD_OFFSETS[ptype]
        fields = proto.LAYOUTS[ptype]

        by_group: Dict[str, list] = {}
        for f in fields:
            by_group.setdefault(f.group, []).append(f)

        for group in proto.GROUP_ORDER:
            if group not in by_group:
                continue
            gid = self.tree.insert("", "end", text=group, open=True, tags=("group",))
            for f in by_group[group]:
                iid = self.tree.insert(gid, "end", text="  " + f.label,
                                       values=("", f.unit,
                                               "0x%03X" % offsets[f.name], f.note))
                self._rows[f.name] = iid

        derived = [
            ("speed_kmh", "Velocidade (calc.)", "km/h"),
            ("current_gear", "Marcha atual (calc.)", ""),
            ("suggested_gear", "Marcha sugerida (calc.)", ""),
            ("throttle_pct", "Acelerador (calc.)", "%"),
            ("brake_pct", "Freio (calc.)", "%"),
            ("boost_kpa", "Turbo (calc.)", "kPa"),
            ("ride_height_mm", "Altura (calc.)", "mm"),
            ("fuel_pct", "Combustível (calc.)", "%"),
            ("powertrain", "Tipo de propulsão (calc.)", ""),
            ("car_name", "Nome do carro (base local)", ""),
            ("car_maker", "Fabricante (base local)", ""),
            ("best_lap_str", "Melhor volta (calc.)", ""),
            ("last_lap_str", "Última volta (calc.)", ""),
            ("time_of_day_str", "Hora na pista (calc.)", ""),
        ]
        for w in ("fl", "fr", "rl", "rr"):
            derived.append(("tyre_speed_%s_kmh" % w,
                            "Vel. superfície pneu %s (calc.)" % w.upper(), "km/h"))
            derived.append(("slip_ratio_%s" % w,
                            "Slip ratio %s (calc.)" % w.upper(), ""))
        gid = self.tree.insert("", "end", text="Valores calculados", open=True,
                               tags=("group",))
        for name, label, unit in derived:
            iid = self.tree.insert(gid, "end", text="  " + label,
                                   values=("", unit, "-", "derivado"),
                                   tags=("derived",))
            self._rows[name] = iid

        self.lbl_fields_info.configure(
            text="Pacote %s: %d campos do protocolo + %d valores calculados"
                 % (ptype, len(fields), len(derived)))

    def _update_raw(self, snap: Dict[str, Any]):
        raw, plain = snap["raw"], snap["plain"]
        if not raw or not plain:
            return
        self.lbl_raw_info.configure(
            text="tipo %s | %d bytes | id %d | magic 0x%08X"
                 % (snap["detected_type"], len(raw), snap["data"]["packet_id"],
                    snap["data"]["magic"] & 0xFFFFFFFF))
        view = self.txt_raw.yview()
        self.txt_raw.delete("1.0", "end")
        self.txt_raw.insert("end", "PACOTE CIFRADO (como chega do console)\n")
        self.txt_raw.insert("end", hexdump(raw) + "\n\n")
        self.txt_raw.insert("end", "PACOTE DECIFRADO (Salsa20)\n")
        self.txt_raw.insert("end", hexdump(plain))
        self.txt_raw.yview_moveto(view[0])

    def _on_close(self):
        _reg.info("encerrando o programa")
        if self.client:
            self.client.stop()
        if self._csv_file:
            self._csv_file.close()
        self.destroy()


def hexdump(data: bytes, width: int = 16) -> str:
    lines = []
    for off in range(0, len(data), width):
        chunk = data[off:off + width]
        hexpart = " ".join("%02X" % b for b in chunk).ljust(width * 3 - 1)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append("%04X  %s  |%s|" % (off, hexpart, text))
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Monitor de telemetria do GT7")
    ap.add_argument("--ip", default="", help="IP do PlayStation")
    ap.add_argument("--type", default="", choices=["", "auto", "A", "B", "~", "C"],
                    help="tipo de pacote (padrao: auto)")
    ap.add_argument("--connect", action="store_true",
                    help="conecta automaticamente ao abrir")
    ap.add_argument("--verboso", action="store_true",
                    help="alem do arquivo, mostra o registro no terminal")
    args = ap.parse_args()

    caminho_log = log.configurar("monitor", console=args.verboso)
    if caminho_log:
        _reg.info("registro em %s", caminho_log)

    app = App(ip=args.ip, ptype=args.type or "auto")
    if args.connect and app.var_ip.get().strip():
        app.after(300, app._toggle_connection)
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
