import json

from fastapi.encoders import jsonable_encoder


def _serializar_estado(valor) -> dict:
	return jsonable_encoder(valor)


def capturar_estado_completo(cur, id_campanha: int) -> dict:
	cur.execute(
		"""
		SELECT titulo, premissa, notas_cenario, estilo_mestre, resumo_historia,
			modo_atual, campanha_pendente, dia_atual, minutos_do_dia, clima
		FROM campanhas
		WHERE id_campanha = %s
		""",
		(id_campanha,),
	)
	campanha = dict(cur.fetchone())

	cur.execute("SELECT * FROM personagens WHERE id_campanha = %s", (id_campanha,))
	personagem_row = cur.fetchone()
	personagem = dict(personagem_row) if personagem_row else None

	inventario = []
	if personagem:
		cur.execute(
			"""
			SELECT nome, categoria, quantidade, equipado, propriedades
			FROM itens_inventario
			WHERE id_personagem = %s
			ORDER BY id_item ASC
			""",
			(personagem["id_personagem"],),
		)
		inventario = [dict(r) for r in cur.fetchall()]

	cur.execute(
		"""
		SELECT id_aliado, nome, papel, pv_atual, pv_maximo, ca, deslocamento_m,
			bonus_ataque, dano_padrao, condicoes, ativo, notas
		FROM aliados
		WHERE id_campanha = %s
		ORDER BY id_aliado ASC
		""",
		(id_campanha,),
	)
	aliados = [dict(r) for r in cur.fetchall()]

	cur.execute(
		"""
		SELECT tipo, nome, descricao, status, palavras_chave, atualizada_em
		FROM entidades_mundo
		WHERE id_campanha = %s
		ORDER BY id_entidade ASC
		""",
		(id_campanha,),
	)
	entidades = [dict(r) for r in cur.fetchall()]

	cur.execute(
		"SELECT * FROM combates WHERE id_campanha = %s ORDER BY id_combate ASC",
		(id_campanha,),
	)
	combates = []
	for combate_row in cur.fetchall():
		combate = dict(combate_row)
		cur.execute(
			"""
			SELECT tipo, ref_id, nome, iniciativa, pv_atual, pv_maximo, ca,
				deslocamento_m, deslocamento_usado_m, pos_x, pos_y,
				condicoes, concentracao_magia, vivo
			FROM combatentes
			WHERE id_combate = %s
			ORDER BY id_combatente ASC
			""",
			(combate["id_combate"],),
		)
		combate["combatentes"] = [dict(r) for r in cur.fetchall()]
		combates.append(combate)

	return _serializar_estado(
		{
			"campanha": campanha,
			"personagem": personagem,
			"inventario": inventario,
			"aliados": aliados,
			"entidades": entidades,
			"combates": combates,
		}
	)


def salvar_checkpoint_turno(
	cur,
	id_campanha: int,
	id_mensagem_jogador: int,
	estado_anterior: dict,
	limite_por_campanha: int = 30,
) -> int:
	cur.execute(
		"""
		INSERT INTO checkpoints_turno (id_campanha, id_mensagem_jogador, estado_anterior)
		VALUES (%s, %s, %s::jsonb)
		RETURNING id_checkpoint
		""",
		(
			id_campanha,
			id_mensagem_jogador,
			json.dumps(estado_anterior, ensure_ascii=False),
		),
	)
	id_checkpoint = int(cur.fetchone()["id_checkpoint"])
	cur.execute(
		"""
		DELETE FROM checkpoints_turno
		WHERE id_campanha = %s
			AND id_checkpoint NOT IN (
				SELECT id_checkpoint
				FROM checkpoints_turno
				WHERE id_campanha = %s
				ORDER BY id_mensagem_jogador DESC, id_checkpoint DESC
				LIMIT %s
			)
		""",
		(id_campanha, id_campanha, limite_por_campanha),
	)
	return id_checkpoint


