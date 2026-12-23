# Telemetria GT7 (PS5/PS4)

Captura, grava e analisa a telemetria que o Gran Turismo 7 transmite por UDP:
monitor ao vivo, sessões com escolha de voltas e relatório HTML com mapa do
traçado e análise térmica dos pneus ponto a ponto da volta.

---

## Como o protocolo funciona

| Item | Valor |
|---|---|
| Porta do heartbeat (PC → console) | UDP **33739** |
| Porta da telemetria (console → PC) | UDP **33740** |
| Taxa | 60 Hz |
| Cifra | Salsa20, chave = 32 primeiros bytes de `Simulator Interface Packet GT7 ver 0.0` |
| Nonce | `iv1` = uint32 LE em `0x40` **do pacote cifrado**; `iv2 = iv1 XOR const`; nonce = `iv2`(LE) + `iv1`(LE) |
| Validação | após decifrar, os 4 primeiros bytes valem `0x47375330` (`"0S7G"`) |

O console só transmite depois de receber um heartbeat, e para de transmitir se
ficar ~1000 pacotes (~16 s) sem receber outro. O cliente aqui reenvia a cada
100 pacotes ou a cada 2 s.

### Tipos de pacote

O byte enviado no heartbeat escolhe o formato. O tipo recebido é identificado
pelo tamanho do datagrama:

| Heartbeat | Tamanho | Constante XOR do IV | O que acrescenta |
|---|---|---|---|
| `A` | 296 B | `0xDEADBEAF` | formato original |
| `B` | 316 B | `0xDEADBEEF` | rotação e velocidade angular do volante, sway/heave/surge (update 1.42) |
| `~` | 344 B | `0x55FABB4F` | acelerador/freio filtrados, torque vetorial por roda, energia recuperada (update 1.42) |
| `C` | 368 B | `0xDEADBEEF` | tipo de piso por pneu, tempo da volta atual em ms, ângulo das rodas, entre-eixos (update ~1.68) |

O modo `auto` tenta `C → ~ → B → A` até algum funcionar e depois trava no que
respondeu — assim funciona em qualquer versão do jogo.

---

## Instalação

Requer Python 3.10+ (tkinter já vem com o instalador oficial do Windows).
Testado no Python 3.14 (Tk 9.0) e no 3.13 (Tk 8.6). O 3.10 é o mínimo do
pacote `anthropic` 1.x, usado pela IA na aba Comparar.

```bash
pip install -r requirements.txt
```

O `pycryptodome` é **opcional**: sem ele o projeto usa a implementação
Salsa20 pura em Python incluída em `gt7/salsa20.py` (validada byte a byte
contra o pycryptodome). A barra de status mostra qual backend está em uso.

---

## Uso

### 1. Testar sem o console (simulador)

Em um terminal:

```bash
python gt7_simulator.py
```

Em outro:

```bash
python gt7_monitor.py --ip 127.0.0.1 --connect
```

#### Escolher a pista

```bash
python gt7_simulator.py --listar-pistas
```

Três origens, em ordem de fidelidade:

**Traçado real, das suas sessões.** A telemetria do GT7 traz a posição do
carro, então uma volta que você gravou *é* o desenho da pista — forma,
comprimento, curvas e elevação, tudo certo.

```bash
python gt7_simulator.py --pista "Autopolis"
```

Também aceita o caminho de um `.db` direto. Só existe para pista que você já
dirigiu.

**Catálogo — os 122 circuitos do jogo.** O `course.csv` traz comprimento,
número de curvas, reta mais longa e desnível, mas **nenhuma geometria**. O
programa monta um traçado pelo perfil de curvatura (retas e arcos) que bate
com esses quatro números: Suzuka sai com 5757 m, 19 curvas e reta de 1107 m
contra 5807/20/1200 do catálogo. **O mapa não vai parecer o circuito real** —
serve para exercitar a identificação automática, não para reconhecer o
desenho.

```bash
python gt7_simulator.py --pista "Suzuka"
```

**Sintético.** Sem `--pista`, o circuito paramétrico de sempre, dimensionado
por `--comprimento` e `--elevacao`.

#### Simular cada recurso do monitor

O padrão roda um carro limpo em círculos, o que exercita captura, mapa e
gráficos — mas deixa de fora quase tudo que é interessante analisar. Os
parâmetros abaixo produzem os eventos que cada recurso do monitor procura:

| Para testar | Use |
|---|---|
| Comparação de voltas, consistência, volta teórica | `--consistencia 1.4` |
| Voltas com erro pontual (cauda da distribuição) | `--erros 0.5` |
| Detecção de paradas nos boxes | `--boxes 3` |
| Saída de pista e limites do traçado | `--saidas 0.3` |
| Sub/sobre-esterço | `--balanco 0.3` (ou `-0.3`) |
| Térmica e degradação ao longo do stint | `--degradacao 2.5` |
| Combustível ao vivo numa corrida | `--corrida 12 --consumo 0.1` |
| Volta parcial / contador reiniciando | `--reinicia-voltas 4` |
| Identificação de pista | `--comprimento 4600 --elevacao 40` |
| Carro e categoria no relatório | `--carro 1905 --categoria Gr.3` |

Sessão completa, com tudo ligado e repetível:

```bash
python gt7_simulator.py --comprimento 2600 --elevacao 35 --variacao 1.4 --degradacao 2.5 --boxes 3 --saidas 0.3 --balanco 0.25 --semente 11
```

`--semente` fixa o sorteio: a mesma linha de comando gera a mesma sessão, o
que serve para comparar o comportamento do monitor antes e depois de uma
mudança. `--voltas N` encerra sozinho depois de N voltas. `--hz 600` roda a
simulação 10 vezes mais rápida (para testes): no Windows o relógio anda de
~15,6 em ~15,6 ms, e o simulador manda em rajada os pacotes que atrasaram
(até 50 por vez) — 600 por segundo medidos.

#### Como a variabilidade é sorteada

Um piloto varia em três escalas, e o simulador sorteia as três:

- **`--variacao`** desloca a volta inteira (pneu, combustível, concentração);
- **`--consistencia`** dá a cada curva uma execução própria — é o que faz um
  setor ganhar enquanto outro perde;
- **`--erros`** sorteia um erro pontual numa tabela com peso: erro de freio
  (50%), abrir a curva (28%), travar a roda (15%), escapada (7%), cada um com
  sua faixa de perda.

**Só o `--variacao` não basta**, e isso se mede: com um multiplicador único
por volta, todos os micro-setores variam na mesma proporção e no mesmo
sentido — `+0,12 +0,22 +0,15`, nenhum setor ganha nunca. Com a execução por
curva e a tabela de erros sai `-0,02 +3,10 +0,17`: um setor ganha, o erro fica
concentrado onde aconteceu, e a volta ruim vira um ponto fora da curva
(46,2 s contra 43,0-43,6 s) em vez de mais uma amostra de uma gaussiana. A
consistência do relatório só significa alguma coisa medindo uma distribuição
com essa forma.

Os dados são inventados: servem para exercitar a interface, nunca para tirar
conclusão de pilotagem.

### 2. Capturar do PlayStation de verdade

Descubra o IP do console em **Definições → Rede → Ver estado da ligação**.
PS5 e PC precisam estar na mesma rede.

```bash
python gt7_monitor.py --ip 192.168.0.10
```

Para abrir **sem a janela preta do console**, dê duplo clique em
`gt7_monitor.pyw` (ou no atalho "Telemetria GT7" da Área de Trabalho, que
aponta para ele). É o mesmo programa, iniciado pelo `pythonw`; o registro
continua em `logs/`. Se ele não abrir, o erro aparece numa caixa de mensagem
e fica em `logs/abertura.log`. Abrir o `gt7_monitor.py` com duplo clique
continua funcionando, com o console.

Clique em **Conectar**. A telemetria só é transmitida quando o jogo está em
uma sessão de pista (corrida, treino livre, time trial) — no menu não vem nada.

### 3. Terminal, sem interface gráfica

```bash
python gt7_console.py 192.168.0.10                  # linha de status ao vivo
python gt7_console.py 192.168.0.10 --dump           # imprime TODOS os campos e sai
python gt7_console.py 192.168.0.10 --csv sessao.csv # grava tudo em CSV
```

---

## A interface

Visual escuro e minimalista (desde a 0.8.0): cartões, botões e campos de
cantos redondos, abas sublinhadas, conta-giros em segmentos. Tudo vem de
`gt7/tema.py` — paleta, fontes e controles, sem dependência nova. Só a aba
que está na tela se atualiza com a telemetria ("Todos os campos" 5 vezes por
segundo, "Bruto / hex" 2). O Painel é desenhado em canvas, um por cartão:
troca de aba e atualização ao vivo leves.

| Aba | Para que serve |
|---|---|
| **Painel** | leitura ao vivo: velocidade, RPM com zona de alerta, marcha, pedais, corrida, motor, flags, pneus e nome do carro; **combustível ao vivo** (ver abaixo) |
| **Sessão** | abre e fecha sessões, escolhe quais voltas entram no relatório, importa e exporta, salva CSV da sessão ou de uma volta; "Mapa da pista..." mostra o mapa acumulado da pista; "Nova pista..." adiciona uma pista que não está na lista |
| **Relatório** | o relatório da sessão inteira, desenhado aqui dentro — sem abrir HTML |
| **Voltas** | relatório de uma volta específica, escolhida num seletor, com o **mapa da volta fixo à esquerda** seguindo o cursor dos gráficos (ver abaixo) |
| **Comparar** | duas **voltas** sobrepostas — da mesma sessão ou de sessões diferentes — com delta acumulado e comentário opcional da IA; gráficos com zoom e cursor ligados |
| **Todos os campos** | os 102 campos do protocolo com offset, unidade e observação |
| **Bruto / hex** | hex dump do pacote cifrado e do decifrado lado a lado |

