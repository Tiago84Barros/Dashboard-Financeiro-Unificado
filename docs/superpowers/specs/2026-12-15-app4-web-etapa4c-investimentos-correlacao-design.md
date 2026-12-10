# App4 web, etapa 4c: Investimentos, Correlação entre ativos — desenho

Última seção da aba Dashboard de Investimentos que ainda está no Streamlit
(🧬 Correlação entre ativos, `views/investimentos.py`, linhas ~2250–2406).
Depois dela a aba Dashboard fica inteira na web e a nota "Correlação entre
ativos ainda está no Streamlit." sai.

## O que a seção mostra hoje (Streamlit, a referência)

1. Título "Correlação entre ativos", subtítulo "Retornos dos ativos negociáveis
   para medir a força da diversificação".
2. Três cartões: Dependência ponderada (média de |corr.| ponderada pelos pesos),
   Maior positiva e Inversa mais forte (o par, os meses e o intervalo 95%; tom
   neutro quando o intervalo cruza o zero).
3. Detalhe técnico quando algum par tem intervalo 95% cruzando o zero.
4. Mapa de calor da matriz (-1 a +1, escala de `design/tema_canvas.py`).
5. "Relações entre os pares", abas Positivas / Inversas / Independentes, oito
   pares cada (Par, Correlação, Observações, Intervalo 95%, Leitura), e a
   legenda do intervalo 95% (`core.glossario.INTERVALO_95_CORRELACAO`).
6. Aviso "Fora da matriz de correlação: …" (até 12 nomes).
7. Legenda "Correlação de Pearson sobre retornos mensais; janela …".
8. Detalhe técnico da metodologia (fonte, moeda-base, faixa de observações,
   mínimo exigido, cobertura, câmbio).
9. Aviso "Sem câmbio histórico e fora da matriz de correlação: …".
10. Sem matriz: aviso "Não há séries suficientes…" e a legenda "Esta análise
    não está disponível no momento."

Os dados vêm de `_build_corr_data`: yfinance (até 28 símbolos, mais USDBRL=X),
PU do Tesouro pela curva oficial, e o banco (`asset_quotes`, depois
`portfolio_position_snapshots`) como reserva. Cache de 3600 s.

## Desenho

**Função única no `core/`.** Módulo novo `core/investimentos_correlacao.py`
recebe a carga de preços (`_yf_symbol_for_pos`, `_eh_tesouro`,
`_com_fracionario`, `_preco_por_ticker_base`, `_pu_tesouro`,
`_juntar_pu_tesouro`, `_load_corr_precos_db`, `_load_corr_precos`,
`_build_corr_data`) sem o cache do Streamlit, e a conta da seção (pares,
grupos, cartões, legendas, cobertura, janela, metodologia, avisos). A view
continua com os nomes antigos como embrulhos finos: o cache
`user_cache_data(ttl=3600)` fica nela, e os testes que trocam
`view._pu_tesouro` e `view._load_corr_precos` seguem valendo porque o embrulho
passa essas funções ao núcleo na hora da chamada.

Os textos com número saem do núcleo com o separador decimal como parâmetro:
o Streamlit pede ponto (igual a hoje, letra por letra); a API pede vírgula,
como o resto da web.

**API.** `GET /api/investimentos/correlacao` devolve:

- `titulo`, `subtitulo`;
- `matriz`: `{ativos: [...], valores: [[número | null]]}` ou `null`;
- `escala`: `{claro: [[pos, cor]], escuro: [[pos, cor]]}`, lida de
  `design/tema_canvas.py` (fonte única das cores);
- `kpis`: três cartões com `valor` cru, `detalhe` pronto e `tom` decidido no
  Python;
- `detalhe_ic`: texto do detalhe técnico dos intervalos que cruzam o zero, ou
  `null`;
- `relacoes`, `grupos` (três, com até oito pares cada: `par`, `correlacao`,
  `observacoes`, `intervalo`, `leitura`), `ajuda_intervalo`,
  `legenda_intervalo`;
- `legenda_janela`, `metodologia`;
- `avisos` (fora da matriz, sem câmbio);
- `vazio`: o texto "Não há séries suficientes…" quando não há matriz, e
  `indisponivel` com "Esta análise não está disponível no momento.".

Cache próprio na API: o resultado da carga de preços por
`(symbol_map, period, tesouro)`, 3600 s, com trava (o mesmo padrão do
`_macro_trava`). Carteira que não carrega: 503, como as outras rotas. Falha
inesperada na montagem: 503 com "Não foi possível montar a correlação entre
ativos.".

**Web.** Componente novo do kit `MapaCalor` (grade de células com cor
interpolada entre as paradas da escala; as duas escalas, clara e escura, vão
como variáveis CSS na célula, e o tema decide qual vale; o texto da célula
escolhe a cor que contrasta). `Correlacao.tsx` com `CarregaDados` próprio (a
carga é lenta e não pode segurar o resto da aba), cartões, `Abas`
(`nome="pares"`), `Tabela`, `Avisos` e dois "Detalhe técnico". Entra no
`Dashboard.tsx` depois de `<Macro />`; a nota de fim de aba sai do payload e
da tela.

## Mudanças de layout (permitidas, registradas no PR)

- Número com vírgula decimal (cartões, células, intervalo, cobertura).
- Matriz desenhada de cima para baixo na ordem das colunas (o Plotly punha a
  primeira linha embaixo).
- Cor do texto da célula escolhida pelo contraste (o Plotly usava branco nos
  dois temas).
- Avisos da seção juntos no fim dela.

## Correção junto

`_corr_pairs` quebrava (`KeyError` em `sort_values`) quando a matriz existia
mas nenhum par tinha valor. O núcleo devolve tabela vazia, e a seção mostra o
mapa sem cartões nem abas, que é o que o código já previa.

## Fora do escopo

As três abas de ⚙️ Configurações não mudam: o menu oficial ainda é o
Streamlit, e a estrutura dele não muda.
