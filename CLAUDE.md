# Telemetria GT7

Captura a telemetria UDP do Gran Turismo 7 (PS5), grava sessões em SQLite e
analisa: monitor ao vivo em tkinter, relatório dentro do programa e em HTML,
stints/pneus e estratégia de corrida. Python puro + tkinter; única dependência
real é o `pycryptodome` (opcional, acelera o Salsa20).

- **`ESTADO_DO_PROJETO.md` — ler primeiro numa sessão nova**: o que o
  programa faz e como, histórico versão a versão, todos os testes, defeitos
  conhecidos e pendências. Atualizar a cada versão.
- `README.md` — como usar, protocolo, estrutura de arquivos
- `CHANGELOG.md` — por que o código é assim: decisões, bugs, números medidos.
  **Ler a seção do módulo antes de mexer nele** — muita coisa estranha ali é
  proposital e já custou caro (ex.: `ai.py` fala com o CLI por arquivos, não
  por pipe; ajuste da estratégia *recusa* separar pneu e combustível com
  |r| >= 0,97).
- `devlog.md` — diário pessoal do usuário: o básico para quem chega ("pra
  quem chegou agora") e a história em ordem, em linguagem simples. Não
  editar sem pedido. **Fica fora do git do projeto e do GitHub**
  (`.gitignore`, desde 09/11/2026): tem histórico próprio, só local, em
  `.git-devlog/`, sem remoto — nunca adicionar remoto nem enviar. Commit do
  devlog (só quando pedido) é lá:
  `git --git-dir=.git-devlog --work-tree=. add devlog.md` e
  `git --git-dir=.git-devlog --work-tree=. commit`. As versões até a 0.13.0
  continuam no histórico do git do projeto.

## Rodar e testar

Testes automatizados (estratégia e sua aba; `unittest`, sem dependência):

```
python -m unittest discover -s tests -v
```

`tests/test_estrategia.py` tem o cenário das fotos de 25/10 com resposta
conhecida (39:39.9 contra 39:50.3) — se mexer no motor, ele tem de continuar
passando. Sessões de teste são montadas em memória (`_sessao`).
`tests/test_sessoes_reais.py` usa as sessões reais (treino 25/10 → corrida
26/10 fora da amostra, parada de 33,4 s, Spa, mapa de Suzuka): COPIA para
pasta temporária e é pulado sem `sessoes/`; numa cópia do projeto (worktree),
`GT7_SESSOES_REAIS` aponta a pasta de origem. Número esperado mudou de
propósito? Muda no teste também, com o porquê no CHANGELOG.
`tests/test_robustez.py`: protocolo, Salsa20, gravador, banco e 60 provas
sorteadas da estratégia com as regras conferidas.

O resto testa-se com o simulador no lugar do console:

```
python gt7_simulator.py --pista "Suzuka"          # terminal 1
python gt7_monitor.py --ip 127.0.0.1 --connect    # terminal 2 (o usuário abre pelo gt7_monitor.pyw, sem console)
python gt7_console.py 127.0.0.1 --dump            # alternativa sem interface
python gt7_relatorio.py <sessao.db> --saida x.html
```

`sessoes/` são dados reais do usuário (fora do git). Para testar análise ou
relatório, **trabalhar sobre cópia** em pasta temporária — `session.carregar`
e a gravação de rótulos podem migrar o banco com `ALTER TABLE`.
Para investigar: `GT7_LOG=DEBUG`; o log fica em `logs/`.

## Convenções

- Tudo em português: nomes, comentários, mensagens, níveis de log
  (`INFO / AVISO / ERRO / GRAVE`). Commits também.
- Sem dependências novas sem perguntar. Gráficos desenhados à mão (Canvas do
  tkinter / SVG inline no HTML, arquivo único); nada de matplotlib.
- Laço de 60 Hz: nada é chamado por pacote; log do caminho quente só via
  `log.limitar()`.
- Nunca quebrar `.db` antigos: coluna nova entra por migração `ALTER TABLE`.
- Falha ao gravar dado do usuário não pode sumir em `except: pass` — loga.
- Paleta `#3987e5 #d95926 #199e70 #c98500` testada para daltonismo (gráficos).
- Interface: cores, fontes e controles só por `gt7/tema.py` (`tema.f/ft/fn/fd`
  para fontes; estilos `Accent.TButton`, `Card.TFrame` etc.). `ui_report` e
  `tkcharts` não usam estilo ttk próprio do tema (os testes os montam sem ele).
  `tests/test_ui_inventario.py` exige que nada da interface suma; se um recurso
  mudar DE PROPÓSITO, regravar: `python tests/ui_inventario.py --gravar`.
- Imagem de elemento ttk: grande (o miolo é repetido como azulejo; 24 px fazia
  a janela levar 9,5 s para abrir), com `width`/`height` mínimos e OPACA
  (`sobre=FUNDO`): pixel semitransparente faz o Tk misturar em software a
  cada desenho.
- Cada widget é uma janela do Windows: ~1 ms a cada troca de aba. Muitos
  rótulos num lugar só → textos de um canvas (`Cartao` e `Texto` no Painel,
  `tkcharts.Tiles`), com a etiqueta `rotulo` para o inventário ler.
- Linha longa no canvas: `tkcharts.linha_em_pedacos` (itens de 64 pontos). O
  Tk redesenha inteiro todo item que cruza a área mudada: o cursor sobre uma
  linha de 1600 pontos num item só custava 23 ms por movimento.
- Gráficos com o mesmo eixo X (distância na volta) dividem uma
  `tkcharts.Sincronia` (zoom e cursor); o `MapaPista` entra com `ligar()`.
  Dados entram inteiros; `decimar` reduz para a tela guardando os picos.
- Versão em `gt7/__init__.py` (aparece no título da janela e no log).
  Cada entrega ao usuário sobe a versão — correção: PATCH (0.7.1 → 0.7.2);
  recurso novo: MINOR (0.7.x → 0.8.0) — com entrada `## X.Y.Z — data —
  título` no topo do `CHANGELOG.md`, commit e etiqueta anotada `vX.Y.Z`
  (mensagem: "Versão X.Y.Z — título" e um resumo curto). Commit só de dados
  aprendidos não sobe versão. Commit e etiqueta só quando o usuário pedir.

## Ambiente (Windows)

- Python 3.14 / Tk 9.0 (3.13 / Tk 8.6 também instalado: `py -3.13`).
  Terminal aberto antes de instalar algo não vê o PATH novo.
- `pkill` não existe no Git Bash: sai 127 em silêncio. Encerrar o simulador
  pelo PID (`Start-Process -PassThru` / `$!`) e conferir que morreu —
  `taskkill //IM python.exe` fecha também o monitor do usuário, se aberto.
- Piso por pneu: o GT7 manda T/C/G (grama é **G**, não D). O simulador imita.
- Replay: o console manda o pacote C completo com o bit 0 das flags
  desligado (medido em 28/10/2026); o gravador aceita. Sessão é toda ao vivo
  ou toda replay.
- Reconhecimento de pista: primeiro pela posição (`tracks.identificar_por_posicao`,
  contra `dados/tracados_gt_telemetry.json` — dados de terceiros, MIT, regerar
  só com `helper/atualizar_tracados.py` — e contra as pistas que o piloto
  adicionou em "Nova pista...", `dados/pistas_usuario.json`); o catálogo é o
  reserva. Só uma volta que fecha decide sozinha (`_fecha`); variantes quase
  iguais (Spa/Spa 24h, Monza com/sem chicane) se separam pelo trecho próprio
  de cada uma (`_desempatar_variantes`). Teste que reconhece pista aponta
  `tracks.PISTAS_USUARIO` (e `tracks.CONHECIDAS`, se encerra sessão) para
  pasta temporária.
- Número de volta repete na sessão (o `lap_count` reinicia ao voltar do
  menu): identificar volta pela volta em si (`id(v)`), nunca pelo número; o
  nome vem de `analysis.nome_volta` (põe a posição só quando o número se
  repete).
- PowerShell 5.1: `Set-Content` grava ANSI e `Out-File -Encoding utf8` põe
  BOM (inclusive em mensagem de commit) — usar `-Encoding utf8` com cuidado ou
  escrever pelo Python/Bash.
- Socket UDP no Windows morre com WinError 10054 sem `SIO_UDP_CONNRESET`
  desligado (já tratado em `client.py`).

## Estado

- Módulo de IA (`gt7/ai.py`, aba Comparar) está **parado** — não mexer nem
  migrar modelos sem pedido.
- Estratégia — os requisitos do piloto (16/11/2026; ESTADO §14, pedido 15):
  ele responde as perguntas da prova (voltas/tempo, parada obrigatória,
  pneus obrigatórios POR DUREZA — `est.dureza`/`cumpre` —, pneus e mapas
  A CONSIDERAR, combustível da largada, tempo médio de parada OBRIGATÓRIO;
  campo escondido não entra na conta) e o treino entra de várias sessões e
  de stints DIGITADOS volta a volta (`digitadas=`). SEM multiplicadores: ele
  treina na sala com os da prova — não voltar a perguntar. Ele raciocina com
  um stint por pneu, pneu e combustível juntos — separar os dois é sugestão,
  não requisito. Cada stint da conta é um PNEU NUM MAPA DE COMBUSTÍVEL
  (`chave_opcao`; mapa marcado por stint em "Pneus / stints...", `Lap.mapa`;
  sem marcar = mapa 1 e a chave é só o pneu); o efeito do mapa é de CADA
  combinação pneu + mapa — nunca propagar de um pneu para outro (a 0.16.0
  propagava e saiu). Confiança mínima por opção (`confianca`: 5 voltas e
  1/3 do stint mais longo da prova; a aba usa `exigir_confianca=True`).
  Consumo vem da telemetria (`consumo`: medido/desligado/sem dado); sem
  medida, o piloto diz quanto o tanque dura (`autonomia_voltas`). O consumo
  NÃO se digita — não voltar a pedir; toda conta de combustível passa por
  `_consumo()`. Prova por voltas ou por
  tempo (`Corrida(duracao_s=...)`): a por tempo tem caminho próprio
  (`_avaliar_por_tempo`) e compara pelo tempo equivalente (`_pontos`).
  Quantas paradas a CONTA decide (`enumerar`, busca por conjunto de opções +
  programação dinâmica com prefixos guardados, `_divisoes_com_prefixos`,
  sobe paradas até piorar duas vezes); o piloto só dá o mínimo e os pneus
  obrigatórios — não voltar a pedir máximo de paradas. Com combustível inicial
  fixado, a ordem importa: cada pneu abre a prova, e o 2º stint depende do
  1º (a sobra) — a programação dinâmica continua exata pelo `usado`;
  conferir contra a força bruta se mexer. Otimização do motor tem de dar o
  MESMO resultado (`tests/test_motor_estrategia.py` compara com o jeito
  antigo); o Monte Carlo sorteia os pneus na ordem dos stints (`_na_ordem`),
  nunca na de um `set`. Voltas ruins em sequência são incidente, não
  desgaste (`_voltas_atipicas`, acima do melhor ritmo dos dois lados).
- Replay: o jogo manda o pedal no fundo alternando 254/255 (ao vivo, 255
  estável com o mesmo controle) — não é o controle; as barras do Painel
  andam em passos de 1% (`gt7_monitor.pedal`).
- Mapa da pista (`gt7/mapa.py`): acumula todas as sessões de cada pista em
  `dados/mapas/` (fora do git). O resumo de cada sessão não depende das
  outras; mudou o que entra nele, suba `mapa.VERSAO` (refaz ao abrir a
  sessão; "Recalcular" na janela "Mapa da pista..." refaz todas). Mudou só a
  montagem (o que se faz com os resumos), suba `mapa.MONTAGEM`: o mapa
  gravado é remontado uma vez ao abrir uma sessão da pista. Levantamento
  importado é "fim do asfalto" (tipo `asfalto`), não borda. Borda cercada
  (fonte "B", 0.15.0): pneu na faixa e outro logo fora, a até 2,5 m.
- Próxima rodada (combinada em 09/11/2026, detalhes em
  `ESTADO_DO_PROJETO.md` seção 17): recursos DURANTE a corrida — combustível
  ao vivo feito na 0.18.0 (`gt7/ao_vivo.py`, alimentado pelo ciclo da
  interface, nunca por pacote); segue o delta ao vivo, depois volta fantasma
  e MoTeC i2.
- Depois (combinado em 16/11/2026, ESTADO seção 17): app Android NATIVO em
  Kotlin, só Android — não agora; primeiro amadurecer conceito e interface
  no PC. Até lá: conta nova no núcleo (`gt7/` sem tkinter), a tela só mostra
  — o que fica na tela é reescrito duas vezes.
- Pendências: mais casos fora da amostra (só um validado: treino 25/10 →
  corrida 26/10, +0,58%, em `test_sessoes_reais.py`). As 4 sessões de Spa de 04/11 estão gravadas como
  "Spa 24h Layout" mas são do traçado normal — o piloto corrige pelo botão
  "Corrigir pista da sessão" (0.16.0; o programa não muda nome gravado
  sozinho).
