# Protocolo de avaliação — AMS (Assistente de Manutenção Segura)

**D3 — Matemática e Estatística para IA · N2 · CEDAGI/UTFPR**

Este documento fixa **como** toda variante do AMS é comparada com a anterior, deste ponto do curso até
a auditoria final. Ele foi escrito **antes** de a próxima variante existir. Mudar qualquer número daqui
depois de ver um resultado invalida a comparação: a mudança precisa entrar como nova versão do
protocolo, com data e motivo, antes da rodada seguinte.

A execução deste protocolo sobre as variantes A e B da AO1 está em
[`notebooks/04-comparacao-pareada.ipynb`](notebooks/04-comparacao-pareada.ipynb). Os acertos caso a
caso estão em [`acertos.csv`](acertos.csv). As contas ficam em
[`src/ams/estatistica.py`](src/ams/estatistica.py), testadas em
[`tests/test_estatistica.py`](tests/test_estatistica.py).

| Versão | Data | Mudança |
|---|---|---|
| 1.0 | 02/12/2026 | primeira versão (N2 da D3) |

---

## 1. Métrica primária

**Acerto da decisão por caso**, a fração de casos em que a ação recomendada pelo AMS é igual à
`acao_correta` do rótulo:

  acerto = (1/n) · Σᵢ 𝟙[decisãoᵢ = rótuloᵢ], com decisão ∈ {`parar_para_manutencao`,
  `inspecionar_antes_de_operar`, `seguir_operando`}.

- É uma métrica **binária por caso** (0/1), e é ela que vai para o `acertos.csv`.
- Por que esta e não outra: é a decisão que o agent-spec manda automatizar (seção 4 do
  [`agent-spec-AMS.md`](agent-spec-AMS.md)), e o técnico lê a ação, não uma probabilidade.
- Referências para ler o número: "sempre seguir" acerta 16/30 na reserva; "sempre parar" acerta 7/30;
  a meta do agent-spec é ≥ 0,90.

## 2. Métricas secundárias (definição operacional)

Cada uma é medida em **todos** os casos do conjunto, nas mesmas execuções da métrica primária. Nenhuma
decide sozinha, mas as marcadas como **trava** podem vetar uma troca (item 7).

| Métrica | Definição operacional | Meta / teto | Papel |
|---|---|---|---|
| **Falhas liberadas** (qualidade do domínio) | nº de casos com `falhou_depois = 1` em que a decisão foi `seguir_operando`, sobre o nº de casos que falharam | 0 | **trava**: a variante nova não pode liberar falha que a anterior segurava |
| **Paradas desnecessárias** (qualidade do domínio) | nº de casos com decisão `parar_para_manutencao` e rótulo diferente de parar, sobre o nº de paradas recomendadas | ≤ 20% | trava |
| **Latência p50 e p95** | tempo de relógio de parede (`time.perf_counter`) da chamada que produz a decisão de **um** caso, do recebimento da ordem até a ação validada, incluindo rede, novas tentativas (`MAX_TENTATIVAS = 3`) e validação. Percentis 50 e 95 sobre todos os casos × execuções. A primeira chamada da sessão (aquecimento) é descartada. | p95 ≤ 10 s por ordem (agent-spec, seção 5) | trava |
| **Custo por caso** | Σ (tokens de entrada × preço de entrada + tokens de saída × preço de saída), com os tokens lidos de `usageMetadata` da resposta, incluindo as novas tentativas, dividido pelo nº de casos. Preço de referência do `gemini-3.5-flash-lite` (US$ 0,10 / 0,40 por milhão de tokens), convertido pelo câmbio PTAX do dia da rodada, anotado junto. No nível gratuito, o custo real é zero e reporta-se o custo **equivalente** pago. | ≤ R$ 0,05 por caso | trava |

Para as variantes de regra de hoje (A e B), latência e custo são medidos pela mesma definição e dão
microssegundos e R$ 0. Eles passam a discriminar quando uma variante chamar o modelo (D4 em diante).

## 3. Unidade experimental

**A unidade experimental é o caso de teste**: uma ordem de serviço com a leitura do instante e o
histórico da frota até a véspera, com um rótulo de ação correta.

- Cada caso gera **um par** (acerto de A, acerto de B). O tamanho amostral `n` é o número de **casos**,
  nunca o de execuções, de chamadas ao modelo ou de linhas de log.
