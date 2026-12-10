# App4 web, etapa 3e: Controle Financeiro, aba IPCA Pessoal v2 (só leitura)

Data: 2026-12-12. Segue `docs/app4_web_nova_tela.md`, o desenho geral
`2026-12-08-app4-web-migracao-design.md` e o da etapa 3d
(`2026-12-11-app4-web-etapa3d-controle-financeiro-cartao-design.md`).

## Escopo

- Entra: a aba **🧺 IPCA Pessoal v2** em leitura, com o que
  `views/controle_ipca_pessoal_v2.py` mostra na aba "📊 Resultados":
  1. Título, legenda e **aviso β** ("Validação da reconstrução … pendente").
  2. **3 KPIs**: IPCA Pessoal (acumulado), IPCA Oficial (acumulado, nos mesmos
     meses da cesta) e Diferença em p.p.
  3. Legenda da janela ("Janela: MM/AAAA a MM/AAAA"), do início da vigência ao
     último mês calculado. O acumulado do motor começa na vigência, não no mês-base;
     a legenda do Streamlit, que mostrava o mês-base, foi corrigida junto.
  4. **Série mensal**: acumulado da cesta pessoal (Streamlit) e, melhoria de
     layout permitida (10/12/2026), o acumulado oficial nos mesmos meses
     (o Streamlit deixou essa linha comentada como "placeholder").
  5. **Metodologia** ("Como os números são calculados", limitações) e o
     **pré-registro** da validação de identidade, ambos recolhidos.
- Fica no Streamlit (a aba web avisa): o formulário "📝 Criar/Atualizar cesta"
  (grava `public.ipca_pessoal_v2_snapshots`; etapa de escrita) e os dois blocos
  que a própria view Streamlit ainda deixa como "será exibido aqui" (decomposição
  por subitem e comparação de pesos): não existem, não migram.
- Fora, por decisão do usuário (09/12/2026): o IPCA Pessoal v1.

## Fonte e identidade

- **Catálogo SIDRA 7060**: `data/public/ipca_catalogo.json.gz`, arquivo público
  do repositório (dado do IBGE). Sem ele a aba não tem base: `TelaIndisponivel`
  (503). O Streamlit mostra um erro; a web mostra o aviso padrão de falha.
- **Cesta do dono**: a mais recente (`max(created_at, sha256)`) entre as cestas
  de `settings.OWNER_USER_ID`, lidas por `RepositorioSnapshotsIpca.listar`
  (remoto `SELECT` + cofre local criptografado quando há chave). Só leitura:
  `salvar`/`reconciliar` não são chamados. No Streamlit o dono é o usuário
  logado; o app web local é de um dono só, como o Cartão (3d).
- Modo demonstração (`MOCK_MODE`): não lê banco; estado `sem_cesta` com selo de
  demonstração.

## Regras que saem da view para `core/ipca_pessoal_v2/painel.py`

Módulo novo, sem Streamlit. A view passa a importá-las (função única, regra dos
gêmeos); o corpo da view e os testes existentes (`_acumulado_oficial`,
`_inicio_vigencia`) seguem valendo.

| Função/constante | Origem |
|---|---|
| `AVISO_BETA`, `EXPLICACAO_3_DEGRAUS` | textos da view, verbatim |
| `acumulado_oficial(catalogo, competencias)` | `_acumulado_oficial`, reescrita com o mesmo resultado (testes de equivalência) |
| `resumo_do_resultado(resultado, catalogo)` | KPIs, linha oficial e janela, antes calculados à mão na view; a view e a API usam a mesma função |
| `catalogo_do_calculo(catalogo, snapshot)` | a regra de `catalogo.com_sha(...)` inline em `render_ipca_pessoal_v2`; devolve `None` se o catálogo não confere |
| `serie_variacoes(catalogo)` | dict inline da view |
| `cesta_mais_recente(cestas)` | regra de `_cesta_salva` |
| `catalogo_publicado_estrito()` | `_carregar_catalogo_publicado` sem engolir erro; a view chama e devolve `None` na falha |
| `cestas_do_dono_estrito(user_id)` | repositório com `SELECT` apenas, em modo estrito (`listar(..., estrito=True)`): banco fora levanta erro mesmo com o cofre local configurado (a view segue com o `_obter_repositorio` tolerante, que precisa do cofre para gravar) |

