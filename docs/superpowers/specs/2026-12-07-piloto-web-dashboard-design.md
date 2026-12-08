# Piloto "web": Dashboard Geral em React + API

Data: 2026-12-07. Status: desenho aprovado pelo usuário, plano ainda não escrito.

## Objetivo

Provar, com uma tela só, se vale migrar o app4 do Streamlit para um front em
React no estilo Lovable (gráficos animados, interação rápida). A tela piloto é o
**Dashboard Geral** (`views/dashboard_geral.py`, rota `dashboard_geral`).

Não é objetivo: substituir o Streamlit, migrar outras telas, publicar na
internet, mexer em regra de negócio.

## Decisões já tomadas

| Tema | Decisão |
|---|---|
| Tela piloto | Dashboard Geral (só leitura, cheia de gráficos) |
| Quem constrói o visual | Claude, em React, dentro do repositório |
| Onde roda | Só na máquina do usuário (`127.0.0.1`); sem deploy nesta etapa |
| Streamlit | Continua intacto e é a referência dos números |

## Arquitetura

```
web/  (React + Vite + Tailwind + shadcn + Recharts)
  └─ GET http://127.0.0.1:8000/api/dashboard
api/  (FastAPI, só localhost)
  └─ chama core/* (get_visao_geral, get_carteira, get_cashflow_mensal, ...)
core/ (inalterado)
```

- `api/` é uma camada fina: monta um JSON único a partir das funções que
  `views/dashboard_geral.py::render` já chama. **Nenhuma conta é copiada**: onde
  a view faz uma conta própria (ex.: `mes_parcial_ate`, `_rotulo_do_periodo`,
  `_n_efetivo`, `_split_br_ext`), a conta sobe para `core/` (ou para um módulo
  sem Streamlit) e as duas telas passam a chamar a mesma função
  (regra "gêmeos" do CLAUDE.md).
- `web/` só desenha. Sem regra financeira no TypeScript.
- Dono dos dados: fora do Streamlit, `settings.OWNER_USER_ID` cai no
  `OWNER_USER_ID` do `.env` (`core/user_context.py::current_owner` sem
  `ScriptRunContext`). Serve ao piloto local de um usuário só. Login por conta
  fica fora do escopo.
- Pontos que ainda leem `st.session_state` (ex.: `visiveis_da_sessao`) precisam
  de um equivalente sem Streamlit na API; no piloto, todas as seções visíveis.

## Escopo da tela

Entra: cabeçalho (período, fonte dos dados), grade de KPIs, histórico de 6
meses, despesas por categoria do ano, comparativo ano a ano, raio-X da carteira
(classes, Brasil × exterior, maiores posições, evolução), aviso de itens fora do
patrimônio por falta de câmbio, tema claro e escuro.

Fica fora (v2): cards de resumo por módulo, carteiras recomendadas (B3, EUA,
FIIs), portão de inteligência, ocultar seções por conta.

## Contrato da API

Um endpoint, `GET /api/dashboard`, devolve JSON com: `meta` (período, fonte,
`data_source`, parcial até), `kpis`, `historico_6m`, `categorias_ano`,
`ano_a_ano`, `raio_x` (`classes`, `br_ext`, `top_posicoes`, `evolucao`) e
`avisos`. Fonte que falha vem nomeada em `avisos`, nunca some (regra do
projeto). Número vem formatado só no front; a API manda valor bruto.

## Segurança e dados

- A API escuta só `127.0.0.1`; CORS libera só a origem do Vite local.
- O repositório é público: nenhum dado real em código, fixture ou PR. Testes
  usam dados sintéticos (ou `MOCK_MODE`).
- Nenhuma escrita no banco. Nenhuma credencial nova.

## Testes e critérios de sucesso

- Teste de equivalência: para a mesma entrada, os números do JSON são iguais aos
  que o Streamlit mostra (KPIs, histórico, categorias, ano a ano).
- Teste da API com dados sintéticos (FastAPI `TestClient`).
- Medição lado a lado: tempo até a tela útil e tempo de resposta a um clique
  (trocar período/aba), Streamlit × web.
- Revisão visual do usuário: o visual é o que ele queria?

## Fora de escopo e riscos

- Dois sistemas para manter se o piloto seguir; decisão após a medição.
- Hospedagem, login por conta e acesso ao armazém local em produção continuam
  sem solução; viram etapa própria se o piloto for aprovado.
- Configurações (Mapa do App, Documentação, Grau de Confiança): o piloto não
  entra no menu do Streamlit, então as três abas não mudam. Dizer isso no PR.

## Execução

Branch nova, separada de `fix/ipca-pessoal-ajustes`. Pastas novas: `api/`,
`web/`. Nenhum arquivo existente de `views/` é removido.
