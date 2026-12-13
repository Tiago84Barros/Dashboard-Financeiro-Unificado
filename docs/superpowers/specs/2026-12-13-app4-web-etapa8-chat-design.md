# App4 web — etapa 8: chats de IA (desenho)

Data: 13/12/2026. Continua `2026-12-08-app4-web-migracao-design.md`, que exige
desenho próprio para qualquer escrita (POST) na API local.

## Decisão do usuário

Os chats da web **gravam o histórico**, como no Streamlit: 30 dias, em
`user_settings.extra_settings["app4_private_chats_v2"]` (`core/chat_repository.py`).
É a única escrita da API. Salvar carteira, preço médio, alocação-alvo e
restaurar versões seguem fora.

## Escrita segura

1. **Token local.** `api/seguranca_escrita.py` gera `TOKEN = secrets.token_urlsafe(32)`
   a cada partida da API. O front lê em `GET /api/chat/token` e manda no cabeçalho
   `X-App4-Token`. A comparação usa `secrets.compare_digest`; token errado ou
   ausente é 403. A rota do token recusa `Origin` fora de `ORIGENS_LOCAIS`
   (um site de fora não lê o token: o CORS barra a leitura e a rota recusa a
   origem).
2. **CORS.** `allow_methods=["GET", "POST"]` e
   `allow_headers=["Content-Type", "X-App4-Token"]`, só para as origens do Vite.
   O cabeçalho próprio força o preflight: um formulário de outro site não
   consegue mandar o POST.
3. **Só rotas de chat escrevem.** Teste percorre `app.routes`: todo POST mora em
   `/api/chat/` e depende de `exigir_token`.
4. **Corpo validado.** Pydantic: `pergunta` de 1 a 4000 caracteres,
   `valores_reais: bool = False`. Campo a mais é recusado (`extra="forbid"`).
5. **Identidade do servidor.** O dono vem de `settings.OWNER_USER_ID`, como nas
   outras rotas; o cliente nunca manda usuário. A assinatura da conversa sai dos
   tickers que o servidor leu, nunca do cliente.
6. **Histórico limpo.** Mensagens passam por `core.chat_memory._sanitize`
   (só `user`/`assistant`, texto, 40 mensagens, 12 mil caracteres cada).
   Pergunta sem resposta não é gravada. Turno respondido que o banco não
   guardou (leitura ou gravação falhou) fica em memória do processo, como a
   sessão do Streamlit, e entra na próxima pergunta até uma gravação dar certo.
7. **Sem segredo na resposta nem no log.** Falha vira texto fixo em português.
   O log `api` leva só a classe do erro: a exceção do banco carrega os
   parâmetros do SQL, que são a própria conversa.
8. **Mesmo crédito do Streamlit.** O pedido roda marcado por
   `core.llm_b3.pedido_interativo`: o Claude atende o chat da web como atende
   quem está na tela do Streamlit. Rotina e job nunca usam a marca.

## Uma regra, dois caminhos

`core/chat_carteira_fluxo.py` passa a ser o ponto único do chat da carteira:
sugestões, placeholder, título, `com_veredito`, `responder` e o contexto da
Visão Geral (`contexto_geral`) e o veredito da carteira
(`vereditos_da_carteira`, com o analisador injetado). O Streamlit
(`design/chat_carteira.py`, `views/investimentos.py`) e a API chamam as mesmas
funções. O contexto segue a premissa máxima: `bloco_contexto_mercado` e a
varredura do armazém (`bloco_detalhe_armazem`) entram iguais nos dois.

O chat de cada classe (Ações, FIIs, Tesouro, Exterior) usa `contexto_classe`,
também em `core/chat_carteira_fluxo.py`: o contexto da classe
(`build_carteira_classe_context`), o bloco de mercado dos ativos da classe e a
varredura do armazém do universo dela (ações → B3, FIIs → FII, exterior → EUA;
o Tesouro não tem universo no armazém). O Streamlit
(`views/investimentos.py::_bloco_analise_classe`) e a API montam os insumos da
mesma forma: o Tesouro leva médias, macro e lotes e não leva veredito; as outras
classes levam valuations, banco e fundamentos; todas levam os documentos.

## Rotas (`{classe}` = geral, acoes, fiis, tesouro ou exterior)

- `GET  /api/chat/carteira/{classe}` — título, sugestões, placeholder, o texto de
  espera (`ESPERA`, o mesmo do spinner do Streamlit), se há provedor e quantas mensagens a memória guarda (`lembradas`). O texto salvo
  não volta para a tela: como no Streamlit, a memória alimenta a LLM, e a tela
  mostra só as mensagens da visita.
- `POST /api/chat/carteira/{classe}/mensagem` — pergunta → resposta, aviso de
  ancoragem, aviso de memória e a nova contagem.
- `POST /api/chat/carteira/{classe}/limpar` — apaga a conversa.