def restaurar_estado_completo(cur, id_campanha: int, estado: dict) -> None:
	campanha = estado.get("campanha") or {}
	cur.execute(
		"""
		UPDATE campanhas
		SET titulo = %s,
			premissa = %s,
			notas_cenario = %s,
			estilo_mestre = %s,
			resumo_historia = %s,
			modo_atual = %s,
			campanha_pendente = %s,
			dia_atual = %s,
			minutos_do_dia = %s,
			clima = %s,
			atualizada_em = CURRENT_TIMESTAMP
		WHERE id_campanha = %s
		""",
		(
			campanha.get("titulo", ""),
			campanha.get("premissa", ""),
			campanha.get("notas_cenario", ""),
			campanha.get("estilo_mestre", "Equilibrado"),
			campanha.get("resumo_historia", ""),
			campanha.get("modo_atual", "exploracao"),
			bool(campanha.get("campanha_pendente", False)),
			int(campanha.get("dia_atual", 1)),
			int(campanha.get("minutos_do_dia", 480)),
			campanha.get("clima", "Céu limpo"),
			id_campanha,
		),
	)

	personagem = estado.get("personagem")
	if personagem:
		cur.execute(
			"""
			UPDATE personagens
			SET nome = %s,
				especie = %s,
				antecedente = %s,
				classe = %s,
				subclasse = %s,
				nivel = %s,
				xp = %s,
				forca = %s,
				destreza = %s,
				constituicao = %s,
				inteligencia = %s,
				sabedoria = %s,
				carisma = %s,
				pv_atual = %s,
				pv_maximo = %s,
				pv_temporario = %s,
				ca = %s,
				deslocamento_m = %s,
				dado_vida = %s,
				dados_vida_disponiveis = %s,
				atributo_conjuracao = %s,
				inspiracao_heroica = %s,
				nivel_exaustao = %s,
				sucessos_morte = %s,
				falhas_morte = %s,
				concentracao_magia = %s,
				moedas = %s::jsonb,
				pericias = %s::jsonb,
				salvaguardas = %s::jsonb,
				espacos_magia = %s::jsonb,
				magias = %s::jsonb,
				recursos_classe = %s::jsonb,
				condicoes = %s::jsonb,
				tracos = %s::jsonb,
				idiomas = %s::jsonb
			WHERE id_campanha = %s
			RETURNING id_personagem
			""",
			(
				personagem.get("nome", "Aventureiro Sem Nome"),
				personagem.get("especie", "A definir"),
				personagem.get("antecedente", "A definir"),
				personagem.get("classe", "A definir"),
				personagem.get("subclasse", ""),
				int(personagem.get("nivel", 1)),
				int(personagem.get("xp", 0)),
				int(personagem.get("forca", 10)),
				int(personagem.get("destreza", 10)),
				int(personagem.get("constituicao", 10)),
				int(personagem.get("inteligencia", 10)),
				int(personagem.get("sabedoria", 10)),
				int(personagem.get("carisma", 10)),
				int(personagem.get("pv_atual", 10)),
				int(personagem.get("pv_maximo", 10)),
				int(personagem.get("pv_temporario", 0)),
				int(personagem.get("ca", 10)),
				float(personagem.get("deslocamento_m", 9.0)),
				personagem.get("dado_vida", "d8"),
				int(personagem.get("dados_vida_disponiveis", 1)),
				personagem.get("atributo_conjuracao", ""),
				bool(personagem.get("inspiracao_heroica", False)),
				int(personagem.get("nivel_exaustao", 0)),
				int(personagem.get("sucessos_morte", 0)),
				int(personagem.get("falhas_morte", 0)),
				personagem.get("concentracao_magia", ""),
				json.dumps(personagem.get("moedas") or {}, ensure_ascii=False),
				json.dumps(personagem.get("pericias") or {}, ensure_ascii=False),
				json.dumps(personagem.get("salvaguardas") or [], ensure_ascii=False),
				json.dumps(personagem.get("espacos_magia") or {}, ensure_ascii=False),
				json.dumps(personagem.get("magias") or [], ensure_ascii=False),
				json.dumps(personagem.get("recursos_classe") or [], ensure_ascii=False),
				json.dumps(personagem.get("condicoes") or [], ensure_ascii=False),
				json.dumps(personagem.get("tracos") or [], ensure_ascii=False),
				json.dumps(personagem.get("idiomas") or ["Comum"], ensure_ascii=False),
				id_campanha,
			),
		)
		pers_atualizado = cur.fetchone()
		if pers_atualizado:
			id_personagem = int(pers_atualizado["id_personagem"])
			cur.execute("DELETE FROM itens_inventario WHERE id_personagem = %s", (id_personagem,))
			for item in estado.get("inventario") or []:
				cur.execute(
					"""
					INSERT INTO itens_inventario (id_personagem, nome, categoria, quantidade, equipado, propriedades)
					VALUES (%s, %s, %s, %s, %s, %s::jsonb)
					""",
					(
						id_personagem,
						item["nome"],
						item.get("categoria", "Equipamento"),
						int(item.get("quantidade", 1)),
						bool(item.get("equipado", False)),
						json.dumps(item.get("propriedades") or {}, ensure_ascii=False),
					),
				)

	cur.execute("DELETE FROM aliados WHERE id_campanha = %s", (id_campanha,))
	for aliado in estado.get("aliados") or []:
		cur.execute(
			"""
			INSERT INTO aliados (
				id_aliado, id_campanha, nome, papel, pv_atual, pv_maximo, ca,
				deslocamento_m, bonus_ataque, dano_padrao, condicoes, ativo, notas
			)
			VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
			""",
			(
				int(aliado["id_aliado"]),
				id_campanha,
				aliado["nome"],
				aliado.get("papel", "Companheiro"),
				int(aliado.get("pv_atual", 10)),
				int(aliado.get("pv_maximo", 10)),
				int(aliado.get("ca", 12)),
				float(aliado.get("deslocamento_m", 9.0)),
				int(aliado.get("bonus_ataque", 3)),
				aliado.get("dano_padrao", "1d6+1"),
				json.dumps(aliado.get("condicoes") or [], ensure_ascii=False),
				bool(aliado.get("ativo", True)),
				aliado.get("notas", ""),
			),
		)
	cur.execute(
		"""
		SELECT setval(
			pg_get_serial_sequence('aliados', 'id_aliado'),
			COALESCE((SELECT MAX(id_aliado) FROM aliados), 1),
			EXISTS (SELECT 1 FROM aliados)
		)
		"""
	)

	cur.execute("DELETE FROM entidades_mundo WHERE id_campanha = %s", (id_campanha,))
	for entidade in estado.get("entidades") or []:
		cur.execute(
			"""
			INSERT INTO entidades_mundo (id_campanha, tipo, nome, descricao, status, palavras_chave, atualizada_em)
			VALUES (%s, %s, %s, %s, %s, %s, COALESCE(%s::timestamp, CURRENT_TIMESTAMP))
			""",
			(
				id_campanha,
				entidade["tipo"],
				entidade["nome"],
				entidade.get("descricao", ""),
				entidade.get("status", "ativo"),
				list(entidade.get("palavras_chave") or []),
				entidade.get("atualizada_em"),
			),
		)

	cur.execute("DELETE FROM combates WHERE id_campanha = %s", (id_campanha,))
	for combate in estado.get("combates") or []:
		cur.execute(
			"""
			INSERT INTO combates (
				id_campanha, ativo, modo, rodada, indice_turno,
				largura_grid, altura_grid, obstaculos, criado_em
			)
			VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, COALESCE(%s::timestamp, CURRENT_TIMESTAMP))
			RETURNING id_combate
			""",
			(
				id_campanha,
				bool(combate.get("ativo", True)),
				combate.get("modo", "combate_teatro"),
				int(combate.get("rodada", 1)),
				int(combate.get("indice_turno", 0)),
				int(combate.get("largura_grid", 12)),
				int(combate.get("altura_grid", 12)),
				json.dumps(combate.get("obstaculos") or [], ensure_ascii=False),
				combate.get("criado_em"),
			),
		)
		novo_id_combate = int(cur.fetchone()["id_combate"])
		for combatente in combate.get("combatentes") or []:
			cur.execute(
				"""
				INSERT INTO combatentes (
					id_combate, tipo, ref_id, nome, iniciativa, pv_atual, pv_maximo, ca,
					deslocamento_m, deslocamento_usado_m, pos_x, pos_y,
					condicoes, concentracao_magia, vivo
				)
				VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
				""",
				(
					novo_id_combate,
					combatente["tipo"],
					combatente.get("ref_id"),
					combatente["nome"],
					int(combatente.get("iniciativa", 10)),
					int(combatente.get("pv_atual", 10)),
					int(combatente.get("pv_maximo", 10)),
					int(combatente.get("ca", 10)),
					float(combatente.get("deslocamento_m", 9.0)),
					float(combatente.get("deslocamento_usado_m", 0.0)),
					int(combatente.get("pos_x", 0)),
					int(combatente.get("pos_y", 0)),
					json.dumps(combatente.get("condicoes") or [], ensure_ascii=False),
					combatente.get("concentracao_magia", ""),
					bool(combatente.get("vivo", True)),
				),
			)


