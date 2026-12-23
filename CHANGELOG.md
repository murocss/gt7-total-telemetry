# Registro de desenvolvimento

O que foi construído, por quê, e o que se aprendeu medindo. O `README.md`
explica **como usar** o programa; este arquivo guarda **por que ele é assim** —
as decisões que parecem estranhas de fora, os erros que custaram tempo, e os
números que foram medidos e não devem ser re-derivados do zero.

As datas são a última modificação de cada arquivo, não a data exata de cada
mudança. Cada entrada traz a versão em que entrou (`MAJOR.MINOR.PATCH`: sobe
o PATCH numa correção, o MINOR num recurso novo); no git, cada versão tem a
etiqueta `vX.Y.Z` com o resumo dela (`git tag -n9` lista todas).

---

## 0.18.0 — 23/12/2026 — Combustível ao vivo

Primeiro recurso da rodada "durante a corrida" (combinada em 09/11): cartão
"Combustível ao vivo" no Painel, com quanto sobra ou falta para terminar,
quantas voltas o tanque dura, o consumo por volta e quantas voltas faltam.

**A conta** (`gt7/ao_vivo.py`, `CombustivelAoVivo`) fica no núcleo, sem
tkinter, e não depende de sessão aberta. Quem a alimenta é o ciclo da
interface (20 por segundo, em qualquer aba e com a tela congelada), não a
thread de rede: nada é chamado por pacote. A virada vista até 50 ms atrasada
custa uns 0,003 L.

- **Volta limpa**: vista da linha à linha, sem o tanque subir, sem buraco de
  mais de 1 s na telemetria e com pelo menos 97% da volta mais longa. A
  volta 1 fora de corrida não entra: na sala de treino ela começa na saída
  do box (Yas Marina, 16/11: 2,35 L contra 4,7 L de uma inteira).
- **Média das 3 últimas.** Na corrida de 26/10, com 3 ou com 5 voltas o erro
  da sobra prevista é o mesmo (0,47 e 0,46 L em média); 3 acompanha antes a
  troca de mapa de combustível.
- **Fim da prova**: o total de voltas que o jogo manda; sem ele, a prova
  calculada na aba Estratégia para a pista do campo (por voltas ou por
  tempo). A nota do cartão diz qual valeu. Por tempo, acaba na 1ª passagem
  depois do zero, contado da abertura da volta 1: quem conecta depois disso
  não vê o saldo.
- **Cores**: vermelho falta; amarelo sobra menos de meia volta; verde sobra
  mais. Com parada ainda por fazer, "faltam" é o que se tem de abastecer.
- Contador de volta andando para trás ou outro carro recomeça a medida: pode
  ser outra pista.

**Conferido com a corrida real de 26/10** (cópia, a 20 Hz): da parada até a
bandeirada a sobra prevista ficou entre 2,5 e 4,0 L; terminou com 2,77 L.
Virou teste em `test_sessoes_reais.py`. Não foi conferido com o console
ligado: o `total_laps` numa corrida por tempo nunca foi medido.

**O cartão fica ao lado dos pneus.** Numa linha própria, ele empurrava os
pneus para fora da janela padrão (visto na captura de tela). As colunas dos
pneus ficaram mais estreitas para caber em 1000 px.

Simulador: `--corrida N` (total de voltas no pacote) e `--consumo` (L/s).
Inventário da interface regravado: só entraram os textos do cartão. 445 →
470 testes, em 3.14 (o 3.13 não está instalado no computador novo).

## 0.17.0 — 16/11/2026 — Estratégia: confiança mínima, voltas digitadas e mapa por pneu

O piloto listou o que o recurso de estratégia tem de cumprir e pediu para
conferir e implementar o que faltasse. Já cumpria: prova por voltas ou por
tempo; paradas e pneus obrigatórios na conta; curva do pneu estendida a partir
de poucas voltas; vida do pneu opcional, com a curva decidindo se vale trocar
(tempo de parada e tanque junto); autonomia pelo consumo medido em cada pneu
e mapa; pneu e mapa rotulados à mão (o jogo não manda nenhum dos dois; o
palpite de composto pela aderência não tem confiança para decidir sozinho).
Faltava, e entrou — de novo em cópias isoladas, com a bateria inteira nos
dois Pythons a cada etapa (423 → 435 → 445):

**O efeito do mapa não passa de um pneu para outro.** A 0.16.0 estimava
"médio no mapa 3" a partir do macio treinado nos mapas 1 e 3
(`com_mapas_derivados`, `efeitos_dos_mapas`). O piloto pediu o contrário:
o efeito do mapa é de cada combinação pneu + mapa, medida. Saíram as duas
funções; só o treinado (ou digitado) vira opção da conta.

**Confiança mínima** (`estrategia.confianca`, `stint_maximo`,
`avaliar(exigir_confianca=True)`, que a aba sempre usa). Para uma opção (pneu
· mapa) entrar na conta: 5 voltas limpas (medido em 12/09: com 5 a
degradação sai com ±0,19 s/volta; com 12, ±0,06) e um stint de pelo menos
1/3 do stint mais longo que a prova pode pedir dela — a prova, limitada pela
vida informada e pelo tanque (a conta não estende a curva mais que 3×).
Confiança alta: 12 voltas e 2/3. Abaixo do mínimo a opção fica fora e o
resultado diz o que falta ("um stint de pelo menos 9 voltas"); confiança
média na vencedora vira nota. Informar a vida do pneu diminui o treino que a
conta exige. Pelo motor direto (`avaliar` sem o parâmetro) nada muda.

