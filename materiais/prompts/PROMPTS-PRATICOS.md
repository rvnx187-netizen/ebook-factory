# Biblioteca de prompts práticos

Use os prompts como ponto de partida. Sempre forneça contexto, arquivos relevantes, comportamento esperado e testes. Não cole segredos, tokens ou dados pessoais reais.

## 1. Levantamento de requisitos

```text
Você é analista de sistemas. Ajude-me a transformar esta necessidade de um pequeno negócio em requisitos verificáveis.
Contexto do negócio: [descreva]
Problema atual: [descreva]
Usuários: [descreva]
Liste: objetivo, regras de negócio, dados necessários, fluxos principais, casos de erro e o que está fora do escopo. Não invente informações; marque dúvidas.
```

## 2. Planejamento técnico

```text
Com base nos requisitos abaixo, proponha uma implementação didática usando HTML, CSS, JavaScript, Python com FastAPI e SQLite.
Explique responsabilidades dos arquivos, endpoints, tabelas, validações, riscos e uma sequência de pequenos marcos. Não adicione dependências sem justificar.
Requisitos: [cole os requisitos]
```

## 3. Banco de dados

```text
Modele o banco para este domínio. Entregue tabelas, chaves, restrições, índices, relacionamentos e dados fictícios de demonstração.
Explique cada decisão em linguagem simples e inclua consultas para criar, listar, atualizar e excluir quando fizer sentido.
Domínio: [descreva]
```

## 4. Frontend

```text
Implemente apenas a interface do recurso descrito abaixo. Use HTML, CSS e JavaScript sem framework.
Liste os estados de carregamento, sucesso, vazio e erro. Use escape de conteúdo dinâmico, validação no formulário e chamadas para estes endpoints: [liste]
Antes de alterar arquivos, descreva o plano e os testes manuais.
```

## 5. Backend

```text
Implemente o endpoint [método e rota] para [objetivo].
Use validação explícita, consultas parametrizadas, códigos HTTP coerentes e mensagens de erro que não exponham segredos.
Mostre quais testes devem provar sucesso, entrada inválida, registro inexistente e conflito.
Arquivos relacionados: [liste]
```

## 6. Correção de erro

```text
Investigue este erro sem adivinhar a causa.
Mensagem completa: [cole]
Comando executado: [cole]
Arquivos envolvidos: [liste]
Primeiro formule hipóteses, depois indique verificações objetivas. Só proponha alteração após identificar a causa. Inclua um teste de regressão.
```

## 7. Testes

```text
Crie testes para [recurso]. Cubra o caminho feliz, validações, conflitos, registros inexistentes, persistência e segurança básica.
Para cada teste, explique qual comportamento ele protege. Não use dados pessoais reais nem dependa de serviços externos.
```

## 8. Segurança

```text
Faça uma revisão de segurança deste recurso para um sistema pequeno.
Verifique validação, autorização, exposição de dados, SQL injection, XSS, segredos, logs, backups, dependências e privacidade.
Classifique cada achado por risco, evidência, correção e teste necessário. Não declare conformidade jurídica; indique quando é necessária avaliação especializada.
```

## 9. Documentação

```text
Escreva um README para iniciante executar este projeto no Windows com PowerShell.
Inclua requisitos, instalação, ambiente virtual, configuração, comando para iniciar, URL, banco de demonstração, testes, problemas comuns, limitações e limpeza segura.
Confirme cada comando contra os arquivos reais; não invente resultados.
```

## 10. Publicação

```text
Monte um checklist de publicação para esta aplicação.
Separe o que é obrigatório, recomendado e específico do provedor. Inclua domínio, HTTPS, variáveis de ambiente, banco de produção, migrações, backups, monitoramento, custos recorrentes e plano de recuperação.
Não execute publicação nem crie serviço pago sem autorização explícita.
```
