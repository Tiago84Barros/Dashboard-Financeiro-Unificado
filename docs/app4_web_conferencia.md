# App4 web: roteiro de conferência lado a lado

Objetivo: provar que a tela web mostra os mesmos números que o Streamlit e
medir se ela responde mais rápido.

**Os valores reais não entram no repositório.** Este arquivo guarda só as
tabelas em branco. Preencha uma cópia fora do repositório (planilha ou nota
pessoal) e não cole o resultado no PR.

**Situação atual (19/12/2026).** A migração terminou. Desde 14/12/2026 a web
é a versão principal e o Streamlit só abre como modo legado. As gravações
também passaram para a web. Ficaram de fora, por decisão: A pagar e receber,
IPCA Pessoal v1 e a importação de planilha da aba Banco de dados, que gravava
em tabelas antigas que nenhuma tela lê. Cada seção abaixo diz o que a web
fazia **na etapa em que foi conferida**. Frases como "continua só no
Streamlit" e os avisos citados nessas seções valem para aquela etapa, não
para hoje.

## Preparo

1. Use o mesmo usuário e o mesmo `.env` nas duas versões.
2. Abra o Streamlit no modo legado: defina `APP4_STREAMLIT_LEGADO=1` e rode
   `streamlit run app.py`. Sem essa variável ele só mostra o aviso de que
   foi desligado.
3. Abra o web: `py -3.12 scripts/dev_web.py` e acesse
   http://127.0.0.1:5173.
4. Deixe as duas janelas lado a lado, na mesma tela (Dashboard Geral) e no
   mesmo período.
5. Anote a data e a hora da conferência. Se um dado mudou no meio (importação,
   lançamento), recomece.

## Tabela de conferência: Dashboard Geral

Preencha as colunas Streamlit e Web exatamente como aparecem na tela. Marque
"Igual?" com sim ou não. Qualquer "não" vira um defeito a investigar antes do
PR.

### KPIs

| Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|
| Patrimônio investido (valor) | | | |
| Patrimônio investido (número de ativos) | | | |
| Saldo do mês (valor) | | | |
| Saldo do mês (status e cor) | | | |
| Taxa de poupança (valor) | | | |
| Taxa de poupança (meta, sobra e aportes) | | | |
| Taxa de poupança (status e cor) | | | |
| Rentabilidade (valor e cor) | | | |
| Proventos do mês | | | |
| Proventos do ano | | | |
| Leitura do mês (texto) | | | |

### Histórico dos últimos 6 meses

| Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|
| Mês 1: receitas / despesas / investimentos | | | |
| Mês 2: receitas / despesas / investimentos | | | |
| Mês 3: receitas / despesas / investimentos | | | |
| Mês 4: receitas / despesas / investimentos | | | |
| Mês 5: receitas / despesas / investimentos | | | |
| Mês 6: receitas / despesas / investimentos | | | |
| Mês parcial marcado como parcial | | | |

### Categorias do ano

| Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|
| Ano exibido | | | |
| Categoria 1: nome, gasto e % | | | |
| Categoria 2: nome, gasto e % | | | |
| Categoria 3: nome, gasto e % | | | |
| Categoria 4: nome, gasto e % | | | |
| Categoria 5: nome, gasto e % | | | |
| Ordem das categorias | | | |

### Comparativo ano a ano

| Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|
| Ano mais antigo: receitas / despesas / investimentos | | | |
| Ano intermediário: receitas / despesas / investimentos | | | |
| Ano atual: receitas / despesas / investimentos | | | |

### Raio-X da carteira

| Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|
| Maior posição (rótulo e %) | | | |
| Top 5 (%) | | | |
| Número efetivo de ativos | | | |
| Classe 1: nome, valor e % | | | |
| Classe 2: nome, valor e % | | | |
| Classe 3: nome, valor e % | | | |
| Maiores posições: ordem e valores | | | |
| Evolução patrimonial: último ponto (mercado e investido) | | | |

### Avisos e estados

| Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|
| Fonte fora do ar: aviso aparece com o nome da fonte | | | |
| Sem caixa: a seção de evolução some | | | |
| Sem carteira: o Raio-X some | | | |

## Tabela de conferência: Controle CNPJ (etapa 2, só leitura)

Mesmo preparo do Dashboard Geral, na tela 💼 Controle CNPJ, com a mesma
empresa e o mesmo mês nas duas versões. A web só lê: formulários de lançar,
classificar, dar baixa e dados da empresa continuam só no Streamlit.