**Consumo ligado ou desligado, e quanto o tanque dura.** Cada opção diz de
onde vem o consumo (`consumo`: "medido", "desligado" — voltas gravadas sem
o tanque baixar — ou "sem dado" — só voltas digitadas); o diálogo de stints
mostra "combustível 3,20 L/volta" ou "consumo DESLIGADO" em cada stint
(`analysis.consumo_do_stint`). Sem consumo medido, o piloto diz quantas
voltas o tanque dura (`Corrida.autonomia_voltas`, quadro "Combustível sem
consumo medido"); vazio = a prova toda, com aviso. O consumo medido sempre
vale mais.

**Voltas digitadas, volta a volta, por pneu e mapa**
(`modelos_das_sessoes(digitadas=...)`, quadro "Voltas digitadas (stint sem
gravação)"). No lugar do "pneu digitado" de um tempo só: o pneu, o mapa e o
tempo de cada volta, separados por espaço. Vira um stint (idade 0, 1, 2...),
com a curva saindo das voltas; mesmo pneu e mapa de um treino gravado, soma
a ele (e o ajuste não separa pneu de combustível, porque as digitadas não
têm tanque). Volta ruim digitada também fica fora como pico. Preferência
antiga com um tempo só vira um stint de uma volta.

**Sem os multiplicadores; tempo de parada obrigatório.** O piloto treina numa
sala com as regras e os multiplicadores da prova, e o que a telemetria mede já
é o da prova: a pergunta e os campos de consumo × e desgaste × saíram (o
motor continua aceitando, com 1). "Tempo médio de cada parada" começa vazio e
a conta não calcula sem ele (o botão do tempo medido preenche; o quadro dele
aparece mesmo antes de rotular os pneus).

**Pneus e mapas a considerar; o que o treino cobre.** "Pneus permitidos"
virou "Pneus a considerar" (a regra e o que o piloto acha viável) e os mapas
viraram uma lista fixa de 1 a 6, sempre à vista, com os do treino marcados de
início (a lista lembra o que o piloto mexeu: `_Marcaveis.tocadas`). A área
mostra "O que o treino cobre": uma linha por pneu × mapa considerados, com as
voltas, o consumo, quanto o tanque dura, o stint mais longo da prova, a
confiança e o que falta — pneu considerado sem treino aparece como "sem
treino"; quem o piloto acha inviável sai dos considerados e deixa de ser
pedido. Mapa de stint não marcado aparece como "1 (não marcado)". Botão
"Rotular pneus e mapas..." na aba (abre o diálogo de stints).

Conferido com a sessão real de treino de Road Atlanta de 25/10 (cópia): o
arquivo, sem a coluna de mapa, abre; a conta sai coerente; médio obrigatório
sem treino de médio explica em vez de inventar.

**Testes:** `test_confianca_estrategia.py` (15), `test_treino_estrategia.py`
(8); os de propagação viraram testes de que ela não existe; os da aba,
para o tempo de parada obrigatório, as voltas digitadas e o fim dos
multiplicadores. Inventário da interface regravado.

## 0.16.0 — 16/11/2026 — Estratégia por perguntas e mapa de combustível

O piloto pediu: a aba Estratégia por perguntas (lista suspensa e caixas de
marcar) para as regras da prova; pneus obrigatórios e permitidos por dureza;
tirar o consumo digitado ("irrelevante, depende da tocada e do mapa de
combustível") e, no lugar, marcar o mapa de combustível de cada sessão de
treino para a conta usar; o motor mudado para isso e otimizado. Junto, as
duas correções pequenas que estavam oferecidas (a barra do pedal no replay
e corrigir a pista de uma sessão gravada). Cada parte numa cópia isolada do
projeto, com teste que falha no código antigo, aplicada e com a bateria
inteira nos dois Pythons antes da seguinte: 368 → 372 → 379 → 387 → 409 →
423 testes.

**Mapa de combustível** (`Lap.mapa`, coluna `volta.mapa` por `ALTER TABLE`
ao gravar; `analysis.segmentar_stints` traz `mapa`). O pacote não diz o
mapa: o piloto marca em "Pneus / stints..." — "Mapa de combustível da
sessão" preenche todos os stints, e cada stint pode ter o seu. Sem marcar =
mapa 1, o padrão do jogo, e a chave continua só o pneu: sessões, testes e
preferências de antes dão a mesma conta. O CSV da sessão ganhou a coluna
`mapa_combustivel`. Na estratégia, cada stint é **um pneu num mapa**
(`chave_opcao`: "Racing Soft", "Racing Soft · mapa 3"); `modelos_das_sessoes`
ajusta um modelo por pneu e mapa, e a conta escolhe o mapa de cada stint —
um mapa mais econômico pode fazer o tanque durar e poupar uma parada (teste:
30 voltas, macio a 86,0 s e 4,0 L no mapa 1, 86,5 s e 3,2 L no mapa 3;
parada de 30 s → 30 voltas no mapa 3 sem parar; de 5 s → mapa 1 com uma
parada). O efeito do mapa é **medido no treino** (`efeitos_dos_mapas`: um
pneu treinado em dois mapas dá a diferença de ritmo, média das voltas de
pneu que os dois treinos cobrem com o mesmo tanque, e a razão de consumo) e
estendido aos pneus não treinados naquele mapa (`com_mapas_derivados`,
opção marcada `derivado`, também para pneu digitado). A conta supõe que o
mapa age igual em todo pneu e não sorteia a incerteza do efeito; quando a
vencedora usa uma opção estimada, uma nota diz de onde ela veio. Treino
todo num mapa só e prova com parada: nota sugere treinar outro mapa.

**O consumo digitado saiu** (`Corrida.consumo_prova_l` e o consumo do pneu
digitado). Consumo depende da tocada e do mapa: vem do treino de cada pneu
em cada mapa, vezes o multiplicador. Pneu digitado usa o consumo do treino
dos outros pneus no mapa 1. Treino num modo sem consumo continua avisado,
agora mandando treinar com o consumo ligado. Preferência antiga com
"consumo_prova" ou consumo de pneu digitado abre normalmente (ignorado).

**Aba por perguntas** (`ui_report.PainelEstrategia`). A prova é por (Voltas
abre "Quantas voltas", Tempo abre "Duração"); Tem parada obrigatória (abre
"quantas"; marcar com 0 põe 1); Tem pneu obrigatório (abre "Quais", lista
suspensa com caixas de marcar — `_Marcaveis`, um `ttk.Menubutton` com menu
de `checkbutton` do `tema.menu`); Pneus permitidos (Todos / Só alguns, com a
lista); Mapas de combustível que a conta pode usar (só aparece com mais de um
mapa no treino); O evento fixa o combustível da largada? (Sim abre os
litros); O treino teve os multiplicadores da prova? (Não abre Consumo × e
Desgaste ×). O campo escondido não entra na conta mas fica guardado.
Regulamento por **dureza** (`estrategia.dureza`, `cumpre`): "Médio" vira o
pneu ("Racing Medium") quando só há um médio nas opções e vale em qualquer
mapa; com dois médios (Racing e Sports), qualquer um atende. Os permitidos
viram `compostos_disponiveis` (as opções); obrigatório fora dos permitidos dá
erro dizendo isso. A coluna "Obrigatório" da tabela de pneus saiu (virou
pergunta). Preferência de antes das perguntas: as respostas saem do que
estava preenchido (paradas > 0, combustível digitado, multiplicador ≠ 1,
pneu marcado obrigatório). Valor que só vale com a pergunta respondida
responde a pergunta (digitar 2 paradas marca "Tem parada obrigatória").
Inventário da interface regravado: os rótulos antigos viraram as perguntas,
saíram a caixa "Obrigatório" por pneu e o "Consumo na prova"; entraram as
perguntas, as listas, os campos de mapa do diálogo de stints e o botão
"Corrigir pista da sessão". Na tabela das finalistas, numa estratégia que
usa outro mapa, o stint do mapa 1 também diz o mapa, como no título.

**Motor mais rápido, resultado idêntico.** Com mapas, as opções por stint se
multiplicam (pneu × mapa) e a busca por conjuntos cresce junto; o tempo ia
quase todo para o Monte Carlo e para a programação dinâmica. Três mudanças
sem mudar conta nenhuma:
- `_divisoes_com_prefixos`: conjuntos vizinhos (ordem alfabética) começam
  pelos mesmos stints, e as camadas desses prefixos eram refeitas a cada
  conjunto; agora ficam guardadas (com todo estado alcançável até
  `total_max`, para valer a qualquer continuação — um estado que não
  completa não alcança um que completa, então as listas saem iguais) e o
  último stint só fecha a conta. A prova por tempo reaproveita tabelas e
  camadas entre os números de voltas (`enumerar(_cache=...)`), e
  `_Tabelas` só soma as voltas que a busca pede;
- `_Plano`: o que não muda entre sorteios (combustível a bordo em cada volta,
  linha de projeto, borda da extrapolação, queda, custo de cada parada) é
  montado uma vez por estratégia, e o fator de Cholesky uma vez por pneu
  (`_fator_sorteio`); as contas são as de `_prever_com`, na mesma ordem.

Medido nos 6 cenários do banco de prova (mesma semente, resultado igual até
o último dígito em todos, finalistas e médias): fotos 1,44 → 0,59 s; 60
voltas 3,16 → 1,35 s; 60 voltas com combustível inicial 3,64 → 1,66 s;
obrigatórios 2,65 → 1,03 s; 60 min 2,99 → 1,32 s; 90 min 5,96 → 1,90 s (a
busca dele 2,61 → 0,43 s). Com 6 opções (3 pneus × 2 mapas), prova de 90
min: a busca leva 2,0 s, contra 11,0 s sem guardar os prefixos (medido com a
bateria rodando ao lado). A bateria inteira caiu de ~140 s para ~105 s.

**Sorteio que dependia da abertura** (`_na_ordem`). Os coeficientes de cada
pneu eram sorteados na ordem de um `set` de nomes, e o Python embaralha o
hash de texto a cada processo: a mesma conta com a mesma semente dava
3994,121 s numa abertura e 3994,136 noutra. Agora é a ordem dos stints. Os
números do Monte Carlo com mais de um pneu mudam um pouco em relação a antes
(dentro do ruído do sorteio); os testes de resposta conhecida continuam
passando.

**Corrigir pista da sessão** (botão ao lado de "Nova pista..."). O programa
não troca sozinho o nome gravado, e não havia como o piloto corrigir (as 4
sessões de Spa de 04/11 gravadas como "Spa 24h Layout"): mudar o campo com a
sessão aberta não gravava nada. Agora grava a pista do campo no arquivo
(`atualizar_metadados`, que passou a dizer se gravou), tira a sessão do mapa
da pista antiga e a soma ao da nova; a confirmação diz o que a posição do
carro indica. O teste achou um defeito antigo: arquivo que nem abria fazia
`atualizar_metadados` estourar em vez de registrar a falha.

**Barra do pedal no replay** (`gt7_monitor.pedal`). No replay o GT7 manda o
pedal no fundo alternando 254 e 255 (99,6 e 100%) a cada pacote — no replay
de Sugo de 12/11, meio a meio, trocando em 80% das amostras seguidas,
acelerador e freio; ao vivo, com o mesmo controle (confirmado pelo piloto),
255 estável em mais de 150 mil amostras. Não é o controle. O número
arredondava para "100%" e a barra, com o valor exato, tremia ~4 px. A barra
anda agora em passos de 1%, iguais ao número. As contas já tratavam > 98%
como pé no fundo.

**Testes novos:** `test_painel.py` (4), `test_corrigir_pista.py` (7),
`test_motor_estrategia.py` (8: busca e simulação iguais às de antes, cache da
prova por tempo, sorteio igual com hash diferente, velocidade),
`test_mapa_combustivel.py` (22: gravação e migração, CSV, modelos por mapa,
efeito medido e estimados, conta escolhendo o mapa, regras por dureza,
diálogo de stints com Tk), `test_perguntas_estrategia.py` (14: cada
pergunta abre o campo dela, listas com caixas, preferências novas e
antigas, conta com as perguntas). Os testes do consumo digitado viraram
testes de que ele saiu.

## 0.15.0 — 09/11/2026 — Correções da revisão geral

A revisão geral de 09/11/2026 rodou o programa inteiro contra as 36 sessões
gravadas (por cópia), o simulador ponta a ponta, o monitor ao vivo, a
interface com as maiores sessões e testes de robustez — sem mudar nada. Não
achou falha que trave, perca dado ou estrague sessão; achou 4 problemas que
afetam dados ou contas, um ponto fraco no "Mapear limites" e detalhes
menores. Esta versão corrige todos. Cada correção foi feita numa cópia
isolada do projeto (git worktree), testada sozinha — inclusive conferindo
que o teste novo FALHA no código antigo —, aplicada, e a bateria inteira
rodada de novo nos dois Pythons antes da seguinte. Bateria: 297 → 368 testes
(7 deles com as sessões reais, pulados sem `sessoes/`). Inventário da
interface regravado: entraram o botão Cancelar e o campo "Consumo na prova";
nada saiu.

**Spa e Spa 24h, Monza com e sem chicane** (`tracks._desempatar_variantes`).
As sessões de Spa de 04/11 estão gravadas como "Spa 24h Layout", mas ~13%
dos pontos de cada uma caem em trechos que só o traçado normal tem, e
nenhum em trecho só do 24h. A nota não separa as duas variantes — diferem
menos que a grade de 16 m na maior parte da volta. O desempate olha o trecho
PRÓPRIO de cada uma (células a mais de uma célula de qualquer célula da
outra): uma volta inteira de uma variante passa por todo o traçado dela.
Percorreu o trecho próprio de A e não o de B: é A. Em dúvida, não decide (a
pergunta continua). Vale também na conferência do campo Pista ao encerrar a
sessão. As 4 sessões de Spa com 3 voltas saem "Circuit de Spa-Francorchamps";
a de 1 volta fica sem decisão — nunca 24h. **O nome gravado nelas não muda
sozinho**: corrigir o campo Pista dessas sessões tira a mistura do mapa de
Spa (uma delas foi recusada por estar 7% fora das outras).

**Pedaço de volta não decide a pista** (`tracks._fecha`). 30% de uma volta
de Suzuka cabia inteiro no "Suzuka Circuit East Course" e era aceito, nas 8
sessões. Agora só decide sozinha uma volta que fecha (termina a até 60 m, ou
3% do que andou, de onde começou); só com pedaços, o motivo diz "nenhuma
volta fecha" e a pergunta continua. Os 85 traçados, cada um contra todos,
com e sem ±3 m de ruído: 170 de 170 certos, 164 aceitos direto, nenhum
aceito errado (até a 0.14.0, 71 dos 85 aceitos).

**Treino sem consumo de combustível** (`Corrida.consumo_prova_l`, campo
"Consumo na prova (L/volta)"). Nos treinos de Suzuka, Spa e Yas Marina
(03-04/11) o tanque ficou em 100 L do começo ao fim — modo sem consumo. A
estratégia contava com tanque infinito e só dizia "cargas parecidas
(correlação 0.000)". Agora: aviso claro de que o treino não gastou
combustível (e nota quando o tanque não variou entre stints), e o piloto
pode informar o consumo da prova, que vale para todos os pneus no lugar do
medido × multiplicador (o multiplicador não se aplica a ele: já é o da
prova). Toda conta de combustível passa por `_consumo()`.

**Desgaste falso por voltas ruins em sequência** (`estrategia._voltas_atipicas`).
O filtro pegava só pico isolado. No treino de Road Atlanta de 25/10, 88,2 e
89,5 s seguidas (ritmo 86,6, voltou a 87,3 depois) viravam "degradação" de
+0,18 s/volta. Regra nova: a volta que fica acima do melhor ritmo ANTES dela
e também do melhor DEPOIS dela (por mais de metade do limite, 1% da volta)
é incidente — pneu caindo, esquentando ou tanque esvaziando nunca ficam
acima dos dois lados ao mesmo tempo. **Atenção ao número fora da amostra**:
o modelo do treino de 25/10 prevendo a corrida de 26/10 errava −0,14% no
total antes e erra +0,58% agora (24 voltas limpas, RMSE 0,98 s). Não é
piora do modelo: a degradação falsa compensava, por coincidência, a corrida
ter sido um pouco mais lenta que o treino. O modelo novo descreve melhor o
pneu (o 1º stint da corrida saía 0,3 s/volta mais lento que o previsto, e o
2º até 1,5 s mais rápido no fim, com a degradação falsa).

**"Mapear limites": borda cercada pelos pneus** (`mapa`, fonte "B"). A sessão
real de Suzuka de 08/11 foi feita do jeito certo, mas mediu só 23% e 11% da
borda: o carro ficou montado na borda em 70-74% das voltas, e só a troca de
piso de cada pneu virava medida. Agora, um pneu na faixa (asfalto ou zebra)
e outro fora dela, a até 2,5 m um do outro, cercam a borda: ela fica no
meio, com erro de no máximo metade do cerco. Essa sessão sozinha passa a
ter mais 30% e 40% de borda cercada. Vale mais que o levantamento importado
e que a interpolação longa; aparece nos mapas (tela e HTML) como as outras
bordas, e o resumo do mapa diz quanto foi cercado. A instrução do diálogo
mudou de "cruze a borda" para "ande MONTADO na borda".

O resumo de cada sessão não mudou (`mapa.VERSAO` fica 1): a borda cercada
sai da faixa e do limite de fora que ele já guarda. Mudou a montagem, e o
mapa gravado guarda a borda montada — o de Suzuka só a ganharia com
"Recalcular" ou com uma sessão nova. Daí `mapa.MONTAGEM` (= 2, gravado no
mapa): ao abrir ou encerrar uma sessão da pista, o mapa montado por versão
anterior é remontado uma vez, sem refazer os resumos. No mapa real de Suzuka
(cópia): 1,1 s, e ele ganha 27% e 38% de borda cercada.

**Tempo de parada medido** (`analysis.medir_paradas`, quadro na aba
Estratégia). Custo de cada parada = a volta da parada (e a de entrada, se o
pit lane começa antes da linha) menos o mesmo número de voltas típicas (a
mediana das limpas). Corrida de 26/10: 1:29.096 + 1:58.370 − 2 × 1:27.0 ≈
33,4 s — o que o piloto usava de cabeça. Um botão põe a mediana das paradas
medidas no campo "Tempo de cada parada". Voltas de "Mapear limites" não
contam; custo fora de 5 a 180 s fica de fora.

**Estratégia: parada de 0 s, progresso e Cancelar.** Com "Tempo de cada
parada" 0 a conta subia até 30 paradas e levava 60-70 s, sem aviso nem
saída. Agora 0 é recusado com mensagem; a conta mostra a etapa
("calculando — enumerando...") e tem botão Cancelar (`estrategia.Cancelado`,
callback `aviso`). Cancelar não apaga o resultado que estava na tela.

**Interface mais leve.** Abrir uma sessão montava Relatório, Voltas e
Estratégia de uma vez (1,5 a 2,8 s com as sessões reais); agora cada aba é
montada quando fica à vista (`App._sujos`). O diagrama G-G desenhava ~1200
círculos por volta, a maioria uns sobre os outros; ponto a menos de 2 px de
um já desenhado não vira item do canvas. Escolher uma volta na aba Voltas
(corrida de 26/10): 822 → 538 ms.

**Números de volta repetidos** (`analysis.ordens_se_repetem`, `nome_volta`).
O `lap_count` reinicia ao voltar do menu, e a mesma sessão pode ter quatro
"volta 1". Alguns lugares identificavam a volta pelo número: a média
térmica por ponto trocava uma volta pela outra, uma parada na volta 7 cortava
o stint também na outra volta 7, o relatório HTML marcava como melhor todas
as voltas com o número da melhor, e a lista mostrava nomes iguais. Agora é
pela volta em si; o nome ganha a posição na sessão só onde o número se repete
("Volta 3 (13ª da sessão)", "V3 (13ª)") — quase toda sessão real tem duas
"volta 0" parciais, e só elas ganham. Os gráficos volta a volta usam a
posição no eixo quando os números se repetem entre as voltas desenhadas.
Nas 27 sessões reais, nenhum stint mudou e nenhuma volta incluída repete
número: os erros de dado estavam latentes; o que se via eram os nomes.

**Menores.**
- `session.carregar` fecha o banco mesmo quando a leitura falha: no Windows,
  o arquivo estragado ficava preso (não dava para apagar nem mover).
- A volta da parada da corrida de 26/10 está gravada como "largada" (defeito
  da 0.5.0, corrigido na 0.5.1, mas a marcação ficou no arquivo). Ao abrir,
  `consertar_largadas_antigas` troca por "box" a "largada" de volta que não
  é a 1 e que o detector vê como parada — só na memória.
- Cliente: pacote atrasado ou repetido (até 120 ids atrás do último) é
  descartado e contado em "fora de ordem". Antes ia para o gravador e o
  contador de perdidos contava 2 perdas que não existiram.
- Simulador: no Windows o relógio anda de ~15,6 ms em ~15,6 ms e o envio não
  passava de ~64 pacotes/s, nem com `--hz 600`. Agora manda em rajada o que
  atrasou (até 50 por vez; atraso de mais de 1 s recomeça sem despejar):
  600/s medidos.
- Código sem uso removido: `analysis.delta_str`, `analysis.pontos_por_distancia`,
  `estrategia.plano_de_treino`, `report._novo_id`.

**Testes trazidos da revisão.** `tests/test_robustez.py` (sintético, roda
sempre): protocolo contra lixo e pacote truncado (só `DecodeError`), Salsa20
próprio igual ao pycryptodome, gravador com pacotes embaralhados e
duplicados (mesmas voltas que em ordem) e com pausa, teleporte e contador
reiniciando, ida e volta do banco com acentos, importar duas vezes, análises
com volta vazia/1 amostra/parada/NaN, 60 provas sorteadas com as regras
conferidas no resultado, e "parada mais cara nunca pede mais paradas".
`tests/test_sessoes_reais.py` copia as sessões reais para pasta temporária
(pulado sem `sessoes/`; `GT7_SESSOES_REAIS` aponta outra pasta): treino de
25/10 prevendo a corrida de 26/10 (erro médio < 1,5%, RMSE < 1,5 s), stints
e parada medida (33,4 s) da corrida, reconhecimento de uma sessão por pista,
Spa normal, volta cortada nunca vira outra pista, mapa de Suzuka igual em
qualquer ordem e a borda cercada da sessão de mapear. No código de antes da
revisão, 6 dos 17 falham: Spa saía 24h, a volta de Suzuka cortada a 30% era
aceita como outra pista, e o resto é o que não existia (parada medida, borda
cercada).

---

## 0.14.0 — 09/11/2026 — Pneu digitado e combustível inicial na estratégia

Três pedidos do piloto: digitar o pneu e o tempo de volta à mão; considerar
o combustível inicial (1 a 100 L); e a pergunta "os multiplicadores de
consumo e desgaste entram na conta ou são só aprendizado? Se for só
aprendizado, tire, porque a tocada também muda o consumo e o desgaste".

**Os multiplicadores ficam: entram na conta.** Não são aprendizado — o
motor os aplica ao que foi MEDIDO no treino, com a tocada do piloto:
`consumo × mult_consumo` (voltas por tanque, combustível do stint,
abastecimento) e `idade = volta × mult_desgaste` (a curva do pneu medida
no treino, a vida e a queda informadas encolhem na mesma proporção). A
tocada continua lá: o que se multiplica é o consumo e o desgaste dele. O
risco é a referência: o motor supõe treino a ×1, então quem treina no
lobby da prova (com os mesmos multiplicadores) tem de deixar 1, senão conta
duas vezes. Isso não estava escrito em lugar nenhum; agora está na nota da
aba, no README e no comentário da `Corrida`.

**Pneu digitado** (`estrategia.modelo_manual`, quadro "Pneus digitados (sem
treino)" na aba). O piloto escolhe o pneu, digita o tempo de volta
(1:38.500, 1:38,5 ou 98,5) e, se quiser, o consumo. Vira um modelo
constante, sem incerteza de ajuste (`inv` vazio) e sem piso de melhor
volta; a piora vem da queda e da vida da tabela de pneus, onde ele aparece
como os treinados (obrigatório, vida, queda; a curva diz "digitado"). Os
multiplicadores valem para ele como para o treino.

- Consumo vazio = a média do treino dos outros pneus (o carro é o mesmo);
  oscilação volta a volta = a média do treino, ou nenhuma sem treino — e a
  nota diz que aí a faixa do Monte Carlo sai estreita demais.
- Pneu que já tem treino nas sessões escolhidas não pode ser digitado: o
  cálculo recusa e diz qual (enquanto se digita, vira aviso e a linha fica
  de fora). Duas linhas do mesmo pneu, tempo inválido, pneu vazio: idem.
- Digitar a média do médio das fotos (88,5284 s, 2,4 L) no lugar do treino
  dá a mesma conta: 27 voltas de médio em 2390,27 s, e a melhor continua
  13 + 14 de macio.
- Os avisos de treino ("o treino foi até a volta N", "só N voltas de
  treino") não valem para o digitado; no lugar, uma nota diz o que a conta
  supõe dele.
- Dá para calcular só com pneus digitados, sem sessão aberta. O que se
  digita sem sessão fica guardado sob a pista "" e volta ao abrir o
  programa (`mostrar(None)` lê essas preferências só na primeira vez;
  começar a gravar não apaga o que está na tela).

**Combustível inicial** (`Corrida(combustivel_inicial_l=...)`, campo
"Combustível inicial (L)", 1 a 100 e até o tanque; vazio = como antes, o
carro larga com o que o 1º stint precisa). O campo existia na `Corrida` mas
nada o usava.

- O 1º stint larga com esses litros: não vai além do que eles dão
  (`_tetos_primeiro`), e o tanque cheio pesa nas voltas quando o ajuste
  separou o efeito do combustível.
- O que sobra no tanque desconta do abastecimento da 1ª parada
  (`_litros_da_parada`); se sobrar mais do que o 2º stint precisa, ele larga
  com a sobra (`_bordo_na_largada`) — não se tira combustível na parada.
- **A ordem passa a importar**, e a busca por conjunto de pneus da 0.12.0
  supunha o contrário. Com o combustível inicial, cada pneu do conjunto é
  testado abrindo a prova; os stints seguintes continuam sem ordem. O custo
  do 2º stint depende de quantas voltas o 1º fez (a sobra), e a programação
  dinâmica continua exata: `_melhores_divisoes` passa `usado` ao custo, e no
  2º stint `usado` é exatamente as voltas do 1º. Igual à força bruta (todas
  as sequências, todas as divisões) em 30 casos sorteados, com tanque,
  abastecimento por litro e combustível separável variando: diferença zero.
- Sem combustível inicial, o caminho é o de antes (uma ordem por conjunto):
  o cenário das fotos e os 64 testes da estratégia dão o mesmo resultado.

| Fotos de 25/10 (macio 3,2 L/volta, vida 14; médio 2,4 L) | Melhor | Tempo |
|---|---|---|
| sem combustível inicial | 13 → 14 macio | 39:39.9 |
| larga com 60 L (18 voltas de macio) | 13 → 14 macio | 39:39.9 |
| larga com 40 L (12 de macio, 16 de médio) | 13 médio → 14 macio | 40:01.6 |
| larga com 20 L (6 de macio) | 6 → 11 → 10 macio | 40:07.0 |

A nota do resultado diz quantas voltas o combustível inicial dá ao pneu que
abre a prova; pneu sem consumo conhecido (digitado sem consumo e sem treino)
não tem como ser limitado, e um aviso diz isso. Prova por tempo: o mesmo,
em `_simular_tempo`.

`PNEUS` (os compostos do GT7) passou do monitor para `session.py`, para a
aba usar a mesma lista. Inventário da interface regravado: o campo
"Combustível inicial (L)", o quadro "Pneus digitados (sem treino)" e o
botão "+ Digitar pneu"; o quadro de pneus virou "Pneus (do treino e
digitados)". Nada sumiu. 25 testes novos (15 do motor, 10 da aba).

---

## 0.13.0 — 09/11/2026 — Pista nova, com o nome dado pelo piloto

Pergunta do piloto: e as pistas que não estão na lista, como a SUGO, ou uma
que o jogo ganhar depois? O programa reconheceria sozinho?

**Como era.** O reconhecimento pela posição (0.5.0) só conhece os 85
traçados do gt-telemetry, e o catálogo (`course.csv`) as 122 pistas da base.
Pista fora dos dois saía, no máximo, com um palpite errado do catálogo pelo
comprimento. E o campo Pista só listava o catálogo.

- **A Sugo já era reconhecida** pela posição (está nos traçados da base,
  nota 1,00 contra 0,29 da segunda), só não aparecia no campo Pista:
  "Sugo International Racing Course" é o único traçado da base que o
  `course.csv` não tem. `tracks.nomes()` agora junta catálogo, traçados da
  base e as pistas do piloto, sem repetir grafias do mesmo traçado (123
  nomes).
- **Pista de fato nova** não tinha como ser reconhecida. `registrar`
  guardava a assinatura de forma em `pistas_conhecidas.json`, mas essa só
  entra no caminho do catálogo, sempre perguntando.

**Pista nova** (`tracks.adicionar_pista`, botão "Nova pista..." ao lado do
campo Pista). O piloto dá o nome; uma volta inteira dele vira o traçado, na
mesma grade de 16 m e no mesmo formato dos da base (sequência de células,
`celulas_da_volta`: sem repetir a célula seguida e sem o vaivém A B A de quem
anda na divisa de duas), em `dados/pistas_usuario.json`. `referencias()` =
base + as do piloto, e `identificar_por_posicao` compara com todas: daí em
diante a pista é aceita sozinha, com o nome dele. Numa pista sintética de
~2,6 km (205 células): voltas a 0, 5 e 10 m do traçado guardado dão nota
1,00, aceitas, sentido 0,99; ao contrário, não aceita. Com ela na lista, os
85 traçados da base continuam se reconhecendo (85 de 85).

- De onde vem o traçado: da sessão aberta, se tiver volta inteira e a
  posição não a reconhecer como outra pista (a sessão ganha o nome, no
  arquivo também, e entra no mapa); senão, da primeira sessão encerrada com
  o nome no campo Pista, sem perguntar. Nome só digitado no campo, que não
  está na lista, também vira pista nova ao encerrar — perguntando.
- Nome que está na base (catálogo ou traçado) não vira pista nova; nome
  parecido com um da lista avisa antes (`parecidas`: "SUGO" acha a Sugo). Se
  mesmo assim a sessão de um nome novo cair num traçado da base, o
  programa propõe o nome da base, e o nome criado à toa sai da lista.
- "Remover da lista" não apaga: move para `removidas`, com o traçado.
- Arquivo ilegível não é sobrescrito (gravar por cima apagaria as pistas
  que estão nele): `adicionar_pista` recusa, com OSError, e a janela diz.
  Gravação por arquivo temporário + `os.replace`; falha vai para o log e
  para a tela.
- O mapa acumulado confere a sessão contra o traçado da pista nova, como
  faz com as da base (`mapa._no_tracado_conhecido` passou a usar
  `tracks.no_tracado`). O resumo das sessões não mudou: `mapa.VERSAO` fica.

**O campo Pista agora é conferido** (`_conferir_pista_informada`). Ele
guarda a pista da última sessão; indo para outra pista sem trocá-lo, a
sessão ficava com o nome errado e `registrar` **sobrescrevia a assinatura
da pista certa** com a da outra. Agora, ao encerrar:

| Situação | O que acontece |
|---|---|
| a posição reconhece outra pista | pergunta: usar a reconhecida? |
| a pista do campo tem traçado e menos da metade das voltas passa por ele | pergunta: tirar o nome desta sessão? (e o reconhecimento segue como se o campo estivesse vazio) |
| o nome não está na lista | pergunta: guardar como pista nova? |
| pista nova sem traçado ainda | guarda o traçado, sem perguntar |
| a posição confirma a do campo | nada muda |

A pergunta dos palpites do catálogo lembra o "Nova pista...".

**Nome de arquivo** (`Session.nome_padrao`). O nome da pista vira o nome do
arquivo da sessão, e o que o Windows não aceita (`<>:"/\|?*`) vira "_". Com
"/" o banco não abria (visto testando a 0.12.1, com nome de pista
sintética). Com
":" — as duas "Willow Springs International Raceway: ..." do catálogo, ou
um nome de pista nova — o SQLite gravava num fluxo alternativo do NTFS,
dentro de um arquivo "willow_springs_international_raceway" sem extensão:
a sessão sumia da lista de sessões salvas e do mapa (conferido numa pasta
temporária). Nenhuma sessão gravada aqui foi atingida.

Inventário da interface regravado: a lista de pistas ganha a Sugo, o botão
"Nova pista..." e a janela dele; nada sumiu. Os testes de `test_tracks.py`
e o inventário não leem as pistas do piloto. 28 testes novos
(`test_pistas_novas.py`: as pistas novas, o campo conferido ao encerrar com o
`_detectar_pista` de verdade, e a janela no monitor de verdade).

---

## 0.12.1 — 06/11/2026 — "Mapear limites" perdia a sessão inteira

Pergunta do piloto: o mapeamento da pista está funcionando? Nenhuma das 35
sessões gravadas tem volta de mapeamento (conferido lendo os bancos só para
leitura), então o modo nunca tinha rodado com dado real. Testado de ponta a
ponta numa pasta temporária: sessões sintéticas de "Mapear limites" numa
pista circular de ~4 km (12 m de largura, zebra num trecho), passadas pelo
mesmo caminho do monitor ao encerrar (`App._toggle_sessao` com o gravador de
verdade).

**O defeito.** Ao encerrar, o monitor roda `_marcar_boxes` antes de marcar
as voltas como "mapeamento". O detector de box tem um sinal forte "mais de
10 s abaixo de 60 km/h" — que é justamente o que uma volta de mapeamento
faz (o diálogo pede 60 a 100 km/h; rente à borda, numa curva lenta, se anda
menos). A volta ganhava a marcação "box" e, no mapa, `classificar` a punha
como restrita **antes** da exceção que já existia para mapeamento (que só
cobria box detectado sem marcação). Sem nenhuma volta livre, a sessão não
tinha linha e não entrava no mapa; a janela dizia "A sessão não teve volta
inteira para entrar no mapa".

| Sessão de mapeamento (4 voltas, rodas da esquerda e da direita) | 0.12.0 | 0.12.1 |
|---|---|---|
| 70 km/h o tempo todo | entra: borda medida em 81% / 49% | igual |
| 70 km/h com 220 m a 50 km/h (16 s abaixo de 60) | 4 voltas marcadas "box"; **nada no mapa** | entra: 81% / 49% |
| 58 km/h o tempo todo | idem, nada no mapa | entra: 81% / 48% |

**A correção.** O detector passa a dizer quando o box é **só o trecho
lento** (`so_lento`: sem reabastecer e sem trocar pneu; a volta de entrada
herda o da parada). Numa sessão de "Mapear limites", o monitor não marca box
por isso, e `mapa.classificar` também não tira a volta de mapeamento por
isso. Reabastecer ou trocar pneu continua sendo box (a volta passou pelo pit
lane, que não pode entrar no mapa). Fora do mapeamento nada muda: volta
lenta continua box.

O resumo das sessões já gravadas não muda (nenhuma tem volta de
mapeamento; para as outras voltas a regra é a mesma), por isso o
`mapa.VERSAO` ficou em 1.

Também conferido: abaixo de ~18 km/h os pneus deixam de dar ponto de borda
(o rumo precisa de 0,5 m em 0,1 s) — devagar pode, parado não. Numa pista
de ~2 km, as voltas rente à borda de dentro e de fora diferem 2,5% no
comprimento e continuam inteiras (o corte de parcial é 3%).

Testes: 5 novos em `test_mapa.py` (`MapearLimites`: volta lenta de
mapeamento continua livre e dá bordas; volta lenta fora do mapeamento
continua box; mapeamento que reabasteceu passou pelo box; encerrar pelo
monitor não marca box, salva e soma ao mapa; fora do mapeamento o monitor
marca) e 1 em `test_box.py` (`so_lento`). Rodados contra o código da
0.12.0, os 4 que tocam no defeito falham; os outros 2 garantem que fora do
mapeamento nada mudou. 244 em 3.14 e 3.13.

---

## 0.12.0 — 06/11/2026 — A conta decide quantas paradas

Pedido: o campo "Paradas no máximo" não faz sentido. O piloto diz só o que o
regulamento obriga — um mínimo de paradas e/ou quais pneus usar — e quantas
paradas fazer, pelo ritmo de cada pneu, o consumo e o tempo de parada, é a
conta que decide.

**A busca precisava mudar antes do campo sair.** Até a 0.11.0 `enumerar`
testava todas as divisões de voltas de todas as sequências de pneus, até o
máximo dado pelo piloto (2 por padrão). Barato com 2 paradas; com 5 paradas e
3 pneus numa prova de 40 voltas, mais de 400 milhões de divisões — e provas do
GT7 com consumo e desgaste multiplicados pedem 4 a 6 paradas.

- **A ordem dos stints não muda o tempo**: cada um sai com o combustível dele
  e a parada custa o mesmo antes de qualquer um. A busca passou a ser por
  CONJUNTO de pneus (macio, macio, médio), não pelas sequências.
- **As voltas de cada stint por programação dinâmica**
  (`_melhores_divisoes`): as 3 melhores divisões de cada conjunto, pelos
  tempos médios de cada (pneu, voltas) das `_Tabelas` (que vieram da prova
  por tempo e agora servem às duas). Guardar as 3 melhores de cada estado
  mantém o espelho (13+14 e 14+13), que diz o quanto a ordem pesa: nada.
- **Quantas paradas**: começa no mínimo do regulamento (ou no que tanque e
  pneu exigem) e sobe enquanto o melhor tempo ainda pode melhorar; para
  depois de duas contagens seguidas piores que a melhor (o tempo contra as
  paradas desce até o ponto certo e sobe: cada parada custa o mesmo e rende
  cada vez menos). Teto de segurança de 30. `Corrida(paradas_max=...)` ficou
  como teto opcional para quem chama o motor direto; None = sem teto.
- **Prova por tempo** reaproveita a mesma busca: para cada número de voltas
  plausível, as melhores estratégias daquela prova por voltas; fica a que,
  corrida até o fim do tempo, dá exatamente aquelas voltas. Os auxiliares
  da 0.11.0 que testavam todos os prefixos (`_plano_por_tempo`, `_prefixos`,
  `_primeira_passagem`) saíram.
- **Finalistas variadas**: no máximo 2 por conjunto de pneus e número de
  paradas. Sem isso, as 8 finalistas de uma prova longa eram permutações da
  mesma estratégia (12+12+13 e 12+13+12...) e a comparação não mostrava a
  alternativa com uma parada a mais.

Conferido: em 25 casos sorteados (até 14 voltas, 3 pneus, vida, queda,
paradas e pneus obrigatórios) a busca nova acha exatamente o mesmo ótimo que
a força bruta sobre todas as sequências e divisões, olhando uma parada além
de onde ela parou. O cenário das fotos de 25/10 continua igual.

| Caso | Paradas testadas | Melhor | Busca | Com Monte Carlo |
|---|---|---|---|---|
| 60 voltas, 3 pneus, consumo ×3, desgaste forte | 3 a 6 | 4 | 0,18 s | 4,3 s |
| sessão de 25/10, 27 voltas, macio caindo 0,5 s/volta da 8ª, parada 25 s | 1 a 4 | 2 (9+9+9) | — | 2,0 s |
| idem, prova de 90 min | — | 4 | — | 7,2 s |

Bateria de testes de 64 para 53 s (a busca nova é mais rápida que a antiga
também com 2 paradas).

**Aba**: sem "Paradas no máximo"; a nota da prova diz que a conta decide e
pede só o mínimo obrigatório; o resultado diz de quantas a quantas paradas
foram testadas. Preferência gravada com o máximo é ignorada. Nas tabelas, o
pneu escrito uma vez por sequência ("9 → 10 → 8 Racing Soft"): com 3 ou 4
paradas o nome inteiro em cada stint não cabia.

**Inventário da interface regravado** (`tests/ui_inventario.py --gravar`): a
referência da 0.7.1 tinha o rótulo "Paradas no máximo:" e a nota antiga; antes
de regravar, conferido que a nova só perde esses dois (nas telas com e sem
sessão) e passa a proteger 33 itens que vieram depois (botões do mapa, barra
de zoom, "Voltas/Tempo", cartões do Painel...).

Testes: 7 novos do motor (igual à força bruta, desgaste forte pede mais
paradas e o teto ainda funciona, sem desgaste não inventa paradas, mínimo
do regulamento, prova longa rápida, por tempo também decide e não perde
para nenhum teto fixo, finalistas variadas) e 4 da aba. 238 em 3.14 e 3.13.

---

## 0.11.0 — 06/11/2026 — Estratégia para prova por tempo

Pedido: na estratégia, poder escolher prova por voltas ou por tempo — certas
corridas não têm número de voltas, têm duração.

**Como o GT7 termina uma prova por tempo**: na primeira passagem pela linha
depois que o relógio zera (a volta em andamento é completada). Por isso o
número de voltas depende da estratégia, e o motor da prova por voltas — que
reparte N voltas fixas entre os stints — não serve. Caminho novo e separado
em `estrategia.py` (seção 5); o da prova por voltas não mudou uma linha de
conta (o cenário das fotos, 39:39.9 contra 39:50.3, continua passando).

- **`Corrida(duracao_s=...)`** / `por_tempo`; `resumo()` diz "40 min de prova".
- **Estratégia = stints em que o último vai até o fim.** `enumerar_por_tempo`
  varia as voltas dos stints anteriores; as do último saem da conta. O
  combustível dele depende de quantas voltas terá e as voltas dependem do
  peso: duas ou três passadas convergem (oscilando entre duas contagens,
  leva para a maior).
- **Plano que o tempo não deixa cumprir fica de fora**: se o relógio zera
  antes de uma parada planejada, aquele plano é o mesmo que um com menos
  paradas, que já está na lista; e paradas obrigatórias têm de acontecer.
- **Rápido**: `_Tabelas` guarda os tempos médios de volta de cada (pneu,
  combustível para N voltas) uma vez; cada divisão vira uma soma e o último
  stint uma busca binária. 35 candidatas em 0,02 s numa prova de 40 min
  (volta a volta seriam segundos); bate com a simulação volta a volta em
  1e-14 (teste).
- **Monte Carlo por tempo** (`monte_carlo_tempo`): as mesmas três fontes de
  incerteza; em cada sorteio a prova tem as voltas que tiver — uma parada que
  não acontece num sorteio rápido não acontece. Sai quantas voltas em quantos
  % das provas, e o término.

**O critério de comparação, e o primeiro que estava errado.** Comecei
ordenando pela distância percorrida no instante em que o tempo zera (27,6 =
60% da 28ª). Na captura da aba com as fotos de 25/10, "13 → 14 → 1" (2
paradas, a segunda na última volta) aparecia 2 s atrás de "14 → 14" —
terminando 26 s depois, com as mesmas 28 voltas: a parada acontecia quase
toda depois do zero e quase não contava. A classificação do GT7 é por voltas
e, com as mesmas voltas, por quem termina primeiro. Agora cada sorteio vira
um **tempo equivalente**: término menos uma volta de referência (a média de
treino do pneu mais rápido) por volta feita. Com as mesmas voltas a
diferença é quanto uma termina depois; com uma volta a mais, ela ganha uma
volta — é a distância na linha. Menor é melhor, como o tempo total. A
distância no fim do tempo ficou só como informação.

E **o término mostrado é o das provas com o número de voltas mais provável**:
a média de provas de 27 e de 28 voltas (41:04 na sessão de 25/10) era uma hora
em que nenhuma terminou; com 28, 41:18.

Números (modelos das fotos de 25/10, parada 33,4 s):

| Prova | Melhor | Voltas | Termina | 2ª |
|---|---|---|---|---|
| 40 min | macio 14 → 14 | 28 | 41:08.0 | médio sem parar, mesmas 28, +10,8 s |
| 60 min | médio sem parar | 41 | 1:00:29.7 | macio ×3 (2 paradas), +0,8 s — empate (45%) |

Cálculo completo (3000 sorteios por finalista): 1,5 s com um pneu, 2,3–3,6 s
com dois.

**Aba Estratégia**: "Prova por: Voltas / Tempo" e "Duração (min)" (vírgula
decimal); só o campo que vale fica editável; a escolha fica guardada por
pista com o resto (preferência antiga, sem a chave, é por voltas). Resultado
próprio: voltas estimadas e término, "28 (81%) / 27" quando a última volta
está no fio, "Atrás da 1ª" na linha de chegada, aviso quando a melhor faz o
número de voltas mais provável em menos de 80% dos sorteios, e a nota de que
a conta supõe você na liderança (atrás do líder, cruzar a linha logo depois
do zero ainda dá mais uma volta).

Testes: 13 novos do motor (voltas sem parada, prova mais curta que uma
volta, tabelas = volta a volta, mesmas voltas vence quem termina antes, uma
volta a mais vence, parada no fim custa a parada, vida do pneu obriga
paradas, extras em cada modo, paradas e pneus obrigatórios, nada cabe,
Monte Carlo, resumo) e 5 da aba. 227 testes em 3.14 e 3.13.

---

## 0.10.0 — 05/11/2026 — Arrastar o mapa e zoom no ponto do mouse

Pedidos depois de testar a 0.9.0: o que são as bolinhas vermelhas no mapa;
mover o mapa à vontade (com a roda apertada), independente do cursor dos
gráficos; e zoom no ponto da pista para onde o mouse aponta.

**As bolinhas** são as marcas de saída de pista que o mapa do Relatório já
tinha: 2 ou mais pneus fora do asfalto e da zebra (`off_track`, do piso que o
jogo manda por pneu), uma a cada 5 m. Não estavam explicadas em lugar nenhum;
agora a legenda do mapa traz "pneus fora" sempre que há marcas (inclusive no
Relatório), e o texto de ajuda da aba Voltas diz o que são.

**Terceiro modo do mapa, "livre"**: a mesma escala em px por metro, mas a
vista fica onde a pessoa a deixou; a seta continua andando com o cursor dos
gráficos, e passar o mouse no traçado move o cursor (como na pista inteira —
seguindo o carro isso não vale: o mapa andaria junto com o mouse).

- **Botão do meio** arrasta a pista (`scan_mark`/`scan_dragto`) e solta o mapa
  do carro. Da pista inteira, a vista passa para a escala do encaixe, no mesmo
  lugar, sem pulo.
- **Roda**: zoom no ponto sob o mouse (ele fica parado na tela; fica ~2 px de
  arredondamento depois de 9 cliques). Da pista inteira, solta o mapa ali;
  seguindo o carro, continua seguindo (o próximo movimento do cursor volta a
  centrar no carro); solto, continua solto.
- **−/+** ampliam em torno do meio da tela, sem mudar o modo (da pista
  inteira, passam a seguir o carro, como antes). "Seguir o carro" volta a
  centrar.
- Os botões da aba acompanham o modo, inclusive quando o mouse o muda
  (`MapaPista.ao_mudar_modo`); solto, nenhum fica destacado.
- Escala mínima de 0,5 para 0,1 px/m: afastando com a roda dá para ver a pista
  inteira mesmo no modo livre.

Desempenho (Road Atlanta): arrastar 3,7 ms por movimento; roda no mapa 20 ms;
mouse no traçado com o mapa solto 13,5 ms (já movendo o cursor dos 6
gráficos; busca do ponto mais perto de 4 em 4 e depois os vizinhos).

Testes: 6 novos em `test_graficos.py` (zoom no ponto do mouse partindo da
pista inteira e seguindo, arrastar solta o mapa e o cursor só move a seta,
arrastar da pista inteira sem pulo, mouse no traçado com o mapa solto, legenda
das marcas) e a aba Voltas com os botões seguindo o modo. Conferido também por
eventos do Tk de verdade (`<MouseWheel>`, `<ButtonPress-2>`, `<B2-Motion>`).

---

## 0.9.0 — 05/11/2026 — Mapa que segue o cursor e zoom nos gráficos

Pedido (com um vídeo do app Traces): acompanhar com o mouse a linha do carro
no mapa, com boa resolução dos limites da pista, e esticar os gráficos na
horizontal para ver melhor a curva do acelerador e do freio.

**Aba Voltas.** O mapa da volta saiu do meio da página rolável e ficou fixo à
esquerda (num painel com divisória arrastável), ao lado dos gráficos:

- os gráficos da volta (velocidade, pedais, lateral, rotação, temperaturas,
  balanço) ficam ligados por uma `tkcharts.Sincronia`: mesmo trecho visível,
  mesmo cursor, com os valores em cada gráfico;
- o mapa se inscreve na mesma sincronia e põe uma seta no ponto do cursor,
  apontando para onde o carro ia (rumo de alguns pontos antes a alguns
  depois: amostra a amostra o ângulo tremia);
- **Pista inteira** (como antes; passar o mouse no traçado move o cursor dos
  gráficos) ou **Seguir o carro**: escala em px por metro (0,5 a 12; abre
  mostrando ~120 m), carro no centro, barra de escala, asfalto e bordas do
  mapa acumulado (um ponto a cada 2 m). No modo seguir a pista é desenhada
  uma vez na escala e o cursor só move a vista (xview/yview);
- linha colorida pelos pedais (verde acelerador, vermelho freio, quase branco
  sem pedal — com isso a borda medida vai num cinza mais escuro, para não se
  confundir) ou pela velocidade;
- a estimativa do corredor sem mapa acumulado passou de 260 pontos por volta
  (bordas em retas de 15 m numa volta de 4 km) para um a cada ~2 m, calculada
  uma vez por sessão.

**Zoom horizontal** em todo `GraficoLinhas` (Relatório e Estratégia também,
cada gráfico por si): Ctrl + roda amplia no ponto do mouse, arrastar escolhe um
trecho, Shift + roda anda, duplo clique volta; barra com −, o zoom atual, + e
"Volta inteira" acima dos gráficos ligados. Ctrl/Shift + roda devolvem
"break": a roda sozinha continua rolando a página. O eixo Y fica o da volta
inteira (comparar trechos com a mesma escala).

**Resolução.** Os canais da aba Voltas usam as amostras como vieram (60 por
segundo, ~1 por metro; 5179 na volta de Road Atlanta) em vez da volta
reamostrada em 320 pontos; a aba Comparar reamostra a 1 ponto por metro (era
320 por volta). Para a tela, `decimar` guarda o menor e o maior de cada coluna
de pixel, na ordem em que aparecem (os picos de freio ficam; média ou "um a
cada tantos" os apagariam), com as pontas interpoladas exatamente na borda do
trecho visível.

**Desempenho** (Road Atlanta, 6 gráficos ligados + mapa):

| | ms |
|---|---|
| mover o cursor, volta inteira | 53 → **14** |
| mover o cursor, mapa seguindo o carro | 55 → **16** |
| mover o cursor com zoom | 13 |
| um passo de zoom (6 gráficos redesenhados) | 63 |
| andar (Shift + roda) | 30 |
| zoom do mapa | 19 |
| montar a aba Voltas | 543 |
| trocar para a aba Voltas | 109 (0.8.1: 97; 0.7.1: 130) |
| montar a comparação (9 gráficos, 4042 pontos) | 678 |

O que derrubou o cursor de 53 para 14 ms: o Tk redesenha os itens que cruzam a
área que mudou, e uma linha grossa num item só é redesenhada INTEIRA. Num teste
isolado, mover o cursor sobre uma linha de 1600 pontos de largura 2 custava 23
ms; em itens de 64 pontos emendados (`linha_em_pedacos`), 1,2 ms. Trocar a
junção redonda por "miter" ou "bevel" era pior (38 e 31 ms).

A faixa de números (`Tiles`) escolhe quantas caixas cabem por linha (até 6):
com o mapa ao lado, 6 caixas de 135 px encavalavam os valores. E `num` não
escreve mais "-0,000" no zero do eixo.

Testes: `tests/test_graficos.py` (26): `decimar` guarda picos e não vaza,
`Sincronia` (limites, mínimo de 20 m, âncora do zoom, andar, um redesenho por
ciclo ocioso, membros mortos saem), cursor de um gráfico nos outros, arrastar
e duplo clique, Ctrl + roda amplia no mouse e não rola a página, linha em
pedaços, mapa centrado no carro com a seta para a frente, escala e legenda
presas na tela, mouse no traçado move o cursor, aba Voltas com tudo ligado e
as amostras brutas. 203 testes em 3.14 e 3.13; o inventário da interface
(referência da 0.7.1) sem nada faltando. Fumaça com cópias das sessões reais
de Road Atlanta, Autopolis e Yas Marina (03/11), nos dois Pythons: 11 de 11;
ao vivo com o simulador: 9 de 9.

Visto com a sessão de Yas Marina: o desenho bate com o mapa (a volta 3 fica
100% dentro do corredor), mas lá só 8% das bordas são medidas e o índice da
comunidade não tem levantamento (`bundle: null`) — a faixa sai estreita (3,4 a
3,8 m em trechos), com o carro rente à borda estimada.

---

## 0.8.1 — 28/10/2026 — Troca de aba rápida de novo

Queixa: depois do visual novo, a troca de abas ficou lenta, coisa que não
acontecia antes. Medido com uma sessão real aberta (`nb.select` + `update`
até a tela assentar), a 0.8.0 era mais lenta que a 0.7.1 em quase todas as
abas — Painel 197 ms contra 139.

**Onde ia o tempo.** Nesta máquina, cada widget é uma janela do Windows e
custa perto de 1 ms para se redesenhar quando a aba aparece (80 quadros
vazios: 78 ms), e cada colagem de imagem custa ~0,1 ms (o Tk cria dois
contextos de desenho por colagem). Duas coisas da 0.8.0 pesavam:

- **imagens com pixel semitransparente** (cantos suavizados): o Tk lê de
  volta o que está atrás e mistura em software, a cada desenho. 11 botões:
  64 ms, contra 46 com a mesma imagem opaca;
- **imagens pequenas**: o ttk monta o controle colando pedaços (9 por
  controle, mais um de altura zero em cada pedaço de canto e de borda — um
  `<=` no laço do `ttk`), e com 96 px um botão largo eram 15 colagens.

**O que mudou** (o visual é o mesmo — conferido em capturas, os cartões e
as faixas nas mesmas posições):

- todas as imagens do tema são **opacas**, já compostas sobre o fundo da
  janela (todo controle do ttk fica sobre ele): `retangulo_png(...,
  sobre=FUNDO)` sai em RGB. Só a seta da lista fica transparente (vai sobre
  campos de cores diferentes); `test_imagens_opacas` confere;
- imagens **grandes o bastante para uma colagem por pedaço**: botões e abas
  320×48, campos 640×48, barras de rolagem 1024; as abas só têm borda
  embaixo (2 colagens em vez de 9+);
- **Painel em canvas**: cada cartão é um `Cartao` (um canvas que desenha o
  fundo de cantos redondos com 4 imagens de canto e retângulos, o título, os
  rótulos e os valores); os indicadores das flags são desenhados no cartão
  (`Led` deixou de ser um canvas cada). Conta-giros e barras continuam
  canvas próprios, embutidos. **121 widgets → 13.** Os valores são `Texto`,
  que só reescrevem quando mudam e respondem a `cget("text")`;
- **faixa de números** (`tkcharts.Tiles`, Relatório e Voltas) num canvas só:
  eram um quadro e dois rótulos por número (36 janelas para 12 números);
- **"Todos os campos" ao vivo a 5 por segundo** (era 20): a tabela inteira
  se redesenha a cada mudança (~30 ms) e ocupava 64% do tempo da interface.
  "Bruto / hex" já era 2 por segundo.

Troca de aba (ms, mediana; sessão de Road Atlanta aberta):

| Aba | 0.7.1 | 0.8.0 | 0.8.1 | ao vivo 0.7.1 | ao vivo 0.8.0 | ao vivo 0.8.1 |
|---|---|---|---|---|---|---|
| Painel | 139 | 197 | 34 | 181 | 228 | 40 |
| Sessão | 80 | 144 | 96 | 105 | 144 | 100 |
| Relatório | 139 | 137 | 101 | 148 | 140 | 105 |
| Voltas | 130 | 139 | 97 | 138 | 143 | 96 |
| Comparar | 51 | 88 | 52 | 56 | 87 | 55 |
| Estratégia | 120 | 161 | 127 | 132 | 166 | 130 |
| Todos os campos | 29 | 34 | 23 | 67 | 107 | 80 |
| Bruto / hex | 18 | 28 | 16 | 37 | 45 | 44 |

("ao vivo" = com o simulador mandando telemetria.) Painel ao vivo: o ciclo
da interface (atualizar + desenhar) caiu de 24 ms (0.7.1; metade do tempo da
thread) e 12 ms (0.8.0) para **5 ms** (11%). Sessão e Estratégia ficam perto
da 0.7.1 parado: o que sobra lá é a tabela (~35 ms só ela) e os controles de
cantos redondos (cantos retos economizariam 10–15 ms; ficaram redondos).
Tema aplicado em 70 ms (era 90).

O inventário da interface (`tests/ui_inventario.py`) passou a ler textos e
indicadores desenhados em canvas (etiquetas `rotulo` e `led`); a referência
gravada com a interface antiga não mudou e continua sem nada faltando.
Testes novos: imagens opacas e iguais à transparente composta sobre o fundo,
cantos do cartão, faixa de números num canvas só, Painel com no máximo 15
widgets, valores e cores do Painel, barras e marcha presas às bordas do
cartão. 177 no total, em 3.14 e 3.13; fumaça com as sessões reais (11 de 11
×4) e ao vivo com o simulador (9 de 9 ×2).

---

## 0.8.0 — 28/10/2026 — Visual novo, mais leve

Pedido: interface mais atual, minimalista e leve, **sem perder nenhuma
função e sem bug novo** — garantido com testes variados.

**Antes de mexer, uma referência.** `tests/ui_inventario.py` monta o monitor
de verdade com uma sessão sintética, abre as 8 abas e os 8 diálogos e anota
tudo o que se vê e aciona: botões (e se têm comando), caixas de marcar,
listas, campos, abas, colunas, os 28 itens do menu da volta, textos fixos e
quantos gráficos de cada tipo cada painel desenha. Gravado com a interface
ANTIGA em `tests/dados/inventario_ui.json`; `test_ui_inventario.py` exige
que tudo dele continue lá (Tk 9 e Tk 8.6 dão o mesmo inventário). Também
capturas de tela e tempos de antes, com o simulador mandando telemetria.

**`gt7/tema.py` (novo).** Paleta, fontes e os controles, num lugar só:

- um tema ttk ("gt7", derivado do "clam") cujos botões, campos, listas,
  caixas de marcar, abas sublinhadas, barras de rolagem finas e cartões têm
  cantos redondos — imagens PNG geradas no próprio código, com borda
  suavizada (distância com sinal, pixel a pixel), esticadas pelo ttk em 9
  partes. Nenhuma dependência nova;
- fundo quase preto azulado, superfícies em degraus discretos, texto em três
  tons; destaque único no azul `#3987e5`, o mesmo da paleta dos gráficos (que
  não mudou). Verde/âmbar/vermelho só como estado. Contraste conferido pela
  WCAG 2.1 (texto ≥ 4,5; grande ≥ 3) num teste;
- fontes do Windows 11 quando existem (Segoe UI Variable; Bahnschrift nos
  números grandes; Cascadia Mono nos valores), com as de sempre como reserva.

No monitor: barra de cima com nome e versão e o "Conectar" como botão de
destaque; cartões no Painel; conta-giros em segmentos (verde até o alerta,
âmbar até o limitador, vermelho depois, a faixa de alerta apagada em
vermelho escuro); barras de pedal finas com o valor ao lado; indicadores de
flag em bolinhas suavizadas; aba Sessão com os botões em dois grupos
("Sessão" e "Pista e pneus") — numa fileira pediam 1109 px e ficavam
cortados no tamanho mínimo da janela (1000), agora 863. Relatório, gráficos e
diálogos nas mesmas cores e fontes.

**Mais leve.** O Painel custava **24 ms** por atualização, 20 vezes por
segundo, mesmo escondido atrás de outra aba. Agora só a aba visível se
atualiza (Painel, Todos os campos ou Bruto), e o Painel só reescreve o
rótulo cujo texto mudou: **2,5 ms**. Gravação de sessão e CSV não mudam (rodam
na thread de rede).

Achados no caminho:

| Defeito | O que acontecia | Correção |
|---|---|---|
| janela levava 9,5 s para abrir | o ttk preenche o miolo do cartão repetindo o centro da imagem (6×6 px, com transparência): milhares de colagens por desenho | imagens grandes (cartão 256 px; botões, campos e abas 96×40): 0,45 s |
| gerar as imagens custava 140 ms | Python pixel a pixel | só as pontas de cada linha variam; o resto se repete (conferido: imagem idêntica à calculada ponto a ponto). 51 ms |
| botões e campos com 40 px de altura | o ttk usa o tamanho da imagem como mínimo | `width`/`height` mínimos no `element_create` |
| "60.0 L de 100 L (60%" cortado | rótulo de largura fixa curto demais | 24 caracteres |

Abertura (importar + montar + primeiro desenho): 1,0–1,3 s antes, ~1,1 s
agora. Montar Relatório/Voltas/Estratégia: igual (≈2 s, os gráficos).

Testes: `test_ui_inventario.py` (4) e `test_tema.py` (16: contraste, PNG
válido e idêntico ao cálculo lento, tema no Tk 9 e 8.6, altura dos
controles, Painel sem reescrever o que não mudou, só a aba visível, barras e
conta-giros). 169 no total, em 3.14 e 3.13. Fumaça com o monitor de verdade
e cópias das sessões reais de Road Atlanta e Autopolis, nos dois Pythons:
11 de 11 (carregar, incluir/excluir, marcar, abas, CSV, exportar, mapa).
Ao vivo com o simulador, nos dois: 9 de 9 (Painel, Todos os campos, Bruto,
gravar sessão pela interface trocando de aba, mapa em segundo plano,
relatório da recém-gravada, "Gravar CSV", "Uma volta só" fechando e
salvando sozinho, desconectar).

---

## 0.7.1 — 28/10/2026 — Barras do Painel; abrir sem o console; versões numeradas

**Acelerador, freio e embreagem enchiam só parte da barra em 100%.** A
`Bar` desenhava com a largura pedida na criação (380 px), mas o `pack`
estica a barra até a borda do cartão: na janela padrão, 100% pintava 380
de 571 px (67%); maximizada, perto da metade. A barra de RPM tinha o mesmo
defeito (520 px fixos numa barra de 641, texto fora do centro). As duas
passam a desenhar com a largura real, atualizada no `<Configure>` — e
redesenham na hora quando a janela muda de tamanho. Medido depois: 100% =
571/571 px; 50% = 285; com a janela a 1600 px, 823/823.

**Abrir sem a janela preta.** O Windows abre `.py` pelo `py.exe`, que cria
um console. `gt7_monitor.pyw` (novo) chama o mesmo `main()` pelo `pyw.exe`,
sem console; o programa já não escrevia no terminal sem `--verboso`. Sem
console, erro antes da janela abrir sumiria: vai para uma caixa de mensagem
e para `logs/abertura.log`. Atalho "Telemetria GT7" criado na Área de
Trabalho (`pyw.exe "...\gt7_monitor.pyw"`). Testado como o duplo clique
faria, pelo `.pyw` e pelo atalho: processo `pythonw`, nenhum console ligado
a ele, fechamento pelo X registrado no log.

**Versões numeradas.** O programa dizia 0.1.0 desde a restauração do
backup. O histórico ganhou etiquetas `v0.1.0` a `v0.7.0` (com a data de
cada commit e o resumo da versão), cada entrada deste registro ganhou o
número dela, e a versão aparece no título da janela e no registro.

---

## 0.7.0 — 28/10/2026 — CSV de uma sessão ou de uma volta

Pedido: manter o "Gravar CSV" da barra como está (grava todo pacote que
chega, para investigar defeitos — foi ele que mostrou o bit 0 desligado no
replay) e ter um jeito de tirar em CSV uma sessão gravada ou uma volta.

**`session.exportar_csv(sessao, destino, voltas=None)`**: uma linha por
amostra, os canais de `CHANNELS` precedidos da volta (`volta`, `ordem` —
posição na sessão, porque o número se repete quando o contador reinicia —,
`parcial`, `incluida`, `tempo_volta_ms`, `marcacoes`, `pneu`). `;` e ponto
decimal, como o "Gravar CSV". Grava num `.tmp` e troca no fim: erro no meio
não deixa CSV pela metade com o nome certo.

Monitor: botão **"Salvar CSV..."** na aba Sessão (com volta selecionada,
pergunta "volta(s) selecionada(s)" ou "sessão inteira"; sem seleção, salva a
sessão) e **"Salvar CSV desta volta..."** no botão direito. Em segundo plano:
a corrida de 26/10 inteira (160.911 amostras, 92 MB) levava 6 s com a janela
travada; agora o botão devolve a janela em 0,4 s e ela segue atendendo. A
thread não é daemon — fechar o programa no meio espera o arquivo terminar.

Testes: `tests/test_csv.py` (13), inclusive o "Gravar CSV" da barra
continuando a gravar todo pacote (até pausado). Fumaça com o monitor de
verdade e cópias das sessões reais de 25 e 26/10, em 3.14 e 3.13: carregar e
listar voltas, incluir/excluir, marcar/desmarcar (gravando no arquivo),
"Incluir todas", abas Relatório/Voltas/Estratégia, os dois caminhos do CSV
novo (com o diálogo real), Exportar `.gt7db`, "Gravar CSV" da barra e a
janela do mapa — 11 de 11. A fileira de botões da aba Sessão pede 1109 px
(janela de 1180). 149 testes no total.

---

## 0.6.1 — 28/10/2026 — Replay grava; "Uma volta só" não salvava

Teste no console: contra o relógio em Road Atlanta gravado ao vivo (7
voltas), depois o replay dele duas vezes, com "Gravar CSV" ligado (66.692
pacotes). As duas sessões de replay ficaram com 166 e 0 amostras.

O que o CSV mostrou:

| | |
|---|---|
| pacote no replay | **C** (368 bytes) o tempo todo, com piso por pneu, contador e tempo de volta — inclusive pedindo B. O README e este registro diziam "em replay só vêm A e B": errado, ao menos na versão atual do jogo |
| flags no replay | bit 0 ("carro na pista") **desligado** o tempo todo; marcha (bit 3) e turbo ligados |
| tela parada / menu | volta -1, total -1, flags 0, todos os valores congelados (63 s idênticos) |
| fim do replay | carro parado no box, flags 16 (sem marcha), velocidade 0 |
| replay recomeçando | volta 5 → 0 com o carro 656 m adiante, de um pacote para o outro |
| tempo da volta no replay | vale (`current_lap_ms` anda), mas o 1º pacote de cada volta ainda traz o da volta anterior |

**Gravador** (`SessionRecorder`): aceita pacote sem o bit 0 quando há carro
andando (volta ≥ 0 e marcha engatada ou mais de 5 km/h); pausado,
carregando, volta -1 e carro parado sem marcha continuam de fora. Uma
sessão é toda ao vivo ou toda replay — o mesmo trecho nas duas viraria
voltas repetidas e fora de ordem: pedaços da outra fonte são descartados; se
já havia volta inteira, encerra. Replay que volta para uma volta anterior
(recomeçou ou foi rebobinado) encerra e salva; teletransporte (mais de 30 m
entre amostras) dentro da volta corta em parciais. No replay o relógio da
volta conta só os pacotes aceitos: pausar não abre buraco. As voltas saem
marcadas "gravada de replay".

Reproduzido com o CSV, pacote a pacote, contra a sessão ao vivo das mesmas
voltas: V1-V4 com os mesmos tempos (1:23.680, 1:22.643, 1:22.791, 1:22.576),
as mesmas amostras (5020, 4959, 4967, 4955), posição no mesmo instante com
mediana de 0,00 m (máx. 1,14 m), velocidade 0,07 km/h, distância +0,05%.
Os dois testes gravariam V0 (saída) + V1-V4 e parariam no recomeço.

Achados no caminho:

| Defeito | O que acontecia | Correção |
|---|---|---|
| **"Uma volta só" não salvava** | ao fechar sozinho, o monitor chamava o "abrir/fechar sessão", que só fechava gravador *ativo* — e o que fechou sozinho já não está; caía no "abrir" e trocava a volta gravada por uma sessão nova, vazia | fecha também o gravador `concluido`; confirmado contra a versão anterior |
| voltas 2+ do replay viravam parciais | a regra de "rebobinou" via o tempo velho do 1º pacote da volta | rebobinar exige também o carro mudar de lugar |
| fiapo de volta | a sessão ao vivo começou com uma "volta 2" de 2 amostras, resto da tentativa anterior | pedaço de menos de 60 amostras não vira volta |
| "GRAVANDO" sem gravar nada | a tela não dizia que os pacotes estavam sendo jogados fora | "GRAVANDO REPLAY", ou "aguardando: motivo" depois de 1,5 s sem pacote aceito; ao encerrar, o motivo e quantos foram ignorados |

O LED virou **"Na pista (ao vivo)"**: apagado no replay é o jogo, não
defeito.

Testes: `tests/test_replay.py` (10), com pacotes iguais aos do CSV. 136 no
total.

---

## 0.6.0 — 27/10/2026 — Mapa acumulado da pista

Pedido: juntar as coordenadas de todas as sessões de uma pista, descartar o
que diverge, completar o que falta numa com o que as outras têm, e somar o
"Mapear limites" — para o mapa ir ficando mais preciso a cada sessão. Antes,
só as bordas medidas se acumulavam (e sem filtro nenhum); a linha de
referência e a faixa usada vinham da sessão aberta.

**`gt7/mapa.py` (novo).** Um arquivo por pista em `dados/mapas/` (fora do
git: é derivado das sessões).

- **Resumo de cada sessão, independente das outras**: a linha dela (a volta
  livre mais típica, reamostrada a cada 2 m pelo comprimento do traçado, não
  pelo `dist_m`), e em cada ponto da linha a faixa confirmada pelos pneus
  (pneu com T ou C), onde um pneu esteve fora, quantas voltas passaram, e as
  bordas cruzadas nas amostras aceitas. Como não depende de referência
  nenhuma, a referência pode mudar quando chega sessão melhor sem perder
  nada, e sessão apagada da pasta continua contribuindo. ~150 KB por sessão.
- **Voltas livres e restritas** (`classificar`): livre = inteira, sem box,
  comprimento a até 3% do típico; a de mapeamento é livre mesmo devagar (a
  detecção de box a tiraria pelo trecho lento). Restrita só entra onde o
  centro do carro está dentro da faixa das livres ± 1 m. Na corrida de 26/10,
  a volta da parada passa 21 m ao lado da pista (pit lane) — fora; o resto
  dela entra.
- **Projeção** (`Linha`, `projetar`): ponto mais perto seguindo o avanço da
  volta (subida de encosta a partir do ponto anterior), busca global numa
  grade de 25 m só para recomeçar — dois trechos lado a lado não confundem.
- **Montagem** (`montar`): referência = a linha que mais concorda com as
  outras (medoide; sessão de mapeamento só se não houver outra). Sessão
  recusada se mais de 5% da linha fica a mais de 15 m da referência (outra
  pista, outra variante), se anda no sentido contrário, ou se cai fora do
  traçado de referência da pista (os 85 do gt-telemetry). Bordas filtradas
  por mediana e MAD em trechos de 10 m.
- **Borda final**, por ponto: medida → linha da zebra + zebra → interpolada
  (até 10 m sempre; até 60 m só com os pneus perto da borda) → importada →
  estimada logo além do pneu mais de fora, sem passar de onde um pneu esteve
  fora.

Integração: o monitor soma a sessão ao mapa ao encerrar, abrir ou importar
(em segundo plano; na primeira vez da pista, varre `sessoes/` inteira); a
importação da comunidade remonta o mapa; janela **"Mapa da pista..."** na
aba Sessão (mapa, resumo, sessões usadas/recusadas e por quê, recalcular,
tirar sessão). Aba Relatório, aba Voltas e relatório HTML desenham o mapa
acumulado quando a sessão passa por ele (senão, a estimativa antiga), com a
borda medida num traço claro. O monitor deixou de chamar `limites.aprender`:
as bordas de cada sessão, já filtradas, ficam no resumo dela.

Decisões que os dados forçaram (cópias das sessões reais):

| O que parecia certo | O que os dados mostraram | Ficou |
|---|---|---|
| ponto de borda do lado oposto da referência é lixo | 10% das bordas de Road Atlanta caíam ali: no ápice, a volta de referência passa com as rodas na zebra | aceito até 3 m do lado errado |
| interpolar a borda entre duas medidas até 60 m | entre os ápices de um S a referência (uma linha de corrida) atravessa a pista, e a borda interpolada cortava o asfalto: 4 m de pista nas curvas 3-5 | só onde os pneus seguiram perto da borda |
| alargar o trecho estimado até a largura medida nos dois lados | onde os dois lados são medidos é nos ápices e na chicane 10a/10b, que a seção perpendicular corta estreita: 5,9 m de mediana | estimativa não inventa asfalto |
| borda importada = borda | o levantamento marca o fim do asfalto, 1,13 m antes da nossa borda de fora da zebra; brigavam, e 364 posições de pneu eram descartadas à toa | tipo `asfalto`; só onde não há medida própria |
| toda linha asfalto/zebra é borda | Autopolis: pneu direito cruzando T/C a −0,5 m com outras voltas no asfalto a +2,8 m (pintura ou zebra no meio da pista) | ignorada quando há pneu na pista além dela |
| sessão do outro lado do mundo: "sentido contrário" | sem ponto em comum, o avanço dá zero | "fora do traçado" é conferido antes |
| medoide pelo quanto as linhas se afastam | a volta no sentido contrário, no mesmo lugar, se afasta pouco e podia virar a referência | discordar no sentido também custa |

Números (cópias, 27/10/2026):

| | Road Atlanta (2 sessões, 42 voltas) | Autopolis (3 sessões, 64 voltas + comunidade) |
|---|---|---|
| varrer + montar | 4,7 s | 8,8 s |
| borda medida pelos pneus (esq/dir) | 13% / 8% | 10% / 12% |
| importada / interpolada | — / 5% | 82-86% / 3-5% |
| largura mediana | 7,7 m (faixa usada) | 12,5 m (levantamento sozinho: 12,4 m) |
| zebra medida | 0,99 m | 1,12 m |
| voltas recusadas | 3 (pedaços parados no box) | 9 (pedaços no box) |

A sessão de Autopolis duplicada (`_1.db`, mesma data de criação) conta uma
vez; a de 173907 (30 m gravados) fica de fora por não ter volta inteira.
Aba Relatório: 1,7 s com ou sem mapa; o corredor sai do mapa em 10 ms
(a estimativa antiga levava 67 ms).

`limites`: `eventos(validas=...)` para contar só as trocas entre amostras
aceitas; o levantamento importado passa a entrar com o tipo `asfalto` (no
mapa de uma sessão só, continua valendo como borda, como antes).

Testes: `tests/test_mapa.py` (13), com uma pista circular sintética de zebra
e pit lane — o piso de cada pneu sai da posição dele com o rumo do carro,
como o programa calcula; com a aproximação "pneu a ±0,8 m do centro" a borda
saía 0,4 m errada na zigue-zague. 126 no total, em 3.14 e 3.13.

---

## 0.5.1 — 27/10/2026 — Corrida real de Road Atlanta: box, marcações e validação

Sessão de 26/10/2026: Nissan GT-R Gr.4, corrida de 27 voltas com uma parada
(30 voltas gravadas, 47,6 MB). Funcionou o que entrou em 25/10: pista
reconhecida pela posição (100%), 1528 pontos de borda aprendidos, tanque de
100 L gravado, saídas de pista contadas (20 a 135 amostras por volta, depois
da correção da letra G), 500.961 pacotes sem nenhum perdido.

**A estratégia reproduz a corrida.** Era a pendência "validar com treino
real". Modelo ajustado nos dois stints (pneu +0,20 s/volta, desvio 0,41 s),
estratégia corrida (13 + 14), largada (+9,4 s) e parada medidas: **39:52.7
contra 39:56.5 reais (−3,9 s, 0,16%)**, e o real dentro da faixa de 90% do
Monte Carlo (39:47.5 a 39:58.0). Stint 2: 1131,9 s × 1131,0 s. A diferença do
stint 1 é quase toda a volta 9 (+3,4 s, descartada como pico). Ressalva: o
modelo saiu desta mesma corrida — confere a simulação, não a previsão.

**Parada medida pela telemetria: 33,4 s** (entrada 1:29.096 + parada
1:58.370 − 2 × mediana 1:27.029) — exatamente o número que o piloto usava.

Defeitos:

| Defeito | O que aconteceu | Correção |
|---|---|---|
| "Incluir todas" desfazia as marcações | a volta 1 (tempo com a largada), a de entrada e a da parada estavam de volta na média | volta ao padrão: limpas dentro, com marcação de problema (`FLAGS_TIRAM`) fora — inclusive as reincluídas antes —, e diz quantas; duplo clique reinclui uma a uma |
| O menu "Marcar: X" desmarcava | o box detectado na volta 14 sumiu ao "marcar" de novo | rótulo diz "Desmarcar" quando a volta já tem a marcação |
| Volta de entrada no box não era detectada | a 13 termina a 83 km/h (as outras a ~196), só marcada à mão | `detectar_boxes` acha a volta que termina abaixo de 60% da velocidade típica antes de uma parada; tipo `entrada`, que não corta stint |
| "largada" na volta da parada | o box de Road Atlanta fica logo depois da linha: a volta 14 começa a 50 km/h e para — e a regra de 25/10 a chamou de largada | `marcar_largadas` só olha a volta 1 |
| Volta de box reincluída entrava no modelo do pneu | a 1:58 é a 1ª do stint 2, e a regra do pico só olha voltas do meio | o modelo ignora volta com marcação de problema, e também tráfego e "outro" (`FLAGS_FORA_DO_MODELO`), mesmo reincluída |
| Aba Relatório: 3,2–3,7 s com 30 voltas | `detectar_boxes` refazia tudo em cada chamada (duas por tela) | resultado por volta no cache da volta: 1,8 s (1,2 s ao remontar) |

Correção do que foi escrito em 25/10: numa corrida o contador fica em **0 no
grid** e vira 1 **na linha**; a volta 1 não começa parada. Ela continua fora
das contas porque o tempo oficial dela conta desde a largada (1:36.4 contra
1:26.7; a telemetria cobre 6,8 s a menos).

Testes: `tests/test_box.py` (corrida sintética com entrada e parada depois da
linha, cache, "Incluir todas", rótulo do menu, modelo com volta marcada).
113 no total.

---

## 0.5.0 — 25/10/2026 — Pista reconhecida pela posição; largada; tanque do carro

Aprendido com dois projetos de telemetria do GT7 (zetetos/gt-telemetry, em
Go, e jbhoorasingh/gt7-datalogger, em Python/React, os dois MIT) e conferido
nos dados daqui antes de adotar.

**Reconhecimento de pista pela posição** (`tracks.identificar_por_posicao`).
O gt-telemetry publica uma volta de 85 traçados em coordenadas do jogo, numa
grade de 16 m. São as mesmas coordenadas da nossa telemetria: 97-98% das
amostras das nossas sessões na célula exata do traçado certo, 3% no errado, e
a linha de largada deles na célula onde as nossas voltas começam. Os 85
viraram `dados/tracados_gt_telemetry.json` (409 KB, com a licença ao lado;
`helper/atualizar_tracados.py` rebaixa).

- Nota = média harmônica de **precisão** (amostras no traçado, a até uma
  célula) e **cobertura** (traçado percorrido). Precisão sozinha não separa o
  curto do longo que o contém: Autopolis × Short Course dá 1,00 × 0,74.
- **Sentido** pelo avanço líquido ao longo da sequência de células. A
  primeira versão contava passos para frente e para trás; com o traçado
  variando ±8 m o vaivém entre células puxava uma volta certa para 0,62. A
  soma com sinal cancela o vaivém.
- Aceito sozinho quando a nota passa de 0,8 com 0,1 de folga sobre o segundo,
  ou quando o segundo é o mesmo lugar no sentido oposto (Tokyo Expressway).
  Percorrido ao contrário, vira a versão "Reverse" do catálogo, se houver.
- Cada traçado contra os 85: **85 certos**, 71 aceitos direto, 14 pedem
  confirmação (com/sem chicane, Spa/Spa 24h — diferem menos que a grade).
  Os 36 com versão invertida, ao contrário: 36 certos e aceitos.
- No monitor vem antes do catálogo, que fica para pista fora da base. Aceito,
  preenche a pista sem perguntar.

Dois defeitos achados no caminho:

- **11 das 122 pistas do catálogo nunca eram carregadas.** O `course.csv`
  traz as pistas novas com "2977.0" no comprimento, `int("2977.0")` falhava,
  e a linha era descartada em silêncio: Watkins Glen, as seis de Lake Louise,
  três de Catalunya. Agora lê com `float` e avisa no log o que não ler.
- **Nomes entre fontes** (`tracks.normalizar_nome`, que passou de `limites`
  para `tracks`): sem acento ("Autódromo", "Nürburgring") e com as grafias de
  cada fonte ("Center"/"Centre", "Saint"/"Sainte-Croix", "Giles"/"Gilles",
  "Nordeschleife", "race track"/"Racing Circuit"). "Watkins Glen
  International" é a Short Course (3896 m × 3942 m). 84 dos 85 traçados
  casam com o catálogo; Sugo não está no nosso `course.csv`.

**Largada** (flag `largada`, fora das contas). A volta 1 de corrida começa no
grid — atrás da linha e parada —, e o gt7-datalogger a exclui; aqui ela
entrava na melhor volta, na média e na estratégia. O gravador marca pela
informação do pacote (`total_laps > 0`); `marcar_largadas` marca, nas sessões
antigas, a volta inteira que começa abaixo de 15 km/h (nas sessões gravadas,
nenhuma volta inteira começou abaixo de 94 km/h). Reincluir à mão é
respeitado.

**Tanque do carro.** O pacote traz a capacidade (`fuel_capacity`); a sessão
passa a guardá-la (coluna `tanque_l`; sessões antigas abrem sem) e a aba
Estratégia preenche o tanque com ela ao abrir a sessão — não a cada
remontagem, para não desfazer o que o piloto digitar.

**0x154:** o gt7-datalogger o chama de `engine_torque_norm` e o gt-telemetry
de "possivelmente carga do motor"; o teste com o carro imóvel e o motor a
12964 rpm (campo em zero) contradiz os dois. README atualizado; fica sem
nome.

Também visto e deixado para depois: replay provavelmente não grava (o bit 0
das flags, que o gravador exige, é o `live` do gt-telemetry, falso em replay
— a testar no console) e descoberta automática do console por broadcast.

Testes: 106 (posição contra os 85 traçados, catálogo inteiro, grafias,
largada, tanque).

---

## 0.4.0 — 25/10/2026 — Limites da comunidade; voltas de saída que ainda passavam

**Importador de levantamentos da comunidade** (`limites.importar_comunidade`,
botão "Limites da comunidade" na aba Sessão). O projeto
gt7-datalogger-track-data publica, em domínio público (CC0), bordas de 27
traçados levantadas dirigindo — o mesmo princípio de `limites.py`, por outras
pessoas e outro programa. Avaliado antes de usar, contra as duas sessões de
Autopolis gravadas aqui:

| | |
|---|---|
| sistema de coordenadas | o mesmo da telemetria (extensões x/z coincidem) |
| nossas linhas de zebra × bordas deles | 0,46 m mediana, 90% < 0,92 m |
| nossas bordas de asfalto × bordas deles | 0,43 m mediana |
| nossa borda de fora da zebra × bordas deles | 1,00 m (a deles é a linha; a zebra fica ~0,8 m além) |
| lado esquerdo/direito | concordam em 98% (1615 de 1651) — confirma a convenção de lados daqui |

Entram só `edge` (borda marcada pelo piloto) e `auto` (troca de piso sob o
pneu); `wall`, `runoff` e `straddle` ficam além da borda. O tipo é
recalculado pelos votos, como o formato manda (manual vence inferido). Nomes
casam pelo `official_name`, normalizado ("GP" × "Grand Prix", "(Reverse)" ×
"Reverse"). A mesma versão não é importada duas vezes; a fonte fica
registrada. Autopolis: de 18-27% para 100% da volta com borda medida,
largura de 7,6 m (estimativa) para 12,4 m. Testes sem rede, com `baixar`
falso.

**A volta de saída do box ainda passava em sessões com muitas idas ao box.**
O corte de 97% (de hoje cedo) é sobre a mediana das distâncias — e na sessão
de Autopolis de 09/09 os pedaços curtos de volta eram maioria, a mediana caía
para 4330 m, que é o comprimento das próprias voltas de saída (começando a
67 km/h, no limitador). As quatro passavam como inteiras ao lado das de
4600 m. Agora a mediana sai só das voltas com pelo menos 72% da maior.

**O mapa desalinhava com uma volta de outro comprimento.** O corredor
esticava todas as voltas até a mais longa; uma volta de 94% no meio
desalinhava a linha média e os limites medidos caíam do lado errado dela
(Autopolis 09/09: 55% de cobertura). Agora só as voltas a até 2% da mediana,
esticadas até a mediana: 100%. E o resumo deixou de contar duas vezes os
pontos da sessão aberta (`limites.juntar`).

---

## 0.3.0 — 25/10/2026 — Limites da pista medidos pelos pneus

**Defeito grave achado no caminho: nenhuma saída de pista era detectada.**
`_amostra` contava como fora o pneu com letra **D**, que é o que a
documentação da comunidade dizia; o GT7 manda **G** para grama. Na sessão de
Road Atlanta: 4733 amostras de G, `off_track` zero em todas. O simulador
mandava `DDDD`, por isso nada falhou em teste por um mês. Afetava a coluna
"Fora" das voltas, as marcas no mapa e as âncoras do corredor. Agora qualquer
letra que não seja T nem C conta (`session.rodas_fora`), e `carregar`
recalcula `off_track` a partir do piso gravado — sessões antigas passam a
mostrar as saídas sem mexer nos arquivos. O simulador manda `GGGG` e, na
zebra, as rodas de um lado (`TCTC`/`CTCT`) em vez das traseiras (`TTCC`).

**`gt7/limites.py` (novo).** Onde um pneu troca de piso, a posição daquele
pneu é um ponto medido da borda: asfalto↔zebra (linha), zebra↔grama (fora
da zebra), asfalto↔grama (borda sem zebra).

Geometria conferida nos dados, não suposta: a ordem das letras é FL FR RL
RR, e os pneus 1 e 3 ficam do lado `(-dz, dx)` do rumo no plano x-z — nas
curvas que giram para esse lado, eram eles que pisavam na zebra do ápice
(35% e 31% das amostras de zebra, contra 18% e 16%; no outro sentido, o
inverso: 42%/39% contra 10%/9%).

Validação com sessões reais:

| | |
|---|---|
| Autopolis, duas sessões (07/09 e 09/09), mesmo ponto da pista | diferença mediana 0,32 m, 90% abaixo de 0,80 m |
| largura da zebra (borda de fora − linha) | 0,7 m Road Atlanta, 0,8 m Autopolis |
| largura pelo método antigo (envelope das voltas) | 6,7 m em Road Atlanta — estreita demais |
| cobertura numa sessão de corrida normal | borda de fora 3-7% da volta, linha da zebra 15-26% |

Os pontos se acumulam por pista em `dados/limites_pistas.json` (grade de
25 cm para não duplicar; a mesma sessão não soma duas vezes), a partir de
TODA sessão encerrada, aberta ou importada. Para cobrir a volta inteira,
modo de captura novo **"Mapear limites"**: voltas devagar rente a cada borda;
as voltas recebem a marcação "volta de mapeamento" e ficam fora dos
relatórios e da estratégia.

No mapa, `limites.aplicar` troca a borda estimada pela medida (mediana dos
afastamentos por ponto da referência; lacunas de até 4 pontos interpoladas;
onde só a linha da zebra foi medida, borda = linha + largura da zebra). O
relatório diz quanto de cada lado é medido. Bases da pista real foram
avaliadas e descartadas: a TUM Racetrack Database cobre 25 circuitos (Road
Atlanta e Autopolis não), com largura de satélite sem precisão declarada e
medindo asfalto, não a linha do limite.

Testes: `tests/test_limites.py` (12), incluindo a regressão da letra G.
Ponta a ponta com o simulador: 214 amostras fora da pista detectadas (antes
seriam 0) e pontos de borda dos dois lados.

---

## 0.2.1 — 25/10/2026 — Análise do treino real de Road Atlanta

Primeira sessão real depois da troca de computador: Nissan GT-R Gr.4, Road
Atlanta, macio, 15 voltas. Conexão perfeita — **210.071 pacotes, 0 perdidos,
0 erros de decodificação** em ~58 min. Três defeitos e uma função nova:

**Pista reconhecida errado: Willow Springs (55%) em vez de Road Atlanta.**
Três causas somadas:

| Causa | Medido | Correção |
|---|---|---|
| Curvas contadas por ápice | 18 a 26 por volta (catálogo: 12); curva de ápice duplo contava 2-3 vezes, e a da linha de chegada aparecia nas duas pontas | `tracks.contar_curvas`: ápices a menos de 60 m são uma curva → 13-15 |
| Curvas e reta medidas na volta MAIS LONGA; comprimento pela MÉDIA | a mais longa era a volta 7, a do incidente (26 "curvas"); a volta de saída derrubou a média para 3999 m | `tracks.medir_voltas`: mediana de todas as voltas inteiras; traçado da volta de comprimento mais típico |
| Reta comparada pelo valor cru | a telemetria parte a reta em cada dobra de pé embaixo: 69% do catálogo em Autopolis, 52% em Road Atlanta → nota zero para a pista certa | a medida vale como **piso**: só erra quem passa de 110% ou fica abaixo de 50% do catálogo |

Agora: Road Atlanta 88% (a 2ª, 70%); as duas sessões de Autopolis certas
(86% e 81%). Com os números ruins do log de hoje a pista certa também ganha.
Testes em `tests/test_tracks.py`. O detector de curvas dos relatórios
(`analysis.detectar_curvas`) não mudou — a junção é só para comparar com o
catálogo.

**Volta de saída do box contava como volta completa.** A volta 1 começa no
fim do pit lane (121 km/h), cobre 3525 m de 4040 e o jogo dá "1:19.313" — mais
rápida que qualquer volta de verdade (1:26). Só não virou a melhor volta
porque o piloto a marcou à mão. `marcar_parciais` cortava em 72% da distância
típica; medido em todas as sessões gravadas, toda volta entre 72% e 98,5% era
saída de box (inclusive cinco em Autopolis a ~95%, começando a 60 km/h do
limitador, de 1:55 a 2:15 numa pista de 1:47 — que entravam nas médias desde
setembro), e nenhuma volta completa ficou abaixo de 98,5%. Corte agora em
**97%**. Testes em `tests/test_session.py`.

**Estratégia: valores digitados ficam guardados por pista** em
`gt7_config.json` (chave `estrategia`), gravados ao calcular e recarregados ao
abrir uma sessão da mesma pista. Preferência ilegível vai para o log e não
impede a aba de abrir.

Desempenho conferido: sessão de 20 MB carrega em 0,5 s, relatório HTML em
0,8 s, estratégia em 1,3 s.

---

## 0.2.0 — 25/10/2026 — Estratégia: do treino ao tempo total de prova

Pedido do piloto: gravar voltas com cada pneu, informar a prova (voltas,
tempo de parada, pneus e paradas obrigatórios, tempos que o treino não mede)
e receber o tempo total de cada estratégia pelo Monte Carlo com o desvio
padrão das voltas. O motor já fazia o núcleo; faltava quase tudo na entrada
de dados.

| Faltava | Agora |
|---|---|
| Parada = perda 22 s + troca 8 s + litros ÷ 2,5, e o Monte Carlo somava `abs(gauss)` — sempre para cima | **tempo de cada parada** informado direto (`perda_pit_s`), com ± simétrico (`variacao_pit_s`); troca e abastecimento viraram detalhamento opcional (0 = já incluso) |
| tempos que dependem dos outros carros: fora **de propósito** (decisão de 12/09) | **`tempo_extra`**: uma vez na prova, por volta ou por parada, com ± sorteado uma vez por prova. A decisão de 12/09 foi revista a pedido do piloto: o treino continua medindo só o carro; o resto é estimativa dele, declarada |
| só a sessão aberta | **`modelos_das_sessoes`**: stints de várias sessões; macio num dia, médio no outro |
| um composto obrigatório na tela | quantos forem |
| `vida_pneu` sem campo na tela | campo por pneu |
| — | **queda informada** (`queda_pneu`): "a partir da volta 10, +0,3 s acumulando", por cima do treino |
| — | **curva forçada** por pneu (`formas`), ex.: médio constante porque o tanque esvaziando compensa o desgaste |
| oscilação volta a volta desligada no Monte Carlo | **ligada por padrão** (`incluir_pilotagem=True`): a pergunta é quanto a prova leva, e ela oscila |
| faixa em segundos crus, p10–p90 | tempo de prova formatado e faixa de 90% (p5–p95) |
| campos `DoubleVar` | aceitam vírgula decimal ("33,4"); erro diz qual campo |
| diagnóstico: "não pronto" com um stint só | **pendência** (bloqueia: menos de 5 voltas) separada de **sugestão** (2º tanque, stint mais longo) |

**Três defeitos achados no caminho:**

1. **Volta excluída do relatório entrava no ajuste.** `modelos_da_sessao`
   filtrava parcial e incompleta, mas não `incluida`. Uma volta marcada como
   batida puxava a curva do pneu. Agora fica fora — e a idade das seguintes
   continua contando ela, porque o pneu gastou na volta descartada.
2. **Pico isolado contaminava o ajuste.** Na sessão real de hoje (Road
   Atlanta, macio) a volta 7 em 1:35.466, entre voltas de 1:26, não estava
   marcada: o desvio do stint saía **2,68 s** em vez de décimos e a curva
   ficava "constante", escondendo a queda real das voltas 10 a 12.
   `_voltas_atipicas` tira a volta mais de 2% acima das **duas** vizinhas e
   diz qual foi. Desgaste não cai na regra (o pneu cai aos poucos e a volta
   lenta tem vizinha lenta), e a última volta do stint nunca sai — é onde o
   pneu despenca. Com a correção: 10 voltas, curva linear, +0,18 s/volta,
   desvio 0,82 s.
3. **`GREEN` não existia** em `ui_report.py`. Só era avaliado quando todos os
   compostos estavam "prontos" (dois tanques cada), coisa que nunca tinha
   acontecido — bug latente que estouraria `NameError` no dia em que o treino
   ficasse completo. Trocado pela cor da paleta.

**Testes automatizados (novo): `tests/`, 53 testes, `unittest` da biblioteca
padrão.** O cenário das fotos de 25/10 é um teste com resposta conhecida —
27 voltas, macio 13 + parada 33,4 s + macio 14 em **39:39.9**, médio sem
parar em **39:50.3**, ponto de virada em ~43,7 s de parada — calculado à mão
antes de o programa saber fazer. Também: cada modo de tempo extra, cada regra
(um e dois pneus obrigatórios, paradas obrigatórias, combinadas, regra
impossível), vida e tanque limitando o stint, sessões combinadas, e
regressões dos erros de 12/09 (truncamento "tudo Soft", `prob_melhor` de
vetores ordenados, extrapolação da parábola, recusa de separar com um
tanque). A aba é testada com uma janela Tk real.

---

## 0.1.2 — 25/10/2026 — Configuração perdia o IP e a pista

`save_config` gravava o dicionário recebido por cima do arquivo. Conectar
gravava só `ip` e `packet_type`, apagando a pista salva; trocar o tipo de
pacote gravava só `packet_type`, apagando o **IP**. Apareceu porque um teste
com o simulador (`--ip 127.0.0.1`) trocou o IP do PS5 salvo e levou a pista
junto. Agora `save_config` mescla com o que já está no arquivo.

---

## 0.1.1 — 05/10/2026 — Python 3.14, Tk 9 e anthropic 1.x

Projeto levado para um computador novo, com Python 3.14.7 (que traz o Tk 9.0)
e `anthropic` 1.11. Rodado com `-X dev -W always`: análises, estratégia,
relatório HTML e as oito abas do monitor — nenhum aviso de depreciação ou de
recurso aberto. O código já era compatível; mudaram três coisas:

- **Rolagem com touchpad.** `Rolavel._roda` dividia `delta` por 120 e
  truncava. Roda de alta resolução e touchpad mandam deltas menores (30, por
  exemplo), que davam 0 passos: a tela não rolava. Agora o resto acumula
  entre eventos até completar um passo.
- **`requirements.txt`:** `anthropic>=1,<2`. O `ai.py` não usa nada que o 1.x
  removeu (`httpx`, `temperature`, `with_raw_response`, Text Completions).
- **README:** mínimo Python 3.10, exigido pelo `anthropic` 1.x.

---

## 0.1.0 — 05/10/2026 — Projeto restaurado do backup

O git começou aqui, com o projeto trazido do computador antigo. As entradas
abaixo, de 05/09 a 21/09/2026, são todas desta versão.

---

## 21/09/2026 — Registro de execução

**`gt7/log.py` (novo).** Até aqui o programa não tinha nenhum registro:
`import logging` aparecia zero vezes, a interface gráfica não tinha um único
`print`, e de 68 blocos `except` havia 16 que terminavam em `pass`. Quando algo
falhava numa sessão real, não sobrava rastro.

O pior caso era `gt7_monitor.py:_tick`, que captura qualquer erro de `_update()`
e escreve numa etiqueta reescrita 20 vezes por segundo. Um bug ali piscava e
sumia.

Três restrições moldaram o módulo:

| Restrição | Solução |
|---|---|
| O laço de 60 Hz não pode pesar | nada é chamado por pacote; o caminho quente passa por `limitar()` — **0,5 µs** por chamada contra um orçamento de 16.667 µs |
| Erro repetido não pode encher o disco | `limitar()` grava uma vez a cada 30 s e conta o resto; rotação em 1 MB × 6 arquivos (~6 MB, teto absoluto) |
| Exceção não capturada tem de sobrar | três mecanismos distintos: `sys.excepthook`, `threading.excepthook` e `report_callback_exception` do Tk — nenhum cobre o outro |

**Dois defeitos reais encontrados pelo próprio teste do log:**

1. `definir_tipo()` zerava `packets_decoded` e `decode_errors` mas **não**
   `packets_received` nem `packets_lost`. O resumo saía `480 recebidos, 180
   decodificados, 0 erros` e a taxa de perda era medida contra um total de
   outra janela. Corrigido zerando todos os contadores da janela, incluindo
   `_last_packet_id`.
2. O contador de repetições só era emitido junto da *próxima* gravação — que
   pode nunca vir. Três erros de callback e três mil ficavam idênticos no
   arquivo. `zerar_limites()` passou a descarregar o que estava pendente antes
   de esquecer.

**Quatro perdas silenciosas de dado do usuário fechadas.** Todas do mesmo tipo:
a tela confirma, o disco não recebe, ninguém fica sabendo.

- `session.atualizar_voltas` — rótulo de pneu e inclusão de volta
- `session.atualizar_metadados` — pista, notas, categoria
- `analysis._gravar_referencias` — a referência de G aprendida por carro-pista,
  sem a qual a identificação automática de composto nunca aprendia nada
- `tracks._gravar_conhecidas` — a assinatura da pista que o usuário confirmou

Os `except ... : pass` que sobraram são legítimos: fechar socket no
encerramento, `SIO_UDP_CONNRESET` indisponível, tema do Tk ausente, `pragma: no
cover` de import.

**Decisão de formato:** níveis renomeados para `INFO / AVISO / ERRO / GRAVE`,
porque `%(levelname)-5.5s` truncava `WARNING` em `WARNI` — pior que não ter a
coluna. `GT7_LOG` aceita os dois vocabulários.

**Alcance:** rede (conexão, troca de tipo, buracos de 10+ pacotes, resumo ao
desconectar), sessão (abertura, encerramento, falha ao gravar rótulo de pneu),
pista (reconhecida ou não, com as medidas da decisão), estratégia (curva
escolhida, R², se o combustível foi separável), IA (duração, tokens, código de
saída) e toda exceção não tratada. Botão **Log** na barra inferior.

---

## 12/09/2026 — Estratégia de corrida

**`gt7/estrategia.py` (novo, ~37 KB).** Dos tempos de treino, inferir a melhor
estratégia de prova. Tráfego e tempo perdido em ultrapassagem ficaram
explicitamente de fora — são inerentes à corrida, não ao carro.

### O problema central: separar o pneu do tanque

Dentro de um stint, a idade do pneu e o combustível a bordo são quase a mesma
variável. **Medido: correlação de −0,99999.** Qualquer regressão que tente
separar os dois com um stint só está dividindo ruído.

A solução não foi matemática, foi de protocolo de treino: **o mesmo composto
precisa rodar em dois stints com cargas de combustível bem diferentes.** O
ajuste recusa separar quando `|r| ≥ 0,97` ou `n < 5` e diz isso em vez de
devolver um número inventado. Daí vieram `diagnostico_treino()` e
`plano_de_treino()`, que conferem a cobertura **antes de você sair da pista**.

### Escolha da curva

`FORMAS = ("constante", "linear", "quadratica", "joelho")`, decididas por
**AICc** — não por R², que sempre premia o modelo mais complexo.

### Erros encontrados e corrigidos

| Erro | Sintoma | Correção |
|---|---|---|
| Truncamento na enumeração | teto global de 4.000 combinações devolvia só "tudo Soft" | teto **por combinação**, não global |
| `prob_melhor` comparava vetores ordenados | 0% ou 100% em vez de 49% | comparação pareada sem ordenar |
| Monte Carlo tratava o ajuste como exato | incerteza total pequena demais; estratégias indistinguíveis pareciam separadas | sorteio dos coeficientes via Cholesky, **uma vez por corrida**, não por volta |
| σ usava `n−1` | subestimava resíduo de regressão | `n−2` |
| Combustível lido como 0 | `len(f) > 2` falhava com dados de teste de 2 amostras | `>= 2` |
| Extrapolação quadrática | volta de 18 s na volta 25 | `_termos_extrapolados()` estende **linearmente** além do treino |
| Tangente descendente | 102,8 s previstos contra 115,4 s reais | piso no valor de borda: pneu não melhora com idade |
| Parábola vencia AICc com 10 pontos ruidosos | curva errada escolhida | guarda de **3 pontos por parâmetro** |

### Números medidos

Incerteza do estimador de degradação por número de voltas de treino:

| Voltas de treino | Incerteza |
|---|---|
| 3 | ±0,44 s/volta |
| 5 | ±0,19 s/volta |
| 8 | ±0,09 s/volta |
| 12 | ±0,06 s/volta |
| 20 | ±0,02 s/volta |

**5 voltas de treino produzem a estratégia ERRADA; 15 produzem a certa.** Esse
é o achado prático mais importante do módulo.

Consumo medido: 3,717 L/volta, σ = 0,076.

---

## 12/09/2026 — Compostos, stints e tipo de pacote

**Campo de pneu por sessão removido.** Uma sessão tem vários stints com pneus
diferentes; um campo único na aba "Sessão" era mentira. Substituído por rótulo
**por stint**.

**`segmentar_stints()`** usa três sinais para achar as fronteiras: queda de
temperatura ≥ 12 °C, número de volta decrescendo, e box detectado. Detalhe que
custou um bug: usa **todas** as voltas para achar as fronteiras, mas só as
completas para medir — senão uma volta parcial no meio desloca tudo. Devolve
`posicoes`/`ids`/`numeros`, e os rótulos são aplicados **por posição**, não por
número de volta, porque o número reinicia.

**Identificação automática de composto** (`identificar_composto`,
`aprender_aderencia`, `estimar_composto`): o programa aprende a referência de
força G de cada pneu a partir da primeira identificação carro-pista confirmada.

**Tipo de pacote forçável.** Havia um bug relatado pelo usuário: uma vez travado
no pacote B, o seletor não surtia efeito. Causa: `detected_type` sobrescrevia a
escolha manual e prendia o programa no primeiro formato que respondeu. Forçar um
tipo agora desliga o rodízio automático, inclusive o `detected_type`.

---

## 10/09/2026 — Análises de telemetria

Quatro análises novas, calibradas pelo que os softwares profissionais de
telemetria fazem:

- **Diagrama G-G** (círculo de atrito): dispersão de eixos iguais, anéis de
  0,5 G, pontos coloridos por velocidade.
- **Balanço direcional** (sub/sobre-esterço) a partir de `a_lat = V·ψ̇`. Média
  móvel de 15 amostras (0,25 s) — justificada: a relação é de regime
  permanente, e sem o filtro o gráfico ficava afogado em transientes de ±28 °/s.
- **Uso do motor**: histograma de RPM. Corrigido para começar no **mínimo
  observado** — antes 6 de 12 faixas saíam vazias.
- **Micro-setores** com fronteiras compartilhadas. Primeira versão somava
  −5,783 s contra −0,272 s reais; com fronteiras fracionárias compartilhadas o
  erro caiu para **0,005 s**.

**Voltas incompletas.** Detectadas por cobertura (`cobertura_ms`, `buraco_ms`,
`dados_incompletos`) e marcadas com a flag `incompleta`. O gatilho foi uma volta
1 a que faltavam 6,1 s e 238 m, e uma volta com `tempo_ms = -1` aparecendo no
relatório.

**Desempenho.** `reamostrar()` fazia 1,87 milhão de chamadas a `len()`.
Reescrito com plano de interpolação compartilhado e comprimentos içados para
fora do laço.

---

## 09/09/2026 — Simulador com pistas reais

**`gt7/trackgen.py` (novo).** O usuário não pode ligar o PS5 a cada iteração,
então o simulador precisava ser um substituto de verdade: 16 parâmetros de linha
de comando e traçados reais.

Três fontes de traçado: sessão gravada (`de_sessao`), catálogo de 122 circuitos
(`do_catalogo`) e sintético.

**Bug do catálogo:** a primeira geração produzia Suzuka com 41 curvas e reta
máxima de 85 m. Causa: um raio que ondula nunca forma uma reta. Refeito por
**perfil de curvatura** com correção de fechamento.

**Sinais invertidos.** `sway` saía +0,93 contra −0,94 do jogo real → negado.
Depois a correção foi aplicada duas vezes e `angular_velocity_y` chegou a +31
°/s → revertido para `a_lat` positivo. Convenção final:
`put("sway", -carro.a_lat)` e `angular_velocity_y` positivo.

**Variabilidade por Monte Carlo:** consistência, erros, degradação, saídas de
pista e tempo de box sorteados com peso, para que duas execuções não sejam
idênticas.

---

## 09/09/2026 — Análise por IA

**`gt7/ai.py`.** Dois caminhos, que cobram de formas diferentes:

- `ASSINATURA`: `claude -p` headless, consome a cota da assinatura — **sem
  cobrança avulsa**. Modelo `claude-sonnet-4-6`.
- `API`: SDK `anthropic`, cobrado por token. Modelo `claude-opus-5`.

**Automatizar a janela do app desktop foi descartado**: os termos de uso proíbem
acesso automatizado ao app, e o modo headless dá exatamente o mesmo resultado
pelo caminho suportado.

### Três armadilhas do Windows, em sequência

1. **35.000 tokens de sobrecarga por chamada.** O CLI carregava ferramentas,
   MCP, `CLAUDE.md`, skills e hooks. `--tools "" --strict-mcp-config
   --setting-sources ""` derrubou para **218 tokens**.
2. **10.150 tokens de raciocínio, 197 s de latência.** `MAX_THINKING_TOKENS=0`
   → **23 s**. No modo profundo volta a `31999`.
3. **Deadlock de pipe.** 4 KB passavam em 4 s; 10,6 KB nunca retornavam — o
   wrapper `.CMD` do Windows tem buffer de ~4 KB. Tentativa de passar por
   `argv` esbarrou no teto de 8.191 caracteres do `cmd.exe`. Solução final:
   **arquivos** para stdin, stdout e stderr, com `Popen`/`wait`/`kill`.

Timeouts: 420 s rápido, 900 s profundo. Quando a cota acaba o CLI **não devolve
erro** — fica esperando a renovação em silêncio, o que daqui é indistinguível de
lentidão. A mensagem de timeout cita as duas possibilidades.

`CREATE_NO_WINDOW` no Windows, senão pisca um console preto sobre a janela.

---

## 05–08/09/2026 — Base

- **`protocol.py`**: layout binário declarativo, Salsa20, parsing, campos
  derivados. Pacotes `~` e `C` **não são enviados em replay** — só A e B.
- **`salsa20.py`**: implementação pura em Python, sem dependências.
- **`client.py`**: thread UDP. Heartbeat a cada 100 pacotes ou 2 s; o heartbeat
  é quem escolhe o formato. `SIO_UDP_CONNRESET` desligado no Windows, senão o
  socket cai com WinError 10054 quando o console responde ICMP.
- **`session.py`**: uma sessão = um arquivo SQLite. Migração por `ALTER TABLE`,
  para que arquivos de versões antigas continuem abrindo.
- **`tkcharts.py`**: gráficos em Canvas do tkinter, sem dependência externa.
- **`report.py`**: relatório HTML com SVG inline.

---

## Números estabelecidos

Reunidos aqui porque custaram medição e não devem ser re-derivados:

| Medida | Valor |
|---|---|
| Correlação idade do pneu × combustível, dentro de um stint | **−0,99999** |
| Ruído de força G volta a volta | σ = 0,063 – 0,188 G |
| Consumo de combustível | 3,717 L/volta, σ = 0,076 |
| Voltas de treino para a estratégia certa | **15** (5 dão a errada) |
| Erro dos micro-setores após a correção | 0,005 s |
| Sobrecarga do `claude -p` sem as flags de isolamento | 35.000 tokens → 218 |
| Custo de `log.limitar()` no laço de 60 Hz | 0,5 µs (orçamento: 16.667 µs) |

## Paleta de gráficos

Validada para daltonismo: `#3987e5` · `#d95926` · `#199e70` · `#c98500`.

---

## Armadilhas do ambiente

- `pkill` não existe no Git Bash do Windows (sai com 127). Simuladores antigos
  sobreviveram e poluíram uma medição inteira. Use
  `taskkill //F //IM python.exe`.
- `Set-Content`/`Add-Content` do PowerShell gravam em ANSI por padrão — passe
  `-Encoding utf8` ou o acento vira lixo.
- O `\n` dentro de heredoc atravessando Bash → Python → arquivo pode colapsar em
  quebra de linha real e quebrar o literal de string no destino.
