# App4 "web": migração do app inteiro para React + API

Data: 2026-12-08. Status: desenho aprovado pelo usuário nas decisões abaixo;
especificação aguardando revisão. Depende do PR do piloto
(`2026-12-07-piloto-web-dashboard-design.md`, rascunho #842).

## Objetivo

Migrar o app4 inteiro, tela por tela, do Streamlit para um front em React com
uma API em FastAPI, no padrão provado pelo piloto do Dashboard Geral
(gráficos animados, interação rápida, sem recarregar a página a cada clique).

Este documento fixa o **desenho geral** e a **etapa 1 (base comum)**. Cada
etapa seguinte ganha especificação e plano próprios, escritos quando a etapa
anterior estiver mesclada.

Não é objetivo: publicar na internet, login por conta, trocar regra de negócio,
remover o Streamlit antes de tudo estar migrado.

## Decisões do usuário (08/12/2026)

| Tema | Decisão |
|---|---|
| Onde roda | Só na máquina do usuário (`127.0.0.1`). Sem hospedagem, sem login por conta. |
| Ordem | Telas menores e mais usadas primeiro; as gigantes (B3, FIIs) por último. |
| Streamlit | Continua ligado e é a referência dos números até a última tela migrada. |
| Medição | Depois do piloto, decisão de seguir tomada com base no resultado local. |

Consequência de "só local": a API lê o **armazém local** (`dfu_warehouse`) e o
Supabase direto, pelas mesmas funções de `core/`. O problema "produção não
alcança o armazém" some nesta fase. Hospedagem, login e acesso remoto ao
armazém continuam fora do escopo e viram projeto próprio se um dia forem
desejados.

## Arquitetura

```
web/  React + Vite + Tailwind + shadcn + Recharts   (127.0.0.1:5173)
  src/telas/<tela>/    uma pasta por tela
  src/kit/             componentes compartilhados
  src/lib/             api, formato pt-BR, tons, tema
api/  FastAPI                                       (127.0.0.1:8000)
  main.py              monta o app, middlewares, registra os roteadores
  telas/<tela>.py      um roteador por tela: GET /api/<tela>/...
core/                  contas e leitura de dados, SEM Streamlit
views/                 Streamlit, intacto até o fim
```

Regras herdadas do piloto, valem para todas as telas:

1. **Conta mora em `core/`, sem Streamlit.** Quando a view faz uma conta
   própria, ela sobe para `core/` e a view e a API passam a chamar a mesma
   função (regra "gêmeos" do CLAUDE.md). Um teste de identidade por tela
   garante que a view e a API usam a mesma função.
2. **JSON leva número bruto.** Formato pt-BR só em `web/src/lib/format.ts`
   (`N/D` para nulo/NaN). **Tom** (positivo/negativo/atenção) é decidido em
   Python; o front só mapeia tom para cor.
3. **Fonte que falha vem em `avisos`**, nunca some. Falha da fonte base é HTTP
   503 com mensagem em português.
4. **Premissa máxima do projeto** continua valendo: toda LLM recebe o contexto
   de `core/contexto_mercado.py::bloco_contexto_mercado()`. A API de chat chama
   o mesmo ponto único, não uma cópia.
5. **Repositório público:** nenhum dado real em código, fixture ou PR. Testes
   usam dados sintéticos.

### Dono dos dados

Fora do Streamlit, `settings.OWNER_USER_ID` cai no `OWNER_USER_ID` do `.env`
(`core/user_context.py::current_owner`). Serve ao uso local de um usuário só. A
API não aceita identidade vinda do cliente.

### Segurança

- A API escuta só `127.0.0.1`; `TrustedHostMiddleware` contra DNS rebinding;
  CORS só para a origem do Vite local.
- Leitura (GET) é o padrão. **Escrita** (POST/PUT/DELETE) entra só na etapa 3
  (Controle Financeiro) com desenho próprio: token local gerado a cada
  inicialização e enviado pelo front, `allow_methods` liberado só nas rotas de
  escrita, validação do corpo por modelo Pydantic, e a regra do projeto de que
  o classificador barra escrita indevida no Supabase continua valendo.
- Nenhuma credencial nova. A API não devolve segredo do `.env`.

## Etapa 1: base comum

Entrega: o que toda tela vai reusar, provado reescrevendo o Dashboard Geral
sobre ela sem mudar nenhum número.

### 1. Casca do app (`web/`)
- Roteamento por hash (`#/<tela>?aba=x&ano=2025`: filtros e abas na URL), uma
  rota por item de `app.py::_ROTAS`. Menu lateral **plano**, com os mesmos
  nomes, emoji e ordem do Streamlit (o menu do Streamlit não tem seções).
  Um teste de CI barra divergência entre `_ROTAS` e o registro do web.
- Tema claro/escuro e `useMenosMovimento` movidos para o nível do app.
- Estados padrão de tela: carregando, erro, vazio, parcial (com avisos).

### 2. Kit visual (`web/src/kit/`)
Componentes que as telas seguintes pedem, cada um com teste:
- tabela ordenável com formatação pt-BR e linha de total;
- abas e subabas (equivalente de `st.tabs` / `abas_secao`);
- filtros (período, seleção, busca) com estado na URL;
- cartão de KPI com tom, gráfico de barras, linha, pizza e dispersão sobre
  Recharts com o mesmo tooltip e a mesma paleta;
- bloco de aviso/ressalva e selo de fonte/frescor.

### 3. API (`api/`)
- `main.py` registra roteadores de `api/telas/`. O endpoint do piloto
  (`/api/dashboard`) passa a viver em `api/telas/dashboard_geral.py` sem mudar o
  contrato.
- Módulo comum (`api/comum.py`) com um único tratador de erro: `TelaIndisponivel`
  vira HTTP 503 com a mensagem em português. A lista de `avisos` continua sendo
  parte do payload de cada tela.
- Fora da etapa 1 (YAGNI, entram na primeira etapa que precisar): cache curto
  por rota e seleção de fonte (armazém local ou Supabase) numa só função.
- Total de tabela é calculado na API; o front só exibe (sem conta financeira
  em TypeScript).

### 4. Equivalência
- Por tela, teste de identidade (view e API chamam a mesma função) e teste de
  contrato (JSON com dados sintéticos).
- Roteiro de conferência lado a lado documentado em `docs/`, com a ação medida
  igual nas duas versões (clique de trocar período/aba).

### 5. Desenvolvimento
- Script único para subir API e front juntos (`scripts/` ou `npm run dev:tudo`).
- CI: o pytest e o ruff atuais continuam. Entram no CI os testes do front
  (`npm test`, `tsc -b`, `oxlint`) como job separado.

### Critério de aceite da etapa 1
- Dashboard Geral no novo menu, números iguais aos do piloto.
- Todos os componentes do kit com teste; `npm test`, `tsc -b`, build e
  `py -3.12 -m pytest` passam; ruff limpo nos arquivos tocados.
- Documento de "como criar uma tela nova" (receita curta, em `docs/`).

## Etapas seguintes (ordem proposta, sujeita à correção do usuário)

| Etapa | Telas | Observação |
|---|---|---|
| 2 | Controle CNPJ; leitura de Configurações | Telas menores. |
| 3 | Controle Financeiro | Lançamento e upload: primeira escrita; desenho de segurança próprio. |
| 4 | Investimentos; Portfólio Global | Muita conta em `views/`; vão para `core/` com teste de equivalência. |
| 5 | Empresas Americanas | |
| 6 | Empresas B3 | |
| 7 | Seleção de FIIs | Maior e mais pesada em conta. |
| 8 | Chats de IA; Configurações completas; desligar o Streamlit | As três abas de Configurações mudam. |

## Configurações (Mapa do App, Documentação, Grau de Confiança)

Regra do CLAUDE.md: mudou estrutura, as três abas mudam **no mesmo PR**.
- Enquanto o Streamlit estiver ligado e for o menu oficial, as telas novas não
  entram nas três abas (o app oficial não mudou). Cada PR de etapa diz isso.
- Na etapa 8, quando o menu oficial passar a ser o React, as três abas são
  reescritas para descrever o app novo, e `tests/test_configuracoes_sincronizadas.py`
  é adaptado.

## Riscos

- **Dois sistemas para manter** até a etapa 8. Mitigação: conta única em
  `core/`; correção vale para os dois por construção.
- **Regra repetida no TypeScript** (tom, limiar). Mitigação: tom sempre decidido
  em Python; revisão de cada etapa procura isso.
- **Telas gigantes** (5,6 mil linhas): o risco é a etapa virar semana. Mitigação:
  cada tela grande quebra em sub-etapas por aba, cada uma com PR próprio.
- **Escrita** (etapa 3): erro aqui corrompe dado real. Mitigação: desenho de
  segurança e teste de equivalência dos lançamentos antes de ligar.
- **Medição do Streamlit** ainda pendente (depende do `.env` do usuário).

## Execução

Branch `feat/app4-web-base`, empilhada sobre `feat/piloto-web-dashboard` (#842).
Se o #842 for mesclado antes, a branch é rebaseada na `main`. Um PR por etapa
(ou sub-etapa), em rascunho até o CI passar; merge segue a regra do CLAUDE.md
(CI verde e revisão do Codex fechada no último commit).
