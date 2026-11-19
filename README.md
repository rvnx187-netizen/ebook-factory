# EBOOK FACTORY

Aplicação local para inventariar bibliotecas documentais, organizar conhecimento e produzir rascunhos editoriais em PDF revisáveis. A interface e a API são servidas somente em `127.0.0.1`; documentos e textos extraídos permanecem no computador.

> **Importante:** nenhum provedor de IA está configurado por padrão. O plano editorial cria títulos/seções vazios; a geração falha explicitamente até que um provedor real seja conectado, sem inserir texto genérico. É possível escrever os capítulos manualmente. Exportação de revisão e comercial exige corpo substancial em todos os capítulos.

## Requisitos

- Windows 11 e Python 3.11 ou superior.
- Dependências listadas em `requirements.txt`; o inventário e a edição manual não exigem serviços externos nem chave de API.
- Espaço local para o banco SQLite, os textos extraídos e os PDFs gerados.

## Instalação e execução (PowerShell)

```powershell
cd "C:\caminho\para\ebook_factory"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m app
```

Abra `http://127.0.0.1:8000` no navegador. Se a política do PowerShell bloquear a ativação do ambiente, execute diretamente `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` e `.\.venv\Scripts\python.exe -m app`.

O seletor nativo de pastas abre no computador que executa o servidor. A interface também aceita o caminho local digitado. Para parar, use `Ctrl+C` no terminal. Não use `--host 0.0.0.0`: o iniciador rejeita interfaces que não sejam loopback.

## Fluxo de uso

1. Em **Biblioteca**, escolha uma pasta ou informe seu caminho. São percorridas subpastas; somente PDF, DOCX, PPTX, XLSX e TXT são lidos. Arquivos originais nunca são escritos nem removidos.
2. Acompanhe a fila e os estados de extração. Arquivos vazios, corrompidos, inacessíveis, grandes e PDFs sem texto extraível são identificados; PDFs escaneados ficam como `ocr_required`, sem alegar que passaram por OCR.
3. Execute **Analisar assuntos** para classificar localmente o texto extraído e obter um relatório de oportunidades.
4. No **Estúdio editorial**, crie um briefing e um plano de capítulos. Escreva os capítulos manualmente ou conecte um provedor real; sem provedor, a tentativa de geração retorna erro e fica registrada na fila. Revise conteúdo, procedência e referências; exemplos de código e tabelas também podem ser editados.
5. Se o projeto usa fontes importadas, registre a situação de direitos e a revisão humana. Direitos desconhecidos/protegidos bloqueiam a publicação comercial.
6. Rode o controle de qualidade. A exportação de revisão gera um PDF de rascunho; a exportação comercial exige QC aprovado, direitos liberados e aprovação humana explícita.
7. Baixe o produto no **Catálogo**.

## Dados locais e configuração

Por padrão, `data\ebook_factory.db` guarda o SQLite e o estado persistente; `exports\` guarda os PDFs gerados. Ambos são ignorados pelo Git. Configure caminhos e o limite máximo de extração em `.env`:

| Variável | Padrão | Efeito |
|---|---|---|
| `EBOOK_FACTORY_DATA_DIR` | `./data` | Banco de dados SQLite |
| `EBOOK_FACTORY_EXPORT_DIR` | `./exports` | PDFs gerados |
| `EBOOK_FACTORY_MAX_FILE_MB` | `100` | Acima do limite, calcula o hash, mas não extrai o documento |
| `EBOOK_FACTORY_EXCLUDED_DIRS` | `.git,.venv,venv,node_modules,__pycache__,$RECYCLE.BIN,System Volume Information` | Diretórios ignorados durante a varredura |

O esquema é inicializado/atualizado pelo Alembic na primeira execução. Faça backup do banco e dos exports por meios próprios; não coloque bibliotecas documentais, banco real, `.env`, PDFs comerciais ou credenciais no repositório.

## Testes

```powershell
python -m pytest -q
```

Os testes criam documentos fictícios temporários (PDF, DOCX, PPTX, XLSX e TXT) e bancos descartáveis. Nenhum material pessoal do diretório de trabalho é fixture.

## API e capturas de tela

- OpenAPI local: `http://127.0.0.1:8000/docs`
- Verificação: `GET /api/health`
- Para produzir capturas de tela de portfólio, inicie a aplicação com um banco de demonstração vazio, use apenas documentos fictícios criados para esse fim, abra o painel e capture **Visão geral**, **Biblioteca**, **Estúdio editorial** e **Catálogo**. Revise as imagens para excluir caminhos, nomes de arquivos, dados pessoais ou conteúdo protegido antes de publicá-las.

## Escopo e limitações conhecidas

- A classificação é determinística e baseada em palavras-chave/taxonomia local; não é um modelo semântico e pode não reconhecer temas fora das categorias iniciais.
- Nenhum provedor de IA é fornecido/configurado. O contrato de provedor é intercambiável, mas a geração retorna `503` até uma implementação real ser injetada. Não existe fallback de texto-modelo. Capítulos vazios, só com título ou com menos de 120 caracteres de corpo não passam no QC nem podem ser exportados.
- A edição manual salva conteúdo e procedência no SQLite. Textos de teste são fictícios e não representam saída de IA.
- OCR não está implementado. PDFs sem camada de texto são marcados para OCR e não têm o texto inventado.
- A fila é local e em processo. Operações em andamento após encerramento são marcadas como interrompidas; reenvie a importação para continuar com segurança. O reprocessamento pula arquivos inalterados por padrão.
- Migrações e persistência usam SQLite local. Não há autenticação multiusuário: mantenha a aplicação no computador confiável e não a exponha à rede.
- O seletor nativo depende de uma sessão gráfica Windows ativa; o caminho digitado é a alternativa para ambientes sem janela.

## Licenças e publicação

O software não inclui materiais de cursos, apostilas, livros, apresentações, PDFs comerciais, amostras documentais ou banco de dados. Importe apenas arquivos que você tem autorização para processar. O estado inicial de direitos é **desconhecido**; esta ferramenta não concede licença nem constitui parecer jurídico. Consulte `docs/ARCHITECTURE.md` e `docs/MODULES.md` antes de contribuir.
