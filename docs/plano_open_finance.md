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
- corretoras: posição e proventos, pela migração 093 (ver etapa 2).

## 3. Segredos

- `PLUGGY_CLIENT_ID` / `PLUGGY_CLIENT_SECRET`: só no `.env` local (o repositório é
  público) e, se a API hospedada precisar, nos secrets do host. Nunca no banco,
  nunca em log, nunca em teste (fixture usa valores falsos).
- A API key da Pluggy vale 2 h: gerada a cada sincronização, só em memória.
- `item_id` (a conexão): `open_finance.config`, esquema privado (ver seção 6, passo 2).
- Sem webhook: exigiria expor uma URL pública. A sincronização puxa os dados.
- Rota web que dispara sincronização: `Depends(exigir_token)`, corpo Pydantic
  `extra="forbid"`, dono de `settings.OWNER_USER_ID`.
- Log diz contagens e status, nunca descrição, valor ou número de conta.
- Consentimento Open Finance expira (até 12 meses): a tela mostra a data e avisa.
- Alerta (24/12/2026): `core/open_finance/saude.py` julga a última linha de cada
  carga em `open_finance.execucoes`. O mesmo texto sai no topo do Dashboard Geral
  e no Telegram (tarefa "DFU - Vigia Open Finance", 8h10). A função grava em
  `contagens.conexao` o estado da conexão e o vencimento do consentimento.
  Medido em 24/12/2026: o vencimento veio nulo nas três conexões do Meu Pluggy.
  Sem essa data não há aviso antecipado; o aviso sai quando a conexão para.

## 4. Onde ficam os dados