| Aba | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Cabeçalho | Razão social e CNPJ formatado | | | |
| Visão geral | Receita bruta no ano | | | |
| Visão geral | Resultado no ano e margem | | | |
| Visão geral | Saldo em conta | | | |
| Visão geral | Sem categoria no ano (quantidade e valor) | | | |
| Visão geral | Conferência com o extrato (texto e cor) | | | |
| Visão geral | Série de 12 meses: entradas, saídas, resultado | | | |
| Lançamentos | Mês "Todos os meses": total de linhas | | | |
| Lançamentos | Filtro de categoria e de busca: linhas mostradas | | | |
| Lançamentos | Situação (previsto/pago) e origem de cada linha | | | |
| A pagar e receber | Vencidos (quantidade e valor) | | | |
| A pagar e receber | A pagar e a receber em 30 dias | | | |
| A pagar e receber | Saldo hoje e em 90 dias | | | |
| A pagar e receber | Coluna "Saldo após" por linha | | | |
| DRE | Mês, Ano e Últimos 12 meses: cada total | | | |
| DRE | Fora do resultado e aviso de sem categoria | | | |
| Balanço | Hoje e cada fim de mês: ativo, passivo, PL | | | |
| Balanço | Sem saldo de abertura: mensagem | | | |
| Impostos | RBT12, alíquota efetiva, faixa e DAS estimado | | | |
| Impostos | Fator R (Anexo V) e DAS pago no mês seguinte | | | |
| Estados | Fonte fora do ar: aviso com o nome da fonte | | | |

## Tabela de conferência: Controle Financeiro, aba Dashboard (etapa 3a, só leitura)

Mesmo preparo, na tela 💰 Controle Financeiro, seção 📊 Dashboard, com o mesmo
mês nas duas versões. A web só lê: o formulário "Salvar lançamento" e a edição
de lançamentos continuam só no Streamlit.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Seletor | Mês padrão e as 12 opções | | | |
| Fonte | Selo de fonte (reais, fallback ou mock) | | | |
| KPIs | Renda do mês | | | |
| KPIs | Despesas do mês | | | |
| KPIs | Saldo líquido, descrição e cor | | | |
| KPIs | Renda comprometida (%) e cor | | | |
| Categorias | Primeira e última categoria e valores | | | |
| Categorias | % da renda de cada categoria | | | |
| 6 meses | Receitas, despesas e investimentos de cada mês | | | |
| Lançamentos | Primeira e última linha (data, valor, sinal) | | | |
| Lançamentos | Total e legenda "Exibindo 30 de N" | | | |
| Estados | Mês sem lançamentos: aviso do período | | | |
| Estados | Fonte fora do ar: aviso com o nome da fonte | | | |

## Tabela de conferência: Controle Financeiro, aba Análises (etapa 3b, só leitura)

Mesmo preparo, na tela 💰 Controle Financeiro, seção 📈 Análises, com o mesmo
mês e os mesmos anos de referência nas duas versões. O chat financeiro continua
só no Streamlit. Preencha com os números de cada versão; sem valores reais neste
arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| KPIs | Taxa de Poupança, descrição e cor | | | |
| KPIs | Despesa Média / Dia e descrição | | | |
| KPIs | Maior Categoria, descrição e cor | | | |
| KPIs | Saldo Acumulado e cor | | | |
| Categorias | Anos do seletor e ano padrão | | | |
| Categorias | Primeira e última categoria, gasto e % do total | | | |
| Categorias | Fatia "Outros" do gráfico (só no gráfico) | | | |
| Comparativo | Receitas, investimentos e despesas de cada ano | | | |
| Cartão | Anos do seletor e ano padrão | | | |
| Cartão | Total de cada mês (mês sem lançamento = R$ 0,00) | | | |
| Patrimônio | Investido no ano e acumulado de cada ano | | | |
| Estados | Ano sem despesas: "Sem despesas registradas em AAAA." | | | |
| Estados | Ano sem cartão: "Sem lançamentos de 'Pagamento de Cartão' para AAAA." | | | |
| Estados | Só 1 ano de histórico: aviso no comparativo | | | |
| Estados | Histórico anual fora do ar: aviso, sem "sem despesas" | | | |

## Tabela de conferência: Controle Financeiro, aba Tabelas (etapa 3c, só leitura)

