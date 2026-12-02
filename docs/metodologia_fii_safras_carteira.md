# Carteira de FIIs em safras anuais (estrutura da Empresas B3)

Versão `fii-safras-1.2.0` — `core/fii_safras_carteira.py`, medida por
`scripts/medir_safras_fii.py` no armazém local. Ainda não alimenta nenhuma
tela: é a medição que decide se a estrutura merece substituir o otimizador
mensal da Seleção de FIIs.

## Regra

1. **Decisão em 31/03/N, vigência de abril/N a março/N+1.** O snapshot PIT
   de 31/03 (`reconstruct_snapshots(..., decision_dates=...)`) dá o
   `type_score` de cada fundo com o que era público na data.
2. **Universo:** elegibilidade integrada ESTRITA da data
   (`apply_integrated_eligibility`), sem concessão de proteção. Só entra o
   snapshot de 31/03/N (`ultimo_snapshot_na_data(..., idade_max_dias=0)`):
   o fundo que saiu da bolsa não gera snapshot novo e não herda o do ano
   anterior.
3. **Segmento = tipo** (`tijolo`, `papel`, `fof`, `hibrido`) no default; com
   `segmento="cadastral"`, o tipo partido pelo segmento do cadastro CVM (ver
   "Adaptações ao contexto FII").
4. **Líderes por tipo** — o laço de `_processar_segmento` da B3, pelas mesmas
   funções (`core/pesos_por_score.py`): decaimento de 7% a.a. por ano
   consecutivo de liderança (teto 30%), n pela heurística dos três primeiros,
   no mínimo os 4 nomes que o cap 0,25 exige, pesos ∝ score^0,9 com cap suave.
5. **Portão por tipo (modo Econômico, `aprova_economico`)**, só com dados até
   março/N: DCA mensal sobre retorno total com os líderes dos anos anteriores
   precisa superar o DCA na Selic em 15%; Rank-IC médio não pode ser < −0,05;
   teste de seleção (estratégia − Pesos Iguais, janela de 2 anos) não pode
   ser CONTRA; liderança no máximo 5 anos atrás. Sem Selic observável em
   algum mês do DCA, o tipo reprova ("Selic ausente no período do portão"):
   não há taxa suposta. A referência da margem é o parâmetro `portao`
   (`aprova_fii`), ver "Adaptações ao contexto FII".
6. **Seleção por tipo aprovado:** líder + maior participação no DCA
   (`selecao_do_segmento`), com a regra de recência; ou os N primeiros do
   score, com `nomes_por_tipo` (`selecao_fii`).
7. **Montagem:** orçamento igual por tipo aprovado, cap 0,25
   (`montar_carteira`). Menos de 4 nomes → inviável.
8. **Regra D1 (`itens_da_cadeia`):** depois da primeira safra que respondeu,
   safra sem carteira salvável fica em CAIXA à Selic de 31/03/N.
9. **Custos:** giro × (0,15% + 0,10%), giro cheio na entrada; IR de 20% sobre
   ganho de capital realizado (`RastreadorIR`), provento isento. O provento
   que entra no custo é o reinvestido mês a mês
   (`core.backtest_liquido.renda_reinvestida`), a mesma conta do backtest
   robusto: o composto do total menos o do preço isentaria a alta do próprio
   provento reinvestido.
10. **Retorno da safra:** composto mês a mês; mês ausente rende 0 (A-118);
    winsorização P1–P99 pelo universo elegível (mínimo 30 fundos). O
    provento que vai ao IR acompanha o corte (`renda_winsorizada`): o corte
    para baixo sai primeiro do ganho de preço positivo e depois do provento,
    para o razão não ganhar uma perda de capital que não existiu.
11. **Referências:** IFIX oficial (bruto), Pesos Iguais do universo elegível
    winsorizado, Selic. O IFIX precisa existir em cada mês observado da
    carteira; faltando um, o excesso sobre o IFIX da safra fica indisponível
    e não entra na média. Safra incompleta é contabilizada e não entra na
    média.

## Adaptações ao contexto FII (v1.1.0 e v1.2.0)

O porte copia o algoritmo de decisão da B3, não os números dela. Cada
adaptação é um parâmetro; o default é a regra da B3, para a medição comparar
as duas no mesmo armazém (`scripts/medir_safras_fii.py`, que mede a grade
inteira das opções).

| Parâmetro | Valores | O que muda |
|---|---|---|
| `portao` | `selic` (default) | margem `thr_selic` sobre o DCA na Selic bruta — a B3 |
| | `selic_liquida` | margem `thr_selic` sobre o DCA na Selic depois de `ir_renda_fixa` (15%) sobre o ganho |
| | `ifix` | margem `thr_ifix` (default 0) sobre o DCA no IFIX oficial, nos mesmos meses |
| `nomes_por_tipo` | `None` (default) | líder + maior participação, até 2 nomes por tipo — a B3 |
| | N ≥ 1 | os N primeiros do score ajustado do tipo; cap do tipo `max(cap, 1/N)` |
| `segmento` | `tipo` (default) | um grupo por tipo, como na v1.1.0 |
| | `cadastral` | grupo `tipo/segmento` pelo `Segmento_Atuacao` do informe mensal da CVM; sem segmento, o grupo do tipo |
| `decaimento` | `True` (default) | desconto de 7% a.a. por ano consecutivo de liderança, teto 30% — a B3 |
| | `False` | score bruto: o líder de score estável fica no grupo |

