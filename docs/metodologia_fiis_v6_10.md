# Metodologia Integrada de FIIs v6.10

## Objetivo

A v6.10 cobra na decisão os riscos que a metodologia já rastreava e não
pesava: renda não recorrente contada como se fosse recorrente, ausência de
evidência de recorrência valendo zero no ponderado, e cardinalidade tratada
só como teto. Nenhuma restrição nova pode zerar a criação do portfólio:
todas cedem em degraus quando o regime não permite satisfazê-las, e a
cessão fica declarada ticker a ticker na tela e no canal de IA.

## Alterações da fórmula

1. A ordenação deixa de usar o dividend yield divulgado (`dy_12m`), que soma
   amortização e resultado não recorrente, e passa a usar renda recorrente
   (`dy_12m * income_recurrence`), com piso e veto de concentração.
2. Ausência de evidência de recorrência deixa de sair do ponderado valendo
   zero e vira observação explícita. Valer zero punia quem tinha evidência
   e premiava quem não tinha.
3. A recorrência conta a vida observada do fundo em vez de 36 meses fixos,
   e a safra PIT passa a ler a mesma série de renda que a produção — antes
   eram dois caminhos que podiam divergir sem erro visível.
4. O MILP ganha **piso de cardinalidade** (`min_assets = 12`), cedente. Até
   aqui a cardinalidade era só teto, e a função objetivo desempatava por
   MENOS ativos: o solver entregava o menor número que maximizava utilidade
   e nada o obrigava a diversificar.

O valor 12 foi medido, não escolhido. Piso 10 é inerte — devolve exatamente
o que a ausência de piso devolvia nos dois regimes extremos —, portanto
seria um portão calibrado no número que o próprio defeito produzia. Piso 12
fecha os dois regimes sem ceder, ao custo de 0,18% de utilidade no easing.

## Validação point-in-time local

> **Superada.** Os números desta seção (14/09/2026) usavam rendimento
> inflado. A medição vigente é a de "Validação refeita em 07/12/2026":
> excesso de −0,20 p.p./mês sobre o IFIX, status `blocked`.

Walk-forward do otimizador v6.8 executado no warehouse local com dados
observáveis em cada corte, em 14 de setembro de 2026:

- status: aprovado, sem blockers;
- snapshots reconstruídos e persistidos: 23.903;
- períodos com retorno utilizável: 70;
- viabilidade do otimizador: 100%;
- períodos com violação de restrição: 0;
- cobertura média de correlação: 100%;
- retorno médio mensal líquido: 0,56190%;
- retorno médio mensal do IFIX: 0,41328%;
- excesso médio mensal: +0,14861 ponto percentual;
- information ratio: 0,4516;
- estabilidade de ranking: 0,8947;
- drawdown máximo: -13,82%;
- turnover anualizado: 2,36 vezes;
- ativos elegíveis por corte, em média: 13,17.

**O excesso não é estatisticamente distinguível de zero.** O bootstrap do
excesso sobre 70 períodos devolve intervalo de -0,11161 a +0,38644 ponto
percentual ao mês, que contém o zero. A aprovação atesta integridade
temporal, viabilidade e respeito às restrições; não demonstra superioridade
de retorno. Resultados históricos não constituem promessa de desempenho
futuro.

Por regime macro, nenhum intervalo exclui o zero:

| Regime | Períodos | Excesso médio mensal | IC bootstrap | Pior período |
|---|---:|---:|---|---:|
| Juro real alto | 36 | +0,10700 pp | -0,19402 a +0,40894 pp | -3,63% |
| Easing | 17 | +0,44489 pp | -0,03688 a +0,97159 pp | -4,54% |
| Estresse inflacionário | 14 | -0,01269 pp | -0,78781 a +0,54672 pp | -2,90% |
| Neutro | 3 | -0,27824 pp | -1,59828 a +1,59813 pp | -2,40% |

## O que a validação declara sobre si mesma

Duas limitações estão gravadas na safra e não devem ser lidas como ruído:

- **Cessão de proteção em 38 dos 70 períodos (54,3%).** É o preço direto de
  nunca zerar a criação do portfólio: quando o regime não comporta as
  restrições cheias, elas afrouxam em degraus em vez de devolver carteira
  vazia. O número é publicado justamente para que a cessão não passe por
  rigor.
- **50 das 120 datas de decisão não chegaram a rodar o otimizador**
  (`optimizer_input_ready_fraction` 0,5833), por pré-requisito de dado — 37
  delas por menos de duas categorias elegíveis, 7 por pré-seleção inviável
  sob bandas, cardinalidade, liquidez, concentração e incerteza, 3 por
  leitura incompleta do universo e 3 por universo elegível vazio sem
  candidatos à concessão. Essas datas ficam fora da amostra em vez de
  entrarem como resultado neutro.

O backtest roda com `top_n = 12`, igual ao piso de cardinalidade, enquanto a
tela entrega até 14 ativos. A curva medida é, portanto, a da carteira no
piso, não a da carteira cheia.

## Validação refeita em 07/12/2026 (motor corrigido)

