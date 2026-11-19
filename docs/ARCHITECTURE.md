# Arquitetura

## Visão geral

O aplicativo é um monólito modular local. FastAPI serve o painel estático e a API JSON; SQLAlchemy 2 persiste o domínio em SQLite. A execução padrão faz bind exclusivamente em loopback. Não existe envio de documentos, chave externa ou API de IA configurada.

```text
Browser (localhost)
  └── app/api.py ── app/jobs/queue.py ── app/ingestion/
        │                                 ├── source_manager.py
        │                                 └── extractors.py
        ├── app/knowledge/
        ├── app/editorial/
        ├── app/quality/
        └── app/book/
              │
              └── SQLAlchemy models ── SQLite (data/)
                                      └── PDF products (exports/)
```

## Limites de responsabilidade

- **API e interface (`app/api.py`, `app/static/`)**: validação das entradas, endpoints, seletor nativo Windows, apresentação da fila e controles editoriais.
- **Configuração e persistência (`config.py`, `database.py`, `models.py`, `migrations/`)**: caminhos locais, engine, chaves estrangeiras, índices e revisão Alembic inicial.
- **Repositórios (`app/repositories/`)**: consultas de fontes, projetos/editorial, direitos, qualidade e produtos, sem acoplar o painel aos detalhes dessas consultas.
- **Ingestão (`ingestion/`)**: varredura de leitura, validação de raiz/links simbólicos, hash em blocos, deduplicação e extratores específicos. A captura de falha é limitada ao arquivo, persistida no estado/error e não interrompe os demais.
- **Conhecimento (`knowledge/`)**: palavras-chave e taxonomia local determinística, termos recorrentes entre documentos e oportunidades editoriais. `ContentProvider` é o contrato para extensão futura; nenhum provedor externo é ativado.
- **Editorial (`editorial/`)**: plano padrão de quatro capítulos em branco, validação de conteúdo substancial e integração via contrato de provedor. Sem provedor real, a geração falha sem fallback ou escrita parcial.
- **Qualidade (`quality/`)**: estrutura, conteúdo substancial, título, referências, procedência, direitos e integridade do PDF; aprovação comercial continua sendo uma ação humana.
- **Geração (`book/`)**: ReportLab, duas paletas (“midnight” e “sage”), capa, créditos, sumário, introdução, capítulos, exercícios, conclusão, referências, cabeçalho/rodapé e numeração.
- **Fila (`jobs/`)**: worker local com estados persistidos, progresso, cancelamento cooperativo, duração e recuperação explícita de tarefas interrompidas.

## Persistência e integridade

As tabelas `sources`, `extracted_contents`, `topics`, `source_topics`, `editorial_projects`, `chapters`, `production_jobs`, `quality_checks`, `products` e `rights_records` são declaradas em SQLAlchemy. `migrations/versions/0001_initial_schema.py` cria o esquema de linha de base; Alembic mantém a revisão aplicada. Relações usam chaves estrangeiras e cascatas restritas às entidades derivadas. Arquivos de origem não possuem operação de alteração ou exclusão.

O caminho original é persistido para rastreabilidade local, mas não é retornado pela listagem da API. O texto extraído é armazenado em tabela separada. Banco, arquivos originais e exports são excluídos do Git.

Capítulos iniciam sem conteúdo. A geração chama o provedor configurado, valida cada resposta e só persiste depois que todos os capítulos tiverem corpo válido. Falhas e respostas vazias são registradas em `production_jobs`; nenhuma saída parcial é promovida como concluída. A exportação e o download também verificam o conteúdo, incluindo produtos antigos, sem apagar seus registros ou arquivos.

## Segurança e direitos

- O executável `python -m app` aceita apenas `127.0.0.1`, `localhost` ou `::1`.
- A raiz deve existir e ser diretório; links simbólicos, arquivos fora da raiz, extensões desconhecidas e diretórios excluídos são ignorados/rejeitados.
- O conteúdo do arquivo é apenas lido pelo parser correspondente; nunca é executado.
- A varredura não segue links simbólicos, usa hash streaming, trata erros individuais e não extrai arquivos acima do limite.
- Downloads resolvem caminhos e conferem que continuam dentro do diretório de exportação.
- Fontes iniciam com direitos desconhecidos. `unknown`/`protected` e falta de autorização humana bloqueiam exportação comercial.
- Não há login local; o controle de confiança é o próprio acesso à máquina. Não exponha a porta em interfaces de rede.

## Evolução

Para alterações do esquema, crie revisão incremental (`alembic revision --autogenerate -m "..."`), inspecione o script gerado e teste upgrade em um banco descartável antes de distribuir. Novos extratores devem retornar estados explícitos e preservar origem/avisos. Integrações de IA futuras devem ser opcionais, configuráveis fora do banco e incapazes de transmitir documentos sem consentimento explícito.
