# Mestre D&D 2024

Webapp para jogar D&D 2024 (SRD 5.2) em modo solo com narração por IA (Gemini API), estado determinístico no PostgreSQL e grid tático automático em combates com 4 ou mais combatentes.

## Deploy com Dockhand

1. Envie o repositório para o GitHub.
2. No Dockhand, crie uma stack apontando para o repositório (`compose.yaml`).
3. Configure as variáveis de ambiente baseadas em `.env.example`:
	- `DB_USER`, `DB_PASS`, `DB_NAME`: credenciais do PostgreSQL.
	- `API_PORT`: porta exposta na rede local/VPN (padrão `8000`).
	- `GEMINI_API_KEY`: chave da API do Google Gemini.
	- `GEMINI_MODEL`: padrão `gemini-3.8-flash`.
	- `PROVEDOR_IA`: `gemini`.
4. Após subir os containers, o endpoint `/health` valida a conexão com o PostgreSQL e a aplicação cria as tabelas automaticamente.

## Licença do Conteúdo de Regras

Os dados em `dados/srd_2024/` são derivados do System Reference Document 5.2.1 (SRD 5.2) da Wizards of the Coast sob licença CC-BY-4.0 (ver `dados/LICENSE-SRD-CC-BY-4.0.txt`).
