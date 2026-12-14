# Plano: Open Finance no app4 (gastos diários)

Status: **aprovado o plano grátis (Meu Pluggy) em 14/12/2026; PR 1 em andamento.**
Nada vai para a `main` sem aprovação do dono. Data do plano: 13/12/2026.

## 1. Provedor

| | Pluggy (Meu Pluggy) | Belvo |
|---|---|---|
| Uso pessoal | Plano grátis, sem prazo, sem aprovação comercial | Sem plano pessoal; produção sob proposta |
| Limite | 5 conexões ativas, todas do mesmo titular; atualização a cada 24 h | — |
| Custo de produção comercial | ~R$ 2,5 mil/mês (relato informal) | ~R$ 6 mil/mês (relato informal) |
| Sandbox | grátis | grátis |

**Escolha: Pluggy, via conector Meu Pluggy.** Belvo só faz sentido para empresa.

Como funciona o Meu Pluggy: o dono conecta os bancos em meu.pluggy.ai (consentimento
Open Finance, feito no app do banco). O app4 cria uma conexão com o conector
"MeuPluggy" e lê contas, cartões e transações pela API. A senha do banco nunca passa
pelo app4.

## 2. Cobertura

A confirmar na hora pela API (`GET /connectors?isOpenFinance=true`) e pelo
dashboard do Meu Pluggy antes do PR 1:

- banco da conta PF e do cartão: aparece na tabela de Open Finance da Pluggy (PF e PJ);
- banco da conta PJ: na doc da Pluggy aparece só como conector **direto** (não Open
  Finance). Pode não estar no Meu Pluggy, e a conta é de outro titular (CNPJ), o que
  pode cair fora do plano grátis. Fica fora da primeira versão; o OFX segue valendo.
- corretoras: fora do escopo (gasto diário é conta e cartão).

## 3. Segredos

- `PLUGGY_CLIENT_ID` / `PLUGGY_CLIENT_SECRET`: só no `.env` local (o repositório é
  público) e, se a API hospedada precisar, nos secrets do host. Nunca no banco,
  nunca em log, nunca em teste (fixture usa valores falsos).
- A API key da Pluggy vale 2 h: gerada a cada sincronização, só em memória.
- `item_id` (a conexão): tabela `open_finance_items`, cifrado com Fernet
  (`cryptography` já está no `requirements.txt`); a chave `OPEN_FINANCE_FERNET_KEY`
  fica no `.env`.
- Sem webhook: exigiria expor uma URL pública. A sincronização puxa os dados.
- Rota web que dispara sincronização: `Depends(exigir_token)`, corpo Pydantic
  `extra="forbid"`, dono de `settings.OWNER_USER_ID`.
- Log diz contagens e status, nunca descrição, valor ou número de conta.
- Consentimento Open Finance expira (até 12 meses): a tela mostra a data e avisa.

## 4. Onde ficam os dados

Supabase medido em 13/12/2026: **500,8 MB** (bytes/1e6), no limite.
`public.transactions` tem 1.677 linhas em 0,81 MB (~480 B/linha). Gasto diário dá
~150 linhas/mês, menos de 1 MB por ano. Cabe, mas não há folga para bruto.

- **Supabase** (o que a tela lê):
  - `public.transactions`: novas linhas com `source='openfinance'` e
    `external_id` = id da transação na Pluggy; índice único
    `(user_id, source, external_id)`. Conta corrente entra no fluxo de caixa;
    cartão entra em conta `credit_card` (fluxo futuro), respeitando a separação já
    existente entre fluxo de caixa e cartão.
  - `public.open_finance_items`: poucas linhas (item cifrado, conector, status,
    última sincronização, validade do consentimento). RLS do dono, como em
    `bank_statement_movements`.
- **Armazém local** (Docker `dfu_warehouse`): o JSON bruto de cada sincronização,
  schema `open_finance_raw`, para auditoria e reprocessamento. Não sobe ao Supabase.
- Antes de aplicar a migration: medir de novo e liberar espaço se preciso
  (candidatas em `supabase-o-que-pode-sair`). Aplicar migration é passo do dono.

## 5. Duplicidade com o que já existe

Hoje a conta entra por PDF (`source='import'`) e o cartão por CSV (`source='csv'`).
Se o Open Finance entrar ao lado, o mesmo gasto aparece duas vezes.
Proposta: a partir de uma **data de corte**, Open Finance é a fonte da conta e do
cartão; PDF e CSV continuam para meses antes do corte e como reserva. A importação
de PDF/CSV passa a recusar datas depois do corte para a conta ligada.
**Decisão do dono.**

## 6. Plano de PR

Cada PR: CI verde, sai de rascunho, espera a revisão do Codex, merge só com o sim
do dono.

1. **Cliente Pluggy, só leitura** — `core/open_finance/` (autenticação, itens,
   contas, transações, paginação, repetição com espera). Script
   `scripts/open_finance_previa.py` imprime contagens sem gravar. Testes com
   respostas falsas. Sem tabela, sem tela.
   Detalhes confirmados na doc da Pluggy: o `itemId` do Meu Pluggy é copiado à
   mão do dashboard (`GET /v2/items` não existe nesse plano), então vai em
   `PLUGGY_ITEM_IDS` no `.env`; transações saem de `GET /v2/transactions`
   (cursor `next`), porque o `GET /transactions` antigo dá 410 em aplicação nova
   e sai do ar em 31/12/2026.
2. **Gravação da conta corrente, sem migration** — mudou em 14/12/2026 depois
   de olhar o banco: `transactions` não tem `external_id`, e toda a lógica do
   cartão (fatura, orçamento, IPCA pessoal) reconhece o cartão importado só por
   `source='csv'`. Então:
   - A conta corrente entra pelo **mesmo caminho do extrato em PDF**
     (`bank_statement_movements` → `transactions` com `source='import'`), com
     `origem_arquivo='open_finance:pluggy'`. Mesma classificação por regras,
     mesma conciliação com lançamento manual, mesma trava de importação.
   - Identidade: o hash da linha sai do id da Pluggy (`pluggy:<id>`), não do
     texto. Se o banco reescrever a descrição, não duplica.
   - Regras que evitam contar duas vezes: só `POSTED`; data de corte obrigatória
     e depois do último extrato em PDF gravado; par provável com lançamento
     manual fica esperando conferência (não grava); falha na conciliação não
     grava nada.
   - Dia da transação no horário de Brasília (UTC-3); meia-noite UTC é "só o dia".
   - Script: `--a-partir-de AAAA-MM-DD` simula; com `--gravar`, grava.
   - Fica para depois: **cartão** (precisa decidir como entra ao lado do CSV),
     tabela `open_finance_items` e **bruto no armazém local**.
3. **Sincronização diária local** — tarefa agendada no PC (como as rotinas de
   vitrine), data de corte e trava na importação PDF/CSV.
4. **Tela na web** — Configurações > Atualização de dados > Open Finance: estado da
   conexão, última sincronização, validade do consentimento, botão "sincronizar
   agora" (com token). Mesmo PR: Mapa do App, Documentação e Grau de Confiança.

## 7. O que depende do dono

- Criar a conta no Meu Pluggy e conectar os bancos (consentimento é dele).
- Pôr as credenciais no `.env`.
- Decidir a data de corte e se a conta PJ fica fora.
- Escolher a data de corte da conta corrente (dia seguinte ao último extrato em PDF).