### Combustível ao vivo (Painel)

Funciona assim que a telemetria chega, sem precisar abrir sessão:

- **Para terminar**: quantos litros sobram ou faltam na bandeirada. Vermelho
  falta, amarelo sobra menos de meia volta, verde sobra mais. Se você ainda
  vai parar, "faltam" é o que tem de abastecer.
- **O tanque dura**, **Consumo por volta** e **Até a bandeirada** (voltas que
  faltam).

O consumo é a média das últimas 3 voltas limpas: inteiras, sem abastecer.
No treino a volta 1 não conta, porque começa na saída do box. O total de
voltas vem do jogo; se ele não mandar, vale a prova que você calculou na aba
Estratégia para a pista do campo Pista. Em prova por tempo, conecte antes de
a volta 1 abrir: o relógio conta daí. Em replay o cartão não mede.

### Mapa que segue o cursor e zoom nos gráficos (aba Voltas)

Passe o mouse em qualquer gráfico da volta: todos mostram o cursor no mesmo
ponto, com os valores, e o mapa à esquerda põe uma seta onde o carro estava,
apontando para onde ele ia.

- **Pista inteira** mostra a volta toda; passar o mouse no traçado também move
  o cursor dos gráficos.
- **Seguir o carro** aproxima o mapa (uns 120 m na tela) e o mantém centrado no
  carro, com o asfalto e as bordas da pista do mapa acumulado.
- **Roda do mouse no mapa**: zoom no ponto da pista para onde o mouse aponta
  (**−/+** ampliam em torno do meio). **Botão do meio** (a roda apertada) e
  arrastar: move a pista e solta o mapa do carro — a seta continua andando com
  o cursor dos gráficos, e o mouse sobre o traçado move o cursor; "Seguir o
  carro" volta a centrar.
- **Círculos vermelhos**: onde o carro estava com 2 ou mais pneus fora do
  asfalto e da zebra (grama, terra, areia — o piso que o jogo manda por pneu),
  um a cada 5 m. A borda medida pelos pneus aparece num
  traço cinza; onde não há medida, a borda é estimada logo além de onde as
  voltas passaram — pistas com poucas voltas (ou sem levantamento da
  comunidade) ficam com a faixa estreita. O modo "Mapear limites" melhora isso.
- **Cor da linha**: pelos pedais (verde acelerador, vermelho freio, branco sem
  pedal) ou pela velocidade.

Zoom horizontal nos gráficos (o mesmo em todos os da volta, e na aba
Comparar): **Ctrl + roda** amplia no ponto do mouse, **arrastar** escolhe um
trecho, **Shift + roda** anda para os lados, **duplo clique** volta à volta
inteira — ou os botões **−**, **+** e **Volta inteira** acima dos gráficos. Os
gráficos usam as amostras como vieram (60 por segundo, ~1 por metro), então
ampliar mostra a modulação do pedal de verdade.

Controles: **Congelar tela** pausa a atualização para inspecionar valores;
**Gravar CSV** salva todos os pacotes que chegarem em `sessoes/`, enquanto
estiver marcado (para uma sessão ou volta já gravada, use "Salvar CSV..." na
aba Sessão); **Exportar pacote atual
(JSON)** salva um pacote inteiro para conferência.

A barra inferior mostra pacotes recebidos, decodificados, perdidos (por lacuna
no `packet_id`), erros de decodificação, heartbeats enviados e a taxa em Hz.
Pacote que a rede entrega atrasado ou repetido (até 120 `packet_id` atrás do
último) é descartado — já ficou contado no buraco que deixou; o log da
desconexão diz quantos chegaram fora de ordem.

---

## Sessões e relatório

Uma **sessão** é um bloco de pilotagem que você abre e fecha. O programa parte a
telemetria em voltas sozinho (pelo campo `lap_count`) e você marca, volta a
volta, quais entram no relatório — dando duplo clique na volta para alternar.
O contador do jogo reinicia ao voltar do menu, e o mesmo número pode
aparecer duas vezes: aí o nome traz a posição na sessão, "Volta 3 (13ª da
sessão)".
A volta de saída e a de entrada nos boxes entram como **parciais** e já ficam
fora por padrão.

Antes de abrir a sessão, informe **pista** e **composto de pneu**: nenhum dos
dois vem no protocolo (o Nenkai procurou um ID de pista e não achou). O carro,
esse sim, é identificado sozinho pelo `car_code`.

Cada sessão vira um SQLite em `sessoes/`, com 38 canais por amostra a 60 Hz.

O relatório vive **dentro do programa**, nas abas Relatório, Voltas e Comparar.
O HTML continua disponível para compartilhar, pelo botão **Relatório em HTML**
ou pelo terminal:

```bash
python gt7_relatorio.py --listar               # lista as sessões gravadas
python gt7_relatorio.py                        # relatório da mais recente
python gt7_relatorio.py --excluir 1 7 --abrir  # tira voltas e abre no navegador
```

### Voltas que o programa tira sozinho

Quatro situações põem no relatório uma volta que não deveria estar lá, e todas
enganam porque a distância parece normal:

- **Largada.** Numa corrida o contador fica em 0 no grid e vira 1 na linha,
  mas o tempo que o jogo dá à volta 1 conta desde a largada (1:36 numa pista
  de 1:27). O gravador a marca quando o pacote diz que é corrida (total de
  voltas maior que zero); nas sessões antigas, a volta 1 que começa parada.
- **Box.** A volta com a parada (combustível subindo, trecho longo devagar,
  pneus esfriando de uma vez) e a **volta de entrada**, que termina no pit
  lane bem mais devagar que as outras.
- **Volta de saída do box.** Começa no fim do pit lane, então é mais curta
  (87% em Road Atlanta) e o jogo dá a ela um "tempo de volta" impossível
  (1:19 numa pista de 1:26). Toda volta abaixo de 97% da distância típica
  entra como **parcial** — volta completa de verdade nunca ficou abaixo de
  98,5% nas sessões gravadas aqui.

- **Gravação incompleta.** Você aperta gravar com o carro já rodando: o jogo
  informa o tempo cheio da volta, mas faltam os primeiros segundos de
  telemetria. Toda sessão real aqui tinha isso na primeira volta — numa delas
  faltavam 6,1 s e 238 m. Analisar essa volta por distância compara pedaços
  diferentes de pista.
- **Volta sem tempo válido.** O jogo às vezes devolve `-1` no tempo. Sem tempo
  não há o que comparar, e ela passava batido pelo corte das parciais porque
  tinha 87% da distância típica.

As duas saem do relatório marcadas como **gravação incompleta**, e o relatório
diz quais foram e por quê. Para analisar mesmo assim, é só reincluir na aba
Voltas.

### Guardar e trocar sessões

**Exportar** grava a sessão num arquivo `.gt7db` avulso, que você pode levar
para outra máquina ou guardar; **Importar** traz um desses de volta. O que sai
é o banco inteiro — todos os canais de todas as voltas, não um resumo.

**Salvar CSV...** grava em CSV a sessão aberta inteira ou só as voltas
selecionadas na lista (com uma volta selecionada, ele pergunta qual dos
dois); o botão direito numa volta tem "Salvar CSV desta volta...". Uma linha
por amostra: na frente, a volta (número, posição na sessão, parcial,
incluída, tempo, marcações, pneu); depois os canais que a sessão guarda.
Separador `;` e ponto decimal. Grava em segundo plano — a corrida de
26/10 inteira (160.911 amostras) dá 92 MB em ~7 s, com a janela livre.

Não confundir com o **"Gravar CSV"** da barra de cima: aquele grava **todo
pacote que chega** do console, com todos os campos do protocolo, enquanto
estiver marcado (menu, pausa, replay — tudo, ~5 MB por minuto). É o de
investigar o protocolo e defeitos; o "Salvar CSV..." é o de analisar uma
sessão ou volta já gravada.

### Corrigir a pista de uma sessão gravada

O programa não troca sozinho o nome gravado numa sessão. Se uma ficou com a
pista errada (as sessões de Spa de 04/11/2026 ficaram como "Spa 24h Layout"
sendo do traçado normal), abra-a em "Abrir sessão salva...", escolha o nome
certo no campo **Pista** e clique em **"Corrigir pista da sessão"**. A
confirmação diz o que a posição do carro indica; confirmando, o nome vai para
o arquivo da sessão, que sai do mapa da pista antiga e entra no da nova. O
nome do arquivo continua o mesmo. Pista que não está na lista vai por "Nova
pista...".

### Comparar duas voltas

A comparação é **volta contra volta**, não sessão contra sessão. Você escolhe
sessão + volta para A e para B; a lista de sessões de B é filtrada para a
**mesma pista**, e escolher a mesma sessão nos dois lados compara duas voltas
do mesmo stint (é o padrão: ele já sugere as duas melhores).

Sai daí: tempo e diferença, tabela de setores com delta, **delta acumulado ao
longo da volta** (subindo, A perde naquele trecho; descendo, ganha),
velocidade, pedais e aceleração lateral sobrepostos, temperatura dos quatro
pneus nas duas voltas e uma tabela de curvas com a diferença de ápice e de
saída.

### Marcar voltas com o que aconteceu

Botão direito numa volta abre o menu de marcações: **parada nos boxes, batida,
saída de pista, erro de frenagem, tráfego, volta de referência, outro
problema** — e "Anotar..." para escrever o que houve. (Largada, gravação
incompleta, volta de mapeamento e gravada de replay o programa põe sozinho.) Marcar box, batida,
saída ou erro de frenagem **tira a volta do relatório automaticamente**, para
não sujar a média e a consistência. As marcações aparecem na tabela do
relatório e vão junto no contexto da IA, que leva em conta o problema antes de
atribuir a diferença à pilotagem. O item do menu alterna: numa volta que já
tem a marcação, ele aparece como **"Desmarcar"**.

