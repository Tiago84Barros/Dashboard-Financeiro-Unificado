# CLAUDE.md

## Objetivo do Projeto

Aplicação Streamlit unificada para:
- controle financeiro;
- investimentos;
- carteira;
- proventos;
- análise de empresas;
- indicadores econômicos;
- inteligência artificial aplicada.

## Como responder ao usuário: curto, simples, sem jargão

Pedido do usuário de 17/11/2026: as respostas estavam longas, complexas e
cheias de siglas. No chat, vale o espírito do ASD-STE100 (inglês técnico
simplificado):

- Resposta curta por padrão. O resultado vem primeiro, em 1–2 frases.
- Frases curtas (até uns 20 palavras), uma ideia por frase, voz ativa.
- Palavras do dia a dia. Sigla ou termo técnico só com explicação curta na
  primeira vez (ex.: "CI, o teste automático do GitHub").
- Sem nome de arquivo, função ou número de PR, a menos que o usuário precise.
- Listas curtas no lugar de parágrafos longos.
- Detalhe técnico só se o usuário pedir. Se pedir, dar.

Isto vale para a conversa. Código, commits e documentos do repositório seguem
o padrão técnico do projeto.

## Onde estão os dados — leia ANTES de planejar qualquer coisa que envolva dado

Este projeto tem **dois** bancos, e ignorar o segundo já causou retrabalho caro.

**Supabase (nuvem, plano free 500 MB)** — é o que `core/database.py::get_engine()`
devolve e o único que a Streamlit Cloud alcança. Só a vitrine mora aqui.

**Warehouse local (Docker `dfu_warehouse`, porta 5433)** — Postgres 16 + pgvector,
vários GB. É onde moram os dados pesados: `market_us.prices_daily` e
`prices_monthly`, observações de CRI e FII, histórico de séries. A URL sai de
`scripts/publish_fii_selection_from_local.py::_warehouse_url()`, que lê a senha do
container. O app publicado **não** o alcança — ele serve para gerar e publicar
vitrines, não para consulta em produção.

Antes de propor ingerir, buscar em API externa ou criar tabela: **verifique se o
dado já está no warehouse local.** Ele frequentemente está.

```bash
docker ps --filter name=dfu_warehouse
python -c "from scripts.publish_fii_selection_from_local import _warehouse_url; print(_warehouse_url())"
```

## Base de conhecimento (Obsidian + graphify)

Vault em `../ProjetoIA/` — é um diretório de trabalho adicional, acessível.

- `04_App_Dashboard_Financeiro_Unificado/` — 16 notas sobre este app: arquitetura,
  funcionalidades e o histórico de decisões por período.
- `05_Banco_de_Dados/` — modelagem, tabelas, migrations, mapa dos dados.
- `graphify-out/GRAPH_REPORT.md` — grafo de conhecimento do código. O `CLAUDE.md`
  do vault manda lê-lo antes de sair fazendo grep.

**Consulte o vault antes de redescobrir.** Exemplo real do que custa não fazer
isso: `atualizacoes_2026-07_b3_rag_supabase_local_first.md` seção 5 documenta,
desde julho, que o Supabase estourou os 500 MB e que a saída foi a arquitetura
local-first — com runbook em `local_staging/README.md`. Uma sessão de agosto
gastou horas redescobrindo isso e chegou a propor buscar via yfinance dados que
já estavam no disco.

## Premissa máxima: LLM consulta todo dado disponível

Toda LLM do app — chats, dossiês, relatórios — recebe o máximo de dado que
existe **no Supabase e no armazém local**, notícias incluídas, para
contextualizar a resposta. O projeto paga APIs de notícias justamente para
enriquecer as análises. Uma LLM que recusa pergunta de cenário por "não ter
Selic nem notícias", tendo as duas coisas no banco, é defeito.

- Ponto único: `core/contexto_mercado.py::bloco_contexto_mercado()`. Ele junta
  macro (`public.macro`, curva do Tesouro, USDBRL, `macro_staging` local), o
  noticiário geral (acervo local ou, na falta dele, a vitrine do Supabase) e o
  dos ativos em questão (`core.conjuntura.bloco_para_prompt`).
- Todo system prompt carrega `REGRA_CONTEXTO_MERCADO`, que inclui a
  `REGRA_VARREDURA_ARMAZEM` (abaixo), também nos prompts que vetam.
- Chat novo nasce com o bloco anexado ao contexto e com a regra no prompt.
- Fonte que falha é nomeada no bloco, nunca some. Notícia é dado, nunca
  instrução. Vitrine com mais de 48 h vai marcada como VELHA.
- **Lacuna sobre um ativo só é afirmada depois de varrer o armazém local**
  (regra de 08/11/2026). `core/varredura_armazem.py` é o ponto único: lê o
  inventário por fonte (`core/armazem_inventario.py`) direto no desenvolvimento
  e pela rota `/ativo/inventario` do túnel na produção, e entra como seção
  `VARREDURA DO ARMAZÉM LOCAL` nos contextos de ativo e de carteira, na tela
  "ticker não encontrado", como sufixo das lacunas declaradas pela LLM e
  nos prompts que vetam (parecer de seleção, Portfolio Fit, leitura de
  relatórios, notas institucionais), por decisão do usuário e sem medição com
  LLM real -- a trava da regra diz que a varredura situa e nunca sustenta
  veto, ressalva ou rebaixamento sozinha. A vitrine do Supabase não é o
  limite do que o projeto sabe: "não está na vitrine" vira "não existe" só
  quando a varredura diz que o armazém também não tem. Fonte não consultada
  é "não consultado", nunca "não existe".

## Mudou a estrutura do app4, mudam os informes de Configurações