def voltar_para_mensagem(conn, id_campanha: int, id_mensagem: int | None = None) -> dict:
	with conn.cursor() as cur:
		cur.execute("SELECT 1 FROM campanhas WHERE id_campanha = %s", (id_campanha,))
		if not cur.fetchone():
			raise LookupError("Campanha não encontrada.")

		if id_mensagem is None:
			cur.execute(
				"""
				SELECT id_mensagem, conteudo
				FROM mensagens
				WHERE id_campanha = %s AND papel = 'jogador'
				ORDER BY id_mensagem DESC
				LIMIT 1
				""",
				(id_campanha,),
			)
		else:
			cur.execute(
				"""
				SELECT id_mensagem, conteudo
				FROM mensagens
				WHERE id_campanha = %s AND id_mensagem = %s AND papel = 'jogador'
				""",
				(id_campanha, id_mensagem),
			)
		alvo = cur.fetchone()
		if not alvo:
			raise LookupError("Nenhuma mensagem do jogador encontrada para desfazer.")

		id_alvo = int(alvo["id_mensagem"])
		texto_alvo = alvo["conteudo"]

		cur.execute(
			"""
			SELECT estado_anterior
			FROM checkpoints_turno
			WHERE id_campanha = %s AND id_mensagem_jogador = %s
			ORDER BY id_checkpoint DESC
			LIMIT 1
			""",
			(id_campanha, id_alvo),
		)
		checkpoint = cur.fetchone()
		if checkpoint:
			restaurar_estado_completo(cur, id_campanha, checkpoint["estado_anterior"])
			estado_restaurado = True
		else:
			cur.execute(
				"UPDATE campanhas SET atualizada_em = CURRENT_TIMESTAMP WHERE id_campanha = %s",
				(id_campanha,),
			)
			estado_restaurado = False

		cur.execute(
			"""
			DELETE FROM mensagens
			WHERE id_campanha = %s AND id_mensagem >= %s
			RETURNING id_mensagem
			""",
			(id_campanha, id_alvo),
		)
		mensagens_removidas = len(cur.fetchall())

	conn.commit()
	return {
		"id_mensagem_desfeita": id_alvo,
		"texto_restaurado": texto_alvo,
		"mensagens_removidas": mensagens_removidas,
		"estado_restaurado": estado_restaurado,
	}