Mesmo preparo, na tela 💰 Controle Financeiro, seção 🧾 Tabelas, com o mesmo
mês no topo e os mesmos filtros nas duas versões. Edição e revisão dos
lançamentos e dos extratos continuam só no Streamlit. Preencha com os números de
cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Conciliação | Quantidade de pares e soma em R$ do mês | | | |
| Conciliação | Primeiro par: valor, conta, datas e descrições | | | |
| Conciliação | Mês sem pares: o bloco não aparece | | | |
| KPIs | Total Filtrado e quantidade de lançamentos | | | |
| KPIs | Entradas, Saídas e Investimentos | | | |
| Filtros | Ano padrão e opções de ano, categoria e dia | | | |
| Filtros | Dia só aparece com ano e mês escolhidos | | | |
| Tabela | Colunas e ordem das linhas | | | |
| Tabela | Primeira e última linha: data, valor, sinal e cor | | | |
| Tabela | Legenda: "Exibindo 200 de N registros." ou "N lançamento(s) encontrado(s)." | | | |
| Tabela | Busca por texto e "Incluir fatura de cartão" | | | |
| Extratos | Quantidade de movimentações com cada filtro | | | |
| Extratos | Primeira linha: data, banco, direção, status e valor | | | |
| Estados | Sem lançamentos: "Nenhum lançamento com os filtros aplicados." | | | |
| Estados | Sem extratos: "Nenhuma movimentação bancária importada para os filtros atuais." | | | |
| Estados | Módulo de extratos fora do ar: aviso, sem tabela | | | |

## Tabela de conferência: Controle Financeiro, aba Cartão de Crédito (etapa 3d, só leitura)

Mesmo preparo, na tela 💰 Controle Financeiro, seção 💳 Cartão de Crédito, com
o mesmo mês no topo e os mesmos filtros nas duas versões. Categorizar
lançamentos, editar e o chat do cartão continuam só no Streamlit. A web mostra
os insights logo abaixo do resumo, mas o conteúdo deles é o mesmo. Preencha com
os números de cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Filtros | Ano e mês padrão (com o mês do topo) e opções de ano, final e categoria | | | |
| Resumo | Total de compras reais e quantidade de compras | | | |
| Resumo | Total líquido da fatura | | | |
| Resumo | Ticket médio | | | |
| Resumo | Maior compra: valor e estabelecimento | | | |
| Resumo | Compras parceladas: valor e quantidade | | | |
| Resumo | Tarifas e encargos | | | |
| Resumo | Estornos | | | |
| Resumo | Categoria dominante e percentual | | | |
| Gráficos | Categoria de maior total e o valor dela | | | |
| Gráficos | Rosca: mais de 7 categorias viram 6 + "Outros" | | | |
| Gráficos | Estabelecimento de maior total (top 10) | | | |
| Parcelas | Linhas da tabela e total pendente estimado | | | |
| Parcelas | Projeção: valor da primeira fatura futura | | | |
| Tarifas e estornos | Total por tipo e primeira linha da tabela | | | |
| Evolução | Total do último mês da linha | | | |
| Tabela | Colunas, primeira linha e valor da fatura com sinal | | | |
| Tabela | Legenda: "Exibindo 500 de N lançamentos." quando passa do limite | | | |
| Insights | Textos e tons (alerta, positivo, info) | | | |
| Filtros | Final, categoria, tipo, busca, "Apenas parceladas" e valor mínimo: totais iguais | | | |
| Estados | Sem fatura: pede a importação, sem filtros | | | |
| Estados | Filtro sem resultado: "Nenhum lançamento encontrado para os filtros selecionados." | | | |
| Estados | Menos de 2 meses: "Ainda não há meses suficientes para comparar a evolução." | | | |
| Estados | Lançamentos do cartão fora do ar: erro, nunca "sem fatura" | | | |

## Tabela de conferência: Controle Financeiro, aba IPCA Pessoal v2 (etapa 3e, só leitura)

