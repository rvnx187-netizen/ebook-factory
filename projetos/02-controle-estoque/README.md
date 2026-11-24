# 02 — Controle de estoque

Aplicação didática para registrar produtos e acompanhar quantidades disponíveis.

## Executar

Na pasta do projeto, crie um ambiente virtual, instale `requirements.txt` e execute:

```powershell
python -m uvicorn estoque_app.main:app --reload
```

Abra `http://127.0.0.1:8000`. A API fica em `/docs`.

## Funcionalidades

- Cadastrar, listar, atualizar e excluir produtos.
- Pesquisar por nome ou SKU.
- Impedir quantidade negativa e SKU duplicado.
- Destacar produtos abaixo do estoque mínimo.

Os dados são fictícios e locais em `data/estoque.db`. Este projeto não possui autenticação nem recursos de produção.

## Testes

Na raiz do repositório: `python -m pytest projetos/02-controle-estoque/tests -q`.