Por que cada uma:

- **Selic líquida.** O provento do FII é isento para a pessoa física e é
  quase todo o retorno do fundo; a Selic paga IR. Comparar com a Selic bruta
  pune o FII por um imposto que ele não paga. A alíquota de 15% é a menor da
  tabela regressiva: dá a Selic líquida mais alta, o portão mais exigente
  dessa variante. O DCA da estratégia continua bruto dos 20% sobre ganho de
  capital (o portão só tem o retorno total), o que favorece o FII aqui.
- **IFIX.** É o que o investidor compraria no lugar da carteira, e é o
  benchmark do resultado. O IFIX precisa existir em cada mês do DCA; faltando
  um, o tipo reprova ("IFIX ausente no período do portão"). Só o IFIX
  oficial da B3 decide: quando o armazém não o tem e o benchmark cai no
  XFIX11 ou na mediana do universo, o tipo reprova com "IFIX oficial ausente
  (fonte: ...)". O substituto continua como referência do resultado, com o
  nome no campo `benchmark`, mas não escolhe carteira.
- **N por tipo.** A regra de 2 nomes é da B3, onde o segmento CVM tem 2 ou
  3 empresas. Tipo de FII tem dezenas de elegíveis; com 2 nomes por tipo e
  cap 0,25, um único tipo aprovado não fecha a carteira e a safra vai para
  caixa. Com N ≥ 4, um tipo basta. O cap da carteira (0,25) continua valendo
  na montagem, sobre todos os tipos juntos.
- **Segmento cadastral.** Logística, lajes e shoppings reagem a ciclos
  diferentes, e o tipo `tijolo` os junta num grupo só. O segmento vem da
  exposição `segment` de `market.fii_exposures`, gravada do
  `Segmento_Atuacao` do informe mensal com o `knowledge_at` do próprio
  informe: a carteira de 31/03/N usa o segmento que era público na data. O
  grupo é `tipo/segmento` (ex.: `tijolo/logistica`), porque o `type_score` é
  medido contra os pares do tipo e só compara dentro dele. O rótulo é
  normalizado sem acento e sem caixa: a CVM escreve o mesmo segmento de mais
  de um jeito.
  - A ingestão descarta o segmento que não informa nada: "Híbrido",
    "Outros", "Multicategoria" e "Títulos e Val. Mob.". Esse último é o de
    quase todo FII de papel. Por isso **recebíveis não vira segmento**: o
    papel continua num grupo só. O fundo sem segmento fica no grupo do tipo.
  - `cobertura_segmento` de cada safra (e `elegiveis_com_segmento_cadastral`
    em `universo`, no script) diz quantos elegíveis tinham segmento. Com
    cobertura baixa, a variante mede pouco além do default.
  - A liderança é contada por grupo: o fundo que muda de segmento recomeça a
    contagem do decaimento no grupo novo.

- **Decaimento ligado ou desligado.** Na B3 o desconto força a rotação das
  empresas que lideram há anos. No FII a rotação custa giro e IR de 20% sobre
  o ganho de capital, e o provento, que é quase todo o retorno, não pede
  troca de fundo. `--decaimento on,off` no script mede as duas: se a
  rotação forçada paga o giro e o IR que gera. O desconto vale também para
  os líderes dos anos anteriores que o DCA do portão usa, então desligá-lo
  muda o portão junto com a seleção.

Nenhum valor novo foi escolhido sem medir: o default fica na regra da B3 até
a medição no armazém mostrar qual variante sustenta excesso sobre o IFIX.

## Hipótese 2 com o universo leve (fii-safras-1.3.0, regra registrada antes de medir, 29/11/2026)

### Por que a regra mudou

Contagem no armazém local em 29/11/2026, depois do parser 1.8.3 e do
reprocessamento: com a elegibilidade integrada estrita, as safras de 2017 a
2019 têm **0** fundos elegíveis, 2020 e 2021 têm **1**, e de 2022 a 2024 o
universo é quase só papel (15 a 25 fundos). O corte que mais exclui é a
liquidez mínima de R$ 1 milhão por dia, fixa em reais da época. O dado de
liquidez existe; a régua é que não deixa universo para medir o líder por
tipo. Nenhum retorno foi olhado nessa contagem.

Decisão do usuário (29/11/2026): medir a hipótese 2 num **universo leve**,
igual para todas as hipóteses anuais de FII. A regra estrita fica como
variante informativa.

### Regra (registrada antes de medir)

