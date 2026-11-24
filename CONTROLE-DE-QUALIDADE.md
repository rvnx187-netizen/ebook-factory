# Controle de qualidade

## Estado atual

- [x] Repositório identificado e histórico preservado.
- [x] Estrutura editorial inicial registrada.
- [x] Critérios de qualidade registrados.
- [x] Pesquisa de mercado documentada.
- [x] Cinco sistemas implementados em versão inicial funcional.
- [x] Testes dos cinco sistemas executados.
- [ ] Prompts testados.
- [ ] Modelos SQL validados.
- [ ] Tutoriais executados do início ao fim.
- [ ] Revisão técnica e ortográfica concluída.
- [ ] PDF e arquivos-fonte revisados.
- [ ] Pacote comercial revisado.
- [ ] Push final confirmado.

## Evidências obrigatórias

Para cada marco, registrar:

- arquivos criados ou alterados;
- comandos executados;
- resultado dos testes;
- limitações conhecidas;
- commit correspondente;
- confirmação real do push, quando houver.

## Segurança de publicação

Antes de cada push:

1. Executar `git status`.
2. Revisar a lista de arquivos.
3. Procurar tokens, senhas, chaves, `.env` e dados pessoais.
4. Executar os testes relevantes.
5. Criar commit com mensagem clara.
6. Fazer push sem `--force`.
7. Confirmar o resultado.

## Critérios de aceite dos projetos

- Instalação documentada e reproduzível.
- Interface funcional, quando aplicável.
- API e persistência funcionando.
- Validação de entradas e erros compreensíveis.
- CRUD implementado quando fizer sentido.
- Dados de demonstração fictícios.
- Testes automatizados ou procedimento reproduzível.
- Limitações e custos documentados.
