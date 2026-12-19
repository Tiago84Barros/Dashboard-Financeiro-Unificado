"""Base validada: checagens dos dados dos estudos e versão congelada.

Pedido de 15/12/2026: nenhum estudo roda antes de a base passar por uma
validação automática e ser congelada numa versão com nome e data. O estudo lê
só dessa versão, pelo leitor único (`core.base_validada.versao.LeitorBase`), e
grava qual versão usou.

* ``limites``  -- margens fixadas ANTES de olhar o resultado.
* ``checagens`` -- funções puras (DataFrame entra, ``Resultado`` sai), testadas
  no CI com dado sintético.
* ``versao``   -- manifesto da versão congelada, cópia das tabelas mutáveis,
  soma de conferência das imutáveis e o leitor único.

O roteiro que roda tudo contra o armazém local é ``scripts/validar_base.py``.
"""