Preparo: Streamlit e API com `MOCK_MODE=false`, a mesma cesta de teste e o
mesmo dono (`OWNER_USER_ID` da API igual ao usuário logado no Streamlit). Abra
💰 Controle Financeiro, aba 🧺 IPCA Pessoal v2, nas duas versões. Criar ou
atualizar a cesta continua só no Streamlit; a web só lê. Preencha com os
números de cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Cabeçalho | Título e legenda (método Laspeyres puro, variações oficiais do IBGE) | | | |
| Cabeçalho | Aviso β "Validação da reconstrução do IPCA por subitens pendente." com o mesmo texto | | | |
| KPIs | IPCA Pessoal (acumulado), duas casas | | | |
| KPIs | IPCA Oficial (acumulado) nos mesmos meses | | | |
| KPIs | Diferença em p.p., com sinal | | | |
| Janela | "Janela: MM/AAAA a MM/AAAA.", começando no início da vigência da cesta (não no mês-base) | | | |
| Gráfico | Linha "Sua cesta": valor de cada mês, ponto a ponto | | | |
| Gráfico | Último ponto da linha igual ao KPI IPCA Pessoal | | | |
| Recolhidos | "Limitações e metodologia completa": mesmo texto | | | |
| Recolhidos | "Pré-registro da validação de identidade": mesmo JSON | | | |
| Estados | Sem cesta: "Nenhuma cesta criada ainda", sem KPIs nem gráfico | | | |
| Estados | Cesta indisponível (banco fora do ar): aviso, nunca "sem cesta" | | | |
| Estados | Aguardando IBGE: o IBGE ainda não publicou o mês em que a cesta passa a valer | | | |
| Estados | Catálogo diferente: cesta feita com outro catálogo | | | |
| Estados | Sem pontos: cesta sem meses para calcular | | | |
| Estados | Catálogo ausente: erro no Streamlit, tela indisponível (503) na web | | | |

Diferenças aceitas (layout além do Streamlit, números iguais):

- O gráfico mostra também a linha "IPCA oficial", ao lado de "Sua cesta".
- "Limitações e metodologia completa" e "Pré-registro" vêm recolhidos
  (abrem ao clicar).
- A Diferença usa o tom `alerta` quando a cesta sobe mais que o IPCA oficial
  e `positivo` quando sobe menos.
- A tela mostra o selo da fonte dos dados.
- Um aviso lembra que criar ou atualizar a cesta continua no Streamlit.
- O filtro de Mês do topo do Controle Financeiro aparece, mas não muda esta
  aba (o IPCA Pessoal usa o último mês publicado pelo IBGE).

## Tabela de conferência: Investimentos, cabeçalho e aba Dashboard (etapa 4a, só leitura)

Preparo: Streamlit e API com `MOCK_MODE=false` e a mesma carteira. Abra
📈 Investimentos, aba Dashboard, nas duas versões. Importar, editar e
atualizar cotações continua só no Streamlit; a web só lê. Preencha com os
números de cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Cabeçalho | Referência (data da carteira) | | | |
| Cabeçalho | Cotações (rótulo da cotação viva ou "Fechamento gravado") | | | |
| Cabeçalho | Fonte (rótulo e cor) | | | |
| Cabeçalho | Selo 1 | | | |
| Cabeçalho | Selo 2 | | | |
| Cabeçalho | Selo 3 | | | |
| KPIs | Patrimônio Total: valor e detalhe | | | |
| KPIs | BR Brasil: valor e detalhe | | | |
| KPIs | Exterior: valor e detalhe | | | |
| KPIs | Resultado de Mercado: valor, sinal e detalhe | | | |
| KPIs | Renda Recebida (12M): valor e detalhe | | | |
| KPIs | Dividend Yield (12M): valor (duas casas) e detalhe | | | |
| KPIs | Nº de Ativos: valor e detalhe | | | |
| Estado da Carteira | Aviso acima da lista (se houver) | | | |
| Estado da Carteira | Cada item: tipo, título e texto, na mesma ordem | | | |
| Evolução | Tipo (snapshots, fluxo de caixa ou vazio) e a nota abaixo do gráfico | | | |
| Evolução | Último ponto: Valor de Mercado, Valor Investido e proventos acumulados | | | |
| Radar | Nota de cada uma das cinco dimensões (passar o mouse no Streamlit) | | | |
| Ações Sugeridas | Cada ação: tag, título e texto, na mesma ordem | | | |
| Distribuição | Cada fatia: tipo e valor de mercado | | | |

Com proventos fora do ar, a web mostra "—" em Renda e DY; o Streamlit passou
a mostrar "—" também (antes R$ 0,00 e 0,00%).

Diferenças aceitas (layout além do Streamlit, números iguais):