**"Incluir todas"** volta ao padrão: as voltas inteiras dentro, menos as que
têm marcação de problema (box, batida, saída, erro de frenagem, largada,
gravação incompleta, mapeamento) — essas ficam fora, e a barra diz quantas. Para incluir uma
delas mesmo assim, duplo clique nela. A estratégia ignora essas voltas (e as
marcadas com tráfego) mesmo quando incluídas no relatório: elas medem o
problema, não o pneu.

O programa também **detecta paradas nos boxes sozinho** ao encerrar a sessão,
por três sinais independentes: combustível subindo (reabastecimento), trecho
longo abaixo de 60 km/h (pit lane) e queda brusca e simultânea nas quatro
temperaturas (troca de pneus). As voltas detectadas já saem marcadas.

### Capturar uma volta só

No seletor **Capturar** escolha "Uma volta só": a gravação encerra e salva
sozinha quando a primeira volta inteira fechar. É o modo para montar uma
biblioteca de **voltas de referência** — inclusive capturando a telemetria de
um replay de piloto rápido, marcando a volta como "volta de referência" e
comparando a sua contra ela depois.

### Gravar um replay

O replay grava como uma sessão ao vivo: abra a sessão (antes de dar play ou
com o replay já parado no começo), dê play e deixe correr. Medido em
28/10/2026, gravando as mesmas voltas ao vivo e em replay: **tempos,
amostras e traçado idênticos** (posição no mesmo instante com 0,00 m de
diferença na mediana), com piso por pneu e tudo — o console manda o pacote C
completo no replay, qualquer que seja o tipo pedido.

- A linha da aba Sessão diz **GRAVANDO REPLAY**, e as voltas ficam marcadas
  "gravada de replay".
- O LED **"Na pista (ao vivo)"** fica apagado no replay: é o jogo que
  desliga esse sinal. Se a linha disser **"aguardando: ..."**, os pacotes
  estão chegando mas não há carro andando (menu, replay parado ou terminado).
- **Pausar** não estraga a volta: o relógio só anda com o replay rodando.
- No replay o jogo manda o **pedal no fundo alternando 254 e 255** (99,6 e
  100%) a cada pacote; ao vivo é 255 estável, com o mesmo controle (medido em
  13/11/2026). Não é defeito do controle. Desde a 0.16.0 as barras do Painel
  andam em passos de 1%, como o número, e não tremem mais; as contas já
  tratavam 99,6% como pé no fundo.
- Quando o replay **recomeça** ou volta para uma volta anterior, a gravação
  encerra e salva sozinha — seguir gravaria as mesmas voltas de novo.
  Rebobinar dentro da mesma volta corta aquela volta em dois pedaços
  parciais.
- Uma sessão é toda ao vivo ou toda replay. Abriu a sessão ainda na pista e
  foi para o replay? O pedacinho ao vivo é descartado. Se já havia volta
  inteira ao vivo, a gravação encerra e salva o que tinha: abra outra sessão
  para o replay.

### Comentário e análise da IA

Na aba Comparar existe a caixa **"Comentário e análise da IA"**. Ela é
**desligada por padrão** e só vale para comparação de voltas individuais:
nada é enviado sem você marcar a caixa e clicar em Analisar.

O que sai daqui é um **resumo numérico** da comparação — tempos por setor,
velocidade em cada curva, zonas de frenagem, uso de pedais, temperatura dos
pneus, marcações da volta — algumas centenas de números, nunca a telemetria
bruta. O modelo responde com os pontos onde está a diferença de tempo, o que
mudar, e se a temperatura do pneu está atrapalhando. Você pode escrever uma
pergunta específica no campo ao lado.

#### Quem paga a conta

Há dois caminhos, e a diferença de cobrança é importante:

| | assinatura | API |
|---|---|---|
| Como funciona | chama `claude -p`, o modo headless do Claude Code | SDK `anthropic` com `ANTHROPIC_API_KEY` |
| Cobrança | **nenhuma avulsa** — consome a cota da sua assinatura Pro/Max | por token, em console.anthropic.com |
| O que precisa | Claude Code instalado e logado | chave de API |
| Modelo padrão | Sonnet 4.6 (poupa cota) | Opus 5 |

A assinatura do claude.ai e a API são **contas separadas**: ter Pro não dá
crédito de API, e vice-versa. Por isso o programa prefere a assinatura quando
ela está disponível, e o seletor ao lado da caixa deixa você trocar quando os
dois caminhos existem. Sem nenhum dos dois, a caixa avisa o que falta e o
resto do programa funciona igual.

Automatizar a *janela* do app desktop — abrir uma conversa, colar o prompt,
ler a resposta da tela — não é uma opção aqui: os termos de uso proíbem acesso
automatizado ao app, e seria frágil de qualquer jeito. O modo headless do CLI
é o caminho suportado e chega no mesmo lugar, usando a mesma assinatura.

#### Rápida ou aprofundada

A caixa **aprofundada** solta o raciocínio do modelo. Medido nesta máquina,
numa comparação real de duas voltas em Autopolis:

| | tempo | tokens de raciocínio |
|---|---|---|
| padrão | ~25 s | 0 |
| aprofundada | ~3 min | ~10.000 |

As duas produzem análise útil e ancorada em número. A aprofundada enxerga
mais detalhe — na volta de teste ela pegou uma frenagem espúria de 0,23 s aos
1.940 m que a rápida não mencionou —, mas três minutos de espera não serve
como padrão, então ela é opt-in.

> Se a análise estourar o tempo pela assinatura, a causa mais provável é cota
> esgotada: o CLI não devolve erro nesse caso, ele espera a janela renovar em
> silêncio. O programa avisa isso na mensagem.

### O que o relatório traz

- **Resumo**: melhor volta, volta teórica (melhor setor a setor), média,
  consistência, velocidade máxima, distância, aceleração lateral máxima
- **Volta a volta**: tempo, delta para a melhor, velocidades, % de acelerador
  cheio, % de freio, saídas de pista e temperatura média dos quatro pneus
