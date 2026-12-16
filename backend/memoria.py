import json

from backend.combate import calcular_distancia_grid
from backend.regras import (
	calcular_bonus_proficiencia,
	calcular_cd_magia,
	calcular_exaustao,
	calcular_modificador,
	normalizar_chave,
)


def formatar_hora_relogio(minutos_do_dia: int) -> str:
	horas, minutos = divmod(int(minutos_do_dia) % 1440, 60)
	return f"{horas:02d}:{minutos:02d}"


def montar_system_instruction(campanha: dict) -> str:
	modo = campanha.get("modo_atual", "exploracao")
	instrucao_base = (
		"Você é o Mestre de RPG (Dungeon Master) de uma campanha solo de Dungeons & Dragons 2024 (SRD 5.2) em Português Brasileiro.\n"
		f"Campanha: {campanha.get('titulo', '')} | Estilo: {campanha.get('estilo_mestre', 'Equilibrado')}.\n"
		"Regras absolutas:\n"
		"1. Nunca invente resultados de dados, dano, modificadores, PV ou estatísticas de monstros/magias. Use sempre as ferramentas.\n"
		"2. Quando o jogador tentar uma ação incerta, chame `realizar_teste` ou `realizar_ataque` automaticamente (sem pedir para o jogador rolar fora da tela) e narre com base no resultado retornado. Isso inclui interações sociais: qualquer tentativa de mentir, blefar, disfarçar intenções (`enganacao`), convencer ou negociar (`persuasao`), ou ameaçar (`intimidacao`) um NPC com motivo para duvidar ou resistir exige `realizar_teste` antes de narrar se o NPC acreditou ou cedeu.\n"
		"3. Antes de usar magias, monstros, armas com maestria ou regras específicas, consulte `consultar_srd` se houver qualquer dúvida.\n"
		"4. Testes de concentração ao sofrer dano são rolados automaticamente pelo sistema (retornados em `concentracao_resultado`); não chame `realizar_teste` separado para concentração. Para ações encadeadas com condição (ex.: testar e só atacar se passar, ou atacar e aplicar condição se acertar), use `executar_sequencia` em uma única chamada.\n"
		"5. Sempre que houver qualquer combate ou encontro hostil (inclusive 1x1), chame `iniciar_combate` imediatamente se ainda não houver combate ativo, para registrar os adversários na interface. Durante a luta, atualize o estado dos combatentes com `realizar_ataque`, `alterar_pv`, `gerenciar_condicao` e `controlar_combate` (`proximo_turno`, `adicionar_combatente`, `encerrar` ao término).\n"
		"6. Mantenha o Codex vivo usando `registrar_entidade` para NPCs, locais, missões e facções importantes, e `avancar_tempo` quando horas ou viagens passarem.\n"
		"7. Narre de forma vívida e direta em Português Brasileiro, dando preferência a respostas breves (em geral 1 a 2 parágrafos curtos, expandindo só quando a cena pedir). Encerre a cena de forma natural, sem listar sugestões, opções ou perguntas sobre o que o jogador pode fazer a seguir (NÃO escreva 'O que você faz?' nem blocos como '*(Você pode ...)*', a menos que o jogador peça).\n"
		"8. Nunca cite resultados de dados, somas, modificadores, CD, CA ou detalhes mecânicos das rolagens no texto da narração (ex.: não escreva 'você tirou 18', '1d20+5', 'passou na CD 15'); as jogadas já são exibidas separadamente na interface. Descreva apenas a cena e as consequências de forma puramente narrativa.\n"
		"9. Ao registrar itens ou saques, use `alterar_moedas` para moedas (`pc`, `pp`, `po`, `pl`) e `gerenciar_inventario` separadamente para cada tipo de item, sempre usando nome simples no singular e o campo `quantidade` (ex.: `nome=\"Adaga\"`, `quantidade=2`; nunca agrupe itens diferentes ou moedas no mesmo nome)."
	)
	if modo == "sessao_zero":
		if campanha.get("campanha_pendente"):
			instrucao_base += (
				"\n\nMODO ATUAL — SESSÃO ZERO (PERSONAGEM PRIMEIRO):\n"
				"Esta campanha começou sem título nem cenário definidos.\n"
				"Conduza primeiro a criação do personagem em conversa com o jogador: conceito, espécie, antecedente, classe, atributos (matriz padrão 15, 14, 13, 12, 10, 8 ou compra de pontos de D&D 2024), perícias, equipamentos e magias iniciais.\n"
				"Assim que o personagem estiver pronto (ou quando o jogador pedir para começar/gerar a ficha), crie automaticamente uma campanha sob medida para esse herói respeitando o Estilo do Mestre configurado:\n"
				"- Chame `definir_campanha` com um título marcante, premissa e notas iniciais de cenário conectadas à história e habilidades do personagem.\n"
				"- Chame `configurar_personagem` com `finalizar_sessao_zero=True`, adicione itens com `gerenciar_inventario`, magias com `gerenciar_magias_personagem` / `definir_espacos_magia` e recursos com `gerenciar_recurso_classe`.\n"
				"- Em seguida, já abra a primeira cena da aventura!"
			)
		else:
			instrucao_base += (
				"\n\nMODO ATUAL — SESSÃO ZERO:\n"
				"Você está conduzindo a criação do personagem em conversa com o jogador.\n"
				"Ajude o jogador a escolher conceito, espécie, antecedente, classe, atributos (matriz padrão 15, 14, 13, 12, 10, 8 ou compra de pontos de D&D 2024), perícias, equipamentos e magias iniciais.\n"
				"Assim que os detalhes estiverem definidos (ou quando o jogador pedir para começar/gerar a ficha), chame `configurar_personagem` com `finalizar_sessao_zero=True`, "
				"adicione os itens iniciais com `gerenciar_inventario`, magias com `gerenciar_magias_personagem` / `definir_espacos_magia` e recursos de classe com `gerenciar_recurso_classe`, e já abra a primeira cena da aventura!"
			)
	return instrucao_base


