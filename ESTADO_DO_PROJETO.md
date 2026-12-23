# Estado do projeto — Telemetria GT7

**Versão atual: 0.18.0 (23/12/2026)** · ramo `main` · GitHub
`murocss/gt7-total-telemetry`, privado. O último commit e as etiquetas:
`git log -1` e `git tag -n1`.

Este arquivo é o retrato completo do programa: o que ele faz, como faz, por
onde passou, o que ainda está errado e como se testa. Foi escrito para que
uma sessão nova (pessoa ou IA) saiba exatamente com o que está lidando sem
reler a conversa inteira.

**Ordem de leitura numa sessão nova:**

1. este arquivo, inteiro;
2. `CLAUDE.md`, com as regras curtas que valem sempre;
3. antes de mexer num módulo, a seção dele no `CHANGELOG.md`, que guarda o
   porquê de cada decisão e os números medidos;
4. o `README.md`, que é o manual de uso para o piloto.

O `devlog.md` é o diário pessoal do usuário: **não editar sem pedido**. Ele
começa com "pra quem chegou agora" (o básico, um glossário, as regras e a
linha do tempo) e conta a história em ordem, em linguagem simples — bom para
quem nunca viu o projeto. Desde 09/11/2026 ele **não está no git do projeto
nem no GitHub**: tem histórico próprio, só local, em `.git-devlog/` (ver
`CLAUDE.md`).

> **Manter atualizado.** A cada versão nova, atualize o cabeçalho, a seção
> 14 (histórico), a 15 (testes) e a 16 (defeitos).

---

## Índice

