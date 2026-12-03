# IPCA Pessoal v2 — cesta manual de subitens

## Intenção

Adicionar uma sétima aba ao Controle Financeiro para estimar a variação de preços
de uma cesta de subitens escolhida e ponderada manualmente pelo usuário. A v1
(`core/ipca_pessoal.py`) permanece intocada como baseline de regressão.

## Limites e decisões

- O motor v2 é puro e só consome catálogo, série e snapshot recebidos; nunca usa
  rede, banco, gastos ou LLM.
- O catálogo é um artefato público congelado da tabela SIDRA 7060, variável 66
  para pesos e variável 63 para variações. Seu formato é canônico, gzip com
  `mtime=0`, e é versionado por competência.
- O snapshot pessoal é imutável, canônico e identificado pelo SHA-256 do
  conteúdo. Pesos são participações do orçamento mapeado no mês-base e são
  normalizados para somar um; não há padrão uniforme.
- A persistência remota só é proposta em migration aditiva com RLS por dono,
  política de tamanho e rollback documentado. Nenhuma migration é executada
  nesta tarefa. O repositório usa SQL parametrizado e a contingência local só
  opera com chave de criptografia provida em variável de ambiente.
- A ausência de variação publicada nunca vira zero: zero é apenas o valor
  publicado `"-"`; `".."` e `"X"` são ausência. Resultado parcial traz
  intervalo de incerteza, cobertura e motivo explícito.
- O teste de identidade é pré-registrado para base dezembro/2021, Brasil, com
  calibração 2022, teste 2023–2024 e tolerância de 0,01 p.p. Sem fixture de
  folhas públicas, ele deve pular de modo explícito, sem alegar identidade.

## Arquitetura

`core/ipca_pessoal_v2/catalogo.py` representa e valida o catálogo local;
`snapshot.py` cria/serializa snapshots e define os adaptadores de persistência;
`motor.py` calcula o Laspeyres por duas formulações equivalentes. O coletor em
`scripts/coletar_catalogo_sidra.py` é o único componente que acessa o SIDRA.
`views/controle_ipca_pessoal_v2.py` apenas orquestra formulário, leitura do
catálogo, snapshot e apresentação.

## Abordagens consideradas

1. Estender a v1: descartada, pois altera o baseline e mistura gasto observado
   com cesta declarada.
2. Guardar catálogo e snapshots somente no banco: descartada, porque a tela
   precisa funcionar de modo explícito sem rede e o Supabase está quase cheio.
3. Namespace v2 separado com catálogo local e adaptador de persistência:
   escolhido para preservar a v1, isolar a matemática e manter a origem pública
   reproduzível.

## Não objetivos

- Não medir inflação efetivamente paga, nem sugerir investimentos.
- Não imputar valores ausentes, mudar a cesta existente ou executar migration.
- Não publicar, enviar dados financeiros, fazer push ou consultar despesas
  privadas.