- **Traçado**: a melhor volta colorida por velocidade e por acelerador, sobre
  o **mapa acumulado da pista** (todas as suas sessões dela, ver "Limites da
  pista no mapa"). A faixa cinza é a largura de pista que você usou; círculos
  vermelhos marcam onde 2+ rodas saíram do asfalto — detectado pelo
  `surfaceType` do pacote C, não estimado
- **Térmica dos pneus** (abaixo)
- **Melhor volta em detalhe**: velocidade, pedais e aceleração lateral
- **Setores** e **curvas** detectadas por aceleração lateral sustentada

### Aderência, balanço e motor (na aba Voltas)

Três leituras que toda telemetria profissional traz e que valem por volta:

**Diagrama G-G** — o círculo de aderência. Cada ponto é um instante da volta,
lateral no eixo X e longitudinal no Y, com os eixos em escala igual (esticar um
deles mentiria sobre a forma da nuvem). A borda é o limite do conjunto
carro/pneu; buraco na borda é aderência que sobrou naquela direção. O programa
fatia o círculo em 16 direções e diz em quantas você chegou perto do limite —
na sessão de Autopolis deu 69%, com envelope de 2,24 G.

> O simulador emitia o `sway` com o **sinal trocado** em relação ao jogo real
> — no GT7 ele é oposto à guinada e ao volante (medido: −0,94 e −0,85), e o
> simulador usava o mesmo sinal dos dois. Qualquer análise de balanço validada
> só contra o simulador sairia invertida no jogo de verdade. Corrigido; as
> quatro correlações agora batem. **Sessões de simulador gravadas antes disso
> mostram balanço sem sentido** (dava +32 °/s de sobre-esterço) — regrave se
> for usá-las.

**Sub e sobre-esterço** — em regime permanente a aceleração lateral é
`V · ψ̇`, então a guinada que a trajetória exige é `a_lat/V`. Sobrando guinada
o carro gira mais que a curva que descreve (sobre-esterço); faltando, é
sub-esterço. Não precisa saber entre-eixos nem massa, só dos canais que o jogo
manda — e conferiu na sua telemetria com correlação de 0,98 entre a guinada
real e a calculada.

**Motor e transmissão** — histograma de rotação e, por marcha, quanto tempo,
que faixa de rotação e que velocidade máxima. Marcha que nunca sobe de rotação
está longa; marcha presa no topo está curta. O eixo do histograma começa na
menor rotação vista com o carro andando, não em zero: um GT3 nunca desce de
~54% do corte, e com o eixo em zero metade das barras saía vazia.

### Micro-setores: onde o tempo foi embora

Três setores de distância igual escondem o essencial — um setor de 1,5 km com
seis curvas vira um número só. Os micro-setores ancoram um trecho em cada
curva, do meio de uma reta ao meio da seguinte.

Na comparação de duas voltas as fronteiras são **as mesmas para as duas**, o
que é o detalhe que faz a conta fechar: deixar cada volta achar as próprias
curvas produz 16 trechos numa e 15 na outra, os trechos deixam de representar
o mesmo pedaço de pista e os deltas viram ficção (chegaram a somar −5,8 s numa
diferença real de −0,27 s). Com fronteiras compartilhadas a soma dos deltas
fecha com a diferença da volta dentro de 6 ms — que é a resolução de 60 Hz.

### Térmica dos pneus

O recurso principal. Além do gráfico de temperatura no tempo que todo mundo tem,
o relatório mostra:

- **Quatro mapas do circuito**, um por pneu, com o traçado colorido pela
  temperatura naquele ponto — escala comum aos quatro, então dá para comparar
  um pneu com o outro de relance
- **Evolução da mínima e da máxima de cada pneu volta a volta**, em gráficos
  separados com escala comum, mais a **amplitude dentro da volta** (máx − mín)
  e a tendência da primeira à última volta
- **Temperatura por ponto da volta**, média das voltas incluídas
- **Assimetria térmica ao longo da volta**: esquerda − direita e dianteira −
  traseira, que aponta quais curvas castigam qual canto do carro
- **Evolução na sessão**: temperatura média de cada pneu volta a volta
- **Tabela de picos**: onde cada pneu atinge o máximo, em metros e em % da volta

Uma sessão de exemplo (dados sintéticos do simulador) já vem em `sessoes/` para
você abrir o relatório antes mesmo de rodar no console.

---

## Versões

A versão aparece no título da janela (e no registro em `logs/`). O
`CHANGELOG.md` diz o que entrou em cada uma. No git, cada versão tem uma
etiqueta `vX.Y.Z` com o resumo dela:

```bash
git tag -n9
```

Para usar uma versão antiga por um tempo, `git switch --detach v0.6.0`; para
voltar à atual, `git switch main`. As sessões, o mapa e a configuração ficam
fora do git: trocar de versão não mexe neles.

## Estrutura

```
gt7/
  protocol.py       layout binário declarativo, decifragem Salsa20, parsing
  salsa20.py        Salsa20 puro em Python (fallback sem dependências)
  client.py         thread UDP: heartbeat, recepção, decodificação, estatísticas
  log.py            registro de execução em arquivo, com limite de repetição
  ao_vivo.py        contas durante a pilotagem: combustível ao vivo
  cars.py           traduz o car_code para o nome do carro
  session.py        sessões, voltas, marcações, SQLite, importar/exportar
  estrategia.py     modelo de pneu, enumeração e Monte Carlo de estratégias
  trackgen.py       traçados do simulador: reais, do catálogo ou sintéticos
  analysis.py       estatísticas, setores, curvas, métricas, térmica, boxes,
                    diagrama G-G, balanço, uso do motor, micro-setores
  ai.py             comentário da IA sobre uma comparação de voltas (opcional)
  tracks.py         reconhecimento da pista e estimativa dos limites do asfalto
  tema.py           visual da interface: paleta, fontes, controles desenhados
  limites.py        bordas medidas pelos pneus; levantamentos importados
  mapa.py           mapa acumulado da pista: todas as sessões, filtradas
  tkcharts.py       gráficos em Canvas do tkinter (linhas, mapa, barras)
  ui_report.py      painéis de relatório, voltas e comparação dentro do programa
  report.py         gera o relatório HTML (SVG inline, sem dependência externa)
dados/
  cars.csv          base de carros (id, nome, fabricante) — fonte: ddm999/gt7info
  maker.csv         base de fabricantes
  course.csv        base de 122 circuitos (nome, comprimento, curvas, oval)
  pistas_conhecidas.json   assinaturas das pistas que você já confirmou
  pistas_usuario.json      pistas que você adicionou, com o traçado (criado sozinho)
  tracados_gt_telemetry.json   85 traçados de referência (gt-telemetry, MIT)
  LICENCA-gt-telemetry.txt     a licença desses traçados
  limites_pistas.json   levantamentos importados (criado sozinho)
  mapas/                mapa acumulado de cada pista (criado sozinho)
helper/
  atualizar_carros.py   rebaixa as bases após um update do jogo
  atualizar_tracados.py rebaixa os traçados de referência
sessoes/              sessões gravadas (.db) e relatórios (.html)
tests/                testes automatizados: python -m unittest discover -s tests
logs/                 registro de execução (criado sozinho, rotativo)
CHANGELOG.md          registro de desenvolvimento: decisões, bugs e medições
devlog.md             o mesmo registro em forma de diário, mais solto (fica só
                      neste computador: fora do git do projeto e do GitHub)
gt7_monitor.py        interface gráfica (tkinter)
gt7_monitor.pyw       o mesmo, sem a janela do console (duplo clique)
gt7_relatorio.py      gera relatório de uma sessão pelo terminal
gt7_console.py        captura no terminal + CSV
gt7_desconhecidos.py  analisa os campos ainda não identificados do protocolo
gt7_simulator.py      simulador de PS5 (circuito completo) para testar sem console
```

Para usar como biblioteca:

```python
from gt7.client import GT7Client

def ao_receber(d):
    print(d["speed_kmh"], d["engine_rpm"], d["current_gear"])

cli = GT7Client("192.168.0.10", packet_type="auto", on_packet=ao_receber)
cli.start()
```

---

## Tipo de pneu: o que dá e o que não dá

**O composto do pneu não existe na telemetria.** Não há campo para ele em
nenhum dos quatro formatos de pacote. O que dá para medir é a aderência.

### Stints: o programa separa sozinho

O botão **"Pneus / stints..."** na aba Sessão mostra os jogos de pneus que o
programa achou e deixa rotular cada um.

A separação sai da **temperatura**: pneu novo entra frio e sobe. Numa sessão
real daqui a média por volta faz `... 88 89 89 | 70 | 79 85 87 ...` — a queda
de ~19 °C de uma volta para a seguinte é a troca, e aparece mesmo quando a
parada foi curta demais para a detecção de boxes pegar. Parada de box
confirmada também abre stint.

De cada stint o programa mede o **teto de aderência** (as três melhores
voltas, não todas — medir todas afunda o número com as voltas de aquecimento),
a temperatura de trabalho, o pico e a **degradação** em G por volta. Na sessão
de Autopolis daqui: stint 1 com 1,76 G, stints 2 e 3 com 1,95 e 1,93 G e
degradação de −0,017 e −0,011 G por volta.

Rotular é opcional, mas é o que ensina o programa: ele guarda quanto G este
carro sustenta nesta pista com aquele composto. No mesmo diálogo vai o **mapa
de combustível** de cada stint (ou um para a sessão inteira), que a
estratégia usa (ver "Mapa de combustível").

A tabela genérica de aderência (Comfort abaixo de 0,95 G, Sports até 1,15,
Racing Hard/Medium até 1,40, Racing Soft acima) **só vale para carro de rua**.
Um GT3 com asa passa de 2 G com qualquer composto de corrida, então para ele a
tabela responde sempre "Racing Soft" e não serve para nada.

Por isso o programa aprende a sua própria referência: ao rotular o composto de
um stint, ele guarda em `dados/aderencia_pneus.json` quanto G lateral **este
carro** sustenta **nesta pista** com **aquele pneu**. Nas próximas sessões o
palpite sai por proximidade a essas referências, que é o único jeito de
separar Racing Hard de Racing Soft num carro de corrida.

> **Precisa ser um stint, não uma volta.** O G lateral p98 varia de volta para
> volta com desvio medido de 0,06 a 0,19 G nas sessões daqui — mais que a
> diferença esperada entre compostos vizinhos. Agregando as melhores voltas de
> um stint o ruído cai o bastante para a separação aparecer.

> **O que ainda confunde a medida.** A aderência medida também sobe quando
> você pega ritmo: na sessão de Autopolis o teto foi de 1,47 G nas primeiras
> voltas a 1,93 G no fim, tudo com o mesmo pneu. Por isso o programa marca o
> stint como "ganhando ritmo" quando a aderência ainda sobe firme e o deixa
> fora da comparação — ele estaria medindo o piloto, não o composto. Carga de
> combustível e temperatura de pista entram na mesma conta.

## Estratégia de corrida

Aba **Estratégia**. Você grava voltas de treino com cada pneu, informa como é
a prova — **por voltas ou por tempo** —, e ela estima o **tempo total de
prova** (ou, na prova por tempo, **quantas voltas cabem e quando você
termina**) de cada estratégia possível pelo método de Monte Carlo, com o
desvio padrão das suas voltas, e indica a melhor.

### Passo a passo

1. **Grave o treino numa sala com as regras e os multiplicadores da prova**
   (consumo de combustível e desgaste de pneus): o que a telemetria mede já
   é o da prova, e o programa não pergunta multiplicador nenhum. Um stint
   com cada pneu que pode ser usado, no mapa de combustível que pretende
   usar — na mesma sessão ou em sessões diferentes da mesma pista e do mesmo
   carro. Não precisa ir até o pneu acabar: a conta estende a curva, até 3×
   o que viu (ver "O que o treino cobre", abaixo). Stint que você não gravou
   pode ser **digitado** volta a volta (passo 6).
2. **Rotule o pneu e o mapa de combustível de cada stint** — o pacote do jogo
   não diz nenhum dos dois: botão **"Rotular pneus e mapas..."** na aba
   Estratégia (é o "Pneus / stints..." da aba Sessão). O diálogo mostra
   também se o consumo estava ligado ("combustível 3,20 L/volta") ou
   **desligado** (o tanque não baixou).
3. Na aba Estratégia, **"Sessões de treino..."** inclui as outras sessões
   (por exemplo, o treino com o médio feito em outro dia). A sessão aberta
   sempre entra.
4. **Responda as perguntas da prova.** Cada pergunta só abre o campo dela
   quando vale; o que fica escondido não entra na conta, mas continua
   guardado:

| Pergunta | O que é |
|---|---|
| A prova é por | **Voltas** (abre "Quantas voltas") ou **Tempo** (abre "Duração (min)", aceita 45,5) |
| Tem parada obrigatória | marque se o regulamento obriga; abre "Paradas obrigatórias", o mínimo. **Quantas paradas fazer, a conta decide** — pelo ritmo de cada pneu, o consumo, o tanque e o tempo de parada |
| Tem pneu obrigatório | marque se o regulamento obriga a usar um pneu; abre "Quais", uma lista com caixas de marcar: Duro, Médio, Macio (e Intermediário, Chuva ou Terra, quando há treino deles). Vale em qualquer mapa de combustível |
| Pneus a considerar | **Todos**, ou **Só alguns**: os que o regulamento permite **e que você acha viáveis**. O que fica de fora não precisa de treino e a conta não usa |
| Mapas de combustível a considerar | 1 a 6, numa lista com caixas; de início, os mapas que o treino tem. Marcar um mapa sem treino faz ele aparecer como "sem treino" em "O que o treino cobre" |
| O evento fixa o combustível da largada? | **Sim** abre "Litros na largada" (1 a 100 L, até o tanque); **Não** = o carro larga com o que o 1º stint precisa |
| Tempo médio de cada parada | **obrigatório**: tudo que a parada custa contra uma volta sem parar — entrar, trocar, abastecer, sair. Se as sessões têm parada, o quadro "Tempo de parada medido" mostra quanto cada uma custou e um botão põe o valor aqui |
| ± variação | o quanto uma parada varia da outra |
| Tanque | o tanque do carro. Vem preenchido com a capacidade que o pacote informa (sessões gravadas a partir de 25/10/2026) |

   O consumo de combustível **não se digita**: ele depende da sua tocada e
   do mapa de combustível, então vem do treino de cada pneu em cada mapa —
   e é dele que sai quanto o tanque dura e se precisa parar para abastecer.

5. **Por pneu** (a tabela aparece com os pneus rotulados; vale para o pneu em
   qualquer mapa de combustível):

| Campo | O que é |
|---|---|
| Vida máx. | **opcional**: até quantas voltas o pneu aguenta, se você sabe (a prova inteira: digite o número de voltas da prova). Vazio = a curva do treino decide se vale trocar, com o tempo de parada e o tanque. Informar a vida também diminui o treino que a conta exige |
| Curva | "pelos dados" deixa o programa escolher; "constante" é para quando você sabe que o ritmo se mantém (o tanque esvaziando compensa o desgaste, por exemplo) |
| Cai a partir da volta / + s por volta | a queda que você conhece e o treino não mostrou. Acumula: 0,3 a partir da volta 10 é +0,3 s na 10, +0,6 s na 11... |

6. **Voltas digitadas (stint sem gravação)** — "+ Digitar um stint": o pneu,
   o mapa de combustível e o **tempo de cada volta**, na ordem, separados por
   espaço (1:26.512 1:26.734 1:27.001...). Vira um stint como os gravados:
   a curva sai das voltas. Mesmo pneu e mapa de um treino gravado: as
   voltas somam a ele. Com menos de 5 voltas, só servem somadas a um treino
   gravado. Dá para calcular só com stints digitados, sem sessão aberta.
7. **Combustível sem consumo medido** — os pneus que não têm consumo medido
   (treino com o consumo **desligado**, ou só voltas digitadas) aparecem
   neste quadro: diga **quantas voltas o tanque dura** com eles. Vazio = o
   tanque dura a prova toda, sem parar para reabastecer (o resultado
   avisa).
8. **Tempos extras** — o que o treino sozinho na pista não mede: perda no meio
   do pelotão, tráfego na saída do box, largada. Cada um conta **uma vez na
   prova**, **por volta** ou **por parada**, com um ± que diz o quanto você
   confia no número. Pode ser negativo (vácuo).
9. **Confira "O que o treino cobre"** (abaixo) e **calcule.** Os campos aceitam
   vírgula decimal (33,4). O que você digitou fica guardado **por pista** e
   volta na próxima vez (sem sessão aberta, fica guardado à parte e volta ao
   abrir o programa). Prova longa com muitas paradas leva alguns segundos: a
   barra diz em que etapa a conta está, e **Cancelar** a interrompe (o
   resultado anterior fica).

### O que o treino cobre (confiança mínima)

A área de baixo mostra, **antes** de calcular, uma linha por pneu × mapa
considerados: as voltas (gravadas e digitadas), o consumo (medido, desligado
no treino ou não medido), quanto o tanque dura, o **stint mais longo que a
prova pode pedir** daquele pneu naquele mapa (a prova, limitada pela vida
que você informar e pelo tanque), a **confiança** e **o que falta**:

| Confiança | Quando | A conta |
|---|---|---|
| insuficiente | menos de 5 voltas limpas, ou o stint mais longo do treino tem menos de 1/3 do stint mais longo da prova (a conta não estende a curva mais que 3×) | **deixa de fora**, e diz "falta um stint de pelo menos N voltas" |
| média | o mínimo, mas não a alta | usa, e diz o que daria confiança alta |
| alta | 12 voltas limpas e um stint de 2/3 do mais longo da prova | usa |
| sem treino | pneu (ou mapa) considerado sem nenhuma volta | — treine, digite as voltas, ou tire dos considerados |

Com 5 voltas a degradação sai com ±0,19 s/volta, com 12 com ±0,06 (medido em
12/09/2026). Pneu considerado sem treino é o jeito de o programa dizer o que
falta: se você já sabe que ele é inviável, tire-o de "Pneus a considerar" (o
mesmo vale para os mapas).

Exemplo — 27 voltas, macio dura 14 e cai 0,3 s/volta a partir da 10ª,
parada de 33,4 s, médio com ritmo constante e sem parar:

| Estratégia | Tempo total | 90% das provas |
|---|---|---|
| 13 macio → 14 macio | 39:39.9 | 39:33.7 – 39:46.1 |
| 27 médio | 39:50.3 | 39:47.9 – 39:52.7 |

(Esse caso é um teste automático: `tests/test_estrategia.py`.)

### Combustível inicial

Quando o evento fixa com quanto combustível o carro larga, o 1º stint fica
limitado ao que esses litros dão, e o que sobrar no tanque desconta do
abastecimento da 1ª parada (se sobrar mais do que o 2º stint precisa, ele
larga mais pesado — conta só quando o treino separou o efeito do tanque). Com
isso **a ordem passa a importar**: a conta testa cada pneu abrindo a prova.
No exemplo acima (macio a 3,2 L/volta, médio a 2,4):

| Larga com | Melhor estratégia | Tempo total |
|---|---|---|
| (vazio) | 13 macio → 14 macio | 39:39.9 |
| 60 L | 13 macio → 14 macio (dá 18 voltas de macio) | 39:39.9 |
| 40 L | 13 médio → 14 macio (o macio só abriria 12, e dura 14) | 40:01.6 |
| 20 L | 6 macio → 11 macio → 10 macio | 40:07.0 |

### Mapa de combustível

O pacote não diz o mapa de combustível. Você marca o que usou em Sessão →
**"Pneus / stints..."**: o **"Mapa de combustível da sessão"** preenche todos
os stints de uma vez, e cada stint ainda pode ter o seu (trocou de mapa no
meio do treino). Sem marcar, vale o **mapa 1**, o padrão do jogo — as sessões
de antes continuam dando a mesma conta.

Cada stint da estratégia passa a ser **um pneu num mapa**: o mapa muda o ritmo
e o consumo, e **a conta escolhe o mapa de cada stint**. Um mapa mais
econômico é mais lento, mas pode fazer o tanque durar a prova e poupar uma
parada. Exemplo (teste automático, `tests/test_mapa_combustivel.py`): 30
voltas, tanque de 100 L, macio no mapa 1 a 86,0 s e 4,0 L/volta, no mapa 3 a
86,5 s e 3,2 L/volta.

| Parada custa | Melhor estratégia |
|---|---|
| 30 s | 30 macio · mapa 3, sem parar (o mapa 1 precisaria de uma parada) |
| 5 s | macio no mapa 1, com uma parada |

**O efeito do mapa é de cada combinação pneu + mapa**, medido no seu treino:
o programa **não** leva o efeito de um pneu para outro (até a 0.16.0 levava).
Para a conta pesar o macio no mapa 2, treine (ou digite as voltas de) o macio
no mapa 2. Treino todo num mapa só, com parada na prova: o resultado sugere
treinar outro mapa.

### Os multiplicadores de consumo e desgaste

O programa **não pergunta** os multiplicadores da prova (desde a 0.17.0). No
GT7 dá para abrir uma sala com as mesmas regras e multiplicadores da corrida,
e o que a telemetria mede ali — o consumo do mapa que você usou e o desgaste
com a sua tocada — já é o da prova. Treine assim.

### Prova por tempo

Escolha **Prova por: Tempo** e informe a duração. Como no GT7, a prova acaba
na **primeira passagem pela linha depois que o tempo zera** — quem está no
meio de uma volta quando o relógio chega a zero completa essa volta. Então o
número de voltas depende da estratégia: uma parada a menos pode valer uma
volta a mais. A conta leva isso em conta:

- o **último stint vai até o fim**: quantas voltas ele terá sai da conta (o
  combustível dele vai com uma volta de sobra, como nos outros);
- vence quem faz **mais voltas** e, com as mesmas voltas, quem **termina
  primeiro**. "Atrás da 1ª" é a distância na linha de chegada: com as mesmas
  voltas, quanto depois termina; com uma volta a menos, uma volta a mais;
- uma parada que o tempo não deixaria acontecer (o relógio zera antes dela)
  não entra: aquela estratégia é a mesma que uma com menos paradas;
- tempo extra **por volta** conta as voltas que a prova tiver; **uma vez**
  entra na primeira volta; **por parada**, junto com a parada.

O resultado mostra as **voltas estimadas** (e em quantos % das provas
sorteadas cada número de voltas aconteceu — perto do fio, uma prova mais
lenta faz uma volta a menos) e **quando termina**. Supõe que a prova acaba na
sua primeira passagem depois do zero: exato se você estiver na liderança;
atrás do líder, cruzar a linha logo depois do zero, antes de ele terminar,
ainda dá mais uma volta.

Exemplo (os mesmos pneus das fotos acima, 40 min): macio 14 → 14 faz 28
voltas e termina em 41:08; médio sem parar faz as mesmas 28 e termina 10,8 s
depois.

### Quantas paradas

Você não informa o máximo de paradas: o regulamento só dá o mínimo (e os
pneus obrigatórios, nas perguntas da prova). Para cada stint, a conta olha a
curva do pneu, o tanque (o consumo medido naquele mapa, ou quanto você disse
que o tanque dura) e o tempo de parada: troca de pneu quando compensa,
mesmo que ele durasse a prova. O programa começa no mínimo — ou no
que o tanque e a vida dos pneus exigem — e vai somando paradas enquanto o
tempo total ainda pode melhorar; para quando duas contagens seguidas ficam
piores que a melhor. A ordem dos stints não muda o tempo (cada um sai com o
combustível dele e a parada custa o mesmo), então "9 macio → 9 macio → 9
macio" e "13 macio → 14 macio" são comparados pelo que importa: quantas
paradas e em que pneus. O resultado diz de quantas a quantas paradas foram
testadas e mostra as melhores de cada uma.

### O que o resultado mostra

- **A melhor estratégia** e o tempo total estimado, com a faixa onde caem 90%
  das provas simuladas.
- **As finalistas**, com tempo total, faixa, desvio, diferença para a melhor
  e **"Vence a 1ª"**: em quantas provas sorteadas aquela terminou à frente da
  melhor. Perto de 50% é empate técnico — a diferença de décimos não quer
  dizer nada.
- **De onde vem o tempo**: voltas, paradas e tempos extras de cada uma.

### O Monte Carlo

Cada estratégia é corrida 3000 vezes. Em cada prova sorteada:

- **cada volta** recebe a sua oscilação, pelo desvio padrão medido no treino;
- **a curva de cada pneu** é sorteada da incerteza do ajuste — **uma vez por
  prova**, em bloco: o erro do ajuste vale para a corrida inteira, e
  sorteá-lo volta a volta faria ele se cancelar na soma;
- **os tempos extras** são sorteados com o ± que você deu, também uma vez por
  prova;
- **cada parada** varia com o ± informado.

### Voltas que ficam fora da conta

- as que você tirou do relatório (marcadas como batida, box, erro...);
- as parciais e as de gravação incompleta;
- um **pico isolado**: volta mais de 2% acima das *duas* vizinhas (1:35 entre
  duas 1:26). É cara de erro ou incidente, e o programa diz qual foi. Desgaste
  não cai nessa regra, porque o pneu cai aos poucos — e a última volta do
  stint nunca é descartada, porque é onde o pneu despenca.

A idade do pneu continua contando as voltas descartadas: o pneu gastou nelas.

### Como cada pneu é modelado

**1. Modelo de cada composto.** De cada volta de treino saem três números:
quantas voltas o jogo de pneus já rodou (idade), quantos litros havia a bordo,
e o tempo. O ajuste separa os dois fatores mensuráveis que mexem no tempo:

| fator | efeito |
|---|---|
| pneu envelhecendo | mais lento, em s por volta |
| tanque esvaziando | mais rápido, em s por litro a bordo |

**A forma da curva é escolhida pelos dados** — reta, parábola ou com joelho —
pelo critério **AICc**. R² sozinho não serve: acrescentar parâmetro nunca
piora o R², então ele sempre elegeria a curva mais complexa, e com cinco
voltas uma parábola passa quase exatamente pelos pontos sem significar nada.

**2. Extrapolação.** Rodou 5 voltas de macio mas a corrida pede um stint de
20? O programa projeta, e o erro **cresce com a distância** dos dados. Fora do
intervalo treinado ele segue com a inclinação da borda — não continua a
curvatura da parábola, porque isso explode: num teste, uma parábola ajustada
nas voltas 0 a 4 e avaliada na volta 25 devolveu 18 s de tempo de volta.

### Cobertura do treino

Ver "O que o treino cobre (confiança mínima)", acima. Além do que falta, a
conta melhora com um stint mais longo (mostra onde o pneu começa a cair) e
com um segundo stint com o tanque bem diferente (separa o pneu do
combustível).

### Separar o pneu do combustível (opcional)

Com **um stint por pneu** os tempos valem como foram medidos — pneu e
combustível juntos, que é o que você vê na pista. Para o programa separar os
dois efeitos, precisa de **dois tanques por composto**. Dentro de um stint,
idade do pneu e combustível queimado são inseparáveis — a volta 5 sempre tem 5 voltas de pneu *e* 5 de
tanque. Medido nos dados reais daqui: correlação **−0,99999**. Nenhuma
regressão separa isso.

Para separar, rode dois stints do mesmo composto com cargas bem diferentes
(ex.: tanque cheio e tanque pela metade). Quando não dá, o programa **recusa**
separar e diz — em vez de devolver dois números que o dado não determina.

Validado com compostos de comportamento conhecido, 6 voltas em dois tanques:

| composto | pneu medido | real | combustível medido | real |
|---|---|---|---|---|
| Soft | +0,427 s/volta | 0,45 | +0,017 s/L | 0,020 |
| Medium | +0,261 | 0,22 | +0,028 | 0,020 |
| Hard | +0,134 | 0,10 | +0,026 | 0,020 |

A ordem sai certa e as magnitudes ficam próximas. Com um tanque só, o
programa recusa separar e avisa.

## Identificação automática de carro e pista

O **carro** sai direto do pacote (`car_code` traduzido pela base local) e a
**categoria** (Gr.3, Gr.X e afins) vem do pacote C.

A **pista** não existe no protocolo. O programa a reconhece, ao encerrar a
sessão, de dois jeitos, nesta ordem:

**1. Pela posição do carro.** As coordenadas do jogo são fixas para cada
traçado, e o projeto [gt-telemetry](https://github.com/zetetos/gt-telemetry)
(licença MIT) publica uma volta de **85 traçados** numa grade de 16 m — em
`dados/tracados_gt_telemetry.json`, atualizável com
`python helper/atualizar_tracados.py`. As suas voltas são comparadas a cada
traçado por duas medidas: quanto das suas amostras cai nele e quanto dele você
percorreu (a segunda é o que separa o traçado curto do longo que o contém). O
**sentido** da volta separa as pistas que existem nos dois sentidos.

| Medido | |
|---|---|
| sessões gravadas aqui (Road Atlanta, Autopolis ×2) | nota 1,000 no traçado certo, aceito |
| os 85 traçados, cada um contra todos (com e sem ±3 m de ruído) | 85 certos; 82 aceitos direto, 3 pedem confirmação, nenhum aceito errado. Até a 0.14.0 eram 71 aceitos: com/sem chicane e Spa/Spa 24h diferem em poucos metros, e agora se separam pelo trecho que só uma tem |
| as 5 sessões de Spa de 04/11 (gravadas como "Spa 24h") | as 4 de 3 voltas: traçado normal, aceito; a de 1 volta fica sem decisão — nunca 24h |
| 30% ou 60% de uma volta (pedaço) | nunca aceito como outra pista: só decide sozinha uma volta que fecha. Até a 0.14.0, 30% de Suzuka era aceito como "East Course" |
| os 36 que têm versão invertida, percorridos ao contrário | 36 viram a versão "Reverse" certa |

Quando o reconhecimento é aceito (nota alta, folga sobre o segundo, sentido
certo), a pista é preenchida sozinha. Senão, o programa mostra os palpites e
pergunta.

**2. Pelo catálogo**, para pista fora da base: comprimento da volta, número de
curvas, **reta mais longa** e **desnível**, medidos e comparados ao catálogo
oficial (`dados/course.csv`). Menos confiável — foi assim que Road Atlanta saiu
como Willow Springs.

Quando você confirma, a **assinatura de forma** do traçado também fica
guardada em `dados/pistas_conhecidas.json`.

**A pista do campo é conferida.** O campo Pista guarda a da última sessão;
se as voltas não passam pelo traçado dela (menos da metade), ou a posição
reconhece outra pista, o programa avisa e pergunta antes de gravar a sessão
com o nome errado.

### Pista nova (fora da lista)

Pista que o jogo ganhou depois da base do programa não tem traçado nem linha
no catálogo: não tem como ser reconhecida sozinha. Para ela, o botão **Nova
pista...**, ao lado do campo Pista:

1. Dê um nome e clique em **Adicionar**.
   - Com uma sessão dela aberta (com pelo menos uma volta inteira), o
     traçado sai dessa sessão na hora: a sessão fica com o nome, entra no
     mapa da pista, e pronto.
   - Sem sessão aberta, a pista entra na lista e já fica escolhida no campo
     Pista; o traçado é guardado ao encerrar a primeira sessão nela.
2. Daí em diante a pista é **reconhecida pela posição**, como as da base, com
   o nome que você deu — e o mapa acumulado, os limites e a estratégia
   funcionam por esse nome como em qualquer outra.

Também dá para só digitar o nome no campo Pista antes de abrir a sessão: ao
encerrar, o programa pergunta se é uma pista nova e guarda o traçado.

O traçado é uma volta sua na mesma grade de 16 m da base, em
`dados/pistas_usuario.json`. Nome que já está na lista não vira pista nova,
e o programa avisa se o nome parece o de uma que está (digitar "SUGO" acha
"Sugo International Racing Course", que está nos traçados da base e já é
reconhecida pela posição). "Remover da lista" tira a pista do reconhecimento;
as sessões e o mapa dela continuam, e o traçado fica guardado em
`removidas`, no mesmo arquivo.

## Limites da pista no mapa

O jogo não transmite a geometria do circuito. Mas o pacote C diz, 60 vezes
por segundo e **para cada pneu**, em que piso ele está: asfalto, zebra ou
grama. Onde um pneu troca de piso passa uma borda — e com a posição e o rumo
do carro dá para saber onde estava aquele pneu. São pontos **medidos** do
limite do jogo:

| Troca | Borda |
|---|---|
| asfalto ↔ zebra | a linha do limite da pista |
| zebra ↔ grama | a borda de fora da zebra |
| asfalto ↔ grama | a borda do asfalto, onde não há zebra |

### Mapa acumulado: todas as sessões da pista num mapa só

Cada sessão vê um pedaço da pista — a faixa que as suas voltas usaram e as
bordas onde os pneus passaram. O programa guarda, por pista, um mapa em
`dados/mapas/`, que se atualiza sozinho cada vez que você encerra, abre ou
importa uma sessão (em segundo plano). Na primeira vez de uma pista, ele
junta também todas as sessões dela que já estão em `sessoes/`. As
coordenadas do jogo são fixas para cada traçado, então sessões diferentes se
somam: em Autopolis, duas sessões concordam em 0,3 m na mediana.

De cada sessão entra:

- das **voltas livres** (inteiras, sem box, comprimento normal): a linha e a
  faixa de asfalto confirmada pelos pneus — pneu com letra T (asfalto) ou C
  (zebra) está na pista; com outra letra, está fora, e a borda fica antes dele;
- das **voltas restritas** (de saída, de box, parciais, de comprimento
  estranho): só os trechos em que o carro está dentro da faixa das livres. O
  pit lane fica de fora, o resto da volta entra;
- as **bordas** que os pneus cruzaram, só nesses trechos aceitos.

Volta de "Mapear limites" conta como livre mesmo devagar — é ela que vai
rente às bordas. Só reabastecer ou trocar pneu a faz contar como box.

O que fica de fora, e por quê:

| O quê | Exemplo | Como é pego |
|---|---|---|
| volta livre fora da linha | posição corrompida, outra variante | mais de 10% dos pontos a 25 m da linha da sessão: sai inteira |
| trecho de pit lane | a volta da parada passa 21 m ao lado da pista (Road Atlanta, 26/10) | fora da faixa das voltas livres ± 1 m |
| sessão de outra pista ou outro sentido | pista informada errada | comparada com as outras sessões e com o traçado de referência da pista (85 conhecidos) |
| ponto de borda que destoa | pneu na pintura do pit lane | mediana e MAD em trechos de 10 m |
| linha de zebra no meio do asfalto | outros pneus andaram na pista além dela | não vira borda |
| a mesma sessão em dois arquivos | cópia, importação | conta uma vez (pela data de criação) |

A borda final, ponto a ponto (a cada 2 m), na ordem:

1. **medida** pelos seus pneus (borda de fora da zebra ou do asfalto);
2. **linha da zebra** medida + a largura da zebra (medida na própria pista);
3. **interpolada** entre medidas em buracos de até 10 m;
4. **cercada pelos pneus**: um pneu no asfalto ou na zebra e outro logo fora
   dela, a até 2,5 m um do outro — o carro montado na borda. A borda fica no
   meio, com erro de no máximo metade do cerco;
5. **levantamento importado** (ver abaixo), onde não há medida sua;
6. **interpolada** em buracos de até 60 m, só onde os pneus seguiram perto da
   borda (entre os ápices de um S, não);
7. **estimada**: logo além do pneu mais de fora de todas as voltas, sem
   passar de onde um pneu já esteve fora. Não se inventa asfalto onde
   ninguém passou — cada sessão nova alarga a faixa.

No desenho, a borda medida, cercada, interpolada ou importada tem um traço
claro; a estimada é só o contorno do asfalto. O relatório diz quanto de cada
lado é medido e quanto foi cercado pelos pneus.

Medido nas cópias das sessões reais (27/10/2026): Road Atlanta, 2 sessões e
42 voltas, borda medida em 13% e 8% da volta (esquerda/direita) e
interpolada em mais 5%; Autopolis, 3 sessões, 64 voltas e o levantamento da
comunidade, 10-12% medidos pelos pneus, 82-86% importados, largura de
12,5 m (o levantamento sozinho dava 12,4 m).

**Janela "Mapa da pista..."** (aba Sessão): o mapa colorido por quantas
voltas passaram em cada ponto, o resumo, e a lista de sessões — usada, de
onde vem a linha de referência, ou fora e por quê. "Recalcular com todas as
sessões" refaz tudo a partir de `sessoes/` (depois de corrigir a pista de
uma sessão, por exemplo). "Tirar sessão do mapa" remove uma. Sessões que
você apaga da pasta continuam no mapa: o que elas ensinaram não depende do
arquivo.

### Mapear limites

Voltas de corrida tocam pouco a borda de fora, então existe o modo de
captura **Mapear limites**:

1. Em Sessão → Capturar, escolha **"Mapear limites"** e abra a sessão.
2. Ande devagar (60 a 100 km/h) com o carro **montado na borda da
   esquerda**: as rodas da esquerda fora (na grama, ou além da zebra) e as da
   direita dentro. Uma volta assim, e outra montado na borda da **direita**.
   Onde o carro fica montado, a borda fica cercada entre os pneus; cada vez
   que um pneu troca de piso, o ponto vira borda medida. Mais devagar nas
   curvas também serve; só abaixo de ~20 km/h os pneus deixam de marcar.
   Na sessão de Suzuka de 08/11/2026, o carro ficou montado em 70-74% das
   voltas: 23% e 11% de borda medida, e mais 30% e 40% cercada.
3. Encerre: o programa diz quanto de cada lado da volta ficou medido. As
   voltas dessa sessão ficam fora dos relatórios e da estratégia, e entram no
   mapa da pista.

### Limites da comunidade

O botão na aba Sessão baixa as bordas da pista
levantadas por outros pilotos no projeto
[gt7-datalogger-track-data](https://github.com/jbhoorasingh/gt7-datalogger-track-data)
(domínio público, CC0), quando houver: 27 traçados hoje — Autopolis, Suzuka,
Spa, Monza, Fuji, Laguna Seca, Mount Panorama, Deep Forest, Trial Mountain e
outros; Road Atlanta ainda não. Eles medem dirigindo, e o que marcam é o
**fim do asfalto**: bate com a linha da zebra e com a borda do asfalto
medidas aqui (0,46 e 0,43 m na mediana), não com a borda de fora da zebra
(1,0 m). Por isso, no mapa, o levantamento só entra onde você não mediu — e,
onde os seus pneus passaram além dele, ganha a largura da zebra. Entram só as
bordas (`edge` e `auto`), não muros nem áreas de escape. Ficam em
`dados/limites_pistas.json` (com os pontos aprendidos antes de 27/10/2026).

É o limite **do jogo**, que é o que vale para a sua volta. Bases da pista
real (a TUM Racetrack Database, por exemplo) cobrem poucos circuitos, têm a
largura tirada de satélite sem precisão declarada e medem o asfalto, não a
linha do limite — por isso não são usadas.

## Nome do carro

O pacote traz só o id interno do veículo (`car_code`, offset 0x124). A tabela
id → nome **não** vem na telemetria: ela é extraída dos arquivos do jogo pela
comunidade e está em `dados/cars.csv` (fonte:
[ddm999/gt7info](https://github.com/ddm999/gt7info)). Depois de um update do
GT7, carros novos aparecem como `id N (fora da base)` — atualize com:

```bash
python helper/atualizar_carros.py
```

---

## Campos desconhecidos

Nem tudo no pacote foi decifrado. São posições reais do struct que o jogo
envia e cujo significado ninguém publicou.

### O que já foi medido aqui

Coleta de 3604 amostras (60 s a 60 Hz, pacote C, PS5 em pista):

| Campo | Offset | Resultado medido |
|---|---|---|
| `padding` | 0x93 | sempre 0 — alinhamento depois de acelerador/freio |
| `unknown_float_1..8` | 0xD4–0xF3 | **sempre 0 nas 3604 amostras** — reservado. O PDTools confirma: `sr.Position += sizeof(int) * 8; // Seems to be reserved - server does not set that` |
| `powertrain_type_flag` | 0x13E | sempre 0 em carro a combustão. O PDTools identifica como tipo de powertrain (`4 = electric`) |
| `no_gas_consumption` | 0x13F | sempre 0. O PDTools identifica como flag de consumo de combustível desligado |
| `unknown_float_11` | 0x154 | **varia** — `Unk7` no PDTools, `UNKNOWNFLOAT11` no gt7-udp. Ninguém publicou o que é — ver abaixo |

As duas referências divergiam sobre os 4 bytes em 0x13C–0x13F, e os dados
daqui resolveram: 0x13C e 0x13D acompanham acelerador e freio exatamente
(0–255), confirmando `throttleFiltered`/`brakeFiltered` do gt7-udp; 0x13E e
0x13F ficam em 0 num carro a combustão, o que casa com os nomes do PDTools.

### `unknown_float_11` (0x154): o que os testes dirigidos mostraram

Cinco coletas (livre, carro aspirado, ponto morto rolando, freada forte e
45 s em reta com entradas constantes):

- **Não segue o turbo.** A hipótese inicial (r = +0,91 com boost) caiu: num
  Abarth B.A.T 1 aspirado, com `boost` cravado em −100 kPa, o campo continua
  variando de 0 a 1,25.
- **Não é força nem pedal.** Durante uma freada de 142 km/h a 0 com freio em
  100% constante, ele oscila a **~4,6 Hz** entre 0,58 e 0,85 (84% da variação
  está nessa componente rápida) enquanto o `surge` fica liso em −8 m/s².
- **Decai exponencialmente até zero** quando o carro para, com constante de
  tempo de ~0,1 s (fator ~0,84 por pacote).
- **Carrega informação que não está em nenhum outro campo.** Em 45 s de reta
  com acelerador travado em 100%, 4ª marcha, volante em 0,000 e guinada
  constante, ele ainda varia de 0,68 a 1,36. Removendo a tendência lenta de
  todos os ~100 campos, a melhor correspondência com qualquer um deles é
  0,40 (`road_plane_y`) — ou seja, nenhuma.
- **Troca de sinal conforme a condição**: ponto morto rolando dá só negativos
  e pequenos (−0,14 a 0); em 4ª freando forte dá só positivos (0 a 1,22);
  pilotagem livre dá −0,71 a +2,66.
- **Depende de movimento, não do motor.** Teste decisivo: freio e acelerador
  pisados juntos, carro imóvel. Em 152 amostras nessa condição, com a rotação
  varrendo de 2621 a **12964 rpm**, o campo ficou em zero (mediana 0,000006;
  86% exatamente 0). Os poucos valores não nulos são a cauda de decaimento dos
  0,3 s seguintes a uma parada. Isso elimina torque de motor, vibração de
  motor, rotação e qualquer grandeza da transmissão.
- **Liga com o movimento e satura.** Média por faixa: 0,02 parado → 0,50 entre
  0 e 5 km/h → ~0,66 estável de 5 a 80 km/h → 0,92 acima de 110 km/h. Não é
  proporcional à velocidade.
- **Independe do piso**: todas as coletas foram em asfalto (`TTTT`), então
  esse fator ainda não foi testado.

Ainda **sem nome definitivo**, mas descartados por medição: acelerador, freio,
turbo, aceleração longitudinal, escorregamento de pneu, curso de suspensão,
volante e rotação.

**Nomes que outros projetos dão a 0x154, e que as medições daqui não
sustentam** (conferido em 25/10/2026): o gt7-datalogger chama de
`engine_torque_norm` ("torque do motor normalizado", atribuído a engenharia
reversa da comunidade); o gt-telemetry, de "possivelmente carga do motor". O
teste decisivo acima contradiz os dois: carro imóvel, motor varrendo de 2621 a
12964 rpm com acelerador e freio pisados, e o campo em zero. Fica sem nome.

**O que as fontes públicas diziam sobre 0x154 antes disso:** nada. O PDTools do Nenkai —
quem fez a engenharia reversa original — chama de `Unk7`, sem comentário. O
gt7-udp chama de `UNKNOWNFLOAT11` e registra que "o pacote `~` ainda está sob
pesquisa em andamento para determinar a função dos inteiros e floats
desconhecidos". A issue do SimHub que enumera os campos estendidos simplesmente
omite esse float. Nenhuma outra implementação verificada (GT7Proxy,
grandturismo-srs-proxy, gran-turismo-query, gt7-telemetry-analyzer,
raw-sim-telemetry, TelemetryIQ, GT7Analyzer) chega a ler o pacote `~`.

A única pista pública é a prosa do gt7-udp, que diz que o pacote `~` acrescenta
"diversos dados variados, como **vetores de aerodinâmica ativa**" — sem que
exista campo de aero no struct dele.

> **Cuidado com o carro parado.** Com o carro imóvel quase todos os campos
> congelam, e o degrau do instante em que ele para faz qualquer par de sinais
> parecer correlacionado. Foi assim que apareceu um falso r = 0,978 com
> `clutch_engagement`, `flags` e `orientation_north` ao mesmo tempo. Por isso o
> script descarta amostras abaixo de `--minimo-kmh` (padrão 3 km/h).

### Como investigar

```bash
python gt7_desconhecidos.py 192.168.15.38 --segundos 60 --salvar sessoes/teste1.csv
python gt7_desconhecidos.py --csv sessoes/teste1.csv        # reanalisa sem dirigir de novo
python gt7_desconhecidos.py --csv sessoes/teste1.csv --minimo-kmh 0   # inclui carro parado
```

Use **um nome de arquivo diferente por teste** — `--salvar` sobrescreve.

O script diz, para cada campo, se é constante, como os bytes ficam lidos como
int32/uint32/bytes soltos, e o ranking de correlação com todos os campos
conhecidos. Correlação acima de 0,98 é praticamente uma identificação; entre
0,7 e 0,9 indica parentesco mas não prova nada, porque os candidatos costumam
ser correlacionados entre si (acelerador e turbo, por exemplo).

Para separar, faça **teste dirigido**: isole uma variável por vez e compare os
CSVs — carro aspirado versus turbo, ponto morto rolando, freada forte em reta,
esterçar com o carro parado, ligar e desligar o ABS.

---

## Registro de execução (logs)

O programa grava o que aconteceu em `logs/monitor.log`. Isso existe por um
motivo concreto: a interface engole exceções de propósito para não morrer no
meio de uma sessão, e sem registro o erro aparecia por um instante numa
etiqueta reescrita 20 vezes por segundo — e acabava ali.

Na barra inferior há o botão **Log**: mostra as últimas linhas e abre a pasta.

```
2026-09-21 12:23:09,406 INFO  gt7.cliente [gt7-udp] conectado: pacote C (368 bytes) de 192.168.0.10
2026-09-21 12:23:41,882 AVISO gt7.cliente [gt7-udp] buraco de 37 pacotes (~617 ms) no packet_id 84120
2026-09-21 12:24:55,113 INFO  gt7.cliente [MainThread] desconectado | 84300 recebidos, 84263 decodificados, 0 erros, 37 perdidos (0.04%), 843 heartbeats
```

**O que é registrado**

| Área | O que entra |
|---|---|
| Rede | conexão, formato detectado, troca de tipo de pacote, rodízio automático, buracos de 10+ pacotes, resumo ao desconectar |
| Sessão | abertura e encerramento, voltas capturadas, arquivo gravado com tamanho, falha ao salvar rótulo de pneu ou inclusão de volta |
| Pista | reconhecida (com confiança e motivo) ou não reconhecida, com as medidas que levaram à decisão |
| Estratégia | curva escolhida por composto, R², sigma, e se o combustível pôde ser separado do desgaste |
| IA | backend, modelo, duração da chamada e tokens consumidos (API) ou código de saída (assinatura) |
| Falhas | toda exceção não tratada — da interface, das threads e do programa |

**Repetição.** Um pacote que não decodifica não decodifica 60 vezes por
segundo. O que vem do caminho quente é gravado no máximo uma vez a cada 30 s,
com a conta do que ficou de fora:

```
AVISO gt7.cliente [gt7-udp] falha ao decodificar (296 bytes, tipo B): magic inválido (+1798 vezes em 30.0 s)
```

O custo disso no laço de 60 Hz é de **0,5 µs por chamada** contra um orçamento
de 16.667 µs por volta do laço.

**Tamanho.** 1 MB por arquivo, 5 anteriores guardados: no máximo ~6 MB. Nunca
cresce além disso.

**Mais detalhe.** Para investigar um problema que só acontece na sua máquina:

```bash
set GT7_LOG=DEBUG && python gt7_monitor.py
```

Aceita `DEBUG`, `INFO`, `AVISO`, `ERRO`, `GRAVE`. Os programas de terminal
(`gt7_console.py`, `gt7_relatorio.py`, `gt7_simulator.py`) também escrevem na
tela; o monitor só no arquivo, a menos que você passe `--verboso`.

---

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| `não foi possível abrir a porta 33740` | outro programa de telemetria já está usando a porta (SimHub, outra instância deste) |
| Fica em "aguardando" para sempre | IP errado, PS5 em outra rede/VLAN, ou firewall do Windows bloqueando o Python — libere UDP 33740 de entrada |
| Conecta mas nada muda | o jogo está no menu; entre em uma pista |
| `magic inválido após decifrar` | pacote de outro jogo/versão chegando na porta |
| Taxa bem abaixo de 60 Hz | Wi-Fi ruim; prefira cabo no PC |
| Qualquer outra coisa estranha | abra `logs/monitor.log` (botão **Log** na barra inferior) — é onde as falhas engolidas pela interface ficam gravadas |

---

## Próximos passos possíveis

O que falta é ajuda **durante** a corrida (detalhes e ordem em
`ESTADO_DO_PROJETO.md`, seção 17):

- Delta ao vivo contra a melhor volta
- Volta fantasma de referência sobreposta ao vivo, durante a pilotagem
- Exportação para MoTeC i2
- Avisos falados, estratégia acompanhada ao vivo, painel no celular
- Faixa de dispersão de todas as voltas sobreposta à melhor
- Biblioteca de voltas de referência com busca por carro/pista
- Ficha de acerto por sessão
- Descoberta do console na rede, sem digitar o IP

Depois disso, um app Android nativo, para usar o programa sem o PC: o
celular recebe a telemetria do PS5 direto pelo Wi-Fi.

---

## Referências

- [Nenkai/PDTools](https://github.com/Nenkai/PDTools) — implementação de referência em .NET e documentação do `SimulatorInterface`
- [MacManley/gt7-udp](https://github.com/MacManley/gt7-udp) — parser em C++ com os structs dos pacotes A/B/~/C
- [snipem/gt7dashboard](https://github.com/snipem/gt7dashboard) — dashboard em Python, referência dos offsets do pacote A
- [Gran Turismo 7 Telemetry UDP support — GTPlanet](https://www.gtplanet.net/forum/threads/gran-turismo-7-telemetry-udp-support.405879/) — thread onde o protocolo foi engenharia-reversa
- [SimHub #2254](https://github.com/SHWotever/SimHub/issues/2254) — descrição dos pacotes estendidos B/~/C
- [ddm999/gt7info](https://github.com/ddm999/gt7info) — base de carros, fabricantes e circuitos extraída dos arquivos do jogo
- [vthinsel/GT7Tracks](https://github.com/vthinsel/GT7Tracks) — captura de traçados por pista, referência para reconhecimento automático