Rodada de `scripts/run_fii_optimizer_pit_local.py` (10 anos, `top_n = 12`)
no warehouse local, com a renda corrigida (#825, #828, #829) e a Selic do
dia da decisão (#836). Run de validação 165, backtest 69, snapshots
25.725. Status: **blocked**.

- períodos com retorno utilizável: 117 (116 com excesso);
- viabilidade do otimizador: 100%; violações de restrição: 0;
- retorno médio mensal líquido: 0,3533%; IFIX: 0,5524%;
- **excesso médio mensal: −0,2024 ponto percentual**;
- bootstrap do excesso: −0,4564 a +0,0289 p.p. ao mês (contém o zero, por
  pouco);
- information ratio: −0,4680;
- drawdown máximo: −22,0%; turnover anualizado: 2,83 vezes;
- por padrão de carteira: padrão da casa (101 períodos) −0,201 p.p.;
  exceção (16 períodos) −0,210 p.p.

Blocker registrado: "carteira não ganha do IFIX: excesso médio líquido de
−0,202 p.p./mês no walk-forward". Os +0,149 p.p. e o IR de 0,4516 de
14/09 vinham do rendimento inflado em 79 fundos. A rodada de 19/11 (116
períodos, −0,19 p.p./mês) já apontava para isso; a de hoje confirma com o
motor corrigido. Nenhuma estratégia de FII bate o IFIX nesta régua.

## H6 — limite de idade da observação (pré-registro de 07/12/2026)

**Isto é um pré-registro do laboratório de hipóteses. Foi escrito e commitado
antes de qualquer medição. Nada aqui muda a tela.**

### Defeito que motivou

`reconstruct_snapshots` aplica as linhas de `market.fii_metric_observations`
por cima do valor calculado na data (`dy_12m`, `liquidez_diaria`,
`total_return_trend`, `max_drawdown`, `income_growth_per_share_3y`,
`income_recurrence`), sem olhar a idade. As observações `brapi_fii_v2` de
12 a 16/07/2026 (reference_date de 05/2025 a 16/07/2026) valem em todas as
decisões de 31/07 a 30/11/2026: em 30/11 o `dy_12m` de 429 fundos é o de
julho, não o calculado em 30/11.

### Regra proposta (uma só variante)

Com `idade_maxima_observacao_dias = 45`: a observação só sobrepõe um valor
calculado se `decisão − reference_date <= 45 dias`. Sem valor calculado, ela
ainda vale (dado velho ganha de nenhum). Vale para todas as métricas acima.
O parâmetro já existe em `reconstruct_snapshots`, desligado por padrão
(`None` = regra de produção). **Os 45 dias não serão trocados** depois do
resultado: outro valor é hipótese nova, com variante contada.

### O que o dado deixa medir (limite antes da medição)

- A regra só muda algo em decisões em que exista observação com mais de 45
  dias: 31/08, 30/09, 31/10 e 30/11/2026. Antes de julho não há observação
  `brapi_fii_v2`; as safras (decisão de 31/03) e os 117 períodos do
  backtest mensal não mudam, salvo uns 3 ou 4 períodos finais.
- Logo, **retorno de carteira não é testável**: duas ou três decisões, sem
  horizonte realizado suficiente, não separam efeito nenhum de zero. Não será
  feita afirmação de retorno em nenhum sentido.
- O que é testável é a **fidelidade do número**: qual dos dois `dy_12m` (o
  da observação velha ou o calculado na data) prevê melhor o rendimento
  que o fundo de fato pagou depois.

### Medidas

Decisões primárias: **31/08/2026 e 30/09/2026**. A decisão só entra se a
data mais 60 dias estiver até 10 dias antes do último provento carregado em
`market.dividends`. "Último provento carregado" é o maior `ex_date` que não
passa da data da medição (07/12/2026); datas de pagamento no futuro, que a
fonte traz até 2027, não contam. Por esta regra, em 07/12/2026 só a decisão de
31/08 fecha o horizonte (31/08 + 60 = 30/10); a de 30/09 (29/11) fica de
fora do veredito e sai só como descritiva. Corte de dados: o do motor
(23:59:59 UTC do dia da decisão), igual para A e B.

- Regra A: produção (`None`). Regra B: limite de 45 dias.
- Universo primário: fundos cujo `dy_12m` do snapshot **difere** entre A e B
  **e** que pagam todo mês: pelo menos 10 dos 12 meses anteriores à decisão
  com provento de rendimento (contado pelo motor, `renda_por_evento`). Os
  demais fundos que diferem entram numa análise separada, só descritiva,
  porque 60 dias contêm zero ou um pagamento deles e o realizado não mede o
  mesmo que o `dy_12m`.
- Verdade: provento pago no horizonte, `renda_por_evento` com `ex_date` em
  (decisão, decisão + 60 dias], somado e dividido pelo preço da época que o
  motor usa na decisão (mesma escala do `dy_12m`), anualizado por 365/60.
  É uma aproximação curta do rendimento de 12 meses: o horizonte de 12 meses
  ainda não existe no dado.
- **Medida primária:** `EAM(A) − EAM(B)`, o erro absoluto médio entre
  `dy_12m` e o realizado anualizado; positiva favorece B. Intervalo de 95%
  por bootstrap **por conglomerado de fundo**: reamostra fundos (10 mil
  vezes, semente 42) e leva as duas decisões de cada fundo juntas, porque os
  horizontes se sobrepõem em cerca de 30 dias.
- **Medida de não pior:** correlação de postos de Spearman entre `dy_12m` e o
  realizado, calculada com as duas decisões juntas e a amostra comum de A e
  B (empates por posto médio); `ρ(B) − ρ(A)` com intervalo de 95% pelo mesmo
  bootstrap.
- **Descritivas, sem veredito:** sobreposição dos 12 primeiros do ranking de
  A e de B em 30/11/2026; análise dos fundos que diferem mas não pagam todo
  mês.
- **Auditoria** (sem veredito): fundos que mudam o `dy_12m` em cada decisão e
  a variação mediana em pontos percentuais; quantas das outras cinco métricas
  também mudam (o veredito **não** cobre elas, só o `dy_12m`); empates de
  observação com valores diferentes no mesmo (fundo, métrica); dividendos
  com `ex_date` até a decisão e carregados depois dela (`created_at`, quando
  a coluna existir).

### Veredito fixado antes

- **PASSA** (como correção do `dy_12m`, nunca como ganho de retorno):
  limite inferior do intervalo de `EAM(A) − EAM(B)` acima de zero **e** limite
  inferior do intervalo de `ρ(B) − ρ(A)` acima de −0,05.
- **NÃO PASSA**: estimativa pontual de `EAM(A) − EAM(B) <= 0`, ou limite
  superior do intervalo abaixo de zero.
- **NÃO TESTÁVEL COM ESTE DADO**: qualquer outro caso, incluindo menos de 30
  fundos mensais diferentes no total, horizonte indisponível ou mais de 10%
  desses fundos com dividendo carregado depois da decisão (o valor
  "calculado na data" deixaria de ser da data).
- O estimando é local: observações velhas que substituíam `dy_12m` calculado
  nesta fonte (`brapi_fii_v2`) e nestas duas decisões. Não vale como regra
  para outra fonte ou safra sem nova medição.
- Quando a regra passar, ela só é proposta; entrar na tela é decisão do
  usuário, e exige reprocessar as safras e atualizar as três abas de
  Configurações se algo estrutural mudar.

### Medição e dados

No motor de produção (`reconstruct_snapshots`) sobre o warehouse local
(`dfu_warehouse`). Medições reais ficam em `local_staging/laboratorio/`,
fora do git. O teste do repositório é sintético.

### Resultado (07/12/2026): NÃO TESTÁVEL COM ESTE DADO

Medido com `scripts/medir_h6_idade_observacao.py`, sem mudar a regra depois
de ver o número. Os valores ficam no cofre (registro do laboratório), não
aqui.

- A única decisão primária foi 31/08/2026. A de 30/09 ficou descritiva.
- Nas contas, a variante B (45 dias) errou menos a renda dos 60 dias
  seguintes e ordenou melhor os fundos que a produção. Pelas duas medidas
  de estatística ela passaria.
- Mas quase todos os fundos mensais do universo (99,6%) tinham dividendo de
  renda gravado no banco **depois** da decisão (teto registrado: 10%). A
  trava conta só os eventos que entram no `dy_12m` (renda, já sem
  amortização e sem repetição por revisão da brapi), na mesma data efetiva
  e na mesma janela de 12 meses do motor. A maior parte dessas
  linhas foi gravada em setembro e outubro, e boa parte delas é de eventos
  antigos. O motor lê o `market.dividends` de hoje e ignora `created_at`,
  então o "calculado na data" não é o que se sabia na data. A regra
  registrada manda o veredito **não testável**.
- Segunda leitura (Codex, sem a conclusão): a medição segue o registro e a
  saída do script concorda com ele. Ele aponta o mesmo vazamento e mais um
  risco do mesmo tipo (VPA e fita lidos do armazém atual).
- A medição tira da comparação o fundo cujo horizonte de 60 dias contém
  desdobramento ou grupamento (o provento futuro estaria na cota nova e o
  preço na velha), pela mesma faixa e limpeza de pico do motor. Foi 1 fundo.
- O limite de idade vale só para as seis métricas calculadas
  (`METRICAS_CALCULADAS`); preço e as demais observações seguem como antes.
- A regra continua desligada (`idade_maxima_observacao_dias=None`) e nada
  muda na tela, na vitrine nem nas safras.
- Remedir exigiria um motor que respeite `created_at` nos proventos. Isso é
  outra hipótese e outra variante, e só entra se o usuário pedir.

## H6b — a mesma regra de 45 dias, com proventos pela data de gravação (pré-registro de 08/12/2026)

**Isto é um pré-registro do laboratório de hipóteses. Foi escrito e commitado
antes de qualquer medição de erro. Nada aqui muda a tela, a vitrine nem as
safras.** O usuário pediu esta variante depois que a H6 saiu "não testável".
Ela conta como variante a mais da mesma ideia (H6 e H6b somam no N da barra
do acaso).

### O que muda em relação à H6

Só o motor. Na H6, `reconstruct_snapshots` lia o `market.dividends` de hoje:
um provento gravado em outubro entrava no `dy_12m` calculado "em 31/08". Na
H6b, quando o motor recebe `dividendos_gravados` (as linhas brutas, com
`created_at`), cada decisão usa **só as linhas com `created_at` até o corte
da decisão** (23:59:59 UTC do dia). Depois disso, a regra de evento é a de
sempre (`proventos_por_evento`, e `apenas_renda` no bundle), aplicada **sobre
as linhas conhecidas**: se a fonte reescreveu um provento com valor ou data
de pagamento novos, a chave do upsert muda e a linha velha é a que vale na
data. Sem o parâmetro, o motor é idêntico ao de hoje (o padrão de produção
não muda).

As regras A (produção, `None`) e B (45 dias) são as da H6, **as duas rodando
no motor novo**. Os 45 dias, as decisões (31/08 e 30/09), o universo, a
verdade, as medidas, o bootstrap (10 mil sorteios, semente 42, por
conglomerado de fundo) e o veredito são os da H6, sem troca. A única
diferença de universo: "paga todo mês" passa a contar os eventos **conhecidos
na decisão** (pelo menos 10 dos 12 meses anteriores), e a verdade continua
sendo o realizado visto hoje (o futuro, por definição, é lido depois).

### O que o dado deixa medir (limite antes da medição)

- `created_at` é a data em que **nossa carga** gravou a linha, não a data em
  que o mercado soube do provento. Um provento antigo carregado depois da
  decisão sai do cálculo mesmo que o mercado o conhecesse. O motor da H6b é,
  por isso, **conservador (sabe menos do que se sabia)**: ele mede "o que o
  nosso banco sabia na data", não "o que era público". Um PASSA aqui vale
  para o que o banco sabia; não prova ganho com o dado público completo.
- **Só os proventos são filtrados pela data de gravação.** O VPA
  (`_vpa_mensal` guarda a revisão mais nova, sem olhar `knowledge_at`) e os
  fatores da fita (`_fator_bruto_ticker` preenche o passado com `bfill`, e
  pode usar fita futura) continuam lidos como hoje. Eles mexem no preço e no
  `dy_12m` calculado que B passa a usar, e esse efeito pode não se cancelar
  entre A e B. A trava de vazamento abaixo só vale para os proventos. Por
  isso a conclusão, qualquer que seja o veredito, é sobre "uma reconstrução
  com **proventos** filtrados pela gravação", nunca sobre "o conhecimento
  integral do banco na decisão". (Achado do Codex no pré-registro, antes de
  qualquer medição; os dois gêmeos, VPA e fita, ficam reportados, sem mudar
  a produção.)
- Antes de 22/06/2026 (primeira carga) o banco não sabia de provento nenhum;
  decisões anteriores teriam `dy_12m` vazio. Só importa para decisões
  antigas, que a H6b **não** usa.
- A carga de setembro e outubro de 2026 pode ter regravado eventos de meses
  antigos. Se muitos fundos mensais perderem eventos por isso, o universo
  encolhe; o veredito de poucos fundos é "não testável" (regra abaixo), não
  uma nota de estatística.
- Antes da medição só foram olhadas **contagens de carga** (linhas por mês de
  `created_at`) para saber se o desenho era viável. Nenhum erro, correlação
  ou comparação entre A e B foi calculado.

### Veredito fixado antes

Igual ao da H6, com um ajuste: a trava de vazamento deixa de contar.

- **PASSA** (como correção do `dy_12m`, nunca como ganho de retorno):
  limite inferior de `EAM(A) − EAM(B)` acima de zero **e** limite inferior de
  `ρ(B) − ρ(A)` acima de −0,05. **Multiplicidade (fixada antes de medir, a
  pedido do Codex):** a H6 e a H6b são duas variantes da mesma ideia nos
  mesmos dados, então os intervalos da H6b são de **97,5%** (percentis 1,25 e
  98,75 do bootstrap, correção de Bonferroni para duas variantes), não de
  95%. Mesmo assim um PASSA é **exploratório**: o desenho não tem a barra do
  acaso do laboratório (`maximo_esperado_do_acaso` vale para retornos, não
  para erro de DY), e só vira proposta, nunca regra da tela.
- **NÃO PASSA**: estimativa pontual de `EAM(A) − EAM(B) <= 0`, ou limite
  superior do intervalo abaixo de zero.
- **NÃO TESTÁVEL COM ESTE DADO**: qualquer outro caso, incluindo menos de 30
  fundos mensais que diferem entre A e B, ou horizonte indisponível.
- **Trava de vazamento do motor novo:** no motor da H6b a parcela de
  dividendos gravados depois da decisão e usados no `dy_12m` tem de ser
  **zero**. Se a medição achar qualquer caso, a rodada é nula (defeito do
  motor) e é reportada assim, sem veredito.
- O estimando é local: esta fonte (`brapi_fii_v2`), estas duas decisões e o
  que o banco sabia. Se passar, a regra só é proposta; entrar na tela é
  decisão do usuário.

### Descritivas, sem veredito

- Quantos fundos mudam o `dy_12m` entre o motor de hoje e o da H6b na regra
  A (o tamanho do vazamento no número) e a variação mediana em pontos
  percentuais.
- Quantos fundos mensais perdem o `dy_12m` (ficam sem número) no motor novo.
- Sobreposição dos 12 primeiros do ranking de A e de B em 30/11/2026, no
  motor novo.

### Medição e dados

No motor de produção (`reconstruct_snapshots`) sobre o warehouse local, com
`dividendos_gravados` ligado, pelo mesmo script da H6 estendido
(`scripts/medir_h6_idade_observacao.py`, opção de motor). Medições reais ficam
em `local_staging/laboratorio/`, fora do git. Os testes do repositório são
sintéticos e incluem a equivalência: sem linha gravada depois de nenhum
corte, o motor novo devolve o mesmo que o de hoje.

### Resultado (08/12/2026): NÃO TESTÁVEL COM ESTE DADO (a estimativa favorece B, mas o intervalo cruza o zero)

Medido com `scripts/medir_h6_idade_observacao.py --gravacao`, sem mudar
nenhuma regra depois de ver o número. Os valores ficam no cofre (registro do
laboratório), não aqui.

- **O motor novo funcionou.** A trava de vazamento deu zero: a conferência
  independente (motor de produção sobre uma tabela em que as linhas gravadas
  depois do corte foram removidas) bateu em todas as comparações, nas duas regras:
  a A (sem limite) e a B (45 dias), cada uma com o próprio limite. A primeira
  versão da trava só conferia a A; o Codex apontou que isso não provava a B, e a
  trava foi estendida às duas antes de mesclar. O resultado não mudou. A parcela de
  fundos com dividendo gravado depois da decisão foi zero, contra 99,6% na H6.
- **O universo foi grande o bastante.** Passou do mínimo de 30 fundos, com
  folga. A recarga de setembro e outubro tirou poucos fundos mensais do
  cálculo da decisão de 31/08.
- **O veredito vem da regra escrita antes.** A estimativa pontual de
  `EAM(A) − EAM(B)` ficou acima de zero e a de `ρ(B) − ρ(A)` também, a favor
  da variante de 45 dias. Mas o intervalo de 97,5% de `EAM(A) − EAM(B)`
  inclui zero. Não é PASSA (limite inferior acima de zero) nem NÃO PASSA
  (estimativa ≤ 0 ou limite superior abaixo de zero). Cai em "qualquer outro
  caso". O rótulo "não testável" é o da regra; na prática quer dizer
  **inconclusivo**: o dado deixa medir, mas a diferença é pequena demais para
  separar do acaso.
- **O efeito encolheu.** O ganho aparente da H6 era bem maior e vinha com
  intervalo longe de zero. Com os proventos filtrados pela gravação, a maior
  parte dele some. É coerente com a leitura da H6: o vazamento dos proventos
  de hoje favorecia a regra de 45 dias.
- **Limites que continuam valendo.** A conclusão é sobre uma reconstrução com
  **proventos** filtrados pela data de gravação, não sobre tudo o que o banco
  sabia. VPA e fita de preços seguem lidos como hoje. `created_at` é a data da
  nossa carga, então o motor sabe menos do que o mercado sabia.
- **Nada muda na tela, na vitrine nem nas safras.** A regra segue desligada
  (`idade_maxima_observacao_dias=None`). Nenhuma variante nova foi tentada.

### Gêmeos do vazamento (H6b-2: corrigidos os dois caminhos)

A validação PIT (`run_pit_validation`) e as safras (`scripts/medir_safras_fii.py`)
liam o `market.dividends` de hoje em toda decisão. Desde a H6b-2 os dois passam
`dividendos_gravados=_load_dividendos_gravados(conn)` a `reconstruct_snapshots`:
é o mesmo motor da H6b, com a mesma função de leitura, e não duas cópias.
`tests/test_fii_pit_gravacao_nos_chamadores.py` barra, pela AST, qualquer
chamada de produção sem o quadro. O motor aceita `None` só para a medição que
quer reproduzir o número velho (`scripts/medir_h6_idade_observacao.py`).

Ficam como estão, com o motivo:

- **Retorno realizado** (`_monthly_returns`, rendimento mensal da carteira): o
  provento pago no mês é o que o cotista de fato recebeu, na data em que foi
  pago. Gravá-lo tarde no banco não muda o que a carteira rendeu. O vazamento é
  só na DECISÃO (o `dy_12m` que ranqueia), não no retorno medido depois dela.
- **`scripts/inventario_safras_fii.py`**: só conta linhas por `ex_date`, para o
  inventário de cobertura. Não entra em score nem em retorno.
- **VPA** (`_vpa_mensal` guarda a revisão mais nova, sem olhar `knowledge_at`) e
  **fita de preços** (`bfill` de `_fator_bruto_ticker`): continuam lendo o dado
  de hoje. É um limite declarado, de outro ciclo.
- **Consequência medida:** como o banco local só começou a gravar proventos
  recentemente, toda decisão anterior à primeira gravação fica sem renda
  conhecida. No armazém atual isso zera o universo elegível de TODAS as safras
  (31/03 de cada ano), e a validação PIT perde o `dy_12m` do histórico. O vazio
  não é achado: `aviso_gravacao_tardia` o transforma em bloqueio escrito
  (`status: blocked` nas safras; bloqueio na validação quando nenhuma decisão vê
  renda gravada; aviso nas métricas quando só as mais antigas não veem). Os
  números anteriores à correção eram otimistas, pois viam renda futura. Só
  voltam a ser medidos com histórico de proventos com data de divulgação.
- `created_at` é a data em que NÓS carregamos a linha, não a data em que o fundo
  anunciou. O corte é conservador para o histórico antigo (carga em lote):
  decisões antigas veem pouco provento. Por isso o número depois da correção
  mede o que o BANCO sabia, não o que o mercado sabia.

### H6b-3: o provento é conhecido na divulgação do informe mensal da CVM

A H6b-2 cortava por `created_at`, a data da nossa carga (a primeira é de
jun/2026), e zerava todas as safras de 31/03. A H6b-3 troca o corte pela data
em que o mercado pôde ler o provento.

**O que existe e o que não existe.** A data de **anúncio** de cada provento não
está no armazém: `market.dividends` não tem coluna de anúncio; `fii_documents`
não guarda o aviso de distribuição; e a `approvedOn` da brapi é igual à data-com
em 96% dos casos em que vem preenchida, e vem preenchida em ~20% dos eventos de
2023 em diante. Não serve. O que existe, verificado, é a data em que a CVM
publicou o **informe mensal** do fundo (`market.fii_metric_observations`,
`source = 'cvm_informe_mensal'`, `availability_quality = 'verified_publication'`,
`knowledge_at`). Nenhum informe saiu antes do evento (0 em 24.942), então a data
do informe é um limite **conservador**: atrasa o conhecimento, nunca o adianta.

**A regra** (`fii_pit.conhecimento_dos_proventos`, função única; é lida por
`_load_dividendos_gravados`, que alimenta `run_pit_validation` e
`scripts/medir_safras_fii.py`). O evento tem a data de `_dividendos_do_bundle`
(`event_date`, `ex_date`, `payment_date`). `conhecido_em` é, em ordem:

1. `informe_do_mes`: primeira publicação do informe do mês do evento;
2. `informe_posterior`: faltou o do mês, a menor publicação de um informe de mês
   posterior do mesmo fundo;
3. `sem_data_verificada`: sem informe que o cubra, `conhecido_em` fica nulo e o
   provento **nunca entra**. Não há data estimada (defasagem fixa ou
   percentil) no caminho verificado: dado ausente é ausente, não inferência
   disfarçada de observação.

Só vale informe com `availability_quality = 'verified_publication'`.
`first_observed_proxy` tem `knowledge_at` igual à hora da coleta, não à da
publicação, e traria de volta o corte pela data de carga com cara de divulgação.
O `conhecido_por` de cada linha diz qual regra a atendeu. Nunca vale data
anterior ao próprio evento. Se nenhuma renda tem data verificada,
`aviso_gravacao_tardia` bloqueia com texto explícito.

**Limites declarados.** (a) A data é por fundo e mês, não por evento: o provento
anunciado no começo do mês só é "conhecido" quando o informe sai (mediana 16 dias
após o fim do mês), então o `dy_12m` da decisão perde, em geral, o último mês de
renda, igual para todos os fundos. (b) Uma revisão do mesmo evento (valor ou data
de pagamento novos) herda a data do informe: as duas linhas entram juntas e a
regra de evento escolhe uma com o que o banco sabe hoje. (c) Provento sem informe
verificado que o cubra (fundo sem informe na CVM, ou evento recente demais) fica
de fora até o informe sair. (d) `created_at` deixa de ser usado no corte quando
`conhecido_em` existe; sem ela (quadro sem a coluna) o motor volta ao corte por
carga. (e) VPA e fita de preços seguem lidos como hoje.

## Provento da época sobre preço da época (dados da validação, 02/12/2026)

**Os números da validação de 14/09 foram medidos com o rendimento inflado.
Foram refeitos em 07/12/2026 (seção abaixo) e o resultado se inverteu.** A
fórmula não mudou (`6.10.0` fica); mudou o dado que a validação lê.

### O defeito

`market.historical_prices.close` da brapi legada é reajustado para trás a cada
desdobramento ou grupamento. O provento de `market.dividends` fica na cota da
época. O motor PIT (`data_pipeline/market/fii_pit.py`) dividia um pelo outro:
o rendimento saía multiplicado por k = preço da época / fechamento gravado.
No armazém local, 79 de 394 FIIs tinham k fora de 0,9–1,1, com k mediano 10
nesses meses. O volume da mesma fonte não é reajustado, então a liquidez
`fechamento × volume` saía cerca de 10 vezes menor nesses fundos.

Além disso, cerca de 13% das linhas de provento de FII eram cópias do mesmo
evento com outra data de pagamento, e o motor somava as duas.

### A correção

- O preço da época vem da fita da B3 (`market.fii_b3_security_history`).
  No mês com fita, k = fita / fechamento gravado (origem `fita`).
- Sem fita no mês, vale o k do mês de fita mais próximo: até 6 meses direto
  (`fita_vizinha`); mais longe, só se o VPA por cota não saltou mais de 1,5×
  entre os dois meses (`fita_distante_vpa`). Senão, o mês fica com escala
  `escala_incerta` e sem preço.
- Ticker sem nenhum mês de fita fica com k = 1 (`sem_fita`), como antes.
- Sem k confirmado pela fita, o mês com rendimento acima de 5% sai do retorno
  e é contado em `escala_proventos.meses_descartados_escala`.
- O DY 12m, o P/VP e a liquidez do snapshot usam o mesmo preço da época, e a
  origem do k vai em `metric_metadata.price_scale`.
- O provento repetido conta uma vez: `core.dividend_types.proventos_por_evento`
  no PIT e `renda_por_evento` na produção (`fii_ingest`), a mesma regra.
- Usar o k de um mês posterior não olha o futuro: o fechamento gravado já
  carrega o fator do evento futuro; o k só o desfaz.

### Efeito medido (armazém local, só FIIs, média simples dos fundos com 12 meses no ano)

| Ano | Motor antigo | Corrigido | Mediana corrigida | IFIX |
|---|---:|---:|---:|---:|
| 2017 | 34,7% | 15,5% | 15,8% | 19,4% |
| 2018 | 25,0% | 2,5% | 5,1% | 5,6% |
| 2019 | 61,5% | 32,5% | 33,7% | 36,0% |
| 2020 | 0,2% | −12,8% | −12,5% | −10,2% |
| 2021 | 13,5% | −7,2% | −5,7% | −2,3% |
| 2022 | 20,2% | 1,9% | 2,9% | 2,2% |
| 2023 | 31,9% | 11,3% | 15,1% | 15,5% |
| 2024 | 1,8% | −5,0% | −5,2% | −5,9% |
| 2025 | 24,4% | 20,2% | 20,2% | 21,1% |

O motor antigo ganhava do IFIX por 15 a 25 pontos ao ano na média simples; o
corrigido fica perto dele, com a mediana quase em cima. Origem do k por mês:
`fita` 22.630, `escala_incerta` 2.876, `fita_distante_vpa` 1.372, `sem_fita`
1.316, `fita_vizinha` 979; 205 meses saíram pelo teto de 5%.

### O que não foi corrigido

- Dentro de um mesmo mês, `historical_prices` pode misturar fontes (brapi
  legada reajustada e COTAHIST bruto), o que cria degraus no fechamento. O k
  por mês absorve a maior parte, mas não o degrau dentro do mês.
- Fundos em `escala_incerta` ficam sem preço nesses meses, e a amostra perde
  esses fundos-mês em vez de chutar a escala.

## Desdobramento e liquidez nas features da safra (contraprova da H5, 05/12/2026)

Dois defeitos do motor PIT, achados na contraprova da hipótese H5:

1. **DY inflado no ano do desdobramento.** O DY 12m somava proventos de antes
   do evento (na cota da época, ex.: R$ 0,80) com os de depois (R$ 0,08) e
   dividia pelo preço de depois. Medido no armazém, no corte de 6 meses após o
   evento: HGLG11 43,5% → 7,6%, CBOP11 43,1% → 7,8%, FLRP11 406% → 8,9%. A
   recorrência caía e o crescimento da renda saía negativo pelo mesmo motivo.
2. **Liquidez ~21× menor desde ~set/2026.** O PIT dividia toda barra da brapi
   por 21, como se fosse total do mês; desde ~set/2026 a brapi grava barra
   diária.

Correção (`data_pipeline/market/fii_pit.py`):

- Base de cotas S = fechamento bruto ÷ preço encadeado, no fim de cada mês.
  Cada provento até o corte vira `valor × S_corte / S_mês`, só quando a razão
  sai da faixa de 1,5× (oscilação menor não mexe no provento). DY, recorrência
  e crescimento usam o provento convertido.
- Queda de S por até 2 meses que volta ao nível de antes é erro de gravação do
  fechamento, não evento (varredura de 05/12: REIT11, ANCR11, DAMT11 ×0,5 e
  ×2; VVRI11 ×0,1 por 2 meses). A corrida que chega ao corte nunca é tratada
  como pico.
- No mês do evento, o fim de mês não diz se o provento foi pago na cota de
  antes ou na de depois (HGLG11 e CBOP11 pagaram na de antes; ALZR11 e CPSH11
  na de depois). Os proventos vizinhos (até 6 meses) decidem; sem vizinho,
  vale a cota de depois. Medido: o provento do mês do evento casa com os
  vizinhos em 64 de 71 eventos.
- Liquidez: com a fita diária da B3 (`b3_cotahist_daily`), a mesma função da
  liquidez publicada (`fii.liquidez_diaria_b3`: soma por mês, mês sem negócio
  conta zero, mediana dos 6 meses fechados ÷ 21), ancorada no último pregão
  da fita até o corte. Sem fita, a granularidade sai do espaçamento das
  barras: mediana ≥ 14 dias é barra mensal (÷ 21); senão, mediana dos últimos
  63 pregões depois da última barra mensal (barra com 25 dias ou mais até a
  anterior e até a seguinte), para a troca de mensal para diária não misturar
  total do mês com pregão. O método vai em `liquidity_method`.

Conferência: XPML11 em 30/11/2026 dá R$ 19,31 mi/dia no PIT e na produção, a
mesma conta. Fora do ano de evento o DY não muda (HGLG11, KNRI11, MXRF11 e
XPML11 em 2019 e 2026).

**Gêmeo na produção, corrigido em 06/12/2026:**
`fii_ingest._derive_income_observations` calculava a recorrência e o
crescimento publicados com o provento bruto. Fundo que desdobrou nos últimos 3
anos saía com recorrência baixa e crescimento negativo na tela. Agora a
produção converte cada provento para a cota do fim do mês corrente com as
mesmas funções do PIT: `fii_pit.bases_de_cotas_do_armazem` (base de cotas pela
mesma `_serie_mensal_do_ticker` das features, com fita e VPA) e
`fii_pit._proventos_na_base_do_corte` (faixa de 1,5×, pico falso e vizinhos no
mês do evento). Provento anunciado para depois do mês corrente e fundo sem
preço ficam como gravados. A equivalência PIT × produção está em
`tests/test_fii_renda_publicada_desdobramento.py`. Já `fii.liquidez_diaria`
(÷ 21) está certa: a produção busca a brapi com `interval="1mo"`. O `dy_12m`
publicado vem da brapi (`dividendYield12m`), não da soma dos proventos.

## Identificação

- metodologia e modelo integrado: `6.10.0`;
- elegibilidade: `6.10.0`;
- estratégia: `fii_integrated_robust_optimizer.v6.8`;
- fórmula: `br-fii-integrated-income-resilience-6.10.0`;
- protocolo de validação: `fii-pit-robust-optimizer-3.6.0` (os números da
  validação acima foram medidos sob a `3.4.0`; ver "Protocolo 3.6.0" abaixo).

## Protocolo 3.6.0 — aprovar exige ganhar do IFIX (19/11/2026)

Decisão do usuário de 19/11/2026. Até a `3.5.0`, `validate_methodology`
atestava só o protocolo -- integridade temporal, viabilidade, restrições,
cobertura e a existência do intervalo bootstrap. O run 153 (v6.8, 116
períodos) saiu `passed` com excesso médio de −0,189 p.p./mês, a curva
publicável em −0,277 p.p. com IC [−0,556; −0,020], e a vitrine publicou a
carteira-modelo com o selo de aprovada.

Desde a `3.6.0` o portão também bloqueia quando o excesso **médio** mensal
líquido sobre o IFIX não passa de zero (`PISO_EXCESSO_MEDIO = 0.0`,
estritamente maior: empatar não é ganhar). Sem média medida também bloqueia.
A média é a da manchete do walk-forward (`mean_excess`, publicável + caixa a
Selic), lida por `leitura_do_excesso` -- a mesma função do card e do motor.

O que **não** entrou no portão: a significância. O piso do limite inferior do
IC (`PISO_IC_EXCESSO`) segue aviso. Com ele como bloqueio, nenhum run da
história do app teria passado, inclusive o run 90 (+0,136, IC [−0,127;
+0,380]). A tela segue marcando "não significativo" quando o IC cruza o zero.

Consequência: com a estratégia atual, um walk-forward novo sai `blocked`, e a
tela de FIIs mostra Lista de Diligência em vez de Carteira-Modelo.
Certificados `3.5.0` ou anteriores gravados como `passed` não são
reavaliados; o card os identifica como anteriores ao portão quando a média é
negativa.

## Protocolo 3.5.0 — fundo que sai de campo rende zero (A-118)

Até a `3.4.0`, o walk-forward do otimizador robusto renormalizava os pesos
sobre os fundos com retorno no período. Um fundo da carteira que liquidou,
foi incorporado ou perdeu o dado tinha a fatia redistribuída entre os
sobreviventes, e o dinheiro dele rendia o que os outros renderam. A correção
do A-118 existia só no backtest simples (`point_in_time_backtest`), que não
roda em produção.

Na `3.5.0` a fatia ausente rende zero no período, pela mesma regra, e o
resultado grava `saida_de_campo` (peso ausente médio, máximo e períodos
afetados), que a tela já sabia exibir.

A validação de 14/09/2026 foi refeita em 07/12/2026 no warehouse local
(`scripts/run_fii_optimizer_pit_local.py`); ver "Validação refeita em
07/12/2026".

## Setor de inquilino só se cobra de quem tem inquilino (parser CVM 1.7.0)

A validação PIT de 30/09/2026 (run 105) foi recusada por um único motivo:
`optimizer_feasible_fraction` 0,861 (99 de 115), contra piso de 0,95. As 16
carteiras recusadas foram montadas pelo MILP e barradas no portão de
publicação por `exposicoes obrigatorias sem cobertura suficiente: sector`.

A exposição `sector` tem uma única fonte estruturada: a tabela de inquilinos
de **imóvel para renda acabado** do informe trimestral
(`inf_trimestral_fii_imovel_renda_acabado_inquilino`, coluna
`Setor_Atuacao`). Fundo de obra, de terreno, de estoque à venda ou de cotas
nunca aparece nela. Mesmo assim ele ficava na máscara de aplicáveis, porque
o informe mensal somava `Imoveis_Renda_Acabados`, `Imoveis_Renda_Construcao`,
`Imoveis_Venda_*` e `Terrenos` numa classe só (`real_estate`), e o híbrido
sem `pct_imoveis` no PIT era aplicável por cautela. Nas carteiras gravadas
no run 105, quem ficou sem setor foram fundos desse perfil: TGAR11 (todas as
recusas de 2021-08 a 2022-01), MFII11 (2018-04 a 2018-06) e, pelo mesmo
padrão, VGHF11 (2024-01). Essa leitura foi inferida das carteiras gravadas e
do cadastro atual. O `scripts/diagnosticar_cobertura_setor_fii.py` a
confirma ou refuta fundo a fundo no warehouse local.

A partir do parser `1.7.0`:

- o informe mensal grava `pct_imoveis_renda`, a fração da carteira em
  imóvel para renda acabado mais direitos reais (que entram por cautela,
  porque a CVM não diz se o direito é sobre imóvel locado). Se o layout do
  ano não traz a coluna `Imoveis_Renda_Acabados`, ou se ela veio em branco
  (parser `1.8.1`, revisão do Codex no PR #692), a métrica não é gravada:
  coluna ausente ou valor não informado não vira fração zero. No acervo
  2017-2026, 8% a 12% dos fundos-mês por ano traziam o campo em branco e
  saíam da máscara por um zero inventado. Direito real em branco conta zero,
  porque só pode elevar a fração e o setor por inquilino existe só para o
  imóvel para renda acabado, que veio informado;
- `core.fii_lookthrough.dimension_is_applicable` tira `sector` e `tenant` da
  máscara quando essa fração está observada abaixo de 20% e nenhum setor foi
  observado. Setor observado mantém o fundo na máscara. Região não muda,
  porque a tabela de imóveis lista obra, estoque e terreno.

Não mudaram `min_optimizer_feasible_fraction` (0,95) nem
`min_dimension_coverage` (0,80). A regra está numa função só, que a carteira
(`_dimension_observation_masks`), o diagnóstico de look-through e a revisão
de carteira chamam.

**Aprovada não quer dizer que bate o IFIX.** No run 105 o excesso sobre o
IFIX oficial era de −0,116 p.p./mês, com IC 95% de [−0,32; +0,10], que
contém o zero. A validação aprovada de 08/11/2026 (run local 148, parser
`1.8.1`, publicado no Supabase como id 108, `as_of` 31/10/2026, 112
períodos; o run 147, com o `1.8.0`, deu os mesmos números) mede pior:

- retorno médio mensal de 0,372%, contra 0,634% do IFIX oficial;
- excesso de −0,262 p.p./mês (−0,223 depois de custos), com IC 95% de
  bootstrap de [−0,536; −0,004]. **O intervalo inteiro está abaixo de zero:**
  a carteira perde do IFIX de forma estatisticamente distinguível;
- information ratio de −0,58 e drawdown máximo de −20,7%;
- cessão de proteção em 58,9% dos períodos.

A aprovação atestava integridade temporal, viabilidade (112/116 = 0,966) e
respeito às restrições. Ela não dizia que a carteira bate o IFIX; no histórico
medido, ela não bate. Sob o protocolo `3.6.0` este run sairia `blocked`.

**A tela diz isso desde 17/11/2026 (achado D12).** Antes, run aprovado com
excesso negativo saía "Aprovado · excesso não significativo", o mesmo rótulo
do run 90, que ganha do IFIX sem significância. O portão
(`validate_methodology`) não mudou naquela data (mudou em 19/11/2026, ver
"Protocolo 3.6.0"). Mudou a leitura, numa função só
(`core.fii_validation.veredito_do_excesso`), que a tela e o motor
(`core.validacao_motor._vantagem_fii`) usam:

- IC inteiro acima do piso → "significativo" (verde);
- IC inteiro abaixo de zero → "perde do IFIX, significativo" (vermelho, mesmo
  com o selo "Aprovado");
- média negativa e IC cruzando o zero → "excesso negativo, não significativo"
  (âmbar);
- média positiva e IC cruzando o zero → "excesso não significativo" (âmbar).

O limiar da perda é o zero, não o piso: o piso mede vantagem mínima; a perda
é qualquer intervalo que não alcança o empate.

## Segmento cadastral do mensal é reserva do setor por inquilino (parser CVM 1.8.0)

A validação PIT de 08/11/2026 (run 146, parser 1.7.0) ficou em 110 de 116
carteiras viáveis (0,948, piso 0,95). As recusas de 2017-08-31 e 2017-09-30
eram RCRB11 sem setor. O fundo **tinha** inquilino declarado; o que faltava
era o `knowledge_at`: o ZIP anual da CVM guarda só a última versão de cada
informe trimestral, e RCRB11 reapresentou os de 2016-12, 2017-03 e 2017-06
em outubro de 2017. A `Data_Entrega` que vira `knowledge_at` é a da
reapresentação (v4, v7); a v1, entregue no prazo, não existe mais nos dados
abertos. Baixar o piso ou "corrigir" o `knowledge_at` para trás seria
inventar dado.

O informe **mensal** (`inf_mensal_fii_geral`, colunas `Segmento_Atuacao` e
`Mandato`) chega no prazo todo mês e, para RCRB11, dizia "Lajes
Corporativas" desde 2017. A partir do parser `1.8.0`:

- o mensal grava a exposição `segment`, peso 1,0, com o `knowledge_at` da
  entrega do mensal e `metadata_json.scope = cvm_cadastral_segment`.
  "Híbrido", "Multicategoria", "Outros", vazio e "Títulos e Val. Mob." não
  geram exposição:
  não dizem em que o fundo investe (em 2017 eram 237 dos 369 cadastros);
- `core.fii_lookthrough.apply_exposures` é o ponto único que leva as
  exposições para a linha da metodologia, no PIT e no estado corrente.
  `segment` só preenche `sector` quando **nenhum** setor por inquilino é
  conhecido até a decisão (nem pelo trimestral, nem pelo cadastro da brapi
  no estado corrente). Quando os dois existem, vale o inquilino, mesmo que o
  cadastral seja mais recente, e a linha guarda `sector_source =
  cvm_cadastral_segment` quando a reserva foi usada;
- `segment` nunca entra como `sector`: o PIT fica com a referência mais nova
  por tipo de exposição, e o mensal é sempre mais novo que o trimestral.
  Gravar o cadastral como `sector` trocaria o mix de inquilinos de todo
  fundo de tijolo por um rótulo único.

A tabela `market.fii_exposures` precisa da migration
`086_fii_exposures_segment.sql` (o CHECK de `exposure_type` não aceitava
`segment`). Fundo "Híbrido" sem inquilino, como MFII11 em 2018 (fundo de
desenvolvimento, tabela de inquilinos vazia em todo o período), não se
resolve por aí; é a regra de aplicabilidade do 1.7.0 que o tira da máscara,
se `pct_imoveis_renda` estiver abaixo de 20%.