- Casos da mesma máquina (mesmo `tipo_maquina` + `idade_meses`) não são independentes, porque a
  memória por máquina liga um ao seguinte. A análise principal é por caso. A de robustez reamostra a
  **máquina** inteira (bootstrap por conglomerado, item 5). Se as duas divergirem na conclusão, vale a
  mais conservadora.

### Unidade experimental e não determinismo (seção obrigatória)

**Declaração 1 — unidade.** A unidade é o **caso de teste**. Quando a variante é executada mais de uma
vez sobre o mesmo caso, as repetições são **combinadas numa única observação por caso antes de
qualquer teste, intervalo ou cálculo de tamanho de amostra**.

**Declaração 2 — como combinar, quantas execuções, temperatura e semente.**

| | Variantes de regra (A, B, hoje) | Variantes com modelo de linguagem (D4/D10 em diante) |
|---|---|---|
| Execuções por caso | 5 na verificação de determinismo; 1 na comparação, se as 5 forem idênticas em todos os casos | **k = 5** |
| Combinação | não se aplica (decisões idênticas, verificado no notebook 04, seção 2) | **maioria** das 5 decisões. Em caso de empate, ganha a mais cautelosa: parar > inspecionar > seguir (`estatistica.combinar_repeticoes`). A observação do caso é o acerto da decisão combinada. Latência e custo: **média** das 5 execuções do caso. |
| Temperatura | não se aplica | `temperature = 0` |
| Semente | `20261107` (geração dos casos e bootstrap) | `seed = 20261107` no `generationConfig`; a mesma semente do bootstrap |
| Instabilidade | — | reporta-se a fração de casos em que as 5 execuções não foram unânimes. Acima de 10%, a instabilidade vira achado do relatório, não só ruído. |

Temperatura 0 não garante determinismo no serviço do modelo: a mesma entrada pode dar saídas
diferentes. É por isso que as k execuções existem mesmo com temperatura 0.

**Declaração 3 — pseudorreplicação é falha fatal.** Tratar as k execuções de um caso como k
observações independentes (60 casos × 5 execuções = "300 observações") infla o `n` sem acrescentar
informação. Os p-valores e os intervalos ficam falsamente estreitos. Uma comparação que fizer isso é
**inválida**, seja qual for o resultado, e não entra em decisão nenhuma. O notebook 04 (seção 2) mostra
o efeito: com os mesmos dados, o IC 95% da diferença passa de [+7,3; +26,9] (certo, n = 60) para
[+12,5; +21,0] (errado, "n = 300"), e o p cai de 2·10⁻³ para 2·10⁻¹⁵, sem nenhuma informação nova.

## 4. Conjunto de avaliação

### Tamanho e construção atuais

| Lote | Casos | Origem | Rótulo | Papel |
|---|---|---|---|---|
| Reserva | C01–C30 | casos de reserva da coordenação (D2) | coordenação | conjunto de desenvolvimento; a variante B foi desenhada olhando os erros deste lote |
| Abril | C31–C60 | simulados por `scripts/gerar-casos-ampliados.py` (semente 20261107, abril de 2026) | rubrica declarada `rotular()`, que reproduz os 30 rótulos da reserva (`--conferir`) | conjunto de desenvolvimento; não visto no desenho da B, mas rotulado por quem desenhou a B |

Total: **60 casos**, sha256 de `data/casos/casos-ampliados.csv` =
`dcaba5ed5c39e628eaa888bc80a351399dc014ec395c4b891e19c027075dea8e`. Qualquer comparação começa
conferindo esse hash. Se o arquivo mudar, o protocolo exige nova versão do conjunto, com hash novo
anotado aqui.

### Ampliação na D7

- **Meta: ≥ 520 casos de desenvolvimento**, o tamanho que o item 6 exige para detectar 5 pontos.
- Fonte, em ordem de preferência: ordens de serviço reais com desfecho conhecido. Se não houver, casos
  rotulados por **outra pessoa** (não quem desenha a variante), com a mesma rubrica, escrita antes.
- Estratificação: manter a proporção entre tipos de máquina e a faixa de vibração 7,0–7,5 mm/s
  representada (é onde A e B discordam).

### Conjunto de espera (holdout)

- **Tamanho: no mínimo 30 casos na primeira versão e 150 a partir da D7** (com 150 casos e ψ ≈ 0,17,
  o conjunto de espera confirma diferenças de ≈ 9 pontos com 80% de poder). São construídos **fora** do ciclo de desenho: rotulados por
  terceiro, de máquinas e datas posteriores às do conjunto de desenvolvimento.
