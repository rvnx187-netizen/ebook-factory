# Módulos e contratos

| Área | Arquivos principais | Entrada/saída |
|---|---|---|
| API e UI | `app/api.py`, `app/static/` | JSON local, HTML/CSS/JavaScript sem framework |
| Configuração | `app/config.py` | ambiente local, diretórios, extensões e limites |
| Banco/migrações | `app/database.py`, `app/models.py`, `migrations/` | SQLAlchemy 2, SQLite e Alembic |
| Repositórios | `app/repositories/` | consultas persistentes para fontes, projetos, qualidade e catálogo |
| Source Manager | `app/ingestion/source_manager.py` | diretório permitido → inventário, SHA-256, estados e progresso |
| Content Extractor | `app/ingestion/extractors.py` | PDF/DOCX/PPTX/XLSX/TXT → `ExtractionResult` com texto, estado e avisos |
| Knowledge Engine | `app/knowledge/classifier.py` | conteúdo extraído → palavras-chave, temas, dificuldade e oportunidades |
| Provedores | `app/knowledge/providers.py` | contrato substituível; padrão indisponível, sem simulação local |
| Editorial Engine | `app/editorial/engine.py`, `app/editorial/validation.py` | briefing → plano; validação/resposta de provedor antes da persistência |
| Book Generator | `app/book/generator.py` | projeto + fontes → PDF com tema `midnight` ou `sage`, com tabelas e exemplos de código |
| Quality Control | `app/quality/control.py` | projeto/PDF → pontuação, problemas e validação estrutural |
| Fila | `app/jobs/queue.py` | operação longa → estados, progresso, duração, falha/cancelamento |

## Estados de extração

`completed`, `no_text`, `empty`, `ocr_required`, `too_large` e `failed`. Um PDF sem texto pesquisável recebe `ocr_required`; não há tentativa de OCR embutida. Erros são visíveis na biblioteca e no registro da fonte.

## Estados de direitos

`own`, `authorized`, `general_knowledge`, `protected` e `unknown`. A revisão registra responsável, data/atualização, permissão comercial e notas. Aprovar direitos na ferramenta é uma declaração humana rastreável, não uma verificação automática da licença.

## Geração de capítulos

O provedor padrão está desconfigurado e retorna erro explícito; não existe texto substituto. Uma integração futura implementa `ContentProvider` e `EditorialPrompt`. O motor rejeita exceções, respostas vazias, conteúdo limitado a títulos/seções e capítulos com menos de 120 caracteres de corpo. Geração falha é registrada em `production_jobs`, e nenhuma parte da resposta é persistida até todos os capítulos passarem pela validação.

## Exportação

Projetos sem capítulos substantivos são bloqueados tanto no modo de revisão quanto no comercial. PDFs antigos de projetos incompletos não são apagados, mas a API os sinaliza e bloqueia o download.

## Estados do projeto/produto

O projeto percorre planejamento, rascunho, revisão de qualidade e aprovação comercial. Produtos são `draft` ou `ready_for_commercial`. Exportação em modo de revisão não concede status comercial. Mudanças em capítulo ou direitos invalidam a aprovação comercial e exigem novo QC.

## Extensão segura

Um extrator novo deve ser read-only, registrar aviso quando não conseguir preservar conteúdo, respeitar o limite de arquivo e não tratar texto importado como código. Um gerador novo deve escapar texto ao construir markup e validar o arquivo final. Um provedor externo futuro precisa de consentimento, disclosure e configuração de credenciais fora do SQLite; nenhum segredo deve ser versionado.