`_somar_meses`/`_inicio_vigencia` ficam na view: só o caminho de escrita as usa.

## API

`GET /api/controle-financeiro/ipca-pessoal-v2` (sem parâmetros). Resposta:

```
{ meta: {fonte_rotulo, fonte_tom},
  estado: "ok" | "sem_cesta" | "cesta_indisponivel" | "aguardando_ibge"
        | "catalogo_diferente" | "sem_pontos",
  mensagem: {texto, tom} | null,                     // null só em "ok"
  aviso_beta: str, explicacao: str, preregistro: {...},
  ultimo_ibge: "AAAA-MM-01",
  cesta: {base, valid_from, criada_em, n_subitens} | null,   // sem os pesos
  janela: {inicio, fim} | null,
  kpis: {pessoal: {valor, tom}, oficial: {valor, tom}, diferenca: {valor, tom}} | null,
                                                     // valor em fração (0,0123 = 1,23%); null = N/D
  serie: [{competencia, pessoal, oficial}],          // acumulado em fração, nos mesmos meses
  avisos: [str] }
```

Estados: `sem_cesta` (nenhuma cesta guardada, ou modo demonstração);
`cesta_indisponivel` (leitura das cestas falhou ou `OWNER_USER_ID` ausente:
**nunca** vira "sem cesta"; leva um aviso); `aguardando_ibge` (o último mês do
IBGE é anterior ao início da vigência da cesta); `catalogo_diferente` (o
catálogo não confere com o da cesta: "Crie uma nova cesta"); `sem_pontos` (o
motor rodou e não devolveu nenhum mês: "Nenhum ponto calculado."). Cada estado
fora de `ok` leva `mensagem` com o texto do Streamlit e o tom (`info` em
`sem_cesta` e `aguardando_ibge`; `alerta` nos demais). Erro no cálculo do
motor → `TelaIndisponivel`. `diferenca.valor` = `pessoal − oficial`, `null` se
qualquer um faltar; `diferenca.tom` é `alerta` se positiva, `positivo` se zero
ou negativa e `info` se `null`. `pessoal.tom` e `oficial.tom` são `info`. `serie[i].oficial` = acumulado oficial até o mês `i`
(`null` se faltar mês do IBGE); `pessoal` = `acumulado` do ponto (`null` quando
o mês tem lacuna). Números crus; a formatação pt-BR é do front.

## Front

Nova aba no registro de seções (`SECOES`: `ipca_pessoal_v2` passa a
`disponivel=True`). Componente `IpcaPessoalV2.tsx` e filhos em
`web/src/telas/controle_financeiro/`: selo de fonte, aviso β em destaque,
mensagem por estado (texto igual ao do Streamlit; "criar cesta" aponta para o
Streamlit), 3 `KpiCard`, legenda da janela, `GraficoLinha` (Sua cesta × IPCA
oficial, em %), `<details>` de metodologia (mini-renderizador de texto simples
do kit) e de pré-registro (JSON). Sem filtros.

## Testes e conferência

- Núcleo: movidas com o mesmo resultado (mesmos testes da view seguem passando) + testes dos
  estados e da cesta mais recente.
- Payload: um teste por estado; **equivalência** com o cálculo da view (mesmo
  catálogo e cesta sintéticos → mesmos KPIs e mesma série que
  `calcular_laspeyres` + `acumulado_oficial`).
- HTTP: 200 em cada estado, 503 com catálogo ausente.
- Front: um teste por estado e dos formatadores; `npx tsc -b`, lint, `npm test`, build.
- **Dado sintético apenas** (repositório público): catálogo e cesta de teste
  montados nos testes; nada de cesta real em PR, fixture ou captura de tela.
- Configurações (Mapa do App, Documentação, Grau de Confiança) **não mudam**
  enquanto o Streamlit é o menu oficial; o PR diz isso.

## Layout

Liberdade de layout (10/12/2026) usada em: linha do IPCA oficial no gráfico;
metodologia e pré-registro recolhidos. Registrado em `docs/app4_web_conferencia.md`.
