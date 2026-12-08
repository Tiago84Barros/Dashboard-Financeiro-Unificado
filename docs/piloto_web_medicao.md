# Piloto web — medição lado a lado

Data: 2026-12-08. Máquina: a do usuário. Dados: sintéticos (MOCK_MODE) em todas as medidas da coluna Web. Navegador: painel interno do app Claude. Web servido pelo Vite em modo de desenvolvimento (sem otimização de produção).

| Medida | Streamlit | Web (React) |
|---|---|---|
| Montar os dados no servidor (mediana, ms) | a medir | 2 (dados sintéticos (MOCK_MODE); 1ª rodada fria: 5) |
| Tempo até a tela útil (mediana de 5, ms) | a medir | 810 (faixa 786–1256; dados sintéticos) |
| Resposta ao clique de tema (mediana de 5, ms) | a medir | 187 (faixa 112–257; dados sintéticos) |

O número de 2 ms só prova que o script roda. Com dados sintéticos ele não diz nada sobre a velocidade real.

A coluna Streamlit ficou sem medida: o app exige login e banco reais, e esta máquina de teste usa dados sintéticos. A comparação justa precisa do `.env` do usuário.

A métrica de clique da spec é "trocar período/aba", mas o piloto não tem esse controle; por isso mediu-se um clique de tema, e a coluna Streamlit deverá ser medida depois com a mesma ação.

Como foi medido no Web: a tela útil é o tempo até aparecer o texto "Patrimônio investido" numa página carregada do zero (5 cargas). O clique de tema é o tempo até o DOM parar de mudar (5 cliques).

## Como repetir com os seus dados
- Copie o `.env` do checkout principal para a pasta do worktree. Ele nunca vai para o git.
- Na raiz do worktree, rode `py -3.12 scripts/bench_piloto_web.py 5` (sem `MOCK_MODE`).
- Troque o número da linha "Montar os dados no servidor" pela mediana que o script mostrar.

## Leitura
- No Web, a tela com todos os gráficos fica pronta em cerca de 0,8 s e o tema troca em menos de 0,3 s, ainda em modo de desenvolvimento e com dados sintéticos. Falta a medida do Streamlit para comparar.

## Revisão visual (do usuário)
- O visual é o que você queria? _sim / não / o que ajustar_