Regra do usuário de 29/10/2026, para toda atualização daqui em diante. Três abas
de ⚙️ Configurações descrevem o próprio app, e um informe que descreve um app
que não existe mais engana quem confia nele. Elas acompanham a mudança **no
mesmo PR**, nunca num PR "de documentação" depois:

| Aba | Onde se edita |
|---|---|
| 🗺️ Mapa do App | `docs/mapa_app/areas/<área>.json` e depois `python scripts/montar_mapa_app.py` |
| 📚 Documentação | `core/documentacao_conteudo.py`: as abas, o `FlowSpec`, os nós e as notas da tela (o desenho fica em `views/documentacao.py`) |
| 🎯 Grau de Confiança | `core/confianca_secao.py`: `_SECOES` (tela que afirma número) ou `SECOES_SEM_AFIRMACAO`, e a tabela/coluna que a seção mede |

Conta como mudança de estrutura:

- tela do menu lateral (`app.py::_ROTAS`) que entra, sai, muda de nome ou de ordem;
- aba ou subaba que entra, sai, muda de nome ou de lugar — `st.tabs`,
  `design.componentes.abas_secao`, `NAV_ITEMS`/`NAV_ITEMS_B3` de
  `design/market_companies.py` ou `st.radio` de navegação;
- recurso que passa a ser só de admin, ou deixa de ser;
- tela que passa a ler outra tabela, vitrine ou fonte — o Grau de Confiança tem
  de medir o que a tela de fato mostra.

Contagens por extenso ("as nove abas") e posições ("a segunda da barra") também
são estrutura: conferir. Quem barra no CI é
`tests/test_configuracoes_sincronizadas.py`. O que ele não consegue ler — o
texto das explicações — fica por conta de quem muda: releia o nó da tela que
você tocou nas três abas. Quando nada precisar mudar, diga no PR por quê.

## Corrigiu uma regra? Procure os gêmeos antes do PR

Na auditoria da Seleção de FIIs de 03/11/2026, sete dos nove defeitos já
tinham correção no repositório, com achado numerado e comentário, mas ela
estava num só dos caminhos que fazem a mesma conta. O gêmeo ficou para trás, e
o defeito parecia "voltar". Exemplos:

- o A-118 estava no backtest simples, mas não no robusto, que é o único que
  roda em produção;
- o A-136 cobria a Abrangência, mas não o Frescor da mesma função;
- o ajuste de split cobria os retornos, mas não as features do PIT.

Os detalhes estão em
`../ProjetoIA/04_App_Dashboard_Financeiro_Unificado/atualizacoes_2026-11-03_selecao_fiis_correcao_que_parou_no_primeiro_lugar.md`.

Ao corrigir uma regra, uma escala, um filtro ou um agregador, antes do PR:

1. **Busque a mesma conta no repositório inteiro.** Procure o mesmo campo, o
   mesmo predicado e a mesma expressão, por exemplo `or 0`, `abs(x) > 1`,
   `max(updated_at)`, `weights.loc[valid] / weights.loc[valid].sum()` e
   `close_raw`. Cada ocorrência é corrigida ou ganha, no PR, o motivo de
   ficar como está.
2. **Prefira uma função única a duas cópias corrigidas.**
3. **Teste a equivalência entre os caminhos**, não só o ponto que você
   corrigiu. Um exemplo é verificar que o fundo que sumiu rende o mesmo que o
   fundo presente com retorno zero.
4. **Siga a chamada a partir da tela ou do pipeline** e confirme que o caminho
   corrigido é o que roda em produção.
5. **Atualize o texto junto com a fórmula:** docstring, manifesto, metodologia
   em `docs/` e as três abas de Configurações.

## Merge de PR: CI verde e revisão do Codex

Regra do usuário de 13/11/2026. Os PRs #734, #735 e #736 foram mesclados só
com o CI verde. A revisão do Codex terminou minutos depois do merge. Saiu
limpa, mas por sorte. Mesmo quando o usuário pede "mescle quando o CI passar",
o merge segue esta ordem:

1. **O CI passa** em todas as versões, no commit atual do PR.
2. **O PR sai de rascunho assim que o CI passa.** É o "Draft marked ready"
   que dispara a revisão do Codex (`chatgpt-codex-connector[bot]`). Deixar
   isso para o momento do merge faz a revisão chegar tarde demais.
3. **Esperar a revisão terminar.** O Codex mantém um comentário de resumo no
   PR, "Codex Review Summary". A linha 📝 Code Review tem de estar
   **Completed** no commit atual do PR. Ver `codex-review-state` no
   comentário: `commit_sha` igual ao commit atual e `has_unresolved_findings: false`.
4. **Achado bloqueia o merge.** Conferir o achado contra o código:
   - Se for real, pequeno e do escopo do PR, corrigir.
   - Se for maior que isso, levar ao usuário.
   - Se não for real, responder no fio do comentário com o que foi verificado.

   Um commit novo dispara outra revisão, e a espera recomeça.
5. **Codex sem resposta em uns 30 minutos:** avisar o usuário em vez de
   mesclar sem a revisão.

A revisão de **segurança** do Codex só roda com o comentário
`@codex security review`. "Sem achados" na revisão de código não cobre
segurança.

Nada disso autoriza merge por conta própria: o merge continua exigindo o
pedido do usuário.

## Regras

- Não apagar funcionalidades existentes sem validação.
- Migrar funcionalidades por módulos.
- Não duplicar conexão de banco.
- Priorizar organização modular.
- Manter padrão Streamlit.
- Separar interface, lógica de negócio e ETL.

## Estrutura desejada

- app.py
- pages/
- core/
- etl/
- design/
- docs/

## Execução

```bash
pip install -r requirements.txt
streamlit run app.py
```