Classe fora da lista dá 422. A chave da conversa é a do Streamlit
(`chave_da_conversa(classe, tickers)`), então a conversa é a mesma nos dois.
O botão "Gerar dossiê da classe" fica para um PR próprio.

Os outros chats (controle financeiro, cartão, ativo,
portfólios B3/EUA/FII/global) entram um PR por tela, pelas mesmas peças.

## Web

`web/src/lib/api.ts` ganha `postarJson`, que busca o token uma vez e o manda no
cabeçalho. `web/src/kit/Chat.tsx` desenha mensagens com `TextoSimples` (nunca
HTML), sugestões, campo de pergunta, a caixa "enviar valores em reais" e o botão
Limpar. Na Visão Geral e em cada sub-aba de classe ele toma o lugar da nota "o chat
continua no Streamlit", sempre por último. Só é pedido quando a carteira (ou a
classe) tem posições; a nota saiu de todos os payloads da Análise. Uma falha tira a
pergunta da conversa e devolve o texto à caixa, como o Streamlit, que só grava
o par pergunta–resposta no sucesso.

## Testes

Sintéticos, com LLM e repositório trocados por dublês: nenhuma chamada paga,
nenhuma escrita no Supabase. Cobrem token (ausente, errado, certo), origem,
corpo inválido, histórico gravado só no sucesso, limpar, e a varredura das
rotas POST.

## Chat do Portfólio B3

O chat "Tire Dúvidas sobre o Portfólio" (Empresas B3 → 🧠 Avaliação de Portfólio)
usa as mesmas peças. A regra mora em `core/chat_portfolio_b3_fluxo.py`: o contexto
(`contexto`, que junta carteira, fundamentos, documentos da pergunta, bloco de
mercado, conjuntura e veredito do portão) e a resposta (`responder`) são os mesmos
para o Streamlit e para a API, e a chave da conversa é `chave_conversa(model)`.
Rotas em `/api/chat/portfolio-b3` (GET, POST `mensagem`, POST `limpar`); sem
carteira salva válida o POST dá 503. A web mostra o chat por último na aba, só com
a carteira em estado `ok`, sem a opção de reais. Os gráficos que a IA pede ficam no
Streamlit; a web mostra só o texto.

## Chat do Portfólio EUA

O chat "Tire Dúvidas sobre o Portfólio" (Empresas Americanas → 🧠 Avaliação de
Portfólio) segue o mesmo molde. A regra mora em `core/chat_portfolio_eua_fluxo.py`:
`contexto(model, state, macro, pergunta)` junta a carteira salva, o portão, a camada
ampla do universo americano, a conjuntura e o veredito do portão; `responder` confere
a resposta e mede a ancoragem; a chave é `chave_conversa(model)` (prefixo `apus`).
Rotas em `/api/chat/portfolio-eua` (GET, POST `mensagem`, POST `limpar`). O corpo do
POST leva, além da pergunta, o `cenario` macro da aba (os controles que estão no
endereço; vazio = cenário observado), conferido pela mesma `validar_escolha` da
avaliação: chave desconhecida ou valor fora da faixa dá 422. A análise qualitativa
por LLM fica no Streamlit; na web o contexto diz que ela não foi executada, como a
tela do Streamlit diz antes de rodar. A web mostra o chat por último na aba, só com
a carteira em estado `ok`.

## Chats do Controle Financeiro

Dois chats, um PR. O "Analista Financeiro Pessoal" fica por último na aba Análises;
o "Analista Financeiro do Cartão", por último na aba Cartão, depois da tabela de
lançamentos. A regra dos dois mora em `core/chat_controle_financeiro_fluxo.py`:
textos, chaves da conversa (`chave_pessoal(ano, mes, fonte)` e
`chave_cartao(df, rotulo_do_filtro)`), contexto (`contexto_pessoal`,
`contexto_cartao`, ambos com o bloco de mercado) e resposta (`responder_pessoal`,
`responder_cartao`). O Streamlit e a API chamam as mesmas funções. As contas do
cartão que a tela usava (assinaturas, evolução das compras) foram para
`core/cartao_credito.py`, e os filtros da aba para `api/controle_financeiro_payload.py`
(`filtros_da_tela`, `aplicar_filtros_cartao`), que a rota da aba e o chat dividem.

Rotas:

- `/api/chat/controle-financeiro?ano=&mes=` (GET), POST `mensagem` com
  `{ano, mes, pergunta}`, POST `limpar` com `{ano, mes}`.
- `/api/chat/cartao-credito` (GET com os filtros da aba na query), POST `mensagem`
  com os filtros e a pergunta, POST `limpar` com os filtros. Chave a mais dá 422.
  Sem lançamento no filtro, o GET devolve `tem_posicoes: false` e o POST dá 503.

Filtro novo é conversa nova, como no Streamlit: a chave da conversa leva o filtro.
A web não mostra os gráficos que a IA pede; mostra só o texto.

## Configurações

As três abas não mudam enquanto o Streamlit é o menu oficial.