- A linha de metadados e os selos ficam juntos, numa faixa sob o título.
- Os KPIs se distribuem em quantas colunas a largura permitir (cada cartão tem no mínimo 15rem), para que valores de seis dígitos não saiam cortados.
- O radar quebra os rótulos dos eixos em linhas curtas e não mostra a escala numérica no eixo; a nota aparece ao passar o mouse ("x/10"). A Análise de Risco fica em duas colunas só em telas bem largas.
- Visão Geral, Análise de Risco e Distribuição ficam em duas colunas em telas
  largas.
- Os proventos acumulados do último ponto aparecem numa linha de texto sob o
  gráfico de snapshots (no Streamlit, no passar do mouse).
- Com proventos fora do ar, os dois escondem o selo "N proventos" (o Streamlit
  também esconde, desde esta etapa) e mostram o aviso "Proventos indisponíveis
  no momento." uma vez só, sob as abas.
- A nota da evolução ("Evolução baseada nos snapshots..." etc.) aparece sob o
  gráfico na web; no Streamlit ela é um detalhe técnico e não aparece na tela.
- Os avisos de dados da carteira (`avisos_dados`) aparecem sob as abas na web;
  no Streamlit só vão para o registro de lacunas, menos o de papel com dois
  códigos, que aparece nas duas telas.
- O rótulo da aba Inteligência dos Ativos usa um espaço antes do cadeado
  (dois no Streamlit).
- As abas que ainda não migraram mostram "Esta aba ainda está no Streamlit.".
- Um aviso lembra que importar, editar e atualizar continua no Streamlit.

## Tabela de conferência: Investimentos, Cenário Macro e Dependências Macro (etapa 4b, só leitura)

Preparo: Streamlit e API com `MOCK_MODE=false` e a mesma carteira. Abra
📈 Investimentos, aba Dashboard, nas duas versões, e role até depois da
Distribuição do Portfólio. Os indicadores macro têm cache de 15 minutos nas
duas versões: abra as duas na mesma janela de tempo. Preencha com os números
de cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Cenário macro | SELIC (duas casas) | | | |
| Cenário macro | IPCA 12M (duas casas) | | | |
| Cenário macro | CDI (duas casas) | | | |
| Cenário macro | USD / BRL (quatro casas) | | | |
| Cenário macro | IBOVESPA (milhares, uma casa) | | | |
| Cenário macro | S&P 500 (milhares, uma casa) | | | |
| Cenário macro | Indicador fora do ar aparece como "indisponível" | | | |
| Dependências | Soma das seis barras citada na explicação | | | |
| Dependências | Alerta de concentração (fator e valor), se houver | | | |
| Dependências | Cada barra: valor de 0 a 100 e faixa (alta, moderada, baixa) | | | |
| Dependências | Leitura por fator: mesma ordem, valores e cores | | | |
| Ativos expostos | Fator que abre selecionado | | | |
| Ativos expostos | "dá N de 100" da explicação, para o fator aberto | | | |
| Ativos expostos | Até 12 ativos do gráfico, na mesma ordem, e a contribuição de cada um | | | |
| Ativos expostos | Tabela: ativo, ticker, classe, peso, sensibilidade e contribuição de cada linha | | | |
| Ativos expostos | Trocar o fator: a tabela e a explicação mudam igual nas duas | | | |

Diferenças aceitas (layout além do Streamlit, números iguais):

- Os números saem no padrão brasileiro (vírgula decimal): "R$ 5,4322",
  "130,2k", "3,00 p.p."; o Streamlit mostra "R$ 5.4322", "130.2k",
  "3.00 p.p.".
- Os seis indicadores se distribuem em quantas colunas a largura permitir.
- O trecho entre crases da explicação dos ativos aparece como código.
- A "Leitura por fator" fica ao lado do gráfico em telas largas e abaixo dele
  nas estreitas.
- As barras das dependências seguem, de cima para baixo, a ordem da lista de
  fatores (Brasil / Risco Fiscal no topo); no Streamlit, a mesma lista sai de
  baixo para cima.
- No gráfico dos ativos, o rótulo com mais de 28 caracteres é cortado com
  "…"; ao passar o mouse aparece o rótulo da API, que nas duas versões já vem
  cortado em 48 caracteres com "...". O nome completo fica na coluna Ativo da
  tabela.
- Ao passar o mouse numa barra dos ativos, a web mostra o rótulo e a
  contribuição; ativo, ticker, classe, peso e sensibilidade ficam na tabela ao
  lado (no Streamlit, também aparecem no passar do mouse).