1. **Universo leve em 31/03/N** (`universo_leve` em
   `scripts/medir_safras_fii.py`): snapshot PIT de 31/03/N com
   `liquidez_diaria` ≥ R$ 300 mil, `history_months` ≥ 24, `dy_12m` > 0 e
   `pvp` > 0. Sem os portões de proteção da elegibilidade integrada
   (concentração de locatário, vencimentos, drawdown, renda recorrente
   mínima). O universo leve é também o dos Pesos Iguais e o da
   winsorização.
2. **Grupo com pelo menos 5 fundos** (`min_fundos_grupo=5`): o tipo com menos
   de 5 fundos no universo da safra não concorre ("grupo com menos de 5
   fundos"). Líder de 1 a 4 fundos não é liderança. Na contagem, fundo de
   fundos e híbrido quase nunca chegam a 5.
3. **Variante principal, fixada antes de medir:** `portao=ifix` com
   `thr_ifix=0`, `nomes_por_tipo=4`, `segmento=tipo`, `decaimento` ligado.
   - Portão no IFIX: é o que o investidor compraria no lugar, é a régua da
     R1, e a Selic bruta pune o FII por um imposto que ele não paga (ver
     "Adaptações").
   - 4 nomes por tipo: com cap 0,25, um tipo aprovado já fecha a carteira.
     Com os 2 nomes da B3, uma safra com um só tipo aprovado vai para caixa.
   - Decaimento ligado: é a regra da B3, sem motivo medido para mudar.
   O resto da regra (decisão, custos, IR, D1, winsorização, IFIX oficial) é o
   da v1.2.0, acima.
4. **Safras contadas: 2019 a 2025.** 2019 é a primeira com ao menos 5 fundos
   de papel e 5 de tijolo no universo leve (escolha feita pela contagem, sem
   retorno). 2017 e 2018 rodam só como histórico do portão. Safra incompleta
   não conta: a de 2026 está em curso; a de 2025 conta só se sair completa.
5. **A hipótese 2 passa só se a variante principal passar nas três**, com
   as regras da §29 do guia da B3 adaptadas ao FII:
   - **R1 — retorno:** excesso líquido médio sobre o IFIX acima de zero, com
     IC 95% acima de zero, e média sem a melhor safra acima de zero;
   - **R2 — renda crescendo:** trajetória de quem gasta o provento, R$ 100
     mil em abril/2019, capital que cresce só pelo preço: a tendência da
     renda (reta do log) é maior ou igual à dos Pesos Iguais do universo
     leve, E os anos de queda da renda são menos ou iguais aos dos Pesos
     Iguais;
   - **R3 — capital:** capital final, só pelo preço, maior ou igual ao dos
     Pesos Iguais e maior ou igual aos R$ 100 mil do começo.
6. **Só informativos, não decidem:** a grade de variantes (`--portao`,
   `--nomes-por-tipo`, `--decaimento`, `--segmento`), a regra estrita, o
   excesso sobre os Pesos Iguais e sobre a Selic, e o capital contra o IPCA.
7. Passar nas três não muda a tela. A tela só muda depois da decisão do
   usuário, com as três abas de Configurações no mesmo PR.

### Limites declarados antes

- Sete safras. O IC 95% vai sair largo, e um resultado positivo com IC que
  cruza o zero é "não distingue do IFIX", não "funciona".
- A grade de sensibilidade tem dezenas de variantes. Alguma vai passar por
  sorte, e por isso ela não decide.
- R$ 300 mil é nominal: em 2019 pesa mais que em 2025.
- Sem os portões de proteção, entram fundos com locatário concentrado e
  vencimentos curtos. Esse é o risco que a regra estrita barrava.
- O portão IFIX e a R1 usam o mesmo índice (ver "Limites conhecidos").
- A Selic mensal do armazém termina em jan/2026. Não foi buscada fora.

### Notas de implementação (escritas antes de rodar a medição)

- A safra de 2019 já começa com o custo e o IR da cadeia que vem de 2017:
  2017 e 2018 rodam como histórico do portão (`primeira_safra_contada=2019`)
  e deixam carteira, giro e lucro tributável para 2019. Medir de 2019 do
  zero daria custo de entrada cheio sem a carteira anterior que o portão já
  escolheu.
- Trajetória de quem gasta a renda (`core.backtest_liquido.renda_gasta`,
  `trajetoria_da_carteira`): fundo sem retorno na vigência rende 0 (A-118) e
  mantém o peso; fundo com retorno sem preço separável sai e os pesos
  renormalizam (a cobertura fica gravada). O corte da winsorização sai da
  valorização, nunca do provento. O fator de custo da estratégia é
  `(1 + líquido) / (1 + bruto)`, giro e IR juntos; os Pesos Iguais não pagam
  custo, como na §29 da B3. Safra em caixa usa `linha_de_caixa` da B3.
- O capital contra o IPCA (informativo, regra 6) **não é calculado** nesta
  versão; fica registrado como não medido, não como "passou".
- `scripts/medir_safras_fii.py --hipotese2` mede a variante principal
  primeiro e grava `hipotese2.decisao`; a grade pedida roda nos dois
  universos com o mesmo mínimo de 5 fundos e a mesma contagem a partir de
  2019, e sai marcada como informativa.
- Correção achada na primeira rodada, antes de ler qualquer resultado: ano
  sem nenhum fundo antes do primeiro universo não é safra. O histórico do
  portão começa no primeiro ano com universo. Antes, o ano vazio de 2001
  (a série de retornos começa em 2000) levava o DCA do portão para antes do
  IFIX (julho/2016 no armazém), e todo grupo reprovava com "IFIX ausente no
  período do portão": zero safras contadas nos dois universos. As medições
  anteriores com o portão IFIX na regra estrita tinham o mesmo defeito; as
  do portão Selic, não. Limite que fica: um universo que comece antes do
  IFIX existir ainda reprova o portão IFIX em todas as safras.

## Hipótese 3: o universo leve inteiro, sem portão (regra registrada antes de medir, 30/11/2026)

### Pergunta

A hipótese 2 não passou (−0,1 pp/ano sobre o IFIX, IC [−6,1; +6,3]), e o
portão do IFIX deixou 2020–2022 em caixa. Sortear 4 fundos do universo leve
rendeu, na mediana, +2,6 pp brutos sobre o IFIX. A pergunta agora é de
**universo**, não de seleção: comprar todo o universo leve em pesos iguais,
sem portão e sem escolher nomes, bate o IFIX depois de custo e IR?

### Contaminação declarada

Este teste **não é cego**. A medição da hipótese 2 já mostrou, de forma
indireta, o retorno bruto dos Pesos Iguais por safra (o excesso da H2 sobre
eles foi −2,7 pp) e a mediana do sorteio (+2,6 pp). O que é novo aqui é o
número líquido de giro e IR, o intervalo de confiança e o quadro de limites.
Por isso a regra abaixo é fixa e não admite variante.

### Regra (registrada antes de medir)

1. **Universo:** o universo leve da hipótese 2 em 31/03/N (`universo_leve`),
   todos os tipos, sem mínimo de fundos por grupo.
2. **Carteira:** pesos iguais em todos os fundos do universo leve da safra,
   rebalanceada uma vez por ano (abril a março). Sem portão, sem caixa, sem
   ranking. Fundo do universo sem retorno na vigência rende 0 e mantém o
   peso (A-118): saber de antemão quem terá dado seria olhar o futuro.
3. **Motor de produção:** `core.fii_safras_carteira.medir_safras` com os
   parâmetros da H2, trocando só três peças: o portão sempre aprova, o
   mínimo por grupo é zero e a montagem devolve pesos iguais no universo
   leve da safra. Custo de giro, IR de 20% sobre o ganho, winsorização,
   cadeia e IFIX oficial são os do motor. A cadeia começa em 2017 (custo
   cheio de entrada) e as safras contadas são **2019 a 2025**, como na H2.
4. **Passa só se as quatro valerem**, no excesso líquido sobre o IFIX por
   safra:
   - média acima de zero, com IC 95% acima de zero;
   - média sem a melhor safra acima de zero;
   - média acima da barra do acaso com **N = 34** (as 33 variantes da H2 no
     mesmo dado e esta).
5. **Não decidem, só informam:** a barra com N = 1, o excesso sobre a Selic,
   a renda de quem gasta o provento e o percentil no sorteio de k fundos.
   O sorteio **não é critério**: a média dos sorteios de um universo é a
   própria carteira de pesos iguais dele, e comparar uma com a outra é
   circular.
6. **Previsão escrita antes:** com o desvio da H2 (9,1 pp por safra), sete
   safras só separam de zero um efeito acima de ~12 pp/ano. Um efeito de
   2–3 pp, o tamanho que a H2 sugere, sai como **NÃO TESTÁVEL COM ESTE
   DADO**, e é isso que se espera.
7. Passar não muda a tela. A tela só muda depois da decisão do usuário, com
   as três abas de Configurações no mesmo PR.

### Resultado (medido em 30/11/2026, depois do commit da regra)

Armazém local, o mesmo dado coletado para a H2. **Não passa**, e o veredito
do laboratório é **não testável com este dado**, como a previsão dizia.

- Excesso líquido sobre o IFIX: **+2,5 pp/ano**, IC 95% [−3,6; +8,7] (teste
  t, 7 safras). O resumo do motor dá [−2,0; +7,1]; os dois cruzam o zero.
- Sem a melhor safra (2020, +13,6): **+0,7**.
- Barra do acaso com N = 34: **5,3 pp**. A média fica abaixo dela.
- Desvio 6,7 pp por safra: o menor efeito visível com 7 safras é 8,4 pp; um
  efeito de 2,5 pp exigiria umas 57 safras.
- Por safra (2019–2025): −8,0; +13,6; +6,6; +1,8; −0,3; +0,3; +3,7. Universo
  de 23 a 114 fundos. Giro de 26% a 43% ao ano; custo de 0,06 a 0,11 pp; IR
  só em 2019 (0,3 pp).
- Informativos: +0,7 pp sobre a Selic; quem gasta o provento termina com
  R$ 64,7 mil de cada R$ 100 mil (o preço dos FIIs caiu no período).

Leitura: o universo leve não perde do IFIX e talvez ganhe uns 2 pp por ano,
mas quase todo o ganho vem da recuperação de 2020. Sete safras não separam
isso de sorte.

## Hipótese 4: a carteira "Diversificada por liquidez" da tela (regra registrada antes de medir, 01/12/2026)

### Pergunta

A Carteira-modelo ganhou o modo "Diversificada por liquidez" (PR #823,
`core/fii_metodo_liquidez.py` no commit `6a8738f0`): os 20 fundos de maior
liquidez média de 12 meses na fita da B3, com ao menos R$ 1 mi por pregão e
24 meses de histórico, pesos iguais e tetos de concentração. A regra não
olha preço, DY nem P/VP. A pergunta: no passado, essa carteira, montada só
com o que se sabia em 31/03 de cada ano, bateu o IFIX depois de custo e IR?

### O que a contagem já mostrou (feita antes de olhar retorno)

A contagem usou só o snapshot de 31/03/N e a fita da B3 até essa data.

| Safra | Fundos no snapshot | Com R$ 1 mi e 24 meses | Status da regra |
|---|---|---|---|
| 2016 | 67 | 3 | inviável |
| 2017 | 71 | 3 | inviável |
| 2018 | 81 | 6 | inviável |
| 2019 | 97 | 8 | inviável |
| 2020 | 136 | 18 | incompleta (18 fundos, 5,6% cada) |
| 2021–2025 | 183–333 | 31–61 | completa (20 fundos) |

- **2016 a 2019 não têm carteira.** O teto de 10% por fundo exige 10 fundos,
  e o mínimo de R$ 1 mi é nominal: em 2017 ele equivalia a bem mais do que
  hoje. Isso é a regra da tela, não um defeito da medição.
- **No passado só dois tetos ficam ligados:** administrador e tipo. Segmento,
  inquilino e devedor ficam "sem dados" (cobertura abaixo de 80% entre os
  elegíveis em todas as safras; inquilino e devedor têm cobertura zero no
  snapshot). Nenhum fundo foi pulado por teto em safra alguma *(frase errada: ver a errata no Resultado)*. Na prática, a
  hipótese mede **o ranking por liquidez com pesos iguais**, e não os tetos
  de segmento, inquilino e devedor que a tela aplica hoje.
- De 2020 a 2025, entre 10 e 13 fundos por safra têm R$ 1 mi na fita, mas
  não têm linha no snapshot daquela data, e ficam fora. A tela tem o mesmo limite: ela só vê
  os fundos da vitrine.
- Todos os escolhidos têm série de retorno no armazém.

### Contaminação declarada

Este teste **não é cego**. A hipótese 3 já mostrou o universo leve inteiro
em pesos iguais, safra a safra, e **116 dos 118** fundos escolhidos de 2020
a 2025 estavam nele (universo de 38 a 114 fundos nessas safras).
Também já se sabe que 2020 foi a melhor safra da H3 (+13,6 pp). O que é novo
é a seleção por liquidez, com R$ 1 mi e 24 meses, e o seu número líquido.
Por isso a regra abaixo é a da tela, sem variante. Não se mede o mínimo de
R$ 300 mil, nem outra quantidade de fundos, nem outro teto.

### Regra (registrada antes de medir)

1. **Carteira:** `core.fii_metodo_liquidez.montar_carteira` com
   `RegraDiversificada()` padrão, sobre as linhas do snapshot PIT de 31/03/N
   com `liquidez_media_12m` = média de 12 meses da fita da B3 até essa data
   (`liquidez_diaria_b3(..., n_months=12, min_observed_months=12,
   estatistica="media")`, a mesma função da tela). Pesos da regra: 5% em
   carteira completa e 1/k em carteira incompleta. Safra "inviável" não tem
   carteira e não entra na conta.
2. **Rebalanceamento** anual (abril a março), como as hipóteses 2 e 3. Fundo
   sem retorno na vigência rende 0 e mantém o peso (A-118).
3. **Motor de produção:** `core.fii_safras_carteira.medir_safras` com os
   parâmetros da H2, trocando só três peças: o portão sempre aprova, o
   mínimo por grupo é zero e a montagem devolve os pesos da regra acima. O
   universo passado ao motor é o snapshot inteiro da safra. Custo de giro,
   IR de 20% sobre o ganho, winsorização e IFIX oficial são os do motor.
4. **Safras contadas: 2020 a 2025** (seis). A cadeia começa em 2020, a
   primeira safra com carteira, e o custo cheio de entrada cai em 2020.
   2026 está em vigência e não conta.
5. **Passa só se as quatro valerem**, no excesso líquido sobre o IFIX por
   safra:
   - média acima de zero, com IC 95% acima de zero;
   - média sem a melhor safra acima de zero;
   - média acima da barra do acaso com **N = 35** (as 34 da H3 e esta).
6. **Não decidem, só informam:** a barra com N = 1, o excesso sobre a Selic,
   a renda de quem gasta o provento e a diferença, safra a safra, para o
   universo leve inteiro da H3 nas mesmas safras (2020–2025).
7. **Previsão escrita antes:** com o desvio da H3 (6,7 pp por safra), seis
   safras só separam de zero um efeito acima de ~9,6 pp/ano, e a barra do
   acaso com N = 35 fica em ~5,8 pp. Um efeito de 2–3 pp exigiria de 42 a 91
   safras. O esperado é **NÃO TESTÁVEL COM ESTE DADO**.
8. Passar não muda a tela. Não passar também não tira o modo da tela: ele
   nunca prometeu ganhar do IFIX, só diversificar. A decisão é do usuário.

### Emenda antes de medir (01/12/2026): dados corrigidos

Nenhum retorno da H4 foi olhado antes desta emenda. Ao preparar a medição,
apareceram dois defeitos nos dados que a H2 e a H3 usaram. A regra acima
fica igual; muda só o dado que entra nela.

**1. Retorno inflado no motor.** `data_pipeline/market/fii_pit.py::_monthly_returns`
divide o provento por cota da época por um preço de `market.historical_prices`
que foi retroajustado por desdobramento. Quando o fundo desdobrou depois, o
rendimento do mês sai multiplicado pela razão do desdobramento (k = fita
bruta / preço do motor). 79 de 394 FIIs têm algum mês assim, inclusive fundos
líquidos. No universo leve da H2, a média igual-ponderada de 12 meses da
vigência 2020 dá 26,1% no motor, 11,5% corrigida e 14,1% no IFIX. O gêmeo está
em `_monthly_market_features` (DY das features do PIT). **A H2 e a H3 foram
medidas com esse retorno e ficam reabertas**; não são refeitas aqui. A
correção do motor de produção é decisão do usuário e fica fora deste teste.

**2. Fundos encerrados fora da foto.** De 2020 a 2025, fundos com R$ 1 mi
na fita não tinham linha no snapshot PIT (ex.: BCFF11, RBRF11, BBPO11,
MALL11, IRDM11). A contagem acima os deixava de fora, o que é viés de
sobrevivência.

**Retorno usado na H4 (substitui o de `dados_h2.pkl`):**

- Fundo coberto pelo motor, mês normal: total = variação de preço do motor +
  provento do mês / preço bruto do mês anterior. O preço bruto vem da fita da
  B3; sem fita no mês, preço do motor × k do mês de fita mais próximo (até 6
  meses); mais longe, só se o VPA da CVM entre os dois meses não variou mais
  de 50% (senão o mês sai). Mês de desdobramento: fica o total do motor.
- Fundo sem nenhuma fita (FIAGRO): k = 1, e o mês com rendimento > 5% sai.
  Sem preço anterior: fica o total do motor se o rendimento implícito for ≤ 5%.
- Fundo encerrado, ou meses antes de o ticker entrar no motor: retorno só da
  fita da B3, com desdobramento confirmado pela razão de cotas da CVM; o
  provento vem de `market.dividends` a partir do 1º mês com provento real e,
  antes disso, da estimativa da CVM (DY do mês × VPA, defasagem de 1 mês, mais
  amortização só quando o VPA do mês seguinte cai ao menos metade do anunciado).
- Máscaras do motor: mês ≤ −95% ou > 150% sai.
- Conferência no universo leve da H2 (média de 12 meses, corrigida × IFIX):
  2017 13,1 × 16,0; 2018 10,4 × 5,3; 2019 −7,2 × 0,4; 2020 11,5 × 14,1;
  2021 −2,3 × −2,3; 2022 −1,7 × −0,7; 2023 20,2 × 23,4; 2024 −3,0 × −2,8;
  2025 19,8 × 16,8.

**Estimativa da CVM, validada em fundos vivos** (mesmo preço, provento real ×
estimado, 12 meses): correlação 0,965; viés médio −1,6 pp/ano (mediana −0,03);
p90 da diferença absoluta 3,8 pp. Ela subestima um pouco. **Sensibilidade
registrada:** a medição roda também somando 1,6 pp/ano (÷ 12 por mês) aos
meses com provento estimado pela CVM. Ela só informa; não decide.

**Linhas PIT dos encerrados** (fundo fora do snapshot, liquidez de 12 meses
≥ R$ 1 mi e pregão na fita até 45 dias antes de 31/03/N): histórico = meses
desde o 1º pregão na fita; tipo pelas classes de ativo do informe mensal da
CVM com referência até 2 meses antes da data (mesma função da foto,
`_type_from_asset_classes`); administrador pelo CNPJ do administrador no
mesmo informe. HSRE11 e MCHF11 não têm CNPJ na CVM e ficam com tipo e
administrador vazios (nenhum dos dois entra na carteira).

**Contagem refeita (sem retorno):**

| Safra | Antes | Depois | Entram | Saem |
|---|---|---|---|---|
| 2020 | incompleta (18) | completa (20) | BBPO11, BCFF11, MALL11, RBRF11, SDIL11, UBSR11 | ALZR11, FVPQ11, TGAR11, VRTA11 |
| 2021 | 20 | 20 | BBPO11, BCFF11, IRDM11 | BTLG11, HGCR11, LVBI11 |
| 2022 | 20 | 20 | BCFF11, CVBI11, IRDM11 | HFOF11, MCCI11, XPML11 |
| 2023 | 20 | 20 | IRDM11 | MCCI11 |
| 2024 | 20 | 20 | IRDM11 | RZAK11 |
| 2025 | 20 | 20 | — | — |

2016 a 2019 continuam inviáveis. Todos os escolhidos têm retorno na vigência.
Com 2020 completa, o peso é 5% em todas as safras contadas.

**Limites declarados:** cerca de 478 fundo-meses a partir de 2019 ficam sem
provento (nem real nem estimado) e rendem só o preço; 13 saltos de preço
acima de 50% sem confirmação da CVM ficam, todos em fundos ilíquidos; a
comparação com a H3 (item 6) fica só informativa e **não é a mesma régua**,
porque a H3 usou o retorno inflado.

### Resultado (medido em 01/12/2026, depois do commit da emenda)

Armazém local, com o retorno corrigido da emenda. **Não passa.**

- Excesso líquido sobre o IFIX: **−2,4 pp/ano**. IC 95% pelo teste t
  (6 safras): [−5,3; +0,5], cruza o zero. O resumo do motor (bootstrap) dá
  [−4,4; −0,5].
- Sem a melhor safra (2022): **−3,1**.
- Barra do acaso com N = 35: **2,4 pp**. A média nem é positiva.
- Desvio 2,8 pp por safra: o menor efeito visível com 6 safras é 3,9 pp; a
  média medida exigiria umas 13 safras.
- Por safra (2020–2025): −3,7; −4,7; +1,0; −5,9; +0,3; −1,7. Peso de 5% em
  todas; giro de 28% a 51% ao ano depois da entrada; custo de 0,07 a 0,25 pp;
  IR só em 2021 (0,5 pp).
- Informativos: +0,1 pp sobre a média simples do universo inteiro (IC cruza o
  zero); −3,5 pp sobre a Selic. Sensibilidade com +1,6 pp/ano nos meses de
  provento estimado pela CVM: média −2,3, sem a melhor −3,0.
- H4 − H3 por safra (informativo, réguas diferentes): −17,3; −11,3; −0,8;
  −5,5; 0,0; −5,4.

**Contraprova.** Duas revisões independentes, por execução:

- *Cético* (veredito: mantido). Reproduziu os números. Contra a média simples
  dos próprios elegíveis (R$ 1 mi e 24 meses), a carteira fica em torno de
  −1 pp/ano, IC cruzando o zero. Sorteios de 20 fundos entre os elegíveis
  põem a carteira perto do percentil 15: escolher os 20 mais líquidos não
  acrescenta nada. O universo ponderado por valor de mercado, como o IFIX,
  fica a −0,02 pp do IFIX: o dado reproduz o índice, e o atraso vem dos pesos
  iguais, não do dado. Direitos de subscrição e diluição valem uns +0,6 pp/ano
  e não mudam o veredito.
- *Revisor de dados* (dois defeitos pequenos, corrigidos antes deste
  resultado):
  1. Provento repetido no `market.dividends` (mesmo ticker, tipo, data-com e
     valor, com outra data de pagamento; 528 linhas em 117 tickers, quase
     todas da brapi). A soma por mês contava duas vezes. Na carteira, só 2022
     (cinco fundos, um mês cada). Agora conta uma vez.
  2. Troca de código do mesmo fundo (mesmo CNPJ pelo ISIN): o código antigo
     rendia zero depois de sair. Agora segue com o novo código (UBSR11 →
     RECR11 em set/2020; 37 pares no armazém, só esse toca a carteira).
  Efeito: 2020 passa de −4,4 para −3,7; 2022 de +1,3 para +1,0; a média de
  −2,5 para −2,4.

**Errata da contagem.** A frase "Nenhum fundo foi pulado por teto" está
errada. O teto de 25% por administrador pulou fundos de 2020 a 2024, sempre
do mesmo administrador (2020: TBOF11, IRDM11; 2021: BTLG11, RBRF11; 2022:
MCCI11, XPML11, RBRF11, RBRR11, VGIP11; 2023: MCCI11; 2024: RZAK11, PVBI11,
MCCI11, RBRR11). O teto funcionou como a tela manda; o número medido está
certo. A hipótese mede o ranking por liquidez com pesos iguais e o teto de
administrador.

**Leitura.** A carteira dos 20 mais líquidos perde do IFIX em quatro de seis
safras. O "não passa" é robusto. "Perde do IFIX com segurança" não é: o IC
pelo teste t cruza o zero. A causa principal é o peso igual contra o peso por
valor de mercado do IFIX, e não a escolha dos fundos.

**Defeito de produção achado no caminho (não corrigido aqui).**
`data_pipeline/market/fii_pit.py::_monthly_returns` divide o provento por cota
da época por um fechamento do `historical_prices` retroajustado por
desdobramento; o rendimento sai inflado em 79 de 394 FIIs. Gêmeos:
`_features_as_of` (DY de 12 meses do snapshot, mesmo preço ajustado) e,
a conferir, `data_pipeline/market/fii.py::dy_12m`. As medições H2 e H3 usaram
esse retorno e ficaram reabertas; foram remedidas em 02/12/2026 com o motor
corrigido (seção seguinte).

## Hipóteses 2 e 3 remedidas com o motor corrigido (02/12/2026)

Mesmas regras, mesmo código de medição e mesmo armazém local; só o motor PIT
mudou (rendimento da época sobre preço da época, provento repetido contado
uma vez, `metodologia_fiis_v6_10.md`). O universo leve também muda: a
liquidez dos 79 fundos afetados subiu ~10×, e mais fundos passam no piso.

| | Antes (motor inflado) | Depois (motor corrigido) |
|---|---|---|
| **H2** excesso líquido sobre o IFIX | −0,1 pp/ano, IC [−6,1; +6,3] | **−1,4 pp/ano**, IC [−6,3; +4,3] |
| H2 sem a melhor safra (2020) | — | −3,7 |
| H2 regras R1 / R2 / R3 | não / sim / não | **não / não / não** |
| **H3** excesso líquido sobre o IFIX | +2,5 pp/ano, IC [−3,6; +8,7] | **−1,1 pp/ano**, IC [−4,0; +1,7] |
| H3 sem a melhor safra | +0,7 | −1,8 |
| H3 barra do acaso (N = 34) | 5,3 pp | 2,5 pp |
| Universo leve, 2019 → 2025 | 23 → 114 fundos | 22 → 117 fundos |

Por safra (2019–2025), excesso líquido sobre o IFIX:

- H2: −10,5; +12,6; +4,2 (caixa); −7,3; −5,7; −2,4; −0,6. Cinco negativas.
  Quem gasta o provento termina com R$ 68,5 mil de cada R$ 100 mil; a renda
  cresce 9,2% ao ano, mas cai em 3 anos, e por isso a R2 deixa de passar.
- H3: −7,3; −1,3; −0,7; +1,2; −1,7; −0,5; +2,6. O desvio caiu de 6,7 para
  3,1 pp por safra: o universo leve inteiro em pesos iguais anda colado no
  IFIX, como se espera de um índice que é quase esse universo.

Leitura:

- **H2 não passa**, agora por mais motivos. O ganho de 2020 que segurava a
  média era, em parte, rendimento inflado.
- **H3 não passa.** O "+2,5 pp" de 30/11 era o rendimento inflado dos 79
  fundos. Com o dado corrigido, o universo leve fica perto do IFIX (o
  intervalo cruza o zero) e exclui ganho acima de 1,7 pp/ano. A pergunta
  passou a ter resposta: o universo leve sem portão não bate o IFIX.
- O 2020 de `ew` (pesos iguais) na H2 caiu de +27,8% para +12,9%: era a
  safra mais contaminada.

## O que da B3 ficou de fora

- Resiliência ROIC − Selic: FII não tem ROIC.
- Tetos de setor e de ciclo: o tipo já é o segmento, com orçamento igual.
- Cap adaptativo: tipo de FII tem dezenas de elegíveis; o cap é estrito.
- Portão qualitativo LLM, piso de qualidade e Score de Entrada: são da tela
  de ações e não têm equivalente medido para FII.

## Limites conhecidos

- As medições de 29 e 30/11 das Hipóteses 2 e 3 usaram o motor PIT que
  inflava o rendimento de 79 FIIs. Valem os números remedidos em 02/12/2026
  (seção acima); os de 29 e 30/11 ficam só como histórico.
- No default, cada tipo aprovado contribui no máximo 2 nomes; com cap 0,25
  são precisos ao menos 2 tipos aprovados, senão a safra vai para caixa
  (`nomes_por_tipo` resolve, se a medição sustentar).
- O portão de 15% sobre a Selic é o da B3; FII rende perto do CDI no longo
  prazo, então é o critério que mais reprova. O script mede a sensibilidade
  (`--thr-selic 15,5,0`) e as outras referências (`--portao`).
- O portão IFIX e o resultado usam o mesmo índice: quem passa no portão
  ganhou do IFIX no passado, o que não garante ganhar na safra seguinte.
- Poucas safras (uma por ano): o intervalo de confiança é largo. A leitura
  (`leitura_honesta`) diz quando ele não distingue a carteira de comprar o IFIX.
- Com `segmento="cadastral"`, o grupo pode ter 2 ou 3 fundos, como o
  segmento da B3. Com cap estrito, a regra da B3 leva no máximo 2 nomes por
  grupo; mais grupos aprovados fecham o cap mais fácil, mas cada portão mede
  menos fundos (Rank-IC com pouco universo).
- O giro de saída para caixa segue a convenção de `portfolio_turnover`
  (meia soma das diferenças), a mesma do backtest robusto.