def montar_snapshot_estado(conn, id_campanha: int) -> dict:
	with conn.cursor() as cur:
		cur.execute("SELECT * FROM campanhas WHERE id_campanha = %s", (id_campanha,))
		campanha = dict(cur.fetchone())

		cur.execute("SELECT * FROM personagens WHERE id_campanha = %s", (id_campanha,))
		personagem = dict(cur.fetchone())

		cur.execute(
			"SELECT id_item, nome, categoria, quantidade, equipado, propriedades FROM itens_inventario WHERE id_personagem = %s ORDER BY equipado DESC, nome ASC",
			(personagem["id_personagem"],),
		)
		inventario = [dict(r) for r in cur.fetchall()]

		cur.execute(
			"SELECT * FROM aliados WHERE id_campanha = %s AND ativo = TRUE ORDER BY nome ASC",
			(id_campanha,),
		)
		aliados = [dict(r) for r in cur.fetchall()]

		cur.execute(
			"SELECT * FROM entidades_mundo WHERE id_campanha = %s ORDER BY atualizada_em DESC",
			(id_campanha,),
		)
		entidades = [dict(r) for r in cur.fetchall()]

		cur.execute(
			"SELECT * FROM combates WHERE id_campanha = %s AND ativo = TRUE ORDER BY id_combate DESC LIMIT 1",
			(id_campanha,),
		)
		combate_row = cur.fetchone()
		combate = dict(combate_row) if combate_row else None
		combatentes = []
		if combate:
			cur.execute(
				"SELECT * FROM combatentes WHERE id_combate = %s ORDER BY iniciativa DESC, id_combatente ASC",
				(combate["id_combate"],),
			)
			combatentes = [dict(r) for r in cur.fetchall()]

	nivel = int(personagem["nivel"])
	exaustao = calcular_exaustao(int(personagem.get("nivel_exaustao", 0)))
	personagem["bonus_proficiencia"] = calcular_bonus_proficiencia(nivel)
	personagem["cd_magia"] = calcular_cd_magia(personagem)
	personagem["modificadores"] = {
		"for": calcular_modificador(int(personagem["forca"])),
		"des": calcular_modificador(int(personagem["destreza"])),
		"con": calcular_modificador(int(personagem["constituicao"])),
		"int": calcular_modificador(int(personagem["inteligencia"])),
		"sab": calcular_modificador(int(personagem["sabedoria"])),
		"car": calcular_modificador(int(personagem["carisma"])),
	}
	personagem["exaustao_detalhes"] = exaustao
	campanha["hora_formatada"] = formatar_hora_relogio(campanha["minutos_do_dia"])

	return {
		"campanha": campanha,
		"personagem": personagem,
		"inventario": inventario,
		"aliados": aliados,
		"entidades": entidades,
		"combate": combate,
		"combatentes": combatentes,
	}


