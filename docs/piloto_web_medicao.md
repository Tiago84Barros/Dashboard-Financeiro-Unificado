# Piloto web — medição lado a lado

Data: 2026-12-08. Máquina: a do usuário. Dados: dados sintéticos (MOCK_MODE) no lado servidor da coluna Web; o restante está por medir.

| Medida | Streamlit | Web (React) |
|---|---|---|
| Montar os dados no servidor (mediana, ms) | a medir | 2 (dados sintéticos (MOCK_MODE); 1ª rodada fria: 5) |
| Tempo até a tela útil (mediana de 5, ms) | a medir | a medir |
| Resposta ao clique de tema (mediana de 5, ms) | a medir | a medir |

O número de 2 ms só prova que o script roda. Com dados sintéticos ele não diz nada sobre a velocidade real.

## Como repetir com os seus dados
- Copie o `.env` do checkout principal para a pasta do worktree. Ele nunca vai para o git.
- Na raiz do worktree, rode `py -3.12 scripts/bench_piloto_web.py 5` (sem `MOCK_MODE`).
- Troque o número da linha "Montar os dados no servidor" pela mediana que o script mostrar.

## Leitura
- a medir

## Revisão visual (do usuário)
- O visual é o que você queria? _sim / não / o que ajustar_