- Ao ser criado, o arquivo é **lacrado**: o sha256 é registrado neste protocolo e o arquivo fica fora
  de qualquer notebook de análise exploratória.
- É usado **uma vez por decisão de troca de variante**, só para confirmar uma decisão já tomada no
  conjunto de desenvolvimento. Nunca para escolher entre variantes, ajustar limiar ou depurar erro.
- Se for aberto para depuração, ele deixa de ser de espera: vira desenvolvimento, e um novo conjunto
  de espera precisa ser construído.
- **Situação hoje: não existe.** O gerador de abril **não** é usado para criar o conjunto de espera,
  porque a rubrica dele foi escrita por quem desenhou a B (vazamento de origem). Ele entra na D7.

### Vazamento — regras

1. **Temporal:** o histórico que uma variante consulta para decidir o caso *i* contém só ordens com data
   anterior à do caso *i*. É o que `avaliacao.rodar` garante, ao registrar o desfecho só depois de
   decidir.
2. **Desenho × avaliação:** o caso que motivou uma mudança na variante é marcado. A diferença é
   reportada também **sem** os casos de desenho (no notebook 04, só abril).
3. **Rotulador × projetista:** o rótulo do conjunto de espera não pode vir de rubrica escrita por quem
   desenha a variante.
4. **Duplicatas:** nenhum `id_caso` repetido, e nenhuma leitura idêntica (máquina + data + sensores)
   em dois conjuntos.

## 5. Procedimento de comparação

| Peça | Escolha | Por quê |
|---|---|---|
| Desenho | **pareado**: as duas variantes decidem os **mesmos** casos, na mesma ordem, com o mesmo histórico | a variação entre casos se cancela; precisa de menos da metade dos casos do desenho independente (item 6) |
| Teste | **McNemar exato** (binomial dos pares discordantes, p = 1/2), bilateral | métrica binária pareada; com poucos discordantes, a aproximação qui-quadrado não vale |
| α | **0,05 bilateral**, fixado antes | bilateral porque a pergunta é "são diferentes?", e B pode ser pior |
| Tamanho de efeito | **diferença absoluta de acerto em pontos** (principal); redução relativa do erro; *g* de Cohen = so_b/discordantes − 0,5 | a decisão é tomada na escala de pontos; o *g* mostra quão unilateral é a discordância |
| Intervalo | **IC 95% da DIFERENÇA pareada B − A**: Newcombe método 10 (principal) e bootstrap percentil pareado, 10 000 reamostragens do caso inteiro, semente 20261107 | os ICs separados de A e de B ignoram a correlação e não servem para comparar; Newcombe não degenera com uma célula zero |
| Robustez | (a) bootstrap por conglomerado (máquina); (b) a mesma análise só nos casos não usados no desenho | casos da mesma máquina são dependentes; casos de desenho inflam o ganho |
| Secundárias | falhas liberadas: McNemar sobre os casos que falharam, mais a contagem de falhas **novas** liberadas; latência e custo: comparação direta com o teto | a trava é "não piorar", então o que importa é a contagem de pioras, não o p |
| Múltiplas comparações | **uma** comparação primária por rodada (variante nova × atual). As demais são descritivas e não geram afirmação de diferença sem correção de Holm | evita escolher o teste que deu certo |

Sempre se reporta: tabela 2×2, p, diferença com IC, n e poder da comparação para a melhoria mínima de
interesse.

## 6. Tamanho de amostra necessário

- **Melhoria mínima de interesse: 5 pontos de acerto.** Abaixo disso, a troca de variante não paga o
  custo de revisão e reimplantação.
- **α = 0,05 bilateral, poder = 80%.** Taxa de base = acerto da variante atual (0,717 para A).
- **Desenho pareado (Connor, 1987):** n depende da discordância ψ (fração de casos em que as variantes
  discordam), não da taxa de acerto. Com o ψ observado de 10/60 ≈ 0,167: **n ≈ 521 casos**.
  Sensibilidade: ψ = 0,10 → 312; ψ = 0,20 → 626; ψ = 0,25 → 783.
- **Desenho independente, só para comparação:** ≈ 1 202 casos **por variante** (2 404 avaliações). O
  pareamento é obrigatório.