- O maior ativo fica no topo do gráfico (no Streamlit, também; a web não
  precisa inverter a lista).
- A tabela dos ativos rola por dentro com o cabeçalho fixo; a explicação de
  cada coluna aparece ao passar o mouse no cabeçalho.
- Em empate exato de contribuição, a ordem dos ativos segue a da carteira; no
  Streamlit, a ordenação do pandas pode trocar dois ativos empatados de lugar.
  Os números são os mesmos.
- A nota do fim da aba ("Correlação entre ativos ainda está no Streamlit.")
  saiu: a seção de correlação agora existe na web.

## Tabela de conferência: Investimentos, Correlação entre ativos (etapa 4c, só leitura)

Preparo: Streamlit e API com `MOCK_MODE=false` e a mesma carteira. Abra
📈 Investimentos, aba Dashboard, nas duas versões, e role até a seção
🧬 Correlação entre ativos, logo depois das seções macro. Preencha com os
números de cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Título | Título e subtítulo da seção | | | |
| Cartões | Dependência ponderada (duas casas) | | | |
| Cartões | Maior positiva (duas casas) e o par no detalhe | | | |
| Cartões | Inversa mais forte (duas casas) e o par no detalhe | | | |
| Detalhe do IC | Texto do "Detalhe técnico" sob os cartões | | | |
| Mapa | Mesmos ativos: colunas na mesma ordem; linhas na ordem inversa (ver abaixo) | | | |
| Mapa | Valor de cada célula (duas casas) e diagonal em 1,00 | | | |
| Mapa | Cor: mesma escala (inversa a positiva) nos dois temas | | | |
| Abas | Relações entre os pares: Positivas, Inversas, Independentes | | | |
| Abas | Colunas: Par, Correlação, Observações, Intervalo 95%, Leitura | | | |
| Abas | Pares de cada aba, na mesma ordem, com correlação e observações | | | |
| Legenda | Legenda do Intervalo 95% sob a tabela | | | |
| Aviso | Aviso de ativo fora da matriz, se houver | | | |
| Legenda | Legenda da janela comum | | | |
| Metodologia | Texto do "Detalhe técnico" ao fim | | | |
| Aviso | Aviso de câmbio (série sem conversão), se houver | | | |
| Estado vazio | Sem séries: frase de vazio e texto de indisponível, nada mais | | | |

Diferenças aceitas (layout além do Streamlit, números iguais):

- Os números saem no padrão brasileiro (vírgula decimal): "0,62"; o Streamlit
  mostra "0.62".
- O mapa é uma tabela HTML com cor por célula (duas paletas, uma por tema),
  no lugar do gráfico do Plotly: sem zoom, sem barra de cores. O valor
  aparece escrito em cada célula e, ao passar o mouse, o par e a correlação.
- Com mais de seis ativos, os nomes das colunas ficam inclinados a 45 graus;
  o mapa rola na horizontal se não couber.
- Os três cartões se distribuem em quantas colunas a largura permitir.
- As três tabelas de pares ficam em abas (a escolha vai para o endereço, no
  parâmetro `pares`).
- As linhas do mapa vão de cima para baixo na web (o primeiro ativo no topo);
  o Plotly do Streamlit desenha de baixo para cima (o primeiro ativo no
  rodapé). As colunas seguem a mesma ordem nas duas versões.
- Os detalhes técnicos (IC e metodologia) ficam em blocos recolhidos. No
  Streamlit eles não aparecem na seção: vão para a aba Restrições, como
  lacunas `detalhe.*`. Confira o texto lá.
- Par sem contagem de observações mostra "N/D" na web; no Streamlit a célula
  fica vazia.
- Os dois avisos (fora da matriz e câmbio) saem juntos, no fim da seção.

## Tabela de conferência: Investimentos, aba Histórico (etapa 4d, só leitura)

Preparo: Streamlit e API com `MOCK_MODE=false` e a mesma carteira. Abra
📈 Investimentos, aba Histórico, nas duas versões. Preencha com os números de
cada versão; sem valores reais neste arquivo.