1. [Resumo em uma página](#1-resumo-em-uma-página)
2. [Regras do usuário (valem sempre)](#2-regras-do-usuário-valem-sempre)
3. [Ambiente, como rodar e como testar](#3-ambiente-como-rodar-e-como-testar)
4. [Arquitetura e fluxo de dados](#4-arquitetura-e-fluxo-de-dados)
5. [Protocolo do GT7](#5-protocolo-do-gt7)
6. [Sessões: gravação, banco, voltas e marcações](#6-sessões-gravação-banco-voltas-e-marcações)
7. [A interface, aba por aba](#7-a-interface-aba-por-aba)
8. [Análises da telemetria](#8-análises-da-telemetria)
9. [Pista: reconhecimento, limites e mapa acumulado](#9-pista-reconhecimento-limites-e-mapa-acumulado)
10. [Estratégia de corrida, em detalhe](#10-estratégia-de-corrida-em-detalhe)
11. [Outros programas: relatório HTML, console, simulador, desconhecidos](#11-outros-programas)
12. [Tema e desempenho da interface](#12-tema-e-desempenho-da-interface)
13. [Dados e arquivos](#13-dados-e-arquivos)
14. [Histórico, versão por versão](#14-histórico-versão-por-versão)
15. [Testes automatizados](#15-testes-automatizados)
16. [Defeitos conhecidos e limitações](#16-defeitos-conhecidos-e-limitações)
17. [Pendências e próximos passos](#17-pendências-e-próximos-passos)
18. [Como a sessão anterior verificava as mudanças](#18-como-a-sessão-anterior-verificava-as-mudanças)

---

## 1. Resumo em uma página

O programa captura a telemetria que o **Gran Turismo 7** (PS5) transmite por
UDP a 60 Hz e grava cada bloco de pilotagem como uma **sessão** num arquivo
SQLite. Depois analisa essas sessões:

- **monitor ao vivo** em tkinter;
- **relatório** dentro do programa e em HTML;
- **comparação** de duas voltas;
- **mapa da pista** acumulado de todas as sessões;
- **stints e pneus**;
- **estratégia de corrida** por Monte Carlo, com prova por voltas ou por
  tempo, em que a própria conta decide quantas paradas fazer.

É Python puro com tkinter. A única dependência real é o `pycryptodome`, e ela
é opcional: só acelera o Salsa20. O `anthropic` só serve à IA da aba
Comparar, que está **parada**. Os gráficos são desenhados à mão, no Canvas do
Tk e em SVG no HTML, sem matplotlib.

**Números do código (v0.15.0):** cerca de 24.300 linhas.

| Parte | Linhas |
|---|---|
| `gt7/`, 19 módulos | ~15.240 |
| programas da raiz | ~3.940 |
| `tests/`, 28 arquivos | ~8.280 |

São **470 testes automatizados**, todos passando em Python 3.14 (Tk 9.0); até
a 0.17.0 também em 3.13 (Tk 8.6), que não está no computador novo. Um
processo por arquivo, 4 de cada vez: ~30 s (8 deles usam cópias das sessões
reais e são pulados sem elas).

**Quem usa:** um piloto de GT7, o usuário, que treina e corre provas online
(Road Atlanta, Autopolis, Suzuka, Spa 24h, Yas Marina...). Ele abre o
programa pelo atalho "Telemetria GT7" da Área de Trabalho, que aponta para o
`gt7_monitor.pyw`, sem a janela do console.

---

## 2. Regras do usuário (valem sempre)

Vêm do usuário, do `CLAUDE.md` e da memória persistente.

**Git**

- **Commit e push só quando o usuário pedir.** "Faz o commit local" é só
  local. Para o GitHub, só quando ele disser "atualizar no github", "commit no
  github" ou algo parecido.
- O repositório no GitHub é **privado**: nunca torná-lo público.
- Commits e etiquetas **em português**. A mensagem termina com
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Versão:** cada entrega sobe a versão em `gt7/__init__.py`.
  - Correção: PATCH (0.7.1 → 0.7.2).
  - Recurso novo: MINOR (0.7.x → 0.8.0).
  - Cada versão leva uma entrada `## X.Y.Z — dd/mm/aaaa — título` no topo do
    `CHANGELOG.md` e uma etiqueta anotada `vX.Y.Z`, com a mensagem "Versão
    X.Y.Z — título" e um resumo curto.
  - Commit só de dados aprendidos não sobe a versão.

**Dados**

- **`sessoes/` são dados reais.** Para testar, trabalhe sobre uma **cópia**
  numa pasta temporária: `session.carregar` e a gravação de rótulos podem
  migrar o banco com `ALTER TABLE`.
- **Nunca quebrar `.db` antigos.** Coluna nova entra por migração `ALTER
  TABLE`.
- Falha ao gravar dado do usuário **não pode sumir** num `except: pass`: vai
  para o log.
- Não apagar dado do usuário permanentemente. Se for preciso, use a Lixeira.

**Código**

- **Tudo em português:** nomes, comentários, mensagens e níveis de log
  (`INFO / AVISO / ERRO / GRAVE`).
- **Nenhuma dependência nova sem perguntar.**
- **IA (`gt7/ai.py`, aba Comparar) está parada:** não mexer nem migrar os
  modelos sem pedido.
- **`devlog.md`:** não editar sem pedido. Fora do git do projeto e do
  GitHub; o commit dele, quando pedido, vai só para o histórico local em
  `.git-devlog/`, que não tem remoto.

**Estratégia**

- **Não voltar a pedir máximo de paradas.** O piloto informa só o mínimo
  obrigatório e os pneus obrigatórios; quantas paradas fazer, quem decide é
  a conta.

---

## 3. Ambiente, como rodar e como testar

**Máquina:** Windows 11. Python 3.14.7 com Tk 9.0 é o padrão; o 3.13 com Tk
8.6 também está instalado (`py -3.13`). O mínimo declarado é Python 3.10.

`requirements.txt`:

- `pycryptodome>=3.20`, opcional;
- `anthropic>=1,<2`, opcional, só para a IA.

**Testes:**

```bash
python -m unittest discover -s tests -v
```

```bash
py -3.13 -m unittest discover -s tests
```

**Simulador no lugar do console:**

```bash
python gt7_simulator.py --pista "Suzuka"
```

```bash
python gt7_monitor.py --ip 127.0.0.1 --connect
```

**Sem interface:**

```bash
python gt7_console.py 127.0.0.1 --dump
```

**Relatório HTML de uma sessão:**

```bash
python gt7_relatorio.py <sessao.db> --saida x.html
```

**Inventário da interface.** Se um recurso da interface mudar **de
propósito**, regrave a referência depois de conferir o que mudou:

```bash
python tests/ui_inventario.py --gravar
```

**Armadilhas do ambiente** (custaram tempo de verdade):

- **`pkill` não existe** no Git Bash: sai com código 127 em silêncio. Encerre
  o simulador pelo PID (`Start-Process -PassThru` ou `$!`) e confira que ele
  morreu. Cuidado: `taskkill //IM python.exe` fecha também o monitor do
  usuário, se estiver aberto.
- **PowerShell 5.1:**
  - `Set-Content` grava em ANSI;
  - `Out-File -Encoding utf8` põe BOM, inclusive na mensagem de commit;
  - é melhor escrever arquivos pelo Python ou pelo Bash.
- **Heredoc no Bash com `\n` e aspas** quebra os literais. Para editar código
  em lote, escreva um script Python com a ferramenta Write e rode-o (padrão
  `trocar(caminho, [(velho, novo)])`, com `assert` de ocorrência única).
- **Terminal aberto antes de instalar algo** não vê o PATH novo.
- **Socket UDP no Windows** morre com WinError 10054 se o
  `SIO_UDP_CONNRESET` não for desligado. Isso já é tratado em `client.py`.
- **Investigar:** `GT7_LOG=DEBUG`; o log fica em `logs/monitor.log`.

---

## 4. Arquitetura e fluxo de dados

```
PS5 ──UDP 33740 (Salsa20)──► client.GT7Client (thread)
        ▲ heartbeat 33739        │ protocol.decode → dicionário com ~100 campos
        └────────────────────────┤
                                 ├─► App (gt7_monitor) — Painel / Todos os campos / Bruto (só a aba visível)
                                 └─► session.SessionRecorder — corta em voltas, 38 canais por amostra
                                          │ ao encerrar
                                          ▼
                                 sessoes/<pista>_<data>.db  (SQLite: sessao, volta, amostra)
                                          │ session.carregar (migra colunas, recalcula off_track…)
                                          ▼
     analysis (estatísticas, setores, curvas, térmica, boxes, stints, G-G, balanço, motor, micro-setores)
     tracks (pista pela posição/catálogo) · limites (bordas pelos pneus) · mapa (mapa acumulado)
     estrategia (modelo de pneu, busca de estratégias, Monte Carlo)
                                          │
                                          ▼
     ui_report (painéis Relatório/Voltas/Comparar/Estratégia) + tkcharts (gráficos em Canvas)
     report (HTML com SVG) · ai (comentário da IA — parado)
```

### Módulos de `gt7/`

| Módulo | Linhas | Para que serve | Principais nomes |
|---|---|---|---|
| `__init__.py` | 3 | `__version__ = "0.18.0"` | |
| `protocol.py` | 408 | layout binário declarativo dos pacotes A/B/~/C, decifragem, parsing, campos derivados | `Field`, `decrypt`, `encrypt`, `parse`, `decode`, `add_derived`, `decode_flags`, `DecodeError` |
| `salsa20.py` | 94 | Salsa20 em Python puro, usado quando falta o `pycryptodome` (validado byte a byte contra ele) | |
| `ao_vivo.py` | 188 | contas durante a pilotagem, sem tkinter: combustível ao vivo (0.18.0) | `CombustivelAoVivo` (`alimentar`, `situacao`), `prova_da_estrategia` |
| `client.py` | 378 | thread UDP: heartbeat, recepção, decodificação, estatísticas, rodízio C → ~ → B → A no modo `auto` | `GT7Client` |
| `log.py` | 309 | log em arquivo, rotação de 1 MB × 6, `limitar()` (no máximo 1 linha a cada 30 s no caminho quente, 0,5 µs), ganchos de exceção (sys, threading, Tk) | `configurar`, `obter`, `limitar`, `zerar_limites`, `instalar_hook_tk`, `excecao`, `ler_recente` |
| `cars.py` | 99 | `car_code` → nome do carro (`dados/cars.csv`, `maker.csv`) | `get`, `name`, `reload` |
| `session.py` | 977 | sessões, voltas, marcações, SQLite, importar/exportar `.gt7db`, CSV, gravador ao vivo/replay | `CHANNELS`, `FLAGS_VOLTA`, `FLAGS_TIRAM`, `FLAGS_FORA_DO_MODELO`, `Lap`, `Session`, `SessionRecorder`, `salvar`, `carregar`, `marcar_parciais`, `marcar_largadas`, `marcar_incompletas`, `atualizar_voltas`, `atualizar_metadados`, `exportar`, `exportar_csv`, `importar`, `rodas_fora` |
| `analysis.py` | 1445 | estatísticas, reamostragem, setores, curvas, térmica, boxes, compostos, stints, G-G, balanço, motor, micro-setores | `estatisticas_volta`, `reamostrar`, `setores`, `detectar_curvas`, `tracado`, `termica_por_ponto`, `resumo_sessao`, `metricas_volta`, `detectar_boxes`, `medir_paradas`, `segmentar_stints`, `ordens_se_repetem`, `nome_volta`, `identificar_composto`, `aprender_aderencia`, `estimar_composto`, `diagrama_gg`, `balanco_direcao`, `uso_motor`, `fronteiras_microsetores`, `comparar_microsetores` |
| `tracks.py` | 967 | reconhecer a pista pela posição (85 traçados do gt-telemetry e as pistas que o piloto adicionou) ou pelo catálogo (`course.csv`); pistas novas em `dados/pistas_usuario.json`; corredor estimado | `identificar_por_posicao`, `identificar`, `catalogo`, `nomes`, `referencias`, `tracado_de`, `no_tracado`, `adicionar_pista`, `remover_pista`, `celulas_da_volta`, `parecidas`, `medir_voltas`, `contar_curvas`, `normalizar_nome`, `corredor` |
| `limites.py` | 502 | bordas da pista medidas pela troca de piso sob cada pneu; importa os levantamentos da comunidade (CC0) | `eventos`, `bordas_medidas`, `aplicar`, `importar_comunidade`, `resumo` |
| `mapa.py` | 1111 | mapa acumulado por pista em `dados/mapas/`: resumo por sessão, montagem com filtros, corredor final | `VERSAO = 1`, `MONTAGEM = 2`, `Linha`, `projetar`, `classificar`, `resumir_sessao`, `montar`, `contribuir`, `remontar`, `remover_sessao`, `varrer`, `corredor`, `resumo_texto` |
| `estrategia.py` | 1824 | modelo de pneu, regulamento, busca de estratégias, tempo, Monte Carlo, prova por tempo, diagnóstico do treino | ver a seção 10 |
| `trackgen.py` | 403 | traçados do simulador: de sessão gravada, do catálogo (perfil de curvatura) ou sintético | `de_sessao`, `do_catalogo`, `sintetico`, `resolver` |
| `ai.py` | 398 | comentário da IA sobre uma comparação (assinatura: `claude -p` por arquivos; API: SDK). **PARADO** | `backends`, `analisar`, `montar_contexto` |
| `tema.py` | 634 | paleta, fontes, tema ttk "gt7" (derivado do "clam") com imagens PNG geradas em código, opacas | `aplicar`, `retangulo_png`, `caixa_png`, `ponto`, `cantos`, `fonte`, `f/ft/fn/fd` |
| `tkcharts.py` | 1316 | gráficos em Canvas: linhas com zoom, mapa da pista, barras, faixa de números, G-G, histograma, sincronia de eixo | `interpolar`, `decimar`, `linha_em_pedacos`, `Sincronia`, `GraficoLinhas`, `MapaPista`, `GraficoBarras`, `Tiles`, `DiagramaGG`, `Histograma`, `num` |
| `ui_report.py` | 2439 | painéis dentro do programa | `Rolavel`, `PainelSessao` (aba Relatório), `PainelVoltas`, `PainelComparar`, `PainelEstrategia`, `barra_zoom`, `cores_pedais` |
| `report.py` | 693 | relatório HTML de arquivo único, com SVG inline | `gerar` |

### Programas da raiz

| Arquivo | Linhas | Para que serve |
|---|---|---|
| `gt7_monitor.py` | 2482 | interface gráfica: `App` com 8 abas; `Bar`, `RpmBar`, `Texto`, `Cartao`, `Led`; `load_config`/`save_config`, que mescla com o arquivo; `ler_estrategia`/`gravar_estrategia`, que guardam por pista |
| `gt7_monitor.pyw` | 48 | o mesmo `main()`, aberto pelo `pythonw` sem console; erro antes da janela vai para uma caixa de mensagem e para `logs/abertura.log` |
| `gt7_relatorio.py` | 123 | relatório HTML pelo terminal (`--listar`, `--excluir`, `--abrir`, `--saida`) |
| `gt7_console.py` | 148 | captura no terminal: status, `--dump` e `--csv` |
| `gt7_desconhecidos.py` | 386 | investiga os campos não identificados do protocolo (coleta, CSV e correlação) |
| `gt7_simulator.py` | 664 | imita o PS5: circuito completo, 16+ parâmetros, piso por pneu, box, erros, replay não |
| `helper/atualizar_carros.py` | 50 | baixa de novo as bases de carros, fabricantes e circuitos (ddm999/gt7info) |
| `helper/atualizar_tracados.py` | 101 | regera `dados/tracados_gt_telemetry.json`; **é o único jeito de regerá-lo** |

---

## 5. Protocolo do GT7

| Item | Valor |
|---|---|
| Heartbeat (PC → console) | UDP **33739**; o byte enviado escolhe o formato |
| Telemetria (console → PC) | UDP **33740**, 60 Hz |
| Cifra | Salsa20. Chave: os 32 primeiros bytes de `Simulator Interface Packet GT7 ver 0.0`. Nonce: `iv1` = uint32 LE em 0x40 do pacote cifrado; `iv2 = iv1 XOR const` |
| Validação | magic `0x47375330` ("0S7G") depois de decifrar |
| Reenvio do heartbeat | a cada 100 pacotes ou 2 s; o console para depois de cerca de 16 s sem heartbeat |

**Formatos:**

| Byte | Tamanho | XOR do IV | O que acrescenta |
|---|---|---|---|
| `A` | 296 B | `0xDEADBEAF` | formato original |
| `B` | 316 B | `0xDEADBEEF` | volante, sway/heave/surge |
| `~` | 344 B | `0x55FABB4F` | pedais filtrados, torque por roda, energia |
| `C` | 368 B | `0xDEADBEEF` | **piso por pneu** (T asfalto, C zebra, **G grama**; outras letras também contam como fora), tempo da volta atual em ms, ângulo das rodas, entre-eixos |

**Fatos medidos que importam:**

- **Piso por pneu.** A ordem das letras é FL FR RL RR. Grama é **G**, não D:
  a documentação da comunidade dizia D, e isso escondeu todas as saídas de
  pista até a 0.3.0.
- **Replay** (medido em 28/10/2026): chega o pacote **C** completo, com o
  **bit 0 das flags desligado** ("carro na pista" falso). O gravador aceita.
  Tela parada ou menu: volta −1 e valores congelados.
- **Pista:** o protocolo não traz a pista nem o composto do pneu. O carro
  vem pelo `car_code`; a categoria vem do pacote C.
- **Tanque:** a capacidade vem em `fuel_capacity`.
- **Campos desconhecidos:**
  - 0xD4–0xF3 são sempre 0 (reservados);
  - 0x154 (`unknown_float_11`) varia, depende do movimento e não do motor,
    e continua **sem nome**. Os nomes que outros projetos dão a ele foram
    desmentidos por medição; o README tem os testes dirigidos.

---

## 6. Sessões: gravação, banco, voltas e marcações

**Sessão:** um bloco de pilotagem que o piloto abre e fecha. Cada sessão
vira `sessoes/<pista>_<aaaammdd_hhmmss>.db`.

**Captura** (seletor "Capturar:"):

- **Sessão completa:** o padrão.
- **Uma volta só:** encerra e salva sozinha quando a primeira volta inteira
  fecha. Serve para montar voltas de referência, inclusive de replay.
- **Mapear limites:** voltas devagar rente às bordas. Recebem a marcação
  "mapeamento" e ficam fora do relatório e da estratégia.

**Banco SQLite.** Três tabelas:

- `sessao`: `criada_em, pista, pneu, notas, car_code, car_name,
  packet_type, car_category, pista_auto, pista_confianca, encerrada_em,
  tanque_l`.
- `volta`: `id, numero, tempo_ms, incluida, parcial, flags, nota, pneu`.
  `flags`, `nota` e `pneu` entraram por `ALTER TABLE`.
- `amostra`: `volta_id` mais **38 canais** (`session.CHANNELS`):
  - tempo e posição: `t_ms, dist_m, packet_id, pos_x/y/z, speed_kmh, rpm,
    gear`;
  - pedais e volante: `throttle, brake, clutch, steer`;
  - dinâmica: `yaw, ang_vel_y, sway, heave, surge, boost_kpa`;
  - carro: `fuel, ride_height_mm, water_temp, oil_temp, oil_pressure`;
  - por pneu: `tyre_temp_*` (4), `slip_*` (4), `susp_*` (4);
  - piso: `surface` (4 letras) e `off_track` (1 quando 2 ou mais rodas estão
    fora).

`carregar` recalcula o `off_track` a partir do `surface`, para que sessões
antigas mostrem as saídas.

**Gravador** (`SessionRecorder`, na thread de rede):

- corta as voltas pelo `lap_count`;
- pedaço de menos de 60 amostras não vira volta;
- **uma sessão é toda ao vivo ou toda replay**: pedaços da outra fonte são
  descartados, e se já havia volta inteira, a gravação encerra;
- **replay**:
  - aceita pacote sem o bit 0 quando há carro andando;
  - o relógio da volta conta só os pacotes aceitos, então pausar não abre
    buraco;
  - replay que volta para uma volta anterior encerra e salva;
  - teletransporte de mais de 30 m dentro da volta corta em parciais;
  - as voltas saem marcadas "replay";
- a tela mostra "GRAVANDO", "GRAVANDO REPLAY" ou "aguardando: motivo".

**Voltas que o programa tira sozinho:**

- **Parcial** (`marcar_parciais`): menos de **97%** da distância típica. A
  mediana sai só das voltas com pelo menos 72% da maior. Pega a volta de
  saída do box (87% em Road Atlanta, com "tempo" impossível).
- **Largada** (flag `largada`): a volta 1 de corrida, cujo tempo conta desde
  a largada. O gravador marca quando `total_laps > 0`. Nas sessões antigas
  (`marcar_largadas`), marca a volta 1 inteira que começa abaixo de 15 km/h.
  Reincluir à mão é respeitado.
- **Incompleta** (`marcar_incompletas`): faltam amostras no começo, ou o
  tempo é −1.
- **Box** (`analysis.detectar_boxes`, ao encerrar):
  - três sinais: combustível subindo, trecho longo abaixo de 60 km/h e queda
    simultânea das 4 temperaturas;
  - mais a **volta de entrada** (termina abaixo de 60% da velocidade típica
    antes de uma parada; tipo `entrada`, que não corta o stint);
  - o resultado fica guardado no cache da volta.

**Marcações** (`FLAGS_VOLTA`, menu do botão direito na volta):

- **O piloto põe:** `box`, `batida`, `saida`, `erro_freio`, `trafego`,
  `referencia`, `outro` e "Anotar..." para texto livre.
- **O programa põe:** `incompleta`, `mapeamento`, `largada`, `replay`.
- `FLAGS_TIRAM` = box, batida, saida, erro_freio, incompleta, largada,
  mapeamento: tiram a volta do relatório, e "Incluir todas" não desfaz isso.
  Duplo clique reinclui uma a uma.
- `FLAGS_FORA_DO_MODELO` = `FLAGS_TIRAM` + trafego + outro: o modelo de pneu
  da estratégia ignora essas voltas mesmo quando estão incluídas.
- No menu, o item diz "Desmarcar" quando a volta já tem a marcação.

**Guardar e trocar:**

- **Exportar/Importar `.gt7db`:** o banco inteiro.
- **"Salvar CSV..."** (`exportar_csv`), da sessão ou das voltas
  selecionadas:
  - uma linha por amostra, com as colunas da volta na frente;
  - separador `;` e ponto decimal;
  - grava num `.tmp` e troca no fim;
  - roda em segundo plano, numa thread que não é daemon.
- **"Gravar CSV"** da barra de cima é outra coisa: grava **todo pacote** que
  chega, com todos os campos, para investigar o protocolo.

**Configuração:** `gt7_config.json` (fora do git) guarda `ip`,
`packet_type`, `pista` e `estrategia` (os valores da aba Estratégia, por
pista). `save_config` mescla com o arquivo; antes da 0.1.2 ele sobrescrevia.

---

## 7. A interface, aba por aba

A janela tem um título com a versão. A barra de cima tem: IP do
PlayStation, Pacote (auto/A/B/~/C), **Conectar** (destaque), Capturar,
Congelar tela, Gravar CSV e Exportar pacote atual (JSON). A barra de baixo
mostra recebidos, decodificados, perdidos (lacuna no `packet_id`), erros,
heartbeats e Hz, e tem o botão **Log**. Pacote atrasado ou repetido (até
`client.JANELA_FORA_DE_ORDEM` = 120 ids atrás do último) é descartado no
cliente, sem ir ao gravador, e contado em `packets_out_of_order` (no log da
desconexão) — desde a 0.15.0.

**Ritmo de atualização:**

- só a aba visível se atualiza;
- Painel a ~20 Hz;
- "Todos os campos" a 5 Hz;
- "Bruto / hex" a 2 Hz.

| Aba | O que tem |
|---|---|
| **Painel** | leitura ao vivo. 5 cartões (`Cartao`, um canvas cada): velocidade e marcha; conta-giros em segmentos (verde até o alerta, âmbar até o limitador, vermelho depois); barras de pedal; corrida (volta, tempos, posição); motor e combustível; LEDs de flags desenhados no cartão ("Na pista (ao vivo)" fica apagado no replay, por decisão do jogo); pneus; nome do carro. São ~13 widgets no total (eram 121). |
| **Sessão** | grupo "SESSÃO": Abrir sessão salva..., Importar..., Exportar..., Salvar CSV..., Relatório em HTML. Grupo "PISTA E PNEUS": Pneus / stints..., Mapa da pista..., Limites da comunidade. Campos Pista (com o botão **Nova pista...**, para pista que não está na lista) e Notas. Lista de voltas (duplo clique inclui ou exclui; botão direito marca, anota e salva o CSV da volta), Incluir todas e Excluir todas. |
| **Relatório** | o relatório da sessão inteira, desenhado no programa (`PainelSessao`): faixa de números (`Tiles`), tabela volta a volta, traçado sobre o mapa acumulado (cor por velocidade e por acelerador, círculos vermelhos onde houve "pneus fora"), térmica dos pneus, setores e curvas. |
| **Voltas** | uma volta escolhida num seletor (`PainelVoltas`). **Mapa fixo à esquerda**, num `Panedwindow` com divisória arrastável, e à direita os gráficos de velocidade, pedais, lateral, rotação, temperaturas e balanço, ligados por uma `Sincronia`. Também o diagrama G-G, o balanço, o motor por marcha e os micro-setores. |
| **Comparar** | volta A × volta B, da mesma sessão ou de sessões da mesma pista: delta acumulado, setores, micro-setores com fronteiras compartilhadas, velocidade, pedais e lateral, temperaturas e curvas. Reamostra a 1 ponto por metro, com zoom e cursor ligados. Caixa da IA, desligada por padrão. |
| **Estratégia** | ver a seção 10. |
| **Todos os campos** | os ~102 campos do protocolo, com offset, unidade e observação. |
| **Bruto / hex** | hex dump do pacote cifrado e do decifrado. |

**Diálogos:**

- **Abrir sessão salva**;
- **Pneus / stints**, para rotular o composto de cada stint;
- **Mapa da pista**, com o mapa acumulado, as sessões usadas e recusadas
  (e por quê), "Recalcular com todas as sessões" e "Tirar sessão do mapa";
- **Salvar CSV**, que pergunta entre "volta(s) selecionada(s)" e "sessão
  inteira";
- **O que aconteceu nesta volta?**, para anotar;
- **Sessões de treino**, na aba Estratégia;
- **Log**.

### Mapa e zoom na aba Voltas (0.9.0 e 0.10.0)

- **Cursor sincronizado.** Mover o mouse num gráfico põe o cursor no mesmo
  ponto em todos, com os valores, e uma **seta** no mapa onde o carro
  estava. A seta aponta pelo rumo de alguns pontos antes a alguns depois.
- **Três modos do mapa** (`MapaPista`):
  - **inteira:** a volta toda; mouse no traçado move o cursor dos gráficos;
  - **seguir:** escala em px/m (de `ESCALA_MIN` 0,1 a `ESCALA_MAX` 12; abre
    mostrando `VISTA_M` = ~120 m), carro no centro, asfalto e bordas do mapa
    acumulado a cada 2 m. A pista é desenhada uma vez na escala, e o cursor
    só move a vista (`xview`/`yview`, com `scrollregion` mais uma tela de
    folga);
  - **livre:** a vista fica onde a pessoa deixou; a seta anda; mouse no
    traçado move o cursor.
- **Roda no mapa:** zoom no ponto sob o mouse.
  - Da pista inteira, solta o mapa ali.
  - Seguindo o carro, continua seguindo.
- **Botão do meio e arrastar** (`scan_mark`/`scan_dragto`): move a pista e
  passa para o modo livre.
- **Botões −/+** ampliam em torno do meio. "Seguir o carro" volta a centrar.
- Os botões da aba acompanham o modo (`ao_mudar_modo`).
- **Itens fixos na tela** (escala, legenda) são movidos pela origem real da
  vista (`_mover_fixos`).
- **Legenda:** "pneus fora" (`TEXTO_MARCAS`) aparece quando há círculos
  vermelhos: 2 ou mais pneus fora do asfalto e da zebra, uma marca a cada
  5 m.
- **Cor da linha:**
  - pelos pedais (`cores_pedais`): verde acelerador, vermelho freio,
    `TINTA` quase branca sem pedal; nesse caso a borda medida vai em `MUDO`;
  - ou pela velocidade.
- **Zoom horizontal nos gráficos** (`GraficoLinhas`, em todas as abas):
  - Ctrl + roda amplia no mouse; arrastar escolhe um trecho; Shift + roda
    anda para os lados; duplo clique volta à volta inteira;
  - barra − / zoom atual / + / "Volta inteira" (`barra_zoom`);
  - largura mínima de 20 m (`Sincronia.MINIMO`);
  - o eixo Y fica o da volta inteira;
  - Ctrl/Shift + roda devolvem "break"; a roda sozinha rola a página.
- **Resolução:** a aba Voltas usa as amostras brutas (60/s, ~1 por metro).
  `decimar` guarda o mínimo e o máximo por coluna de pixel, então os picos
  de freio ficam.

---

## 8. Análises da telemetria

Ficam em `analysis.py`. Os resultados por volta vão para um cache
(`_cache`).

- **Resumo:**
  - melhor volta;
  - volta teórica (melhor setor a setor);
  - média e consistência;
  - velocidade máxima e distância;
  - lateral máxima.
- **Setores e curvas:** curvas detectadas por aceleração lateral sustentada
  (`detectar_curvas`).
- **Micro-setores** (`fronteiras_microsetores`, `comparar_microsetores`):
  - um trecho por curva, do meio de uma reta ao meio da seguinte;
  - na comparação, as fronteiras são **as mesmas para as duas voltas**, e a
    soma dos deltas fecha com a diferença da volta em 5–6 ms;
  - sem fronteiras compartilhadas, a soma chegou a dar −5,8 s contra
    −0,27 s reais.
- **Diagrama G-G** (`diagrama_gg`):
  - eixos em escala igual;
  - 16 direções, com quantas chegam perto do limite (Autopolis: 69%,
    envelope de 2,24 G).
- **Balanço** (`balanco_direcao`):
  - guinada exigida = `a_lat / V`;
  - sobrando, é sobre-esterço; faltando, sub-esterço;
  - média móvel de 15 amostras;
  - correlação de 0,98 com a guinada real;
  - o `sway` do GT7 é oposto à guinada; o simulador foi corrigido para
    imitar.
- **Motor** (`uso_motor`): histograma de rotação começando na menor rotação
  vista andando; tempo, faixa e velocidade máxima por marcha.
- **Térmica dos pneus:**
  - quatro mapas, um por pneu, com escala comum;
  - mínima e máxima volta a volta;
  - temperatura por ponto da volta;
  - assimetria esquerda/direita e frente/trás;
  - evolução na sessão e tabela de picos.
- **Stints** (`segmentar_stints`):
  - fronteiras por queda de temperatura de 12 °C ou mais, contador de volta
    decrescendo ou box;
  - usa todas as voltas para achar as fronteiras e só as completas para
    medir;
  - rótulos aplicados **por posição**, porque o número de volta reinicia.
- **Composto:** não existe na telemetria.
  - `identificar_composto`, `aprender_aderencia` e `estimar_composto`
    aprendem o G lateral por carro, pista e composto em
    `dados/aderencia_pneus.json`, a partir dos stints rotulados.
  - A tabela genérica (Comfort, Sports, Racing) só vale para carro de rua.
  - Stint "ganhando ritmo" fica fora da comparação.

---

## 9. Pista: reconhecimento, limites e mapa acumulado

### Reconhecimento (`tracks.py`)

1. **Pela posição** (`identificar_por_posicao`, desde a 0.5.0):
   - compara com os 85 traçados de `dados/tracados_gt_telemetry.json`, numa
     grade de 16 m (são as mesmas coordenadas da telemetria);
   - nota = média harmônica de **precisão** × **cobertura**;
   - sentido pelo avanço líquido;
   - aceita sozinho com nota acima de 0,8 e 0,1 de folga sobre o segundo,
     ou quando o segundo é o mesmo lugar no sentido oposto;
   - ao contrário, vira a versão "Reverse" do catálogo;
   - **só uma volta que fecha decide sozinha** (`_fecha`: termina a até
     60 m, ou 3% do que andou, de onde começou; 0.15.0). Um pedaço de volta
     cabe inteiro num traçado curto que começa igual: 30% de Suzuka era
     aceito como "East Course";
   - **variantes quase iguais** (`_desempatar_variantes`, 0.15.0): Spa e
     Spa 24h, Monza com e sem chicane. A nota não as separa (diferem menos
     que a grade); o desempate olha o trecho PRÓPRIO de cada uma (células a
     mais de uma célula de qualquer célula da outra): percorreu o de A e não
     o de B, é A. Em dúvida, não decide. Vale também na conferência do campo
     Pista ao encerrar;
   - resultado: 85 de 85 certos, com e sem ±3 m de ruído; 82 aceitos direto
     (eram 71), 3 pedem confirmação, nenhum aceito errado. Ao contrário: 36
     viram a versão "Reverse". Sessões reais: uma por pista aceita certa; as
     de Spa de 04/11 (gravadas "Spa 24h") são o traçado normal.
2. **Pelo catálogo** (`identificar`, a reserva):
   - comprimento, curvas (ápices a menos de 60 m contam como uma curva) e
     reta (vale como piso) de `course.csv`, com 122 circuitos;
   - medidas pela mediana das voltas inteiras.

Pistas confirmadas pelo piloto ficam em `dados/pistas_conhecidas.json`, em
git, com 5 pistas: Autopolis, Road Atlanta, Suzuka, Yas Marina e Spa 24h.

**Pistas novas** (desde a 0.13.0): pista fora da base (lançada depois dela)
ganha nome e traçado dados pelo piloto, em `dados/pistas_usuario.json`.

- Entra pelo botão "Nova pista..." ao lado do campo Pista, ou por um nome
  fora da lista digitado no campo (ao encerrar, pergunta).
- O traçado é uma volta inteira na grade de 16 m, no formato da base
  (`celulas_da_volta`, sem o vaivém A B A). `referencias()` = base + as do
  piloto, e `identificar_por_posicao` compara com todas: a pista nova é
  aceita sozinha, com o nome dado.
- Vem da sessão aberta (se a posição não a reconhecer como outra pista; a
  sessão ganha o nome, no arquivo também) ou da primeira sessão encerrada
  com o nome no campo.
- Nome da base não vira pista nova; nome parecido avisa (`parecidas`:
  "SUGO" acha a Sugo). "Remover da lista" move para `removidas`, sem
  apagar. Arquivo ilegível não é sobrescrito.
- `tracks.nomes()` (o campo Pista) junta catálogo, traçados da base e as do
  piloto: 123 nomes sem pistas do piloto (a Sugo é o único traçado da base
  que o `course.csv` não tem).

**Campo Pista conferido ao encerrar** (`App._conferir_pista_informada`,
0.13.0). O campo guarda a pista da última sessão, e antes a sessão nova
ficava com o nome errado e `registrar` sobrescrevia a assinatura da pista
certa. Agora:

- a posição reconhece outra pista → pergunta se usa a reconhecida;
- menos da metade das voltas no traçado da informada → pergunta se tira o
  nome (e segue como se o campo estivesse vazio);
- nome fora da lista → pergunta se é pista nova;
- pista nova sem traçado ainda → guarda o traçado sem perguntar.

### Limites medidos pelos pneus (`limites.py`, desde a 0.3.0)

- Onde um pneu troca de piso, a posição daquele pneu é um ponto da borda:
  - asfalto↔zebra é a linha da zebra;
  - zebra↔grama é a borda de fora;
  - asfalto↔grama é a borda sem zebra.
- Os pneus 1 e 3 ficam do lado `(-dz, dx)` do rumo, conferido nos dados.
- **Comunidade** (desde a 0.4.0): `importar_comunidade` baixa os
  levantamentos CC0 do gt7-datalogger-track-data (27 traçados).
  - Entram só `edge` e `auto`.
  - No mapa acumulado entram como tipo **`asfalto`** ("fim do asfalto", não
    borda), só onde não há medida própria.

### Mapa acumulado (`mapa.py`, desde a 0.6.0)

- **Um JSON por pista** em `dados/mapas/`, fora do git. Hoje existem Road
  Atlanta, Spa 24h, Suzuka e Yas Marina.
- **Resumo por sessão, independente das outras** (~150 KB cada):
  - a linha dela (a volta livre mais típica, reamostrada a cada 2 m);
  - a faixa confirmada pelos pneus, onde algum pneu esteve fora, quantas
    voltas passaram e as bordas cruzadas;
  - mudou o que entra no resumo? **suba `mapa.VERSAO`**: refaz ao abrir a
    sessão, e "Recalcular" refaz todas.
- **Voltas livres e restritas:**
  - livre = inteira, sem box, a até 3% do comprimento típico;
  - a de mapeamento é livre mesmo devagar;
  - restrita só entra onde o carro está dentro da faixa das livres ± 1 m.
- **Montagem:**
  - referência = medoide, e sessão de mapeamento só se não houver outra;
  - recusa sessão com mais de 5% a mais de 15 m (outra pista ou variante),
    no sentido contrário, ou fora do traçado de referência;
  - bordas filtradas por mediana e MAD em trechos de 10 m.
- **Borda final, por ponto**, nesta ordem de preferência (letra da fonte
  entre parênteses):
  1. medida (M);
  2. linha da zebra + zebra (L);
  3. interpolada em buracos de até 10 m (I);
  4. **cercada pelos pneus** (B, 0.15.0): um pneu na faixa (asfalto ou
     zebra) e outro fora dela, a até `MONTADA_MAX_M` = 2,5 m — o carro
     montado na borda; fica no meio. É o que o "Mapear limites" mais
     produz: a sessão real de Suzuka de 08/11 sozinha tem 23% e 11% de
     borda medida e mais 30% e 40% cercada (`estat` `montada_esq/dir`);
  5. importada (C);
  6. interpolada até 60 m só com os pneus perto (I);
  7. estimada (E) logo além do pneu mais de fora, sem passar de onde um
     pneu esteve fora.
- **Quando atualiza:** o monitor soma a sessão ao mapa ao encerrar, abrir ou
  importar, em segundo plano. Na primeira vez da pista, varre `sessoes/`
  inteira.
- **Duas versões** (`VERSAO` e `MONTAGEM`, esta desde a 0.15.0): mudou o
  resumo de uma sessão, suba `VERSAO` (refaz o resumo ao abrir a sessão);
  mudou só a montagem, suba `MONTAGEM` (o mapa gravado por montagem anterior
  é remontado uma vez ao abrir uma sessão da pista, sem refazer resumos).

---

## 10. Estratégia de corrida, em detalhe

Arquivo `gt7/estrategia.py` (1824 linhas), em cinco seções; a aba é
`ui_report.PainelEstrategia`.

### 10.1 Modelo de cada pneu (seção 1)

- **Entrada:** voltas de treino de uma ou mais sessões da mesma pista
  (`modelos_das_sessoes`); a sessão aberta sempre entra. Precisa de stints
  **rotulados**: sem rótulo, não há modelo.
- **Um modelo por pneu E mapa de combustível** (0.16.0). O piloto marca o
  mapa de cada stint em "Pneus / stints..." (`Lap.mapa`, coluna
  `volta.mapa`); sem marcar = mapa 1, o padrão do jogo. Cada opção da conta
  é um pneu num mapa (`chave_opcao`: "Racing Soft" no mapa 1, "Racing Soft
  · mapa 3"); o modelo guarda `composto` e `mapa`.
- **O efeito do mapa é de cada combinação pneu + mapa** (0.17.0): só o
  treinado (ou digitado) vira opção. A 0.16.0 estimava os outros pneus no
  mapa medido num pneu (`com_mapas_derivados`); o piloto pediu que não, e
  saiu.
- **Voltas digitadas** (`digitadas=`, 0.17.0): stints que o piloto não
  gravou, {"pneu", "mapa", "tempos"}, entram como um stint a mais daquela
  opção (idade 0, 1, 2...; pico fica fora, como nas gravadas). Sem tanque:
  com elas, o ajuste não separa pneu de combustível. O modelo diz
  `voltas_gravadas`, `voltas_digitadas` e `consumo` ("medido",
  "desligado" — gravadas sem o tanque baixar —, "sem dado").
- **Confiança** (`confianca`, `stint_maximo`, 0.17.0): mínimo para a opção
  entrar na conta (`avaliar(exigir_confianca=True)`, que a aba usa): 5
  voltas limpas (`VOLTAS_MINIMAS`) e um stint de pelo menos 1/3 do stint
  mais longo que a prova pode pedir dela (a prova, limitada pela vida
  informada e pelo tanque — consumo medido ou autonomia informada).
  Confiança alta: 12 voltas (`VOLTAS_BOAS`) e 2/3. Abaixo do mínimo a opção
  fica fora (`_so_com_confianca`) e o resultado diz o que falta.
- **Fora do ajuste:**
  - voltas excluídas, parciais e incompletas, e as marcadas com
    `FLAGS_FORA_DO_MODELO`;
  - **pico isolado** (`_voltas_atipicas`): volta mais de 2% acima das duas
    vizinhas, com a última volta do stint nunca tirada;
  - **incidente de algumas voltas** (0.15.0): volta acima do melhor ritmo
    ANTES dela e também do melhor DEPOIS dela, por mais de metade do
    limite. Pneu caindo, esquentando ou tanque esvaziando nunca ficam acima
    dos dois lados; 88,2 e 89,5 s seguidas no treino de Road Atlanta de
    25/10 viravam desgaste falso de +0,18 s/volta;
  - a idade do pneu continua contando as voltas descartadas.
- **Ajuste** (`ajustar`):
  - tempo = f(idade do pneu) + g(combustível);
  - formas `constante`, `linear`, `quadratica` e `joelho`, escolhidas por
    **AICc**, com guarda de 3 pontos por parâmetro;
  - σ com `n−2`.
- **Pneu e combustível juntos ou separados:**
  - separar exige **dois tanques diferentes** do mesmo composto;
  - a conta **recusa** separar com `|r| ≥ 0,97` ou `n < 5`, porque dentro
    de um stint a correlação é −0,99999;
  - com um stint por pneu, os tempos valem como medidos, com pneu e
    combustível juntos (o normal).
- **Extrapolação** (`_termos_extrapolados`): segue linear além do treino, e
  a curva nunca melhora com a idade.
- **Monte Carlo** (`sortear_coeficientes`): coeficientes sorteados por
  Cholesky, **uma vez por prova**.
- **Diagnóstico** (`diagnostico_treino`):
  - pendência, que bloqueia: menos de 5 voltas;
  - sugestão: um stint de 12+ voltas, um segundo tanque.
- **Pneu digitado** (`modelo_manual`, 0.14.0): pneu sem treino, com um
  tempo de volta só (mapa 1). A aba não usa mais desde a 0.17.0 (o piloto
  digita os tempos de cada volta, acima); fica para quem chama o motor.
  - Modelo constante (`manual: True`), sem incerteza de ajuste (`inv`
    vazio) e sem piso; a piora vem só da queda e da vida informadas.
  - σ = média do treino, ou 0 sem treino (a nota avisa que a faixa sai
    estreita).
  - Pneu que já tem treino nas sessões escolhidas não pode ser
    digitado. Os avisos de treino (extrapolação, poucas voltas) não
    valem para ele; uma nota diz o que a conta supõe.

### 10.2 Regulamento (seção 2, `Corrida`)

| Campo | O que é |
|---|---|
| `voltas` ou `duracao_s` | prova por voltas ou por tempo (`por_tempo`) |
| `paradas_min` | o mínimo obrigatório |
| `paradas_max` | `None` (sem teto; **a interface não pede mais**). Só serve como teto opcional para quem chama o motor direto |
| `compostos_obrigatorios` | pneus que têm de ser usados: o pneu ("Racing Medium") ou a dureza ("Médio"), atendidos em qualquer mapa (`cumpre`, `dureza`; 0.16.0) |
| `compostos_disponiveis` | as opções (pneu · mapa) que a conta pode usar; vazio = todas. A aba manda as dos pneus permitidos e dos mapas marcados |
| `perda_pit_s`, `variacao_pit_s` | **tudo** que uma parada custa, e o ± dela (a aba recusa 0: a conta subia até 30 paradas e levava 60-70 s) |
| ~~`consumo_prova_l`~~ | saiu na 0.16.0: o consumo depende da tocada e do mapa, então vem do treino de cada pneu em cada mapa × `mult_consumo`. Toda conta de combustível passa por `_consumo()` |
| `troca_pneu_s`, `reabastece_l_por_s` | detalhamento opcional (0 = já incluso); a parada custa perda + máx(troca, litros ÷ taxa) |
| `tanque_l` | o tanque do carro |
| `combustivel_inicial_l` (0.14.0) | com quanto o carro larga, se o evento fixa; `None` = com o que o 1º stint precisa. Acima do tanque, vale o tanque |
| `mult_consumo`, `mult_desgaste` | quanto a **prova** multiplica o que foi medido no **treino**. A aba não pergunta desde a 0.17.0 (o piloto treina na sala com os multiplicadores da prova) e passa 1; o motor continua aceitando |
| `autonomia_voltas` (0.17.0) | por opção, quantas voltas o tanque dura quando o consumo não foi medido (desligado no treino, ou só voltas digitadas); ausente = a prova toda. O consumo medido vale mais |
| `vida_pneu`, `queda_pneu`, `formas` | por pneu (valem em todos os mapas): voltas que aguenta; queda informada pelo piloto ("a partir da volta 10, +0,3 s acumulando"); curva forçada (ex.: constante) |
| `tempo_extra(nome, valor, modo, desvio)` | modos `prova` (uma vez), `volta` e `parada`; o ± é sorteado uma vez por prova; pode ser negativo |

### 10.3 Busca (seção 3, `enumerar`, desde a 0.12.0)

- **A ordem dos stints não muda o tempo:** cada um sai com o combustível
  dele, e a parada custa o mesmo. Por isso a busca é por **conjunto** de
  pneus (`combinations_with_replacement`), não por sequência.
- **Exceção: combustível inicial** (0.14.0). O 1º stint larga com aqueles
  litros, então cada pneu do conjunto é testado abrindo a prova; o teto
  dele sai de `_tetos_primeiro`. O que sobra no tanque desconta do
  abastecimento da 1ª parada (`_litros_da_parada`) e, se passar do que o
  2º stint precisa, ele larga com a sobra (`_bordo_na_largada`). Exato:
  `_melhores_divisoes` passa `usado` ao custo, e no 2º stint `usado` são
  as voltas do 1º. Igual à força bruta (todas as sequências) em 30 casos.
  Sem combustível inicial, uma ordem por conjunto, como antes.
- **Divisão das voltas** (`_divisoes_com_prefixos`, 0.16.0; antes
  `_melhores_divisoes`, que continua como referência dos testes):
  programação dinâmica k-best com k = 3. As camadas de cada prefixo de
  stints ficam guardadas (conjuntos vizinhos começam pelos mesmos pneus),
  com todo estado alcançável até `total_max`, e o último stint só fecha a
  conta; resultado idêntico ao de antes. A prova por tempo reaproveita
  tabelas e camadas entre os números de voltas (`_cache`). Os custos vêm de `_Tabelas`, com os tempos acumulados de cada
  (pneu, voltas) — e, com o combustível inicial, de (pneu, litros na
  largada). O teto de cada stint sai de `_tetos_por_composto` (vida do
  pneu e tanque), um por posição.
- **Quantas paradas:**
  - começa em `paradas_min` (ou no que tanque e pneu exigem);
  - sobe enquanto melhora;
  - **para depois de duas contagens seguidas piores que a melhor**;
  - teto de segurança `PARADAS_TETO` = 30.
- **Conferido:** em 25 casos sorteados, a busca acha exatamente o ótimo da
  força bruta.
- **Tempo** (0.16.0): busca de 60 voltas com 3 pneus em 0,15 s; prova de
  90 min em 0,43 s (era 2,6 s); com 6 opções (3 pneus × 2 mapas), 90 min em
  ~2 s (seriam ~11 s sem guardar os prefixos).

### 10.4 Tempo e Monte Carlo (seção 4)

- `tempo_determinista` é a conta sem sorteio.
- **O que não muda entre sorteios** (`_Plano`, 0.16.0): combustível a bordo
  em cada volta, linha de projeto, borda da extrapolação, queda e custo de
  cada parada, montados uma vez por estratégia; o fator de Cholesky uma vez
  por pneu (`_fator_sorteio`). Mesmas contas na mesma ordem: resultado
  idêntico, Monte Carlo ~2,5× mais rápido.
- **Ordem do sorteio** (`_na_ordem`, 0.16.0): os pneus na ordem dos stints.
  Era um `set`, e o hash de texto muda a cada processo — a mesma semente
  dava números diferentes em cada abertura.
- `monte_carlo` faz **3000 sorteios por finalista**, com:
  - a oscilação de cada volta (σ do treino);
  - os coeficientes da curva (uma vez por prova);
  - os extras (uma vez por prova);
  - cada parada (±).
- `avaliar`:
  1. ordena as candidatas pelo tempo determinista;
  2. escolhe até 8 **finalistas variadas** (`_escolher_finalistas`: no
     máximo 2 por conjunto de pneus e número de paradas);
  3. roda o Monte Carlo;
  4. calcula **"Vence a 1ª"** (`prob_melhor`, comparação pareada: perto de
     50% é empate técnico);
  5. informa `paradas_testadas` ("de X a Y paradas") e os avisos do treino.
- O resultado traz o tempo total e a faixa de 90% (p5–p95).

### 10.5 Prova por tempo (seção 5, desde a 0.11.0)

- **Como o GT7 termina:** na 1ª passagem pela linha depois que o relógio
  zera.
- **Estratégia:** os stints anteriores têm voltas fixas e o **último vai até
  o fim**.
  - `enumerar_por_tempo` usa `enumerar` para cada número de voltas
    plausível, de `n_max` até achou−2.
  - Fica a estratégia que, corrida até o fim do tempo, dá exatamente aquelas
    voltas (`_simular_tempo`).
- **Critério** (`_pontos`, tempo equivalente) = término − voltas ×
  `volta_ref`, onde `volta_ref` é a média de treino do pneu mais rápido
  (`_volta_referencia`).
  - Com as mesmas voltas, vence quem termina antes.
  - Com uma volta a mais, a estratégia ganha uma volta.
  - O primeiro critério, a distância no zero, estava errado (ver a 0.11.0).
- **`monte_carlo_tempo`:**
  - em cada sorteio a prova tem as voltas que tiver, e uma parada que não
    acontece não acontece;
  - devolve a distribuição das voltas e o término na **moda de voltas**
    (`termino_moda_s`).
- **Extras:** por volta, contam as voltas reais; "uma vez" entra na 1ª
  volta; por parada, junto com a parada.

### 10.6 A aba Estratégia

**A prova, por perguntas** (0.16.0; "A prova: o regulamento"). Cada
pergunta abre o campo dela só quando vale; o escondido não entra na conta
mas fica guardado (`_regras_mudaram`, `_mostrar`):

- A prova é por: **Voltas** (abre "Quantas voltas") / **Tempo** (abre
  "Duração (min)");
- ☐ Tem parada obrigatória → "Paradas obrigatórias" (marcar com 0 põe 1);
- ☐ Tem pneu obrigatório → "Quais": lista suspensa com caixas de marcar
  (`_Marcaveis`: `ttk.Menubutton` + `tema.menu` de `checkbutton`), por
  dureza — Duro, Médio, Macio, e Intermediário/Chuva/Terra quando há treino;
  a dureza vira o pneu (`_resolver_dureza`) quando só há um daquela dureza;
- Pneus a considerar (0.17.0; era "permitidos"): **Todos / Só alguns** → a
  lista das durezas (todas marcadas ao abrir): a regra e o que o piloto acha
  viável; vira `compostos_disponiveis`;
- Mapas de combustível a considerar (0.17.0): lista fixa de 1 a 6, sempre à
  vista; os do treino entram marcados, a menos que o piloto tenha mexido
  (`_Marcaveis.tocadas`, `sugerir`);
- O evento fixa o combustível da largada? **Não / Sim** → "Litros na
  largada" (1 a 100, até o tanque);
- Tempo médio de cada parada (**obrigatório** desde a 0.17.0: começa vazio),
  ± variação, Tanque (preenchido com o `tanque_l` da sessão ao abrir).

A pergunta dos multiplicadores saiu na 0.17.0: o piloto treina numa sala
com as regras e os multiplicadores da prova.

Valor que só vale com a pergunta respondida responde a pergunta (traços nas
variáveis: 2 paradas marcam "Tem parada obrigatória"). Preferência de antes
das perguntas: as respostas saem do que estava preenchido. O consumo **não
se digita** (o "Consumo na prova" da 0.15.0 saiu); treino sem consumo
continua avisado.

**Calcular / Cancelar** (0.15.0): a conta roda numa thread e diz a etapa
("calculando — enumerando..."); Cancelar a interrompe
(`estrategia.Cancelado`, pelo callback `aviso`) e deixa na tela o resultado
anterior.

**Tempo de parada medido** (0.15.0, `analysis.medir_paradas`): para cada
parada das sessões escolhidas, a volta da parada (e a de entrada, se o pit
lane começa antes da linha) menos o mesmo número de voltas típicas (a
mediana das limpas). Corrida de 26/10: 33,4 s. Um botão põe a mediana no
campo "Tempo de cada parada".

**Tabela por pneu** ("Pneus (do treino e digitados)"; uma linha por pneu,
vale em todos os mapas): Vida máx., Curva ("pelos dados" ou "constante";
"digitado" no pneu digitado), Cai a partir da volta, + s por volta. O
"Obrigatório" saiu na 0.16.0 (é pergunta da prova).

**Voltas digitadas (stint sem gravação)** (0.17.0, à direita, embaixo dos
tempos extras): "+ Digitar um stint", cada linha com o pneu (lista
`session.PNEUS`), o mapa (1 a 6), os tempos de cada volta separados por
espaço (`_separar_voltas`; 1:26.512, 1:26,5 ou 86,5) e ✕. Ao sair do campo
a conta é refeita (`_manuais_editados`, só se algo mudou); no cálculo,
campo errado diz qual; menos de 5 voltas avisa. Sem sessão aberta, dá para
calcular só com stints digitados; os valores ficam sob a pista "" e voltam
ao abrir o programa. Preferência de antes (um tempo só) vira um stint de
uma volta.

**Combustível sem consumo medido** (0.17.0): uma linha por opção sem consumo
medido (desligado no treino ou só digitadas), com "O tanque dura (voltas)";
vazio = a prova toda. Vira `Corrida.autonomia_voltas`; fica guardado por
pista ("autonomia").

**O que o treino cobre** (`_desenhar_cobertura`, 0.17.0; no lugar da
"Cobertura do treino"): no topo da área antes de calcular, e no resultado.
Uma linha por pneu × mapa considerados: voltas (gravadas e digitadas),
consumo, quanto o tanque dura, o stint mais longo da prova, a confiança e o
que falta; considerado sem treino = "sem treino". Mapa de stint não marcado
= "1 (não marcado)". O cálculo usa `exigir_confianca=True`. Botão "Rotular
pneus e mapas..." na barra (abre o diálogo de stints da aba Sessão, que
mostra o consumo de cada stint — ligado ou desligado).

**Tempos extras:** "+ Adicionar tempo extra", cada um com nome, valor, modo,
± e ✕.

**Botões:** "Sessões de treino..." e "Calcular estratégia". Os campos
aceitam vírgula decimal, e o erro diz qual campo está errado. Os valores
ficam guardados **por pista** em `gt7_config.json`; preferência antiga sem
"tipo" é tratada como por voltas, e o "máximo de paradas" antigo é ignorado.

**Resultado:**

- a melhor estratégia, com o tempo total e a faixa de 90%;
- as finalistas, com tempo, faixa, desvio, diferença e "Vence a 1ª";
- "de onde vem o tempo";
- as paradas testadas;
- na prova por tempo: "Voltas estimadas: N · termina em ...", "28 (81%) /
  27" quando a última volta está no fio, "Atrás da 1ª", e o aviso de que a
  conta supõe o piloto na liderança;
- descrição curta das sequências (`_descrever_curto`): o pneu escrito uma
  vez ("9 → 10 → 8 Racing Soft"); numa estratégia com outro mapa, o mapa 1
  também aparece ("1 Racing Medium · mapa 1 → 14 → 15 Racing Soft · mapa
  3");
- "O que o treino mediu": as opções estimadas aparecem como "estimado", e
  uma nota diz o efeito de cada mapa medido.

**Cenário de referência** (teste automático, as fotos de 25/10): 27 voltas;
macio 13 + parada de 33,4 s + macio 14 = **39:39.9**; médio sem parar =
**39:50.3**. **Se mexer no motor, esse teste tem de continuar passando.**

**Validação real (0.5.1):** a corrida de 26/10 em Road Atlanta (27 voltas,
uma parada) deu 39:52.7 simulado contra 39:56.5 real (−0,16%), dentro da
faixa. Mas o modelo saiu dessa mesma corrida, então isso é **validação
dentro da amostra**.

---

## 11. Outros programas

- **Relatório HTML** (`report.py`, `gt7_relatorio.py`): arquivo único com
  SVG inline. Resumo, volta a volta, traçado sobre o mapa acumulado,
  térmica, melhor volta em detalhe, setores e curvas.
- **Console** (`gt7_console.py`): linha de status; `--dump` imprime todos os
  campos; `--csv` grava.
- **Simulador** (`gt7_simulator.py` + `trackgen.py`):
  - imita o PS5 (heartbeat, Salsa20, pacotes A/B/~/C, piso por pneu
    `GGGG`/`TCTC`);
  - traçado vindo de uma sessão gravada (`--pista "Autopolis"` ou um `.db`),
    do catálogo (perfil de curvatura que bate comprimento, curvas, reta e
    desnível; o desenho **não** é o real) ou sintético;
  - parâmetros: `--consistencia`, `--erros`, `--boxes`, `--saidas`,
    `--balanco`, `--degradacao`, `--reinicia-voltas`, `--comprimento`,
    `--elevacao`, `--carro`, `--categoria`, `--variacao`, `--semente`,
    `--voltas`, `--listar-pistas`;
  - os dados são inventados: servem para exercitar a interface.
  - Sessões de simulador gravadas antes da correção do `sway` mostram
    balanço sem sentido.
- **Desconhecidos** (`gt7_desconhecidos.py`): coleta, `--csv` para
  reanalisar e `--minimo-kmh`; mostra a correlação de cada campo
  desconhecido com todos os conhecidos.
- **IA** (`ai.py`, **parado**):
  - assinatura (`claude -p`, modelo `claude-sonnet-4-6`) ou API (SDK,
    `claude-opus-5`);
  - fala com o CLI **por arquivos**, não por pipe: o wrapper `.CMD` trava
    com mais de ~4 KB;
  - flags de isolamento: 35 mil → 218 tokens;
  - `MAX_THINKING_TOKENS=0`; timeouts de 420 s e 900 s;
  - **não mexer nem migrar modelos sem pedido.**

---

## 12. Tema e desempenho da interface

**Regras** (estão no `CLAUDE.md`; o porquê está no CHANGELOG da 0.8.0, da
0.8.1 e da 0.9.0):

- **Cores, fontes e controles** só por `gt7/tema.py`:
  - fontes por `tema.f/ft/fn/fd`;
  - estilos `Accent.TButton`, `Card.TFrame` etc.;
  - `ui_report` e `tkcharts` **não** usam estilo ttk próprio do tema (os
    testes os montam sem ele).
- **Paleta dos gráficos:** `#3987e5 #d95926 #199e70 #c98500`, testada para
  daltonismo. O azul de destaque da interface é o mesmo `#3987e5`.
- **Fontes:** Segoe UI Variable, Bahnschrift (números grandes) e Cascadia
  Mono (valores), com reservas.
- **Imagens de elemento ttk** devem ser **grandes**, **opacas** e com
  `width`/`height` mínimos:
  - grandes porque o miolo é repetido como azulejo: com 24 px a janela
    levava 9,5 s para abrir; botões e abas usam 320×48, campos 640×48;
  - opacas, compostas sobre o fundo (`sobre=FUNDO`), porque pixel
    semitransparente faz o Tk misturar em software a cada desenho. Só a
    seta da lista fica transparente.
- **Cada widget é uma janela do Windows** e custa ~1 ms a cada troca de
  aba. Muitos rótulos num lugar só viram textos de um canvas (`Cartao` e
  `Texto` no Painel, `tkcharts.Tiles`), com a etiqueta `rotulo` (ou `led`)
  para o inventário ler.
- **Linha longa no canvas:** use `tkcharts.linha_em_pedacos`, com itens de
  64 pontos. O Tk redesenha inteiro cada item que cruza a área mudada.
- **Gráficos com o mesmo eixo X** dividem uma `tkcharts.Sincronia`, e o
  `MapaPista` entra com `ligar()`. Os dados entram inteiros; `decimar`
  reduz para a tela. Vários zooms seguidos redesenham uma vez
  (`after_idle`).
- **Laço de 60 Hz:** nada é chamado por pacote; o log do caminho quente só
  passa por `log.limitar()`.

**Números de referência:**

- **Troca de aba** (mediana, com Road Atlanta aberta), na 0.8.1:

  | Aba | ms |
  |---|---|
  | Painel | 34 |
  | Sessão | 96 |
  | Relatório | 101 |
  | Voltas | 97 (109 na 0.9.0) |
  | Comparar | 52 |
  | Estratégia | 127 |

  Ao vivo: Painel 40, Sessão 100. O que sobra em Sessão e Estratégia é a
  tabela (`Treeview`, ~35 ms) e os cantos redondos.
- **Ciclo do Painel ao vivo:** 5 ms (eram 24 ms na 0.7.1).
- **Aba Voltas, com 6 gráficos e o mapa:**

  | Ação | ms |
  |---|---|
  | mover o cursor (eram 53) | 14 |
  | seguindo o carro | 16 |
  | um passo de zoom | 63 |
  | Shift + roda | 30 |
  | arrastar o mapa | 3,7 |
  | roda no mapa | 20 |
  | montar a aba | ~543 |
- **Abertura da janela:** ~1,1 s.
- **Abrir uma sessão** (0.15.0): cada aba de relatório é montada só quando
  fica à vista (`App._sujos`); antes as três eram montadas juntas, 1,5 a
  2,8 s. Na corrida de 26/10: com a aba Sessão à vista, imediato; Relatório
  1,1 a 1,8 s, Voltas ~0,4 s, Estratégia ~0,2 s, cada uma ao ser aberta.
- **Escolher uma volta na aba Voltas:** 822 → 538 ms (0.15.0): o G-G
  desenhava ~1200 círculos, a maioria uns sobre os outros; ponto a menos de
  2 px de um já desenhado não vira item.
- **Estratégia:**
  - busca de 60 voltas: 0,18 s;
  - Monte Carlo completo: 1,5 a 7 s, conforme pneus e duração;
  - 60 voltas, 3 pneus: 4,3 s;
  - prova de 90 min: 7,2 s.

---

## 13. Dados e arquivos

**No git** (`dados/`):

| Arquivo | O que é |
|---|---|
| `cars.csv`, `maker.csv`, `course.csv` | bases de carros, fabricantes e 122 circuitos (ddm999/gt7info). `course.csv` traz comprimentos com ".0": lê com `float` |
| `tracados_gt_telemetry.json`, `LICENCA-gt-telemetry.txt` | 85 traçados de referência (zetetos/gt-telemetry, MIT). Regerar só com `helper/atualizar_tracados.py` |
| `limites_pistas.json` | legado da 0.3.0: pontos de borda e levantamentos importados. O mapa acumulado substituiu o uso principal |
| `pistas_conhecidas.json` | assinaturas das pistas confirmadas (5) |
| `pistas_usuario.json` | pistas adicionadas pelo piloto (0.13.0): nome, traçado em células de 16 m, de que sessão saiu, e as removidas. Criado sozinho; ainda não existe |
| `aderencia_pneus.json` | G lateral aprendido por carro, pista e composto |

**Fora do git** (`.gitignore`): `gt7_config.json`, `sessoes/`, `logs/`,
`dados/mapas/`, `__pycache__`, e o `devlog.md` com o histórico local
dele, `.git-devlog/` (desde 09/11/2026).

- **`sessoes/` hoje (~843 MB):** 35 arquivos `.db`/`.gt7db`, mais HTMLs,
  CSVs e PNGs.
  - Circuito de teste (simulador, 05–06/09).
  - Autopolis (07 e 09/09; há uma duplicata `_1.db`, que o mapa conta uma
    vez).
  - Road Atlanta: 25/10 (o treino das fotos), **26/10 (a corrida real de
    27 voltas com uma parada)** e 28/10 (o teste do replay).
  - Suzuka (7 sessões em 03/11), Yas Marina (4 em 03/11; **nenhum pneu
    rotulado**) e Spa 24h (5 em 04/11).
  - CSVs "Teste N ..." de 03–04/11, com BMW, F-Type, BRZ e Supra, alguns
    "inverso", gravados pelo "Gravar CSV" da barra.
- **`logs/`:** `monitor.log`, `console.log`, `relatorio.log`,
  `simulador.log`, `abertura.log`, com rotação.
- **Atalho na Área de Trabalho:** "Telemetria GT7" → `pyw.exe
  "...\gt7_monitor.pyw"`.

---

## 14. Histórico, versão por versão

O git começa na 0.1.0. Antes dele, as entradas datadas do CHANGELOG (05 a
21/09/2026) são todas parte da 0.1.0. Cada versão tem a etiqueta `vX.Y.Z`
(`git tag -n9`). Os detalhes, números e tabelas estão no `CHANGELOG.md`.

### Antes do git (setembro de 2026)

- **05–08/09 — Base:**
  - `protocol`, `salsa20`, `client` (heartbeat, `SIO_UDP_CONNRESET`);
  - `session` (SQLite + `ALTER TABLE`);
  - `tkcharts` e `report` (HTML/SVG).
  - Escrito então que "~ e C não vêm em replay": **errado**, corrigido pela
    medição da 0.6.1.
- **09/09 — IA** (`ai.py`): assinatura × API; as três armadilhas do Windows
  (sobrecarga de 35 mil tokens, raciocínio de 197 s, deadlock de pipe →
  arquivos).
- **09/09 — Simulador com pistas reais** (`trackgen.py`):
  - o catálogo gerava Suzuka com 41 curvas; foi refeito por perfil de
    curvatura;
  - sinais do `sway` e do `angular_velocity_y` corrigidos.
- **10/09 — Análises:**
  - G-G, balanço, motor (eixo a partir do mínimo), micro-setores com
    fronteiras compartilhadas (−5,783 s → erro de 0,005 s);
  - voltas incompletas;
  - `reamostrar` mais rápido.
- **12/09 — Compostos, stints e tipo de pacote:**
  - rótulo por stint em vez de um pneu por sessão;
  - `segmentar_stints`;
  - composto aprendido pelo G;
  - **defeito:** o seletor de pacote preso no `detected_type`.
- **12/09 — Estratégia** (`estrategia.py`):
  - separar pneu de combustível exige dois tanques (r = −0,99999);
  - formas por AICc;
  - **defeitos corrigidos:** truncamento global ("tudo Soft"),
    `prob_melhor` com vetores ordenados, Monte Carlo sem incerteza do
    ajuste (→ Cholesky por prova), σ com n−1, combustível lido como 0,
    extrapolação quadrática (18 s de volta), tangente descendente, parábola
    vencendo o AICc.
  - Achado: **5 voltas de treino dão a estratégia errada; 15 dão a certa.**
- **21/09 — Registro de execução** (`log.py`):
  - 16 `except: pass` revistos;
  - quatro perdas silenciosas de dado fechadas;
  - **defeitos:** `definir_tipo` zerava só parte dos contadores; o contador
    de repetições só saía na gravação seguinte.

### No git

| Versão | Data | Título | O que entrou e o que corrigiu | Testes |
|---|---|---|---|---|
| 0.1.0 | 05/10 | Projeto restaurado do backup | início do git | — |
| 0.1.1 | 05/10 | Python 3.14, Tk 9 e anthropic 1.x | rolagem com touchpad (delta menor que 120 dava 0 passos: o resto passa a acumular); `anthropic>=1,<2`; mínimo Python 3.10 | — |
| 0.1.2 | 25/10 | Configuração perdia o IP e a pista | `save_config` sobrescrevia o arquivo; agora mescla | — |
| 0.2.0 | 25/10 | Estratégia: do treino ao tempo total | tempo de parada direto com ± simétrico; `tempo_extra` (prova, volta, parada); várias sessões de treino; vários obrigatórios; vida do pneu; queda informada; curva forçada; oscilação ligada no Monte Carlo; faixa de 90%; vírgula decimal; pendência × sugestão. **Defeitos:** volta excluída entrava no ajuste; pico isolado contaminava (desvio de 2,68 s); `GREEN` inexistente (`NameError` latente). Primeira bateria de testes, com o cenário das fotos | 53 |
| 0.2.1 | 25/10 | Correções do treino real de Road Atlanta | pista reconhecida errado (Willow Springs): curvas por ápice, medida na volta mais longa, reta crua → `contar_curvas`, `medir_voltas`, reta como piso; corte das parciais de 72% → **97%**; valores da Estratégia guardados por pista. 210.071 pacotes, 0 perdidos | — |
| 0.3.0 | 25/10 | Limites medidos pelos pneus | **defeito grave:** grama é **G**, não D, e nenhuma saída de pista era detectada (o simulador mandava D); `rodas_fora`; `carregar` recalcula; `limites.py`; modo "Mapear limites" | — |
| 0.4.0 | 25/10 | Limites da comunidade | importador CC0; volta de saída ainda passava (mediana puxada pelos pedaços → mediana só das voltas com ≥ 72% da maior); mapa desalinhava com volta de outro comprimento; `limites.juntar` contava duas vezes | — |
| 0.5.0 | 25/10 | Pista pela posição; largada; tanque | `identificar_por_posicao` (85/85); 11 pistas do catálogo nunca eram lidas (`int("2977.0")`); `normalizar_nome`; flag `largada`; `tanque_l` na sessão e na aba; 0x154 não é torque | 106 |
| 0.5.1 | 27/10 | Corrida real de Road Atlanta: box, marcações | estratégia reproduz a corrida (−0,16%); parada medida em 33,4 s. **Defeitos:** "Incluir todas" desfazia marcações (→ `FLAGS_TIRAM`); "Marcar" desmarcava (→ rótulo "Desmarcar"); volta de entrada não detectada (→ tipo `entrada`); "largada" na volta da parada; volta de box reincluída entrava no modelo (→ `FLAGS_FORA_DO_MODELO`); Relatório lento, 3,2–3,7 s (→ cache, 1,8 s) | 113 |
| 0.6.0 | 27/10 | Mapa acumulado da pista | `mapa.py` inteiro (resumo por sessão, livres e restritas, projeção, medoide, filtros, borda final); janela "Mapa da pista..."; o monitor deixou de chamar `limites.aprender`; levantamento importado vira tipo `asfalto` | 126 |
| 0.6.1 | 28/10 | Replay grava; "Uma volta só" passa a salvar | gravador aceita replay (bit 0 desligado); sessão toda ao vivo ou toda replay; rebobinar e recomeçar tratados. **Defeitos:** "Uma volta só" trocava a volta gravada por uma sessão vazia; voltas 2+ do replay viravam parciais; fiapo de volta virava volta; "GRAVANDO" sem gravar nada | 136 |
| 0.7.0 | 28/10 | Salvar CSV de uma sessão ou de uma volta | `exportar_csv`; botão e menu; segundo plano (a corrida de 26/10, 92 MB, deixou de travar a janela por 6 s) | 149 |
| 0.7.1 | 28/10 | Barras do Painel; abrir sem console; versões | barras de pedal e RPM enchiam só 67% (largura da criação → largura real no `<Configure>`); `gt7_monitor.pyw` e atalho; etiquetas v0.1.0..v0.7.0 criadas e versão no título | — |
| 0.8.0 | 28/10 | Visual novo, mais leve | `tema.py`; cartões; conta-giros em segmentos; só a aba visível atualiza (Painel de 24 → 2,5 ms); **inventário da interface** como rede de segurança. **Defeitos:** janela levava 9,5 s para abrir (miolo da imagem repetido); geração das imagens em 140 ms (→ 51); controles com 40 px; rótulo do tanque cortado | 169 |
| 0.8.1 | 28/10 | Troca de aba rápida de novo | a 0.8.0 ficou mais lenta (Painel 197 ms): alfa nas imagens e imagens pequenas. Imagens opacas e grandes; Painel em canvas (121 → 13 widgets); `Tiles` num canvas; "Todos os campos" a 5 Hz. Painel 34 ms | 177 |
| 0.9.0 | 05/11 | Mapa que segue o cursor e zoom nos gráficos | pedido com o vídeo do app Traces. Mapa fixo à esquerda; `Sincronia`; seta; modos inteira e seguir; cor pelos pedais; zoom horizontal em todo `GraficoLinhas`; amostras brutas + `decimar`; `linha_em_pedacos` (cursor de 53 → 14 ms); `Tiles` responsivo; `num` sem "-0" | 203 |
| 0.10.0 | 05/11 | Arrastar o mapa e zoom no ponto do mouse | explicação das bolinhas vermelhas ("pneus fora" na legenda); modo **livre**; botão do meio arrasta; roda amplia no ponto do mouse; `ao_mudar_modo`; escala mínima de 0,5 → 0,1 | ~210 |
| 0.11.0 | 06/11 | Estratégia para prova por tempo | `Corrida(duracao_s)`; `enumerar_por_tempo`; `_Tabelas`; `monte_carlo_tempo`; critério do tempo equivalente (o 1º critério, a distância no zero, estava errado); término pela moda de voltas; campos "Prova por" e "Duração (min)" | 227 |
| 0.12.0 | 06/11 | A conta decide quantas paradas | campo "Paradas no máximo" removido; busca por conjunto de pneus + programação dinâmica k-best; sobe paradas até piorar duas vezes (teto 30); prova por tempo reaproveita a busca (saíram `_plano_por_tempo`, `_prefixos`, `_primeira_passagem`); finalistas variadas; descrição curta na tabela; inventário regravado (só perdeu os 2 itens removidos de propósito) | 237 → 238 |
| 0.12.1 | 06/11 | "Mapear limites" perdia a sessão inteira | pergunta "o mapeamento está funcional?": o modo nunca tinha rodado com dado real. **Defeito:** ao encerrar, o detector de box (mais de 10 s abaixo de 60 km/h) marcava as voltas lentas de mapeamento como "box", e o mapa as tirava: a sessão inteira ficava fora ("sem volta inteira livre"). Agora o box que é **só trecho lento** (`so_lento`) não conta numa volta de mapeamento; reabastecer ou trocar pneu continua contando. `mapa.VERSAO` não mudou | 244 |
| 0.13.0 | 09/11 | Pista nova, com o nome dado pelo piloto | pergunta "e a SUGO, ou uma pista que não está na lista?": a Sugo já era reconhecida pela posição, só não estava no campo Pista (`nomes()` agora junta catálogo, traçados da base e as do piloto). **Pista nova:** nome + traçado de uma volta na grade de 16 m (`adicionar_pista`, `dados/pistas_usuario.json`), reconhecida pela posição daí em diante; botão "Nova pista...". **Campo Pista conferido** ao encerrar (antes, campo esquecido gravava a sessão com a pista errada e sobrescrevia a assinatura da certa). `nome_padrao` sem `<>:"/\|?*` (com ":" a sessão ia para um fluxo alternativo do NTFS e sumia da lista). Inventário regravado | 272 |
| 0.14.0 | 09/11 | Pneu digitado e combustível inicial na estratégia | pedidos: digitar pneu e tempo de volta; combustível inicial de 1 a 100 L; "os multiplicadores entram na conta?" — entram (aplicados ao que foi medido no treino; supõem treino a ×1), ficam, e agora isso está escrito. **Pneu digitado** (`modelo_manual`): constante, consumo e σ do treino dos outros pneus. **Combustível inicial**: limita o 1º stint, a sobra desconta da 1ª parada; a ordem passa a importar (cada pneu abre a prova) e a programação dinâmica continua exata (`usado` no custo). Inventário regravado | 297 |
| 0.15.0 | 09/11 | Correções da revisão geral | a revisão de 09/11 (36 sessões por cópia, simulador, monitor ao vivo, interface, robustez) não achou falha que trave ou perca dado; esta versão corrige o que ela achou, cada correção numa cópia isolada do projeto. **Spa/Spa 24h e Monza** pelo trecho próprio de cada variante; **pedaço de volta** não decide a pista; **treino sem consumo** avisa, e "Consumo na prova"; **incidente de várias voltas** fora do ajuste (fora da amostra: −0,14% → +0,58%, a degradação falsa compensava por acaso); **borda cercada** pelos pneus no mapa (+30%/40% na sessão de mapear); **parada medida** (33,4 s) com botão; parada 0 recusada, progresso e **Cancelar**; abas montadas só quando abertas e G-G leve (escolher volta 822 → 538 ms); **números de volta repetidos** pela volta em si; banco estragado solto; "largada" antiga na parada vira box; pacote fora de ordem descartado; simulador a 600/s no Windows; código sem uso removido. Testes da revisão em `tests/` (`test_robustez`, `test_sessoes_reais`). Mapa gravado remontado uma vez (`mapa.MONTAGEM`). Inventário regravado | 368 |
| 0.16.0 | 16/11 | Estratégia por perguntas e mapa de combustível | a aba **por perguntas** (voltas ou tempo, parada obrigatória, pneu obrigatório e permitidos por dureza em listas com caixas, combustível da largada, multiplicadores); **mapa de combustível** marcado por stint e usado pela conta (um pneu num mapa por stint; efeito do mapa medido e estendido aos outros pneus); o **consumo digitado saiu**; motor **2,5× mais rápido** com resultado idêntico (prefixos guardados, `_Plano`) e sorteio que não depende mais da abertura; **corrigir pista** de sessão gravada; barra do pedal no replay em passos de 1% (o jogo manda 254/255). Cada parte numa cópia isolada | 423 |
| 0.17.0 | 16/11 | Estratégia: confiança mínima, voltas digitadas e mapa por pneu | conferido o recurso contra a lista do piloto; entrou o que faltava: o **efeito do mapa não passa de um pneu para outro**; **confiança mínima** (5 voltas e 1/3 do stint mais longo da prova; alta com 12 e 2/3), opção abaixo fica fora e o resultado diz o que falta; **consumo ligado/desligado** identificado e **quanto o tanque dura** informado quando não medido; **voltas digitadas** volta a volta por pneu e mapa; **sem os multiplicadores**; **tempo de parada obrigatório**; **pneus e mapas a considerar** e a tabela **"O que o treino cobre"**; botão "Rotular pneus e mapas..." | 445 |
| 0.18.0 | 23/12 | Combustível ao vivo | cartão no Painel: quanto sobra ou falta para terminar, voltas que o tanque dura, consumo (média das 3 últimas voltas limpas) e voltas até a bandeirada; conta em `gt7/ao_vivo.py`; prova do jogo ou da aba Estratégia. Corrida de 26/10: previu sobra de 2,5 a 4,0 L, terminou com 2,77 L. Simulador com `--corrida` e `--consumo` | 470 |

Há também o commit `e9a1828`, "Dados aprendidos em Suzuka, Spa e Yas Marina
(até 04/11)", só com dados: não sobe versão.

### Pedidos do usuário nesta fase (05–09/11) e como foram atendidos

1. **"Otimize a fluidez, transições entre abas lentas"** → 0.8.1.
2. **Vídeo do Traces: acompanhar o cursor no mapa com boa resolução dos
   limites, zoom horizontal nos gráficos** → 0.9.0.
3. **"O que são as bolinhas vermelhas? Mover o mapa com a roda apertada,
   zoom onde o mouse aponta"** → 0.10.0. As bolinhas marcam onde 2 ou mais
   pneus estavam fora do asfalto e da zebra.
4. **"Estratégia por tempo ou por voltas"** → 0.11.0.
5. **"O usuário só diz o mínimo de paradas e os pneus obrigatórios; quantas
   paradas, o programa calcula"** → 0.12.0.
6. **"Resuma toda a integralidade do programa..."** → este arquivo.
7. **"O recurso de mapeamento da pista está devidamente funcional?"** →
   0.12.1 (não estava: a sessão de mapeamento inteira podia ficar fora do
   mapa).
8. **"Pistas que não estão na lista, como a SUGO: o programa reconhece?
   Se não, implemente adicionar manualmente"** → 0.13.0. A Sugo já era
   reconhecida pela posição, só não aparecia no campo; pista de fato nova
   ganhou o "Nova pista...".
9. **"Inserir o tempo de volta e o pneu manualmente; combustível inicial
   de 1 a 100 L; os multiplicadores de consumo e desgaste entram na
   conta ou são só aprendizado?"** → 0.14.0. Entram (sobre o que foi
   medido no treino, com a tocada dele) e ficaram; a nota da aba diz
   que, treinando com os multiplicadores da prova, é para deixar 1.
10. **"Revisão geral: teste tudo, use as sessões gravadas, só relate"** →
    revisão de 09/11, sem mudar nada; nenhuma falha que trave ou perca
    dado.
11. **"Implemente todas as sugestões, cada uma isolada, testando antes e
    depois na suíte inteira"** → 0.15.0 (cada correção numa cópia do
    projeto; 297 → 368 testes).
12. **"O que falta de recurso? Guarde para a próxima rodada"** → seção 17,
    "Próxima rodada de desenvolvimento".
13. **"A barra do acelerador oscila em 100%, só no replay: é o controle?"**
    → não: no replay o jogo manda 254/255 alternando; ao vivo, com o mesmo
    controle, 255 estável. A barra passou a andar em passos de 1% (0.16.0).
14. **"Estratégia por perguntas (lista suspensa e caixas de marcar), pneus
    obrigatórios e permitidos; o consumo digitado é irrelevante — marcar o
    mapa de combustível do treino; mudar e otimizar o algoritmo"**, mais
    "corrigir pista" e a barra → 0.16.0.
15. **"Antes de testar, quero ter certeza que a estratégia cumpre o
    objetivo"**, com a lista: treino com qualquer pneu e consumo ligado ou
    desligado (identificado); pneu e mapa informados pelo piloto; curva do
    pneu de poucas voltas; voltas ou tempo; paradas e pneus obrigatórios;
    tempo de parada obrigatório; multiplicadores irrelevantes; mapa por
    pneu, sem propagar; vida opcional; autonomia pela telemetria; nível de
    confiança mínimo; pneus e mapas que não valem treinar; stints digitados
    volta a volta → 0.17.0.
16. **"Usar no celular, independente do PC"** → app Android nativo em
    Kotlin, só Android, depois de amadurecer o conceito e a interface no PC
    (seção 17).
17. **"Pode começar" (combustível ao vivo)** → 0.18.0.

---

## 15. Testes automatizados

`python -m unittest discover -s tests -v`: só biblioteca padrão, **470
testes**, ~105 s, passando no 3.14 e no 3.13.
Os testes com Tk abrem janelas reais, escondidas. As sessões são montadas em
memória ou em pastas temporárias. **Só o `test_sessoes_reais.py` lê
`sessoes/`, e só para copiar** as sessões que usa para uma pasta temporária
(`carregar` pode migrar o banco); sem a pasta, os 8 testes dele são pulados.
`GT7_SESSOES_REAIS` aponta outra pasta de origem (útil numa cópia do
projeto, que não tem `sessoes/`).

| Arquivo | Testes | O que protege |
|---|---|---|
| `test_estrategia.py` | 87 | o motor da estratégia |
| `test_ao_vivo.py` | 24 | combustível ao vivo: a conta e o cartão do Painel (0.18.0) |
| `test_ui_estrategia.py` | 36 | a aba Estratégia com Tk real |
| `test_mapa_combustivel.py` | 19 | mapa de combustível: gravação, modelos, o efeito não passa de um pneu para outro, conta escolhendo o mapa, regras por dureza, diálogo de stints (0.16.0, 0.17.0) |
| `test_perguntas_estrategia.py` | 15 | a aba por perguntas, tempo de parada obrigatório, sem multiplicadores (0.16.0, 0.17.0) |
| `test_confianca_estrategia.py` | 15 | confiança mínima, autonomia informada, consumo ligado/desligado, voltas digitadas (0.17.0) |
| `test_treino_estrategia.py` | 8 | "O que o treino cobre" e o botão de rotular (0.17.0) |
| `test_motor_estrategia.py` | 8 | o motor otimizado dá o mesmo de antes; sorteio sem depender da abertura (0.16.0) |
| `test_corrigir_pista.py` | 7 | corrigir a pista de sessão gravada (0.16.0) |
| `test_painel.py` | 4 | barras de pedal em passos de 1% (0.16.0) |
| `test_graficos.py` | 32 | `decimar`, `Sincronia`, gráficos, mapa, aba Voltas |
| `test_pistas_novas.py` | 29 | pistas novas, campo Pista conferido ao encerrar, janela "Nova pista", nome do arquivo |
| `test_tema.py` | 24 | paleta, imagens, tema, Painel leve |
| `test_tracks.py` | 22 | reconhecimento de pista |
| `test_mapa.py` | 22 | mapa acumulado, "Mapear limites", borda cercada, remontagem |
| `test_limites.py` | 18 | piso, bordas, acúmulo, comunidade |
| `test_box.py` | 15 | boxes, marcações, parada medida |
| `test_csv.py` | 13 | CSV da sessão e da barra |
| `test_session.py` | 13 | parciais, largada, tanque, arquivo estragado |
| `test_numeros_repetidos.py` | 12 | números de volta repetidos (0.15.0) |
| `test_replay.py` | 10 | gravação de replay |
| `test_robustez.py` | 10 | protocolo, Salsa20, gravador, banco, voltas degeneradas, estratégia sorteada (0.15.0) |
| `test_sessoes_reais.py` | 8 | as sessões reais, por cópia (0.15.0) |
| `test_simulador.py` | 6 | compasso de envio do simulador (0.15.0) |
| `test_abas.py` | 5 | abas montadas só quando abertas, G-G leve (0.15.0) |
| `test_cliente.py` | 4 | pacote fora de ordem (0.15.0) |
| `test_ui_inventario.py` | 4 | nada da interface sumiu |

**Lista completa, por arquivo e classe:**

- **`test_estrategia.py`**
  - `CenarioDasFotos` (o cenário de 25/10, resposta conhecida):
    - `modelos_saem_das_voltas`;
    - `melhor_estrategia_e_dois_stints_de_macio`;
    - `tempo_determinista_bate_com_a_conta_a_mao`;
    - `monte_carlo_bate_com_a_conta_a_mao`;
    - `espelho_empata`;
    - `parada_cara_inverte_a_escolha`.
  - `TempoDeParadaETemposExtras`:
    - `parada_entra_com_o_valor_informado`;
    - `detalhamento_opcional_da_parada`;
    - `extra_uma_vez_na_prova`, `extra_por_volta`, `extra_por_parada`;
    - `extras_somam`, `extra_negativo_e_permitido`;
    - `modo_invalido`;
    - `desvio_do_extra_alarga_a_faixa`;
    - `extras_mudam_a_escolha`.
  - `QuedaEVidaDoPneu`: `queda_acumulada`, `vida_do_pneu_limita_o_stint`,
    `tanque_limita_o_stint`.
  - `Regulamento`:
    - `livre_usa_so_o_mais_rapido`;
    - `um_pneu_obrigatorio`, `dois_pneus_obrigatorios`;
    - `paradas_obrigatorias`, `regras_combinadas`;
    - `obrigatorio_sem_treino_explica`;
    - `paradas_que_nao_cabem`;
    - `maximo_menor_que_minimo_vale_o_minimo`.
  - `SessoesETreino`:
    - `compostos_de_sessoes_diferentes`, `mesmo_composto_em_duas_sessoes`,
      `uma_sessao_continua_funcionando`;
    - `consumo_medido`;
    - `volta_excluida_nao_entra_mas_conta_idade`;
    - `pico_isolado_fica_fora_e_e_explicado`,
      `desgaste_progressivo_nao_e_pico`,
      `pneu_despencando_no_fim_nao_e_pico`, `oscilacao_normal_nao_e_pico`;
    - `sem_rotulo_nao_vira_modelo`;
    - `forma_forcada_que_nao_cabe_cai_para_constante`;
    - `diagnostico_separa_pendencia_de_sugestao`.
  - `RegressoesDoAjuste`:
    - `um_stint_nao_separa_pneu_de_combustivel`,
      `cargas_diferentes_separam`;
    - `extrapolacao_nao_despenca`;
    - `enumeracao_nao_fica_so_no_primeiro_composto`;
    - `semente_reproduz`.
  - `ParadasDecididasPelaConta` (0.12.0):
    - `igual_a_forca_bruta`: 25 casos sorteados contra `_forca_bruta`;
    - `desgaste_forte_pede_mais_paradas`,
      `sem_desgaste_nao_inventa_paradas`;
    - `minimo_do_regulamento_vale_sem_teto`;
    - `prova_longa_e_rapida`;
    - `por_tempo_tambem_decide`;
    - `finalistas_variadas`.
  - `ProvaPorTempo` (0.11.0):
    - `sem_parada_conta_as_voltas`, `prova_mais_curta_que_uma_volta`;
    - `candidatas_terminam_nas_voltas_planejadas`;
    - `mesmas_voltas_vence_quem_termina_antes`, `uma_volta_a_mais_vence`;
    - `parada_logo_antes_do_fim_custa_a_parada`;
    - `vida_do_pneu_obriga_paradas`;
    - `extras_entram_onde_acontecem`;
    - `paradas_obrigatorias_acontecem`, `pneu_obrigatorio`;
    - `nada_cabe_explica`;
    - `monte_carlo_por_tempo`;
    - `resumo_e_duracao`.
  - `PneuDigitado` (0.14.0):
    - `e_constante_e_sem_incerteza_de_ajuste`;
    - `no_lugar_do_treino_da_a_mesma_conta`;
    - `so_pneus_digitados`;
    - `queda_vida_e_desgaste_valem_para_o_digitado`;
    - `obrigatorio_digitado_conta`.
  - `CombustivelInicial` (0.14.0):
    - `sem_ele_nada_muda`, `maior_que_o_tanque_fica_no_tanque`;
    - `limita_o_primeiro_stint`, `a_ordem_passa_a_importar`;
    - `que_nao_da_uma_volta_explica`;
    - `sobra_desconta_do_abastecimento`;
    - `tanque_cheio_pesa_quando_o_ajuste_separa`;
    - `igual_a_forca_bruta` (todas as sequências, 10 casos);
    - `prova_por_tempo`, `digitado_sem_consumo_avisa`.
  - `ConsumoNaProva` (0.15.0):
    - `consumo_da_prova_vale_no_lugar_do_medido`;
    - `consumo_da_prova_tambem_vale_para_o_treino_com_consumo`;
    - `treino_sem_consumo_avisa`.
  - `AvisoECancelamento` (0.15.0): `aviso_conta_as_etapas_e_nao_muda_a_conta`,
    `aviso_falso_cancela`, `prova_por_tempo_tambem_avisa`.
  - Em `SessoesETreino` (0.15.0): `incidente_de_varias_voltas_fica_fora`,
    `tanque_esvaziando_e_pneu_esquentando_nao_sao_incidente`.
- **`test_graficos.py`**
  - `Decimar`:
    - `interpolar`;
    - `poucos_pontos_vem_todos_com_as_pontas_exatas`;
    - `muitos_pontos_ficam_com_os_picos`;
    - `zero_sem_sinal`;
    - `janela_fora_dos_dados`.
  - `Sincronia`:
    - `limites_e_tudo`;
    - `ampliar_avisa_todos_e_mede_o_zoom`;
    - `varios_zooms_seguidos_redesenham_uma_vez`;
    - `preso_dentro_dos_dados_e_com_largura_minima`;
    - `zoom_mantem_a_ancora_no_lugar`;
    - `deslocar`;
    - `cursor_vai_para_todos_e_os_mortos_saem`.
  - `Graficos`:
    - `cursor_de_um_aparece_nos_dois`;
    - `arrastar_amplia_o_trecho_e_duplo_clique_volta`;
    - `roda_com_ctrl_amplia_no_mouse_e_nao_rola_a_pagina`;
    - `com_zoom_a_linha_nao_vaza_do_grafico`;
    - `linha_em_pedacos`;
    - `x_fora_de_ordem_e_ordenado`;
    - `sozinho_tambem_amplia`.
  - `Mapa`:
    - `seguindo_o_carro_fica_no_centro`;
    - `bordas_com_boa_resolucao_no_modo_seguir`;
    - `zoom_do_mapa_tem_limites_e_passa_a_seguir`;
    - `mouse_no_tracado_move_o_cursor`;
    - `roda_amplia_no_ponto_do_mouse`, `roda_seguindo_continua_seguindo`;
    - `arrastar_com_o_botao_do_meio_solta_o_mapa`,
      `arrastar_da_pista_inteira_mantem_o_desenho`;
    - `com_o_mapa_solto_o_mouse_no_tracado_move_o_cursor`;
    - `legenda_explica_os_circulos`;
    - `sem_cursor_a_seta_some`.
  - `AbaVoltas`: `graficos_e_mapa_ligados_com_as_amostras_brutas`,
    `cores_dos_pedais`.
  - O `after_idle` é trocado por uma fila (`ocioso()`) para testar "um
    redesenho por ciclo".
- **`test_tema.py`**
  - `Paleta`: `contraste_do_texto` (WCAG 2.1), `cores_bem_formadas`,
    `o_azul_e_o_da_paleta_dos_graficos`.
  - `Imagens`:
    - `png_valido`;
    - `atalho_igual_ao_calculo_pixel_a_pixel`;
    - `cantos_transparentes_e_miolo_opaco`;
    - `caixa_marcada_tem_o_visto`;
    - `geracao_rapida`;
    - `opaca_e_a_transparente_composta_sobre_o_fundo`;
    - `caixa_opaca`.
  - `Aplicar`:
    - `tema_ligado_e_estilos_existem`, `aplicar_duas_vezes_nao_quebra`;
    - `fontes_existem`;
    - `bolinha_guardada_por_cor`;
    - `imagens_opacas`;
    - `cantos_do_cartao`;
    - `faixa_de_numeros_num_canvas_so`.
  - `PainelMaisLeve`:
    - `painel_nao_reescreve_o_que_nao_mudou`;
    - `painel_mostra_os_valores`;
    - `painel_com_poucas_janelas` (no máximo 15 widgets);
    - `cartao_estica_as_barras_e_prende_a_marcha`;
    - `so_a_aba_visivel_e_atualizada`;
    - `barras_enchem_o_trilho_todo`;
    - `conta_giros_acende_por_faixa`.
- **`test_ui_estrategia.py`** (`PainelDaEstrategia`, com Tk real):
  - pneus e sessões:
    - `sessao_aberta_sozinha_so_tem_o_macio`;
    - `outra_sessao_traz_o_outro_pneu`;
    - `mesma_pista_aparece_primeiro`;
  - campos:
    - `campos_viram_a_corrida`;
    - `pneus_obrigatorios`;
    - `extra_removido_nao_conta`;
    - `campo_invalido_diz_qual`;
  - cálculo: `calculo_completo_na_tela`;
  - memória por pista:
    - `valores_digitados_voltam_na_mesma_pista`;
    - `outra_pista_tem_os_proprios_valores`;
    - `memoria_estragada_nao_impede_a_aba`;
  - `tanque_do_carro_preenche_o_campo`;
  - prova por tempo:
    - `prova_por_tempo_vira_a_corrida`;
    - `duracao_invalida_diz_qual`;
    - `calculo_por_tempo_na_tela`;
    - `tipo_e_duracao_ficam_guardados`;
    - `preferencia_antiga_e_por_voltas`;
  - `erro_de_regulamento_aparece`;
  - paradas:
    - `nao_pede_maximo_de_paradas`;
    - `descricao_curta_cabe_na_tabela`;
    - `preferencia_antiga_com_maximo_e_ignorada`;
    - `a_conta_decide_quantas_paradas`.
  - combustível inicial e pneu digitado (0.14.0):
    - `combustivel_inicial_vira_a_corrida`;
    - `formatos_de_tempo_de_volta`;
    - `pneu_digitado_entra_na_tabela_e_na_corrida`;
    - `consumo_vazio_usa_o_do_treino`;
    - `digitado_no_lugar_do_treino_da_a_conta_das_fotos`;
    - `digitado_com_treino_do_mesmo_pneu_diz_qual`;
    - `tempo_invalido_diz_qual`, `linha_removida_sai_da_conta`;
    - `digitados_e_combustivel_ficam_guardados`;
    - `sem_sessao_so_com_pneus_digitados`.
  - 0.15.0: `consumo_na_prova_vira_a_corrida`, `parada_zero_e_recusada`,
    `cancelar_no_meio_do_calculo` (roda o `mainloop`: o `after` da thread
    da conta só anda com ele).
- **`test_tracks.py`**
  - `Catalogo`:
    - `road_atlanta_pelas_medianas`;
    - `road_atlanta_com_os_numeros_ruins_do_log`;
    - `autopolis`;
    - `reta_maior_que_o_catalogo_ainda_conta_contra`.
  - `ContarCurvas`:
    - `apices_proximos_sao_uma_curva`;
    - `curva_na_linha_de_chegada_conta_uma_vez`;
    - `curvas_separadas_continuam_separadas`;
    - `sem_curvas`.
  - `CatalogoInteiro`: `comprimento_com_casa_decimal_nao_some`,
    `grafias_de_fontes_diferentes`.
  - `PelaPosicao`:
    - `celula_trunca_para_zero_como_no_gt_telemetry`;
    - `todos_os_tracados_se_reconhecem`;
    - `road_atlanta_com_desvio_de_tracado`;
    - `tracado_curto_nao_se_confunde_com_o_longo`;
    - `ao_contrario_vira_a_versao_reverse_do_catalogo`;
    - `sentidos_opostos_no_mesmo_lugar`;
    - `ao_contrario_sem_versao_invertida_nao_e_aceito`;
    - `variantes_quase_iguais_decididas_pelo_trecho_proprio` (0.15.0; no
      lugar de `variantes_quase_iguais_pedem_confirmacao`);
    - `desempate_nunca_aceita_o_traçado_errado` (0.15.0);
    - `pedaco_de_volta_nao_vira_o_tracado_curto`,
      `um_pedaco_junto_de_uma_volta_inteira_nao_atrapalha` (0.15.0);
    - `pouco_dado_nao_decide`.
  - O módulo aponta `PISTAS_USUARIO` para um arquivo que não existe: só a
    base conta.
- **`test_pistas_novas.py`** (0.13.0; tudo em pasta temporária)
  - `PistasNovas`:
    - `fora_da_base_nao_e_reconhecida_ate_ser_adicionada`;
    - `sessao_seguinte_com_outro_tracado_continua_reconhecida`;
    - `ao_contrario_nao_e_aceita`;
    - `so_o_nome_entra_na_lista_sem_reconhecer`;
    - `nome_da_base_nao_vira_pista_nova`;
    - `sugo_esta_na_lista_e_o_nome_curto_acha_ela`;
    - `lista_sem_nomes_repetidos`;
    - `pistas_da_base_continuam_reconhecidas`;
    - `celulas_sem_vaivem`;
    - `volta_fechada_nao_repete_a_largada_no_fim`;
    - `ja_tem_tracado_so_troca_com_substituir`;
    - `volta_curta_nao_vira_tracado`;
    - `remover_guarda_o_tracado_em_removidas`;
    - `arquivo_ilegivel_nao_e_sobrescrito`;
    - `falha_ao_gravar_sobe_e_vai_para_o_log`;
    - `mapa_confere_a_sessao_contra_o_tracado_da_pista_nova`.
  - `NomeDoArquivo`: `nome_de_pista_vira_nome_de_arquivo_valido`.
  - `AoEncerrarASessao` (o `_detectar_pista` de verdade num monitor falso):
    - `nome_novo_digitado_vira_pista_nova_com_o_tracado`;
    - `nome_novo_recusado_fica_so_na_sessao`;
    - `pista_adicionada_antes_aprende_sem_perguntar`;
    - `sessao_seguinte_reconhece_sozinha`;
    - `campo_esquecido_com_a_pista_anterior`;
    - `campo_com_a_pista_anterior_mantida_se_o_piloto_quiser`;
    - `nome_curto_de_pista_da_base_vira_o_nome_da_base`;
    - `pista_da_base_certa_nao_pergunta_nada`.
  - `JanelaNovaPista` (o monitor de verdade):
    - `com_a_sessao_aberta_guarda_o_tracado_e_a_pista_da_sessao`;
    - `sem_sessao_guarda_so_o_nome`;
    - `nome_que_ja_esta_na_lista`.
  - Em `AoEncerrarASessao` (0.15.0): `spa_com_o_campo_no_24h_pergunta` (as
    voltas do traçado normal com o campo em "Spa 24h").
- **`test_limites.py`**
  - `Piso`: `letra_g_e_fora_da_pista` (a regressão da 0.3.0),
    `sessao_antiga_recalcula_fora`, `tipo_da_troca`.
  - `Eventos`: `pneu_direito_na_reta`, `parado_nao_gera_ponto`.
  - `Bordas`:
    - `largura_medida_numa_pista_circular`;
    - `so_a_linha_da_zebra_vira_borda_mais_a_zebra`;
    - `ponto_do_lado_errado_e_ignorado`;
    - `lacuna_curta_preenchida_longa_nao`;
    - `resumo`.
  - `Acumulo`: `soma_e_nao_duplica`, `sem_pista_nao_grava`.
  - `Comunidade` (sem rede, `baixar` falso):
    - `nomes_que_diferem_so_na_escrita`;
    - `so_entram_borda_e_troca_de_piso`;
    - `importa_uma_vez_e_guarda_a_fonte`;
    - `nome_do_catalogo_daqui_acha_o_deles`;
    - `pista_sem_levantamento`;
    - `juntar_nao_conta_duas_vezes`.
- **`test_mapa.py`** (pista circular sintética com zebra e pit lane)
  - `Projecao`: `segue_a_volta_e_marca_o_que_esta_longe`,
    `eventos_so_entre_amostras_validas`.
  - `Montagem`:
    - `sessoes_se_completam`;
    - `estimada_nunca_fica_por_dentro_da_faixa`;
    - `volta_de_box_so_entra_onde_concorda`;
    - `volta_livre_fora_da_linha_e_descartada`;
    - `outra_pista_e_sentido_contrario_ficam_de_fora`;
    - `referencia_nao_vem_de_sessao_de_mapeamento`;
    - `ponto_de_borda_que_destoa_sai`;
    - `importado_so_onde_nao_ha_medida_propria`.
  - `Gravacao`:
    - `contribuir_uma_vez_e_refazer_se_a_sessao_muda`;
    - `corredor_para_o_desenho_e_remover`;
    - `varrer_junta_as_sessoes_gravadas_da_pista`.
  - `MapearLimites` (0.12.1, regressão do box nas voltas lentas):
    - `trecho_lento_nao_tira_a_volta_de_mapeamento`;
    - `volta_lenta_fora_do_mapeamento_continua_box`;
    - `mapeamento_que_reabasteceu_passou_pelo_box`;
    - `encerrar_pelo_monitor_nao_marca_box_e_a_sessao_entra`;
    - `fora_do_mapeamento_o_monitor_marca_o_trecho_lento`.
  - `BordaCercada` (0.15.0): `montado_na_borda_de_fora_cerca_a_borda`,
    `medida_pela_troca_de_piso_continua_valendo`,
    `longe_da_borda_nada_e_cercado`.
  - Em `Gravacao` (0.15.0): `mapa_montado_por_versao_antiga_e_remontado_uma_vez`.
- **`test_csv.py`**
  - `ExportarCsv`:
    - `sessao_inteira_uma_linha_por_amostra`;
    - `valores_voltam_iguais`;
    - `so_as_voltas_escolhidas_com_marcacoes`;
    - `nenhuma_volta_nao_cria_arquivo`;
    - `falha_nao_deixa_arquivo_pela_metade`;
    - `sessao_lida_do_arquivo_sai_igual`.
  - `BotaoSalvarCsv` (com `_ThreadNaHora`):
    - `erro_ao_salvar_aparece`;
    - `volta_do_menu`;
    - `sem_selecao_salva_a_sessao_inteira_sem_perguntar`;
    - `cancelar_no_dialogo_nao_grava`;
    - `menu_sem_volta_selecionada_avisa`;
    - `sem_sessao_avisa`.
  - `GravarCsvDaBarra`: `grava_todo_pacote_que_chega`.
- **`test_session.py`**
  - `VoltasParciais`:
    - `volta_de_saida_do_box_e_parcial`;
    - `saida_pelo_limitador_a_95_por_cento`;
    - `volta_completa_com_variacao_normal_fica`;
    - `pedacos_curtos_nao_puxam_a_mediana`;
    - `pedaco_curto_continua_parcial`.
  - `Largada`:
    - `volta_1_de_corrida_sai_das_contas`;
    - `fora_de_corrida_a_volta_1_vale`;
    - `volta_que_comeca_parada`;
    - `reincluir_a_mao_e_respeitado`.
  - `Tanque`: `capacidade_vem_do_pacote_e_e_gravada`,
    `eletrico_nao_tem_tanque`, `sessao_antiga_abre_sem_tanque`.
  - `ArquivoEstragado` (0.15.0): `falha_e_solta_o_arquivo` (o banco que
    falhou ao abrir pode ser apagado).
- **`test_replay.py`** (pacotes iguais aos do CSV de 28/10)
  - `GravaReplay`:
    - `replay_grava_as_voltas_com_o_tempo_do_jogo`;
    - `telas_paradas_ficam_de_fora`;
    - `pausa_nao_vira_buraco_no_tempo_da_volta`;
    - `replay_que_recomeca_encerra_sem_repetir_voltas`;
    - `rebobinar_dentro_da_volta_corta_em_parciais`.
  - `AoVivoEReplay`:
    - `aberta_na_pista_e_depois_replay_fica_so_o_replay`;
    - `volta_inteira_ao_vivo_e_depois_replay_encerra`;
    - `ao_vivo_continua_como_antes`;
    - `fiapo_de_volta_nao_vira_volta`.
  - `FechaSozinho`: `uma_volta_so_e_salva`.
- **`test_box.py`**
  - `Boxes`:
    - `parada_e_entrada`;
    - `so_o_trecho_lento_fica_marcado_como_tal` (0.12.1);
    - `entrada_nao_corta_o_stint`;
    - `deteccao_fica_no_cache_da_volta`;
    - `parada_logo_depois_da_linha_nao_e_largada`.
  - `MarcacoesEModelo`:
    - `volta_marcada_reincluida_fica_fora_do_modelo_do_pneu`;
    - `incluir_todas_respeita_as_marcacoes`.
  - `MenuDaVolta`: `rotulo_diz_se_marca_ou_desmarca`.
  - `LargadaAntigaNaParada` (0.15.0):
    `largada_na_volta_da_parada_vira_box`, `largada_da_volta_1_fica`,
    `largada_posta_a_mao_numa_volta_sem_parada_fica`.
  - `TempoDaParadaMedido` (0.15.0): `entrada_mais_parada_menos_duas_tipicas`,
    `mapeamento_nao_e_parada`, `sem_parada_nao_mede`,
    `a_aba_estrategia_sugere_e_o_botao_preenche`.
- **`test_numeros_repetidos.py`** (0.15.0; a corrida do `test_box` e mais
  dez voltas 1 a 10 depois do contador reiniciar)
  - `Nomes`: `sem_repeticao_nada_muda`, `com_repeticao_vem_a_posicao`.
  - `SoAsRepetidas`: `so_as_voltas_zero_ganham_a_posicao`,
    `stint_e_grafico_pelo_numero`.
  - `Stints`: `parada_nao_corta_a_outra_volta_de_mesmo_numero`,
    `rotulos_distintos`, `sem_repeticao_rotulo_de_sempre`,
    `contador_que_volta_dentro_do_stint`.
  - `Termica`: `media_usa_as_duas_voltas_de_mesmo_numero`,
    `sem_repeticao_eixo_pelo_numero`.
  - `RelatorioHTML`: `uma_so_melhor_volta`.
  - `Telas`: `aba_voltas_e_lista_do_monitor`.
- **`test_robustez.py`** (0.15.0; tudo que o programa grava vai para pasta
  temporária)
  - `Protocolo`: `pacotes_do_simulador_decifram_nos_quatro_tipos`,
    `lixo_e_pacote_truncado_so_viram_decode_error`.
  - `Salsa20`: `igual_ao_pycryptodome` (pulado sem ele).
  - `Gravador`: `pacotes_fora_de_ordem_e_duplicados` (mesmas voltas que em
    ordem), `pausa_teleporte_e_contador_que_reinicia`.
  - `Banco`: `salvar_e_carregar_devolvem_a_mesma_sessao`,
    `importar_duas_vezes_nao_sobrescreve`.
  - `VoltasDegeneradas`: `vazia_uma_amostra_parada_e_nan_nao_quebram`.
  - `EstrategiaSorteada`: `invariantes` (60 provas sorteadas: soma das
    voltas, paradas = stints − 1, mínimo de paradas, obrigatórios, média
    dentro de p5–p95, stint dentro do teto),
    `parada_mais_cara_nunca_pede_mais_paradas`.
- **`test_sessoes_reais.py`** (0.15.0; por cópia, pulado sem `sessoes/`)
  - `CorridaDeRoadAtlanta`: `modelo_do_treino_preve_a_corrida_do_outro_dia`
    (25/10 → 26/10: erro médio < 1,5%, RMSE < 1,5 s; medido +0,58% e
    0,98 s), `stints_e_parada_medida` (voltas 2 a 13 e 14 a 27; parada de
    33,4 s).
  - `ReconhecimentoDaPista`: `cada_pista_reconhecida_pelas_voltas`,
    `spa_de_04_11_e_o_tracado_normal`, `volta_cortada_nao_vira_outra_pista`.
  - `MapaDeSuzuka`: `a_ordem_das_sessoes_nao_muda_o_mapa`,
    `mapear_limites_cerca_a_borda`.
- **`test_simulador.py`** (0.15.0) — `Compasso`: `antes_da_hora_nao_manda`,
  `na_hora_manda_um`, `um_tique_do_windows_a_600_hz_vira_rajada_de_10`,
  `rajada_tem_teto`, `muito_atrasado_recomeca_sem_despejar`,
  `taxa_media_bate_com_o_pedido`.
- **`test_abas.py`** (0.15.0, monitor de verdade em pasta temporária)
  - `AbasMontadasSoQuandoAbertas`: `monta_so_a_aba_aberta`,
    `sessao_nova_suja_todas_de_novo`,
    `compatibilidade_com_quem_marca_tudo_sujo`.
  - `DiagramaGGLeve`: `pontos_sobrepostos_viram_um`,
    `pontos_separados_aparecem_todos`.
- **`test_cliente.py`** (0.15.0) — `OrdemDosPacotes`:
  `atrasado_e_repetido_nao_chegam_ao_gravador`, `em_ordem_nada_muda`,
  `jogo_recomecando_a_contagem_vale_como_fluxo_novo`,
  `buraco_conta_uma_vez`.
- **`test_ui_inventario.py`** (`InventarioDaInterface`):
  - `nada_sumiu`;
  - `nenhum_erro_nos_callbacks`;
  - `todos_os_dialogos_abriram`;
  - `todo_botao_tem_comando`.

**Inventário da interface** (`tests/ui_inventario.py` +
`tests/dados/inventario_ui.json`):

- monta o monitor de verdade com uma sessão sintética;
- abre as 8 abas e os diálogos;
- anota botões (e se têm comando), caixas, listas, campos, abas, colunas,
  os itens do menu da volta, textos fixos (inclusive os desenhados em
  canvas, pelas etiquetas `rotulo` e `led`) e quantos gráficos de cada tipo
  há;
- o teste exige que **nada do inventário gravado suma**;
- regravado pela última vez na 0.12.0, depois de conferir que só saíram
  "Paradas no máximo:" e a nota antiga.

**Sem teste automático:**

- a captura ao vivo do console de verdade;
- a IA;
- o relatório HTML (conferido à mão);
- o desenho visual (conferido em capturas de tela);
- o simulador em si.

---

## 16. Defeitos conhecidos e limitações

Nada do que está abaixo quebra o programa. É o que se sabe que está
impreciso, aproximado ou faltando.

### Estratégia

1. **Prova por tempo supõe o piloto na liderança:** a prova acaba na
   primeira passagem dele depois do zero. Atrás do líder, cruzar a linha
   logo depois do zero ainda dá mais uma volta. A tela avisa.
2. **Num sorteio rápido, uma parada planejada pode não acontecer** (o tempo
   acaba antes). Isso é proposital e documentado, mas faz a distribuição de
   voltas e de paradas variar entre sorteios.
3. **Combustível do último stint na prova por tempo:** vai com 1 volta de
   sobra, como os outros. Não há margem configurável.
4. **A ordem dos stints é tratada como indiferente.** Isso é exato com o
   tempo de parada único (o caso da tela). Com o detalhamento opcional de
   reabastecimento (`reabastece_l_por_s`, que **não** está exposto na
   tela), o custo da parada depende do combustível do stint seguinte, e a
   ordem passa a pesar um pouco. A busca usa a ordem do conjunto, então o
   resultado é aproximado nesse caso.
5. **Regra de parada da busca** ("duas contagens piores seguidas"): é uma
   heurística. Bate com a força bruta nos 25 casos testados, mas uma curva
   de tempo × paradas que não seja convexa poderia, em tese, esconder um
   ótimo mais adiante.
6. **Monte Carlo de 4 a 7 s** em provas longas ou com muitos pneus (prova de
   90 min: 7,2 s).
7. **Validação fora da amostra: um caso só.** O treino de 25/10 prevendo
   a corrida de 26/10 (Road Atlanta) erra +0,58% no total (24 voltas
   limpas, RMSE 0,98 s; é teste automático em `test_sessoes_reais.py`).
   Antes da 0.15.0 errava −0,14%, mas por coincidência: a degradação falsa
   do treino compensava a corrida ter sido um pouco mais lenta. Um caso só
   não diz quanto o modelo erra em geral.
8. **Modelo exige pneus rotulados:** a sessão de Yas Marina (03/11) não tem
   rótulos, então a estratégia não tem modelo para ela.
9. **Achado de 12/09:** 5 voltas de treino dão a estratégia errada; 15 dão
   a certa. Com pouco treino, a conta avisa mas calcula.

### Mapa e pista

10. **Corredor de Yas Marina estreito:**
    - só 8% das bordas são medidas;
    - a comunidade não tem levantamento (`bundle: null`);
    - a faixa sai com 3,4 a 3,8 m em trechos, com o carro rente à borda
      estimada;
    - melhora com mais sessões ou com o modo "Mapear limites".
11. **~2 px de arredondamento** no zoom do mapa com a roda, depois de uns 9
    cliques: o ponto sob o mouse desliza um pouco.
12. **Pista inteira com o mapa estreito** (~360 px): o asfalto do mapa
    acumulado fica tão fino que praticamente some. Para ver o asfalto e as
    bordas, use "Seguir o carro" ou o zoom.
13. **Reconhecimento pela posição:** 3 dos 85 traçados pedem confirmação
    (eram 14 até a 0.14.0). Sessão sem nenhuma volta inteira não decide
    sozinha (só pedaços de volta). Sugo não está no `course.csv` (desde a
    0.13.0 aparece no campo Pista mesmo assim). Brands Hatch Indy percorrido
    ao contrário é aceito com o nome do sentido normal (já era assim antes;
    o jogo não tem essa pista ao contrário).
    - **As 4 sessões de Spa de 04/11 com 3 voltas continuam gravadas como
      "Spa 24h Layout"**, mas são do traçado normal: o programa não muda o
      nome gravado sozinho. Corrigir o campo Pista delas tira a mistura do
      mapa de Spa.
    - Pista nova (0.13.0): o traçado é uma volta só do piloto. Percorrida
      ao contrário, não vira versão invertida (pede confirmação); e uma
      variante nova quase igual a uma da base pode não ter folga e pedir
      confirmação, como as 14 acima.
14. **Simulador com pista do catálogo:** o desenho não é o do circuito real
    (o catálogo não tem geometria).

### Protocolo e captura

15. **Campos sem significado conhecido:**
    - 0xD4–0xF3: sempre 0;
    - 0x154 (`unknown_float_11`): varia, sem nome; nenhum teste em piso
      fora do asfalto.
16. **Descoberta automática do console por broadcast:** não foi feita. O IP
    é digitado.
17. **O LED "Na pista (ao vivo)"** fica apagado no replay. Não é defeito: é
    o jogo.

### Interface e desempenho

18. **Troca para as abas Sessão e Estratégia** ainda leva ~100–130 ms, por
    causa da tabela `Treeview` (~35 ms) e dos controles de cantos redondos.
    Cantos retos economizariam 10–15 ms, mas o visual foi mantido.
19. **Montar o Relatório** ainda leva 1,1 a 1,8 s numa sessão grande (os
    gráficos), na primeira vez que a aba é aberta depois de escolher a
    sessão. Voltas ~0,4 s, Estratégia ~0,2 s, comparação ~0,7 s.

### Texto desatualizado (inofensivo, conhecido)

20. **CHANGELOG, entrada "05–08/09 — Base":** diz que `~` e `C` não vêm em
    replay. É falso, e a 0.6.1 corrigiu com medição. A entrada antiga ficou
    como histórico.
21. **Comentário em `session.py`:** na lista `CHANNELS`, o canal `surface`
    diz "(T/C/D)". O certo é T/C/**G**. Só o comentário está errado; o
    código usa `rodas_fora` corretamente.
22. **O CHANGELOG da 0.12.0 diz 237 testes,** mas naquela versão a bateria
    rodava 238 (conferido em 06/11/2026, nos dois Pythons). Na 0.12.1 eram
    244; na 0.13.0, 272; na 0.14.0, 297; na 0.15.0, 368; na 0.16.0, 423; na 0.17.0, 445; na 0.18.0, 470.
23. **Sessões de simulador antigas** (antes da correção do `sway`, set/2026)
    mostram balanço sem sentido. Regravar se for usá-las.

### IA (parada)

24. Os modelos citados (`claude-sonnet-4-6` e `claude-opus-5`) são os de
    setembro. **Não migrar sem pedido.**

### Fora do programa

25. Uma pasta vazia **`C:\JOSELU~1`** foi criada por engano numa sessão
    anterior. O usuário pode apagá-la.

---

## 17. Pendências e próximos passos

### Próxima rodada de desenvolvimento (combinada em 09/11/2026)

Depois da 0.15.0 o piloto perguntou o que falta de recurso, comparado ao
que ferramentas de telemetria costumam ter, e pediu para guardar a resposta
para a próxima rodada. A análise **depois** da sessão está completa; o que
falta é ajuda **durante** a corrida: na pista, o Painel mostra só os números
crus (velocidade, RPM, pedais, pneus) e não usa nada do que o programa já
calcula. Esforço estimado entre parênteses.

**Durante a pilotagem — nesta ordem (as duas primeiras são a recomendação
para começar: usam contas que o programa já faz e mudam a decisão na hora em
que ela é tomada):**

1. **Combustível ao vivo** — FEITO na 0.18.0; falta conferir com o
   console ligado (inclusive o que o `total_laps` traz numa corrida por
   tempo). Era (pequeno): consumo médio das últimas voltas
   limpas, voltas que o tanque aguenta e se dá para terminar a prova
   ("faltam 2,3 L" / "sobram 1,1 L"). Duração da prova: o `total_laps` que
   o jogo manda numa corrida, ou a prova da aba Estratégia. Mesma conta de
   combustível da estratégia.
2. **Delta ao vivo** (médio): diferença para a melhor volta (da sessão ou
   uma de referência), pela distância na volta, com número e barra
   verde/vermelha no Painel. A tabela tempo × distância da referência é
   montada uma vez, ao fechar a volta (`analysis.reamostrar`, como no delta
   acumulado da aba Comparar); por pacote, só uma busca binária. A tela
   atualiza na cadência do Painel, nunca por pacote (laço de 60 Hz).
3. **Volta fantasma** (médio): a referência desenhada no mapa junto com o
   carro, mostrando onde ganha e onde perde. Usa a mesma tabela do item 2.
4. **Exportar para MoTeC i2** (médio): abre as voltas no programa de
   análise usado por equipes. O formato `.ld` não é documentado pela MoTeC;
   o que existe para escrevê-lo é de terceiros — conferir a licença antes de
   aproveitar qualquer código (o piloto não aceita quebra de direito
   autoral).

**Depois, sem ordem fixa:**

5. **Avisos falados** (pequeno): "combustível para 3 voltas", "box nesta
   volta", sem tirar o olho da TV. O Windows fala sem dependência nova
   (System.Speech, num processo ou thread à parte) — confirmar com o piloto
   antes. Só em evento, nunca por pacote; com botão para desligar.
6. **Estratégia ao vivo** (grande): o plano escolhido na aba Estratégia
   contra o que está acontecendo — voltas e combustível do stint, aviso
   "box nesta volta", e recálculo das voltas que faltam (prova encurtada,
   combustível a bordo) se o consumo ou o ritmo fugir do previsto. Depende
   dos itens 1 e 5.
7. **Painel no celular ou tablet** (médio): o painel numa página servida na
   rede de casa (`http.server` da biblioteca padrão, só leitura), para uma
   tela ao lado da TV. Só a rede local. Não é o app: precisa do PC ligado; o
   app Android nativo vem depois (abaixo), mas esta página já serve para
   experimentar a tela pequena.

**Análise depois da sessão:**

8. **Faixa de dispersão:** todas as voltas sobrepostas à melhor, mostrando
   em que curva o piloto é inconsistente.
9. **Biblioteca de voltas de referência** com busca por carro e pista
   (alimenta os itens 2 e 3). Já dá para capturar com "Uma volta só" +
   marcação "referência".
10. **Ficha de acerto:** o acerto digitado por sessão (asa, suspensão,
    relação; o jogo não o manda) e qual mudança rendeu tempo. Tabela nova
    por migração, sem quebrar `.db` antigo.

**Integração:**

11. **Descoberta do console por broadcast:** achar o PS5 na rede sem
    digitar o IP.

**O que o GT7 não manda** (nenhuma ferramenta faz sem ler a imagem da
tela): distância e posição dos rivais, desgaste real do pneu (o programa
estima pelo tempo de volta), dano, temperatura da pista e clima, acerto do
carro.

### Depois: app Android nativo, em Kotlin (combinado em 16/11/2026)

O piloto quer usar o programa em qualquer lugar, com o PC desligado ou
longe. Ficou decidido:

- **Só Android** (iPhone fora dos planos), **app nativo**, instalado e
  usado como qualquer outro do celular, **escrito em Kotlin**.
- **Não agora.** Primeiro amadurecer no PC o conceito, a dinâmica e a
  interface (a próxima rodada acima faz parte disso); o port começa depois,
  com o programa do PC servindo de modelo.

**Por que quem captura é o celular, e não um servidor na internet:** o PS5
manda a telemetria só na rede local, para o aparelho que pediu. Para um
servidor receber seria preciso abrir uma porta no roteador da casa do PS5:
não dá fora de casa, muita operadora não dá IP público (CGNAT) e o console
ficaria exposto. A internet serve, no máximo, para guardar cópia das sessões.

**O que o Android exige:** gravar com a tela apagada (serviço em primeiro
plano, com a notificação de "gravando", e o app fora da economia de
bateria); receber os 60 pacotes por segundo pelo Wi-Fi e decifrar
(Salsa20); instalar o APK à mão (a Play Store é opcional). Para desenvolver:
Android Studio e o SDK no PC — perguntar antes de instalar.

**O que o Kotlin implica:** o núcleo (protocolo, Salsa20, gravação,
análises, estratégia, pista e mapa — o grosso das ~15 mil linhas de `gt7/`)
é reescrito, e o programa do PC continua em Python. São dois programas: uma
correção feita num tem de ser feita no outro.

**Para o port sair mais barato, desde já no PC:**

1. **Conta no núcleo, tela só mostra.** `protocol`, `session`, `analysis`,
   `estrategia`, `mapa` e `tracks` não importam tkinter; recurso novo põe a
   conta ali e o mínimo dentro de `ui_report` e do monitor — o que estiver
   na tela é reescrito duas vezes.
2. **Os testes com resposta conhecida são a especificação do app.** Antes
   do port, exportar entradas e respostas para arquivos que os testes do
   Kotlin leiam: pacotes de exemplo do protocolo, o cenário de 25/10
   (39:39.9 contra 39:50.3), a parada de 33,4 s, o reconhecimento de pista.
   O Monte Carlo do Kotlin sorteia com outro gerador: compara-se com
   tolerância, não número a número.
3. **O mesmo `.db` dos dois lados** (o Android tem SQLite): sessão gravada
   no celular abre no PC e vice-versa. A regra de nunca quebrar `.db` antigo
   (coluna nova por `ALTER TABLE`) vale lá também.
4. **Os dados vão junto:** `dados/tracados_gt_telemetry.json` é de
   terceiros (MIT) — pode ir no app com o aviso de licença; os mapas
   aprendidos (`dados/mapas/`) e as pistas do piloto
   (`dados/pistas_usuario.json`) são JSON que o app lê como estão.
5. **Biblioteca nova no app** (Salsa20, gráficos etc.): perguntar antes,
   como aqui, e conferir a licença. O Salsa20 em Python puro
   (`gt7/salsa20.py`) já mostra que dá para fazer sem biblioteca.

### Outras pendências

1. **Mais casos fora da amostra:** a 0.15.0 validou um (treino de 25/10
   → corrida de 26/10, +0,58%, em teste automático). Cada nova corrida com
   treino em outro dia é mais um caso — juntar ao `test_sessoes_reais.py`.
   É o que mais pesa na confiança da estratégia.
2. Mais bordas medidas em Yas Marina e Spa (modo "Mapear limites"). O
   modo já rodou com dado real (Suzuka, 08/11/2026): a sessão entrou no
   mapa, e com a borda cercada da 0.15.0 cobre ~50-55% de cada lado
   (medida + cercada). A instrução agora é andar MONTADO na borda.
3. **Pista nova com dado real:** a 0.13.0 foi conferida com pistas
   sintéticas e com o traçado da Sugo da base. Na primeira pista fora da
   lista, conferir que a segunda sessão nela é reconhecida sozinha.
4. **Campo Pista das 4 sessões de Spa de 04/11** (gravadas "Spa 24h
   Layout", são o traçado normal): o piloto corrige pelo botão "Corrigir
   pista da sessão" (0.16.0); o programa não muda nome gravado sozinho.
5. **Mapa de combustível com dado real** (0.16.0): conferido só com treinos
   inventados. No primeiro treino real com um pneu em dois mapas, conferir o
   tempo e o consumo medidos em "O que o treino cobre" e, numa corrida em
   que a conta mande economizar, se o tanque durou o previsto. Desde a
   0.17.0 cada pneu precisa do próprio treino em cada mapa.

Feito na 0.15.0 e tirado daqui: medir a parada pela telemetria
(`medir_paradas`, 33,4 s na corrida de 26/10).

---

## 18. Como a sessão anterior verificava as mudanças

Além dos testes automatizados, cada versão passou por quatro tipos de
verificação.

### 1. Fumaça com o monitor de verdade

Scripts no scratchpad, que é temporário e já não existe, montavam a `App`
com tudo redirecionado para uma pasta temporária, carregavam uma **cópia**
de uma sessão real e acionavam a interface.

```python
import gt7_monitor as gm
from gt7 import session as ses, limites, tracks, mapa, analysis
tmp = tempfile.mkdtemp()
gm.CONFIG_PATH = os.path.join(tmp, "c.json")          # com "{}" dentro
gm.SESSION_DIR = ses.SESSION_DIR = os.path.join(tmp, "sessoes")
limites.ARQUIVO = os.path.join(tmp, "limites.json")
tracks.CONHECIDAS = os.path.join(tmp, "pistas_conhecidas.json")
tracks.PISTAS_USUARIO = os.path.join(tmp, "pistas_usuario.json")  # 0.13.0
mapa.PASTA = os.path.join(tmp, "mapas")               # o mapa acumulado também
analysis.ARQ_ADERENCIA = os.path.join(tmp, "aderencia.json")
shutil.copy(origem, copia)                            # NUNCA a sessão original
app = gm.App(); app.sessao = ses.carregar(copia)
app._atualizar_lista_voltas(); app._atualizar_paineis()
```

O que era acionado:

- carregar, incluir e excluir, marcar e desmarcar;
- abas, CSV, exportar e o mapa;
- `app.painel_estr.calcular_agora()`.

Resultado: "11 de 11" nos dois Pythons. `mapa.PASTA` e
`analysis.ARQ_ADERENCIA` também vão para a pasta temporária: abrir uma
sessão soma ela ao mapa acumulado, e rotular pneus grava a aderência.

### 2. Ao vivo com o simulador

Simulador e monitor juntos, gravando uma sessão pela interface enquanto
troca de aba, "Gravar CSV", "Uma volta só" e desconectar. Resultado: "9 de
9". Encerrar o simulador pelo PID.

### 3. Tempos medidos

- **Troca de aba:** `nb.select` + `update` até a tela assentar, mediana de
  várias trocas.
- **Cursor e zoom:** eventos gerados (`event_generate`) e cronometrados.

### 4. Capturas de tela

A janela era capturada para conferir o visual antes e depois, e as imagens
eram enviadas ao usuário.