> Proposta original de 13/12/2026. O que vale desde 23/12/2026 está na seção 6,
> passo 2: sem `external_id` em `transactions`, sem `open_finance_items` e sem
> bruto no armazém.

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
2. **Carga diária no Supabase** — decisão do dono de 23/12/2026: a carga roda no
   próprio Supabase, não no PC. Substitui os antigos passos 2 (migration com
   `open_finance_items` e bruto no armazém) e 3 (tarefa agendada no PC).
   - `supabase_unificado/schema/092_open_finance_carga.sql`: esquema privado
     `open_finance` (configuração, vínculos, execuções) e agendamento.
   - Horário: 06:00 e 18:00 em Brasília (migração 097, decisão do dono de
     30/12/2026). O horário antigo, 00:30, rodava antes de a Pluggy receber os
     dados da corretora naquela madrugada.
   - `supabase_unificado/functions/open-finance-carga/`: a Edge Function. Publicar
     com `verify_jwt` desligado; ela confere a própria senha, guardada no Vault.
   - Credenciais da Pluggy: segredos da Edge Function (o "host" da seção 3).
     O `item_id` fica em `open_finance.config`, esquema fora da API pública; sem a
     credencial ele não abre nada, por isso não é cifrado.
   - Linhas entram com `source='open_banking'`. O id da Pluggy fica em
     `open_finance.vinculos`, não em `transactions`.
   - Lançamento já feito à mão, por PDF ou por carga anterior é reconhecido e
     vinculado, não duplicado. Lançamento apagado pelo usuário não volta.
   - Modos: `desligado`, `previa` (guarda a proposta e não grava) e `gravar`.
     Mais de `max_novos` lançamentos numa noite trava a gravação.
   - Uma conta e um cartão do banco. Se a conexão trouxer dois do mesmo tipo, a
     carga para e guarda os ids em `execucoes.detalhe`; o escolhido vai em
     `config.pluggy_corrente` ou `config.pluggy_cartao`.
   - Pendente na conta corrente espera o banco lançar. No cartão entra logo, porque
     toda a fatura aberta vem como pendente. O que foi gravado e o banco deixou de
     mandar aparece na contagem `sumidas`; a carga não apaga.
   - Conta a pagar ou a receber prevista no app recebe baixa quando o banco lança o
     mesmo valor: até 1 dia do vencimento, ou até 3 dias se o nome também bater. A
     data passa a ser a do banco. Fora disso, entra como lançamento novo e o previsto
     segue em aberto.
   - Parcelas da mesma compra dividem o `installment_group`: o que o app já tem ou,
     sem ele, o mesmo id que a fatura CSV daria.
   - Lançamento cancelado no app não casa com o do banco. Imposto (IOF, IR) e
     rendimento de aplicação não contam como aporte nem resgate.
   - Id trocado pelo banco só é aceito com o mesmo nome, além do valor e da data.
     Sem o nome, a transação entra como nova e a antiga conta em `sumidas`.
   - Data ou valor que o banco corrige depois é acompanhado, inclusive a fatura
     da compra, só nos campos que ninguém editou no app.
   - Parcelas de cartões com finais diferentes nunca dividem o mesmo grupo.
   - Corretora entra por `open_finance.custodias` (migração 093), uma linha por
     conexão, com modo próprio (`previa` antes de `gravar`). A posição vai para
     `portfolio_position_snapshots` e o provento que falta, para `dividends`.
   - Transferência para corretora é investimento (pedido do dono de 29/12/2026): tipo
     `investment`, categoria "Aporte em Investimento" e descrição "Transferência para
     <corretora>". O banco só diz "mesma pessoa"; quem prova o destino é a corretora
     ligada, com um crédito de transferência de mesmo valor no mesmo dia ou até 5 dias
     depois. Com mais de uma corretora possível, vale a que o texto do banco cita (pelo nome
     próprio: "banco" ou "investimentos" sozinho não cita ninguém); sem
     citação, a escolha olha todas juntas: o maior número de saídas com prova e, depois, o
     menor atraso; o empate fica sem destino. Tarifa, fatura e
     saída devolvida nunca contam; a devolvida depois de gravada como aporte segura o
     crédito dela, para o dinheiro não contar duas vezes. O crédito que já provou um aporte gravado não serve
     para outra saída, e o registro que a Pluggy repete entre páginas conta uma vez.
     Sem essa prova, a linha segue a classificação comum. Se a entrada só aparece
     na corretora depois, a linha é corrigida na carga seguinte (`reclassificadas`),
     menos a que o usuário editou, mesmo durante a carga: ela trava as linhas antes de ler. Corretora que não responde conta em
     `corretoras_sem_leitura` e não segura a carga do banco.
   - A mesma corretora ligada duas vezes na Pluggy só pode ter uma linha.
   - Papel que a última Posição da B3 (com o nome da corretora) mostra também em
     outra corretora fica de fora, com o total da B3. Limite: a B3 detalhada não
     diz a corretora, então compra feita em outra depois dessa Posição não é vista.
   - Papel que a última linha de outra corretora ligada ainda mostra com cotas também
     fica de fora. Zerada lá, foi vendido, e a posição daqui entra. Aluguel tomado em
     outra corretora é dívida e não conta como cota.
   - O provento casa pelo ticker-base: o fracionário e o lote padrão são o mesmo papel.
     O fundo que a B3 grava no ticker genérico `CFF` é reconhecido pelo código no nome.
     As cópias do mesmo pagamento (B3 e XP, por exemplo) casam com um crédito só.
     Vale nos dois sentidos: extrato importado depois da carga também não repete o
     crédito já gravado, nem com o código fracionário.
   - A declaração de IRPF usa a foto de dezembro do Open Finance. Ela não traz o
     custo: ele vem do último extrato antes dela, de qualquer mês, e só com a mesma
     quantidade.
   - Ação, FII e ETF só entram zerados com prova. A corretora já escondeu papel que o
     dono não vendeu. Valem duas provas:
     - os negócios da Pluggy (`/investments/{id}/transactions`, `BUY` e `SELL`) feitos
       depois de uma das últimas fotos levam as cotas a zero. A recompra desconta a venda;
     - uma foto da B3 mais nova traz a classe do papel e não mostra mais o papel. Sem a
       classe, a aba pode ter faltado no arquivo, e a foto não prova nada.

     A prova fica no zero gravado (`source_id` terminado em `-vendida` ou `-encerrada`)
     e vale até o papel voltar, mesmo que a leitura dos negócios falhe depois.
     Sem prova, as últimas cotas e o último valor vistos se repetem na foto do dia
     (`-mantida`, contagem `posicoes_mantidas`), e o zero antigo sem prova é apagado se
     os negócios foram lidos. Papel que some no mesmo dia em que foi visto fica com a
     linha de visto. O alerta do Open Finance (painel e Telegram) diz quantos papéis
     estão assim e desde quando (`mantidas_desde`). Foto da B3 mais nova que ainda mostra o papel vale no lugar da
     linha mantida: a linha mantida e o zero que a esconderiam são apagados. A exceção é
     o papel ainda devido em aluguel, que segue com as cotas mantidas aqui. Título, fundo e direito de subscrição vencem ou caducam: neles,
     sumir continua sendo sair.
     Limites: papel que troca de código some sem venda, e o código antigo fica junto do
     novo até a próxima Posição da B3. Venda no mesmo dia da única foto não prova saída.
     Compra que a foto pode não ter mostrado também precisa ser coberta pelas vendas.
     Transferência recebida conta como compra.
     Papel que era o único da classe na B3 também não sai pela foto dela.
   - Papel vendido entra zerado a cada carga. O zero para quando outra fonte mostra o
     papel mais de cinco dias depois da saída: são cotas de outra corretora. Antes
     disso a B3 ainda pode mostrar a venda sem liquidar.
     Vender as cotas e seguir devendo o papel em aluguel também zera as cotas.
   - A primeira carga de proventos alcança 365 dias; `inicio_proventos` passa a ser
     a data que ela leu de fato.
   - Papel sem quantidade ou sem valor segura a foto do dia inteira. Papel vivo sem
     código também, se outro sumiu na mesma carga: podem ser o mesmo.
   - Papel sem classificação usa o tipo da última foto; não vira venda.
   - Provento que volta com outro id herda a decisão antiga e não entra de novo.
   - Crédito que a corretora corrige (valor, data ou quantidade) é corrigido aqui e no
     app, menos a linha que o usuário editou ou que veio de outra fonte.
   - Tudo o que a corretora informou como provento fica em `open_finance.proventos`,
     que alimenta a aba Proventos Rico.
   - `regras_cartao.mjs` é gerado: mudou `core/card_categorization.py`, rode
     `python scripts/gerar_regras_open_finance.py`.
3. **Trava na importação PDF/CSV** para datas depois do corte. Pendente.
4. **Tela na web** — Configurações > Atualização de dados > Open Finance: estado da
   conexão, última sincronização, validade do consentimento, botão "sincronizar
   agora" (com token). Mesmo PR: Mapa do App, Documentação e Grau de Confiança.

## 7. O que depende do dono

- Criar a conta no Meu Pluggy e conectar os bancos (consentimento é dele).
- Pôr as credenciais nos segredos da Edge Function e informar o `item_id`.
- Decidir a data de corte e se a conta PJ fica fora.
- Aplicar a migration no Supabase e liberar espaço, se faltar.
