# Sistema 01 — Gestão de clientes

Aplicação didática para cadastrar, consultar, editar e excluir clientes de um pequeno negócio.

## Requisitos

- Python 3.11 ou superior.
- Um ambiente virtual.
- Dependências de [`requirements.txt`](./requirements.txt).

## Executar

No PowerShell, a partir desta pasta:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn clientes_app.main:app --reload
```

Abra `http://127.0.0.1:8000`. A documentação da API fica em `http://127.0.0.1:8000/docs`.

Para usar o banco de demonstração:

```powershell
python -m clientes_app.seed
```

O banco padrão fica em `data/clientes.db`. Ele é local e contém somente dados fictícios.

## Funcionalidades

- Criar cliente com nome, e-mail, telefone e observações.
- Listar e pesquisar clientes.
- Atualizar cliente.
- Excluir cliente.
- Validar campos obrigatórios e formato básico de e-mail.
- Retornar erros JSON compreensíveis.

## Testes

Na raiz do repositório, com o ambiente virtual do projeto principal ativo:

```powershell
python -m pytest projetos/01-gestao-clientes/tests -q
```

## Trilha A — IA

Peça à IA uma mudança por vez. Informe os arquivos, o comportamento esperado e o teste que deve provar a mudança. Revise o diff e execute os testes antes de aceitar o resultado.

## Trilha B — código

Comece por `schema.sql`, depois leia `clientes_app/database.py`, `clientes_app/main.py` e os arquivos da interface. A API é a ponte entre a tela e o SQLite.

## Limitações

Este é um projeto educacional local. Não possui autenticação, multiusuário, criptografia de dados em repouso ou configuração de produção. Não use dados pessoais reais sem adaptar segurança, privacidade, backup e conformidade.
