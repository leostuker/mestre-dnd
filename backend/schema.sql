DO $$
BEGIN
	IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'modo_campanha') THEN
		CREATE TYPE modo_campanha AS ENUM ('sessao_zero', 'exploracao', 'combate_teatro', 'combate_grid');
	END IF;
	IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'tipo_entidade') THEN
		CREATE TYPE tipo_entidade AS ENUM ('npc', 'local', 'missao', 'faccao');
	END IF;
	IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'papel_mensagem') THEN
		CREATE TYPE papel_mensagem AS ENUM ('jogador', 'mestre', 'sistema');
	END IF;
END
$$;

CREATE TABLE IF NOT EXISTS campanhas (
	id_campanha SERIAL PRIMARY KEY,
	titulo VARCHAR(160) NOT NULL,
	premissa TEXT NOT NULL DEFAULT '',
	notas_cenario TEXT NOT NULL DEFAULT '',
	estilo_mestre VARCHAR(80) NOT NULL DEFAULT 'Equilibrado',
	resumo_historia TEXT NOT NULL DEFAULT '',
	modo_atual modo_campanha NOT NULL DEFAULT 'sessao_zero',
	campanha_pendente BOOLEAN NOT NULL DEFAULT FALSE,
	dia_atual INTEGER NOT NULL DEFAULT 1,
	minutos_do_dia INTEGER NOT NULL DEFAULT 480,
	clima VARCHAR(80) NOT NULL DEFAULT 'Céu limpo',
	criada_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
	atualizada_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE campanhas ADD COLUMN IF NOT EXISTS campanha_pendente BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS personagens (
	id_personagem SERIAL PRIMARY KEY,
	id_campanha INTEGER NOT NULL UNIQUE REFERENCES campanhas(id_campanha) ON DELETE CASCADE,
	nome VARCHAR(120) NOT NULL DEFAULT 'Aventureiro Sem Nome',
	especie VARCHAR(80) NOT NULL DEFAULT 'A definir',
	antecedente VARCHAR(80) NOT NULL DEFAULT 'A definir',
	classe VARCHAR(80) NOT NULL DEFAULT 'A definir',
	subclasse VARCHAR(80) NOT NULL DEFAULT '',
	nivel INTEGER NOT NULL DEFAULT 1,
	xp INTEGER NOT NULL DEFAULT 0,
	forca INTEGER NOT NULL DEFAULT 10,
	destreza INTEGER NOT NULL DEFAULT 10,
	constituicao INTEGER NOT NULL DEFAULT 10,
	inteligencia INTEGER NOT NULL DEFAULT 10,
	sabedoria INTEGER NOT NULL DEFAULT 10,
	carisma INTEGER NOT NULL DEFAULT 10,
	pv_atual INTEGER NOT NULL DEFAULT 10,
	pv_maximo INTEGER NOT NULL DEFAULT 10,
	pv_temporario INTEGER NOT NULL DEFAULT 0,
	ca INTEGER NOT NULL DEFAULT 10,
	deslocamento_m NUMERIC(4, 1) NOT NULL DEFAULT 9.0,
	dado_vida VARCHAR(10) NOT NULL DEFAULT 'd8',
	dados_vida_disponiveis INTEGER NOT NULL DEFAULT 1,
	atributo_conjuracao VARCHAR(20) NOT NULL DEFAULT '',
	inspiracao_heroica BOOLEAN NOT NULL DEFAULT FALSE,
	nivel_exaustao INTEGER NOT NULL DEFAULT 0,
	sucessos_morte INTEGER NOT NULL DEFAULT 0,
	falhas_morte INTEGER NOT NULL DEFAULT 0,
	concentracao_magia VARCHAR(120) NOT NULL DEFAULT '',
	moedas JSONB NOT NULL DEFAULT '{"pc": 0, "pp": 0, "po": 0, "pl": 0}'::jsonb,
	pericias JSONB NOT NULL DEFAULT '{"proficientes": [], "especializacao": []}'::jsonb,
	salvaguardas JSONB NOT NULL DEFAULT '[]'::jsonb,
	espacos_magia JSONB NOT NULL DEFAULT '{"maximos": {}, "gastos": {}}'::jsonb,
	magias JSONB NOT NULL DEFAULT '[]'::jsonb,
	recursos_classe JSONB NOT NULL DEFAULT '[]'::jsonb,
	condicoes JSONB NOT NULL DEFAULT '[]'::jsonb,
	tracos JSONB NOT NULL DEFAULT '[]'::jsonb,
	idiomas JSONB NOT NULL DEFAULT '["Comum"]'::jsonb
);

CREATE TABLE IF NOT EXISTS itens_inventario (
	id_item SERIAL PRIMARY KEY,
	id_personagem INTEGER NOT NULL REFERENCES personagens(id_personagem) ON DELETE CASCADE,
	nome VARCHAR(140) NOT NULL,
	categoria VARCHAR(60) NOT NULL DEFAULT 'Equipamento',
	quantidade INTEGER NOT NULL DEFAULT 1,
	equipado BOOLEAN NOT NULL DEFAULT FALSE,
	propriedades JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS aliados (
	id_aliado SERIAL PRIMARY KEY,
	id_campanha INTEGER NOT NULL REFERENCES campanhas(id_campanha) ON DELETE CASCADE,
	nome VARCHAR(120) NOT NULL,
	papel VARCHAR(80) NOT NULL DEFAULT 'Companheiro',
	pv_atual INTEGER NOT NULL DEFAULT 10,
	pv_maximo INTEGER NOT NULL DEFAULT 10,
	ca INTEGER NOT NULL DEFAULT 12,
	deslocamento_m NUMERIC(4, 1) NOT NULL DEFAULT 9.0,
	bonus_ataque INTEGER NOT NULL DEFAULT 3,
	dano_padrao VARCHAR(40) NOT NULL DEFAULT '1d6+1',
	condicoes JSONB NOT NULL DEFAULT '[]'::jsonb,
	ativo BOOLEAN NOT NULL DEFAULT TRUE,
	notas TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS entidades_mundo (
	id_entidade SERIAL PRIMARY KEY,
	id_campanha INTEGER NOT NULL REFERENCES campanhas(id_campanha) ON DELETE CASCADE,
	tipo tipo_entidade NOT NULL,
	nome VARCHAR(140) NOT NULL,
	descricao TEXT NOT NULL DEFAULT '',
	status VARCHAR(40) NOT NULL DEFAULT 'ativo',
	palavras_chave TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
	atualizada_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS mensagens (
	id_mensagem SERIAL PRIMARY KEY,
	id_campanha INTEGER NOT NULL REFERENCES campanhas(id_campanha) ON DELETE CASCADE,
	papel papel_mensagem NOT NULL,
	conteudo TEXT NOT NULL,
	rolagens JSONB NOT NULL DEFAULT '[]'::jsonb,
	criada_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS combates (
	id_combate SERIAL PRIMARY KEY,
	id_campanha INTEGER NOT NULL REFERENCES campanhas(id_campanha) ON DELETE CASCADE,
	ativo BOOLEAN NOT NULL DEFAULT TRUE,
	modo modo_campanha NOT NULL DEFAULT 'combate_teatro',
	rodada INTEGER NOT NULL DEFAULT 1,
	indice_turno INTEGER NOT NULL DEFAULT 0,
	largura_grid INTEGER NOT NULL DEFAULT 12,
	altura_grid INTEGER NOT NULL DEFAULT 12,
	obstaculos JSONB NOT NULL DEFAULT '[]'::jsonb,
	criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS combatentes (
	id_combatente SERIAL PRIMARY KEY,
	id_combate INTEGER NOT NULL REFERENCES combates(id_combate) ON DELETE CASCADE,
	tipo VARCHAR(20) NOT NULL,
	ref_id INTEGER,
	nome VARCHAR(120) NOT NULL,
	iniciativa INTEGER NOT NULL DEFAULT 10,
	pv_atual INTEGER NOT NULL DEFAULT 10,
	pv_maximo INTEGER NOT NULL DEFAULT 10,
	ca INTEGER NOT NULL DEFAULT 10,
	deslocamento_m NUMERIC(4, 1) NOT NULL DEFAULT 9.0,
	deslocamento_usado_m NUMERIC(4, 1) NOT NULL DEFAULT 0.0,
	pos_x INTEGER NOT NULL DEFAULT 0,
	pos_y INTEGER NOT NULL DEFAULT 0,
	condicoes JSONB NOT NULL DEFAULT '[]'::jsonb,
	concentracao_magia VARCHAR(120) NOT NULL DEFAULT '',
	vivo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS checkpoints_turno (
	id_checkpoint SERIAL PRIMARY KEY,
	id_campanha INTEGER NOT NULL REFERENCES campanhas(id_campanha) ON DELETE CASCADE,
	id_mensagem_jogador INTEGER NOT NULL REFERENCES mensagens(id_mensagem) ON DELETE CASCADE,
	estado_anterior JSONB NOT NULL,
	criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_itens_personagem ON itens_inventario(id_personagem);
CREATE INDEX IF NOT EXISTS idx_aliados_campanha ON aliados(id_campanha);
CREATE INDEX IF NOT EXISTS idx_entidades_campanha ON entidades_mundo(id_campanha);
CREATE INDEX IF NOT EXISTS idx_mensagens_campanha ON mensagens(id_campanha, id_mensagem);
CREATE INDEX IF NOT EXISTS idx_combates_campanha ON combates(id_campanha, ativo);
CREATE INDEX IF NOT EXISTS idx_combatentes_combate ON combatentes(id_combate, iniciativa DESC);
CREATE INDEX IF NOT EXISTS idx_checkpoints_campanha ON checkpoints_turno(id_campanha, id_mensagem_jogador DESC);
