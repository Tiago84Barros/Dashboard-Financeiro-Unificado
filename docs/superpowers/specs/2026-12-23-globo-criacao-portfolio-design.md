# Globo 3D nas telas de criação de portfólio

Aprovado pelo usuário em 23/12/2026 ("Pode construir").

## Objetivo

Ocupar o vazio abaixo dos botões das telas de criação (EUA, B3, FIIs liquidez e
FIIs integrada) com um globo estilo Matrix que mostra onde ficam as empresas e
liga as que têm algo em comum.

## Comportamento

- **Antes de gerar:** pontos de todas as empresas com lugar conhecido; arcos
  entre empresas do mesmo setor.
- **Gerando:** o globo gira mais rápido ao lado da barra de progresso.
- **Pronto:** só as selecionadas, ligadas entre si, com tamanho pelo peso; o
  globo encolhe para dar lugar ao resultado.
- Abre virado para os EUA ou para o Brasil. Arrasta com mouse ou dedo. Passar o
  mouse no ponto mostra empresa e lugar.
- Tema claro muda as cores. "Menos movimento" do sistema para a rotação.
- Sem WebGL, ou com falha de dado, a tela fica como era.

## Dado

`data/public/globo_empresas.json.gz`, gerado por `scripts/gerar_globo_empresas.py`
e servido por `GET /api/globo/{mercado}` (atrás do login, como as demais).

| Mercado | Lugar | Fonte |
|---|---|---|
| eua | estado ou país do endereço comercial | SEC (`addresses.business`) |
| b3 | município da sede | cadastro de companhias da CVM |
| fiis | estado com mais imóveis do fundo | `market.fii_imoveis` |

`market_us.companies.country` mistura sede e estado de **registro legal**: o lote
de 11/12/2026, de `ingerir_fundamentos_deslistadas_por_cik_us.py`, gravou
`estado_incorporacao`. Para as empresas desse lote o gerador relê o endereço
comercial na SEC; se a SEC não responde, a empresa fica sem lugar.
A marca do lote é `created_at` (desde 11/12/2026, o que cobre cargas futuras);
`updated_at` muda em qualquer UPDATE e não serve.

Sem lugar conhecido, a empresa não ganha ponto e entra na contagem de fora,
que a tela mostra. Vários no mesmo lugar formam um cacho em volta do centro: a
posição dentro do cacho é só arrumação, e a legenda diz isso.

## Peças

- `web/src/kit/globo/mundo.json`: contornos e máscara de terra (Natural Earth).
- `web/src/kit/globo/geometria.ts`: contas puras (esfera, cachos, arcos).
- `web/src/kit/globo/cena.ts`: a cena three.js, sem React.
- `web/src/kit/globo/GloboCena.tsx`: React + cena; carregado sob demanda.
- `web/src/kit/GloboEmpresas.tsx`: porta de entrada (WebGL, dado, legenda).

## Plano

1. Gerador + arquivo + testes Python. 2. Rota + teste. 3. Geometria + testes.
4. Cena e componente + testes do caminho sem WebGL. 5. Quatro telas.
6. Informes de Configurações. 7. Suíte, build e navegador nos dois temas.