| Bloco | Número/elemento | Streamlit | Web | Igual? |
|---|---|---|---|---|
| Cartões | Valor de Mercado Atual | | | |
| Cartões | Crescimento anual do patrimônio (+x,xx% a.a.) e o detalhe | | | |
| Cartões | Crescimento anual dos proventos (+x,xx% a.a.) e o detalhe | | | |
| Parcelas | Ganho não realizado, realizado em vendas e proventos recebidos, cada um com a cobertura | | | |
| Parcelas | Legenda das parcelas e o "Detalhe técnico" da metodologia | | | |
| Períodos | Anos, 12 M e Tudo: mesmos pontos de valor de mercado e investido | | | |
| Períodos | Tabela "Valor de mercado": mesmos valores, ponto mais novo em cima | | | |
| Procedência | Texto da procedência do histórico | | | |
| Legenda | Legenda do crescimento anual | | | |
| Avisos | Cada aviso da evolução, na mesma ordem, com a legenda dele | | | |
| Posição anterior | Título, explicação, tabela de pendentes, nota e lista de declarados | | | |
| Proventos | Mensal: total no período, resumo e média (rótulo e valor) | | | |
| Proventos | Anual: total no período, resumo e média | | | |
| Proventos | Legenda da média (meses zerados, mês em curso fora) | | | |
| Por ativo | Situação: Todos, Na carteira, Saíram da carteira (mesmos ativos em cada) | | | |
| Por ativo | Ativos marcados por padrão: todos os pagadores, FIIs inclusive | | | |
| Por ativo | Período (Todo o histórico e os anos) e Agrupar (com ano, só Mensal) | | | |
| Por ativo | Ranking: Ativo, Total, % do selecionado, Média, Períodos com pagamento | | | |
| Por ativo | Legenda abaixo do ranking e cores de cada ativo | | | |
| Estado vazio | Evolução sem histórico: só a frase de vazio | | | |
| Nota | Nota de Risco e Atribuição, que seguem no Streamlit | | | |

Diferenças aceitas (layout além do Streamlit, números iguais):

- Números no padrão brasileiro (vírgula decimal).
- Período da evolução (Anos, 12 M, Tudo) e as escolhas de Proventos e de
  Proventos por ativo são botões ou seletores gravados no endereço
  (`periodo_evolucao`, `visao_proventos`, `situacao_prov`, `ativos_prov`,
  `periodo_prov`, `agrup_prov`, `grafico_prov`); o Streamlit usa controles
  de sessão.
- Gráfico da evolução e tabela "Valor de mercado" lado a lado em tela larga e
  empilhados em tela estreita.
- A média dos proventos é uma linha tracejada com o rótulo no próprio gráfico.
- Os ativos da comparação são caixas de marcar numa lista rolável, no lugar do
  seletor múltiplo do Streamlit. Limpar tudo mostra "Escolha ao menos um ativo".
- A situação com carteira indisponível desabilita "Na carteira" e "Saíram da
  carteira" e mostra o aviso da API.
- A posição anterior ao extrato é só leitura: a frase "Para declarar ou
  apagar, use o Streamlit." substitui o editor.
- Os avisos de cada bloco saem com a legenda logo abaixo. Os avisos de fonte
  que falhou saem uma vez só, no fim da aba; o bloco de proventos por ativo
  mostra acima do gráfico só os que não estão lá.
- Os "Detalhes técnicos" (metodologia, procedência) ficam em blocos recolhidos.

## Medida de tempo

Ação medida nas duas versões: **trocar período ou aba** (no Dashboard, o
clique que faz a tela refazer o conteúdo; use o botão de tema se a tela ainda
não tiver período ou aba).

Como medir:

1. Abra a tela já carregada.
2. Inicie o cronômetro do navegador (aba Desempenho das ferramentas do
   desenvolvedor, ou `performance.now()` no console).
3. Clique na ação.
4. Pare quando a tela terminar de responder: o conteúdo novo está visível e
   nada mais muda.
5. Repita 3 vezes e guarde a **mediana** (o valor do meio).

| Medida | Streamlit | Web |
|---|---|---|
| Repetição 1 (ms) | | |
| Repetição 2 (ms) | | |
| Repetição 3 (ms) | | |
| Mediana (ms) | | |

Meça com o mesmo navegador, a mesma máquina e o mesmo usuário. O web em modo
de desenvolvimento (Vite) é mais lento que o build de produção: anote qual
dos dois foi usado.

## Registro do resultado

- Guarde as tabelas preenchidas e os tempos fora do repositório.
- No PR, escreva só o veredito: "igual em todas as linhas" ou a lista de linhas
  diferentes, sem os valores.
- Valores reais (patrimônio, saldos, proventos) nunca entram em arquivo
  versionado, em comentário de PR nem em captura de tela commitada.