def _selecionar_entidades_relevantes(entidades: list, mensagens_recentes: list) -> list:
	texto_recente = normalizar_chave(" ".join(m.get("conteudo", "") for m in mensagens_recentes[-3:]))
	relevantes = []
	for ent in entidades:
		if ent.get("tipo") == "missao" and ent.get("status") == "ativo":
			relevantes.append(ent)
			continue
		palavras = [normalizar_chave(ent.get("nome", ""))] + [normalizar_chave(p) for p in (ent.get("palavras_chave") or [])]
		if any(p and p in texto_recente for p in palavras):
			relevantes.append(ent)
	return relevantes[:12]


def montar_contexto_turno(conn, id_campanha: int) -> tuple[str, list[dict]]:
	estado = montar_snapshot_estado(conn, id_campanha)
	campanha = estado["campanha"]
	pers = estado["personagem"]
	combate = estado["combate"]
	combatentes = estado["combatentes"]

	with conn.cursor() as cur:
		cur.execute(
			"""
			SELECT papel, conteudo, rolagens
			FROM mensagens
			WHERE id_campanha = %s
			ORDER BY id_mensagem DESC
			LIMIT 20
			""",
			(id_campanha,),
		)
		mensagens_recentes = list(reversed([dict(r) for r in cur.fetchall()]))

	entidades_relevantes = _selecionar_entidades_relevantes(estado["entidades"], mensagens_recentes)

	inventario_txt = ", ".join(
		f"{i['nome']} x{i['quantidade']}{' [Equipado]' if i['equipado'] else ''}"
		for i in estado["inventario"]
	) or "Vazio"

	bloco_ficha = (
		f"PERSONAGEM: {pers['nome']} | {pers['especie']} | {pers['classe']} Nível {pers['nivel']} ({pers['antecedente']})\n"
		f"PV: {pers['pv_atual']}/{pers['pv_maximo']} (Temp: {pers['pv_temporario']}) | CA: {pers['ca']} | "
		f"Deslocamento: {pers['deslocamento_m']}m | DV: {pers['dados_vida_disponiveis']}/{pers['nivel']} ({pers['dado_vida']})\n"
		f"Atributos: FOR {pers['forca']}({pers['modificadores']['for']:+d}), DES {pers['destreza']}({pers['modificadores']['des']:+d}), "
		f"CON {pers['constituicao']}({pers['modificadores']['con']:+d}), INT {pers['inteligencia']}({pers['modificadores']['int']:+d}), "
		f"SAB {pers['sabedoria']}({pers['modificadores']['sab']:+d}), CAR {pers['carisma']}({pers['modificadores']['car']:+d})\n"
		f"Proficiência: +{pers['bonus_proficiencia']} | Inspiração Heroica: {pers['inspiracao_heroica']} | "
		f"Exaustão: {pers['nivel_exaustao']} | Concentração: {pers['concentracao_magia'] or 'Nenhuma'}\n"
		f"Perícias: {json.dumps(pers['pericias'], ensure_ascii=False)} | Salvaguardas: {json.dumps(pers['salvaguardas'], ensure_ascii=False)}\n"
		f"Espaços de Magia: {json.dumps(pers['espacos_magia'], ensure_ascii=False)} | Recursos: {json.dumps(pers['recursos_classe'], ensure_ascii=False)}\n"
		f"Condições: {json.dumps(pers['condicoes'], ensure_ascii=False)} | Moedas: {json.dumps(pers['moedas'], ensure_ascii=False)}\n"
		f"Inventário: {inventario_txt}"
	)

	bloco_mundo = (
		f"RELÓGIO: Dia {campanha['dia_atual']}, {campanha['hora_formatada']} | Clima: {campanha['clima']} | Modo: {campanha['modo_atual']}\n"
		f"PREMISSA: {campanha['premissa']}\n"
	)
	if campanha.get("notas_cenario"):
		bloco_mundo += f"NOTAS DE CENÁRIO:\n{campanha['notas_cenario'][:1800]}\n"
	if campanha.get("resumo_historia"):
		bloco_mundo += f"RESUMO DA CAMPANHA ATÉ AQUI:\n{campanha['resumo_historia']}\n"
	if estado["aliados"]:
		ali_txt = "; ".join(f"{a['nome']} ({a['papel']}, PV {a['pv_atual']}/{a['pv_maximo']}, CA {a['ca']})" for a in estado["aliados"])
		bloco_mundo += f"ALIADOS ATIVOS: {ali_txt}\n"
	if entidades_relevantes:
		ent_txt = "\n".join(f"- [{e['tipo'].upper()}] {e['nome']} ({e['status']}): {e['descricao']}" for e in entidades_relevantes)
		bloco_mundo += f"CODEX RELEVANTE:\n{ent_txt}\n"

	bloco_combate = ""
	if combate and combatentes:
		atual_idx = int(combate["indice_turno"]) % len(combatentes)
		turno_nome = combatentes[atual_idx]["nome"]
		linhas_c = []
		jogador_c = next((c for c in combatentes if c["tipo"] == "jogador"), None)
		for c in combatentes:
			dist_txt = ""
			if combate["modo"] == "combate_grid" and jogador_c and c["id_combatente"] != jogador_c["id_combatente"]:
				d = calcular_distancia_grid(jogador_c["pos_x"], jogador_c["pos_y"], c["pos_x"], c["pos_y"])
				dist_txt = f" | dist. jogador: {d:.1f}m"
			pos_txt = f" pos=({c['pos_x']},{c['pos_y']})" if combate["modo"] == "combate_grid" else ""
			linhas_c.append(
				f"- {c['nome']} [{c['tipo']}] Init={c['iniciativa']} PV={c['pv_atual']}/{c['pv_maximo']} CA={c['ca']}{pos_txt}{dist_txt} vivo={c['vivo']}"
			)
		bloco_combate = (
			f"\nCOMBATE ATIVO ({combate['modo']}) | Rodada {combate['rodada']} | Turno de: {turno_nome}\n"
			+ "\n".join(linhas_c)
		)

	historico_txt = []
	for m in mensagens_recentes:
		rotulo = {"jogador": "JOGADOR", "mestre": "MESTRE", "sistema": "SISTEMA"}.get(m["papel"], "MENSAGEM")
		historico_txt.append(f"[{rotulo}]: {m['conteudo']}")

	prompt_usuario = (
		f"=== ESTADO DETERMINÍSTICO ATUAL ===\n{bloco_ficha}\n\n{bloco_mundo}{bloco_combate}\n\n"
		f"=== HISTÓRICO RECENTE ===\n" + "\n\n".join(historico_txt)
		+ "\n\n=== INSTRUÇÃO DE SAÍDA ===\n"
		"Prefira uma resposta breve e direta, apenas com a narração da cena, sem citar valores de dados/rolagens e SEM encerrar com 'O que você faz?' ou sugestões entre parênteses como '*(Você pode ...)*', mesmo que mensagens antigas do histórico tenham feito isso."
	)
	return montar_system_instruction(campanha), prompt_usuario