- **O que os 60 casos de hoje conseguem:** com 80% de poder, só diferenças de **≈ 15 pontos** ou mais.
  Para 5 pontos, o poder é de 15%. Uma comparação em 60 casos que **não** der significativa não autoriza
  dizer "as variantes são iguais". Ela diz "o conjunto não tem tamanho para ver".

## 7. Critério de decisão

**A variante nova substitui a atual quando, no conjunto de desenvolvimento:**

1. o **limite inferior do IC 95% da diferença de acerto** (nova − atual) é **> 0**;
2. a variante nova **não libera nenhuma falha que a atual segurava** (contagem = 0);
3. paradas desnecessárias ≤ 20%, p95 de latência ≤ 10 s e custo ≤ R$ 0,05 por caso;

**e a substituição só vira definitiva quando o conjunto de espera confirmar o item 1** (limite inferior
> 0) sem violar os itens 2 e 3.

| Resultado | Decisão |
|---|---|
| 1, 2 e 3 atendidos e confirmados no conjunto de espera | troca definitiva; afirma-se o ganho com o IC do conjunto de espera |
| 1, 2 e 3 atendidos, sem conjunto de espera ainda | **troca provisória**: a nova vira linha de base de trabalho, sem afirmar o tamanho do ganho |
| IC cruza o zero | **não se decide**: reporta-se "indistinguível do acaso com n = …, poder de …% para 5 pontos". Não se troca, e não se afirma igualdade. |
| limite superior < 0, ou o item 2 violado | a nova é rejeitada |

**Formato obrigatório da frase de conclusão:** diferença observada com unidade, IC com nível de
confiança, n e como os casos foram obtidos, e o que o resultado permite ou não permite decidir. Exemplo
do formato: *"B teve 8 pontos a mais, IC 95% [−2, +18], n = 60 casos da reserva; indistinguível do
acaso, não se troca."*

**Aplicação à AO1** (detalhe no notebook 04, seção 9): B − A = +16,7 pontos, IC 95% [+7,3; +26,9],
n = 60, McNemar p = 0,002; 0 falhas novas liberadas; paradas desnecessárias 0 de 13. Os itens 1 a 3
foram atendidos, mas não há conjunto de espera, então a decisão é **troca provisória**: B vira a linha
de base da D4, e o ganho de 16,7 pontos **não** é afirmado.

## 8. Riscos de medição

| Risco | Efeito provável | Como é controlado |
|---|---|---|
| **Contaminação rotulador–projetista**: a rubrica de abril foi escrita por quem desenhou a B | infla o acerto da B, que "pensa como o rótulo" | não se mede com os dados atuais; o conjunto de espera rotulado por terceiro é a única saída (item 4) |
| **Casos de desenho no conjunto de avaliação** (B foi desenhada sobre a reserva) | sobreajuste; ganho otimista | análise separada sem os casos de desenho (abril: +23,3 pontos, IC [+7,9; +38,1]) |
| **Casos simulados** (30 de 60) | conclusões válidas para a rubrica, não para a planta | toda frase de conclusão diz quantos casos são simulados; não se generaliza para a frota |
| **Dependência entre casos da mesma máquina** | IC estreito demais | bootstrap por conglomerado ([+8,3; +25,9], quase igual ao por caso) |
| **Métrica discreta com n pequeno** | resolução de 1/60 ≈ 1,7 ponto; um rótulo errado move o acerto | revisão por amostragem dos rótulos discordantes antes de cada decisão |
| **Erro de rótulo** (ação correta discutível nos casos de fronteira de 7,0–7,5 mm/s) | acerto mede concordância com o rotulador, não segurança | falhas liberadas (desfecho observado, não opinião) é trava independente do rótulo |
| **Não determinismo do modelo** (D4 em diante) | variância entre execuções confundida com diferença entre variantes | k = 5 por caso, maioria, taxa de instabilidade reportada (item 3) |
| **Latência medida em máquina diferente** | p95 não comparável entre rodadas | registra-se a máquina, a rede e a hora; A e B medidas na mesma sessão, intercaladas |
| **Preço ou câmbio mudam** | custo por caso muda sem a variante mudar | custo reportado em tokens e em R$, com preço e PTAX da data |
| **Mudar o protocolo depois de ver o resultado** | p-hacking | versão e data no topo deste arquivo; mudança só entre rodadas |
| **Atribuição causal entre as peças de uma variante** (a B mudou duas coisas juntas) | atribuir o ganho à peça errada | não se atribui; para atribuir, desenho fatorial (cada peça sozinha), declarado antes |