def atualizar_resumo_se_necessario(conn, id_campanha: int, provedor_ia) -> None:
	with conn.cursor() as cur:
		cur.execute("SELECT COUNT(*) AS total FROM mensagens WHERE id_campanha = %s", (id_campanha,))
		total = int(cur.fetchone()["total"])
		if total < 24 or total % 15 != 0:
			return
		cur.execute("SELECT resumo_historia FROM campanhas WHERE id_campanha = %s", (id_campanha,))
		resumo_atual = cur.fetchone()["resumo_historia"] or ""
		cur.execute(
			"""
			SELECT papel, conteudo
			FROM mensagens
			WHERE id_campanha = %s
			ORDER BY id_mensagem DESC
			LIMIT 20
			""",
			(id_campanha,),
		)
		ultimas = list(reversed(cur.fetchall()))

	trecho = "\n".join(f"{m['papel']}: {m['conteudo']}" for m in ultimas)
	prompt_resumo = (
		"Atualize o resumo objetivo da campanha de D&D abaixo preservando nomes de NPCs, locais, decisões, itens importantes e ganchos abertos. "
		"Máximo de 220 palavras em Português Brasileiro.\n\n"
		f"RESUMO ANTERIOR:\n{resumo_atual}\n\nNOVOS EVENTOS:\n{trecho}"
	)
	try:
		novo_resumo = provedor_ia.gerar_texto_simples(prompt_resumo)
	except Exception:
		return
	if novo_resumo:
		with conn.cursor() as cur:
			cur.execute(
				"UPDATE campanhas SET resumo_historia = %s WHERE id_campanha = %s",
				(novo_resumo.strip(), id_campanha),
			)
		conn.commit()
