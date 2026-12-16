import json

from backend.combate import (
	calcular_distancia_grid,
	determinar_modo_combate,
	validar_movimento,
	verificar_linha_de_visao,
)
from backend.regras import (
	ATRIBUTOS_SIGLAS,
	PERICIAS_ATRIBUTOS,
	aplicar_descanso_curto,
	aplicar_descanso_longo,
	calcular_bonus_proficiencia,
	calcular_cd_concentracao,
	calcular_cd_magia,
	calcular_exaustao,
	calcular_modificador,
	normalizar_chave,
	resolver_teste_morte,
	rolar_d20,
	rolar_expressao,
)
from backend.srd import consultar_srd

DEFINICOES_FERRAMENTAS = [
	{
		"type": "function",
		"name": "configurar_personagem",
		"description": "Cria ou atualiza a ficha base do personagem do jogador na Sessão Zero ou ao ajustar atributos.",
		"parameters": {
			"type": "object",
			"properties": {
				"nome": {"type": "string"},
				"especie": {"type": "string"},
				"antecedente": {"type": "string"},
				"classe": {"type": "string"},
				"subclasse": {"type": "string"},
				"nivel": {"type": "integer"},
				"atributos": {
					"type": "object",
					"properties": {
						"for": {"type": "integer"},
						"des": {"type": "integer"},
						"con": {"type": "integer"},
						"int": {"type": "integer"},
						"sab": {"type": "integer"},
						"car": {"type": "integer"},
					},
				},
				"pv_maximo": {"type": "integer"},
				"ca": {"type": "integer"},
				"deslocamento_m": {"type": "number"},
				"dado_vida": {"type": "string"},
				"atributo_conjuracao": {"type": "string"},
				"pericias_proficientes": {"type": "array", "items": {"type": "string"}},
				"pericias_especializacao": {"type": "array", "items": {"type": "string"}},
				"salvaguardas_proficientes": {"type": "array", "items": {"type": "string"}},
				"idiomas": {"type": "array", "items": {"type": "string"}},
				"tracos": {"type": "array", "items": {"type": "string"}},
				"finalizar_sessao_zero": {"type": "boolean"},
			},
			"required": ["nome", "especie", "classe", "nivel", "atributos", "pv_maximo", "ca"],
		},
	},
	{
		"type": "function",
		"name": "gerenciar_magias_personagem",
		"description": "Adiciona, remove, prepara ou desprepara magias na ficha do personagem.",
		"parameters": {
			"type": "object",
			"properties": {
				"acao": {"type": "string", "enum": ["adicionar", "remover", "preparar", "despreparar"]},
				"nome_magia": {"type": "string"},
				"circulo": {"type": "integer"},
				"ritual": {"type": "boolean"},
				"concentracao": {"type": "boolean"},
				"descricao_curta": {"type": "string"},
			},
			"required": ["acao", "nome_magia"],
		},
	},
	{
		"type": "function",
		"name": "definir_espacos_magia",
		"description": "Define os espaços de magia máximos por círculo do personagem (ex: {'1': 2}).",
		"parameters": {
			"type": "object",
			"properties": {
				"espacos_maximos": {"type": "object"},
			},
			"required": ["espacos_maximos"],
		},
	},
	{
		"type": "function",
		"name": "gerenciar_recurso_classe",
		"description": "Cria, gasta ou recupera recursos de classe como Fúria, Retomar o Fôlego, Pontos de Foco ou Canalizar Divindade.",
		"parameters": {
			"type": "object",
			"properties": {
				"acao": {"type": "string", "enum": ["criar", "gastar", "recuperar"]},
				"nome": {"type": "string"},
				"maximo": {"type": "integer"},
				"quantidade": {"type": "integer"},
				"recarga": {"type": "string", "enum": ["curto", "longo"]},
			},
			"required": ["acao", "nome"],
		},
	},
	{
		"type": "function",
		"name": "subir_nivel",
		"description": "Evolui o personagem para um novo nível aplicando aumento de PV, novos traços, atributos e espaços de magia.",
		"parameters": {
			"type": "object",
			"properties": {
				"novo_nivel": {"type": "integer"},
				"aumento_pv": {"type": "integer"},
				"novos_tracos": {"type": "array", "items": {"type": "string"}},
				"novos_espacos_magia": {"type": "object"},
				"aumento_atributos": {"type": "object"},
			},
			"required": ["novo_nivel", "aumento_pv"],
		},
	},
	{
		"type": "function",
		"name": "rolar_dado",
		"description": "Rola dados genéricos no backend (ex: 2d6+3, 1d100) com suporte a vantagem ou desvantagem.",
		"parameters": {
			"type": "object",
			"properties": {
				"expressao": {"type": "string"},
				"motivo": {"type": "string"},
				"vantagem": {"type": "string", "enum": ["normal", "vantagem", "desvantagem"]},
			},
			"required": ["expressao", "motivo"],
		},
	},
	{
		"type": "function",
		"name": "realizar_teste",
		"description": "Executa um teste de perícia, atributo ou salvaguarda usando automaticamente os bônus reais da ficha e Exaustão 2024. Use também em interações sociais incertas: mentira/blefe (enganacao), convencimento/negociação (persuasao), ameaça (intimidacao) e leitura de intenções (intuicao).",
		"parameters": {
			"type": "object",
			"properties": {
				"alvo": {"type": "string"},
				"tipo": {"type": "string", "enum": ["pericia", "atributo", "salvaguarda"]},
				"chave": {"type": "string"},
				"cd": {"type": "integer"},
				"vantagem": {"type": "string", "enum": ["normal", "vantagem", "desvantagem"]},
				"usar_inspiracao_heroica": {"type": "boolean"},
				"motivo": {"type": "string"},
			},
			"required": ["alvo", "tipo", "chave", "motivo"],
		},
	},
	{
		"type": "function",
		"name": "realizar_ataque",
		"description": "Executa uma jogada de ataque contra a CA real do alvo, detecta crítico e aplica dano se acertar.",
		"parameters": {
			"type": "object",
			"properties": {
				"atacante": {"type": "string"},
				"alvo": {"type": "string"},
				"nome_ataque": {"type": "string"},
				"bonus_ataque": {"type": "integer"},
				"expressao_dano": {"type": "string"},
				"tipo_dano": {"type": "string"},
				"maestria_arma": {"type": "string"},
				"vantagem": {"type": "string", "enum": ["normal", "vantagem", "desvantagem"]},
				"aplicar_dano_automatico": {"type": "boolean"},
			},
			"required": ["atacante", "alvo", "nome_ataque", "expressao_dano", "tipo_dano"],
		},
	},
	{
		"type": "function",
		"name": "alterar_pv",
		"description": "Aplica dano, cura ou PV temporário ao jogador, aliado ou combatente inimigo. Verifica concentração ao sofrer dano.",
		"parameters": {
			"type": "object",
			"properties": {
				"alvo": {"type": "string"},
				"delta": {"type": "integer"},
				"tipo": {"type": "string", "enum": ["dano", "cura", "temporario"]},
				"tipo_dano": {"type": "string"},
				"motivo": {"type": "string"},
			},
			"required": ["alvo", "delta", "tipo", "motivo"],
		},
	},
	{
		"type": "function",
		"name": "gerenciar_condicao",
		"description": "Adiciona ou remove uma condição de D&D 2024 no alvo, ou ajusta seu nível de Exaustão (0 a 6).",
		"parameters": {
			"type": "object",
			"properties": {
				"alvo": {"type": "string"},
				"condicao": {"type": "string"},
				"ativo": {"type": "boolean"},
				"nivel_exaustao": {"type": "integer"},
			},
			"required": ["alvo", "condicao", "ativo"],
		},
	},
	{
		"type": "function",
		"name": "conjurar_magia",
		"description": "Consome um espaço de magia do círculo usado (se > 0) e registra concentração ativa se necessário.",
		"parameters": {
			"type": "object",
			"properties": {
				"conjurador": {"type": "string"},
				"nome_magia": {"type": "string"},
				"circulo_usado": {"type": "integer"},
				"concentracao": {"type": "boolean"},
				"duracao_turnos": {"type": "integer"},
			},
			"required": ["conjurador", "nome_magia", "circulo_usado", "concentracao"],
		},
	},
	{
		"type": "function",
		"name": "teste_contra_morte",
		"description": "Rola uma salvaguarda contra a morte (CD 10) para o jogador quando estiver com 0 PV.",
		"parameters": {
			"type": "object",
			"properties": {
				"vantagem": {"type": "string", "enum": ["normal", "vantagem", "desvantagem"]},
			},
		},
	},
	{
		"type": "function",
		"name": "gerenciar_inspiracao_heroica",
		"description": "Concede ou consome a Inspiração Heroica (D&D 2024) do personagem.",
		"parameters": {
			"type": "object",
			"properties": {
				"acao": {"type": "string", "enum": ["conceder", "usar"]},
				"motivo": {"type": "string"},
			},
			"required": ["acao", "motivo"],
		},
	},
	{
		"type": "function",
		"name": "realizar_descanso",
		"description": "Executa um Descanso Curto (gastando Dados de Vida) ou Descanso Longo (regras de D&D 2024) e avança o relógio.",
		"parameters": {
			"type": "object",
			"properties": {
				"tipo": {"type": "string", "enum": ["curto", "longo"]},
				"dados_vida_gastos": {"type": "integer"},
			},
			"required": ["tipo"],
		},
	},
	{
		"type": "function",
		"name": "gerenciar_inventario",
		"description": "Adiciona, remove, equipa ou desequipa itens no inventário do personagem. Registre cada item separadamente com nome simples no singular e use `quantidade`; nunca coloque moedas aqui (use `alterar_moedas`).",
		"parameters": {
			"type": "object",
			"properties": {
				"acao": {"type": "string", "enum": ["adicionar", "remover", "equipar", "desequipar"]},
				"nome": {"type": "string"},
				"quantidade": {"type": "integer"},
				"categoria": {"type": "string"},
				"propriedades": {"type": "object"},
			},
			"required": ["acao", "nome"],
		},
	},
	{
		"type": "function",
		"name": "alterar_moedas",
		"description": "Adiciona ou subtrai moedas (pc, pp, po, pl) do personagem sem permitir saldo negativo.",
		"parameters": {
			"type": "object",
			"properties": {
				"delta_pc": {"type": "integer"},
				"delta_pp": {"type": "integer"},
				"delta_po": {"type": "integer"},
				"delta_pl": {"type": "integer"},
				"motivo": {"type": "string"},
			},
			"required": ["motivo"],
		},
	},
	{
		"type": "function",
		"name": "gerenciar_aliado",
		"description": "Adiciona, atualiza ou remove um aliado/companheiro NPC que acompanha o jogador solo.",
		"parameters": {
			"type": "object",
			"properties": {
				"acao": {"type": "string", "enum": ["adicionar", "atualizar", "remover"]},
				"nome": {"type": "string"},
				"papel": {"type": "string"},
				"pv_atual": {"type": "integer"},
				"pv_maximo": {"type": "integer"},
				"ca": {"type": "integer"},
				"deslocamento_m": {"type": "number"},
				"bonus_ataque": {"type": "integer"},
				"dano_padrao": {"type": "string"},
				"notas": {"type": "string"},
			},
			"required": ["acao", "nome"],
		},
	},
	{
		"type": "function",
		"name": "registrar_entidade",
		"description": "Cria ou atualiza um NPC, local, missão ou facção no Codex da campanha.",
		"parameters": {
			"type": "object",
			"properties": {
				"tipo": {"type": "string", "enum": ["npc", "local", "missao", "faccao"]},
				"nome": {"type": "string"},
				"descricao": {"type": "string"},
				"status": {"type": "string"},
				"palavras_chave": {"type": "array", "items": {"type": "string"}},
			},
			"required": ["tipo", "nome", "descricao"],
		},
	},
	{
		"type": "function",
		"name": "avancar_tempo",
		"description": "Avança o relógio da campanha em minutos e opcionalmente atualiza o clima.",
		"parameters": {
			"type": "object",
			"properties": {
				"minutos": {"type": "integer"},
				"novo_clima": {"type": "string"},
				"motivo": {"type": "string"},
			},
			"required": ["minutos", "motivo"],
		},
	},
	{
		"type": "function",
		"name": "iniciar_combate",
		"description": "Inicia um combate, rola iniciativa de todos e ativa grid tático automaticamente se houver 4 ou mais combatentes.",
		"parameters": {
			"type": "object",
			"properties": {
				"inimigos": {
					"type": "array",
					"items": {
						"type": "object",
						"properties": {
							"nome": {"type": "string"},
							"slug_srd": {"type": "string"},
							"pv_maximo": {"type": "integer"},
							"ca": {"type": "integer"},
							"bonus_iniciativa": {"type": "integer"},
							"deslocamento_m": {"type": "number"},
							"x": {"type": "integer"},
							"y": {"type": "integer"},
						},
						"required": ["nome", "pv_maximo", "ca"],
					},
				},
				"largura_grid": {"type": "integer"},
				"altura_grid": {"type": "integer"},
				"obstaculos": {
					"type": "array",
					"items": {
						"type": "object",
						"properties": {
							"x": {"type": "integer"},
							"y": {"type": "integer"},
							"tipo": {"type": "string", "enum": ["parede", "pilar", "dificil", "agua_profunda"]},
						},
						"required": ["x", "y", "tipo"],
					},
				},
			},
			"required": ["inimigos"],
		},
	},
	{
		"type": "function",
		"name": "controlar_combate",
		"description": "Controla o combate ativo: avança turno, move combatentes no grid, adiciona reforços ou encerra o encontro.",
		"parameters": {
			"type": "object",
			"properties": {
				"acao": {"type": "string", "enum": ["proximo_turno", "mover", "adicionar_combatente", "encerrar"]},
				"combatente": {"type": "string"},
				"x": {"type": "integer"},
				"y": {"type": "integer"},
				"novo_combatente": {
					"type": "object",
					"properties": {
						"nome": {"type": "string"},
						"tipo": {"type": "string", "enum": ["inimigo", "aliado"]},
						"pv_maximo": {"type": "integer"},
						"ca": {"type": "integer"},
						"bonus_iniciativa": {"type": "integer"},
						"deslocamento_m": {"type": "number"},
						"x": {"type": "integer"},
						"y": {"type": "integer"},
					},
				},
			},
			"required": ["acao"],
		},
	},
	{
		"type": "function",
		"name": "definir_campanha",
		"description": "Define ou atualiza o título, a premissa e as notas de cenário da campanha, encerrando o estado de campanha pendente após a criação do personagem.",
		"parameters": {
			"type": "object",
			"properties": {
				"titulo": {"type": "string"},
				"premissa": {"type": "string"},
				"notas_cenario": {"type": "string"},
				"clima": {"type": "string"},
			},
			"required": ["titulo", "premissa"],
		},
	},
	{
		"type": "function",
		"name": "consultar_srd",
		"description": "Consulta a base local oficial do SRD 5.2 (D&D 2024) para magias, monstros, equipamentos, itens mágicos, condições ou regras.",
		"parameters": {
			"type": "object",
			"properties": {
				"categoria": {
					"type": "string",
					"enum": ["magia", "monstro", "equipamento", "item_magico", "condicao", "regra"],
				},
				"busca": {"type": "string"},
			},
			"required": ["categoria", "busca"],
		},
	},
	{
		"type": "function",
		"name": "executar_sequencia",
		"description": "Executa em lote uma sequência de ferramentas no servidor em uma única chamada, com suporte a ramificação condicional (se_sucesso/se_falha) baseada no passo anterior.",
		"parameters": {
			"type": "object",
			"properties": {
				"passos": {
					"type": "array",
					"items": {
						"type": "object",
						"properties": {
							"ferramenta": {"type": "string"},
							"argumentos": {"type": "object"},
							"condicao": {
								"type": "string",
								"enum": ["sempre", "se_sucesso", "se_falha"],
							},
						},
						"required": ["ferramenta", "argumentos"],
					},
				},
			},
			"required": ["passos"],
		},
	},
]


def _buscar_personagem(cur, id_campanha: int) -> dict | None:
	cur.execute("SELECT * FROM personagens WHERE id_campanha = %s", (id_campanha,))
	return cur.fetchone()


def _buscar_combate_ativo(cur, id_campanha: int) -> dict | None:
	cur.execute(
		"SELECT * FROM combates WHERE id_campanha = %s AND ativo = TRUE ORDER BY id_combate DESC LIMIT 1",
		(id_campanha,),
	)
	return cur.fetchone()


def _buscar_combatentes(cur, id_combate: int) -> list:
	cur.execute(
		"SELECT * FROM combatentes WHERE id_combate = %s ORDER BY iniciativa DESC, id_combatente ASC",
		(id_combate,),
	)
	return list(cur.fetchall())


def _corresponder_nome(alvo: str, candidato: str) -> bool:
	return normalizar_chave(alvo) == normalizar_chave(candidato)


def _resolver_alvo_combate_ou_ficha(cur, id_campanha: int, alvo: str) -> tuple[str, dict | None]:
	alvo_norm = normalizar_chave(alvo)
	personagem = _buscar_personagem(cur, id_campanha)
	if alvo_norm in ("jogador", "personagem", "eu") or (personagem and _corresponder_nome(alvo, personagem["nome"])):
		return "personagem", personagem

	combate = _buscar_combate_ativo(cur, id_campanha)
	if combate:
		for c in _buscar_combatentes(cur, combate["id_combate"]):
			if _corresponder_nome(alvo, c["nome"]):
				return "combatente", c

	cur.execute("SELECT * FROM aliados WHERE id_campanha = %s AND ativo = TRUE", (id_campanha,))
	for ali in cur.fetchall():
		if _corresponder_nome(alvo, ali["nome"]):
			return "aliado", ali

	return "desconhecido", None


def _avancar_relogio_campanha(cur, id_campanha: int, minutos: int, novo_clima: str | None = None) -> dict:
	cur.execute("SELECT dia_atual, minutos_do_dia, clima FROM campanhas WHERE id_campanha = %s", (id_campanha,))
	camp = cur.fetchone()
	total_min = int(camp["minutos_do_dia"]) + int(minutos)
	dias_extras, minutos_restantes = divmod(total_min, 1440)
	novo_dia = int(camp["dia_atual"]) + dias_extras
	clima_final = novo_clima if novo_clima else camp["clima"]
	cur.execute(
		"""
		UPDATE campanhas
		SET dia_atual = %s, minutos_do_dia = %s, clima = %s, atualizada_em = CURRENT_TIMESTAMP
		WHERE id_campanha = %s
		""",
		(novo_dia, minutos_restantes, clima_final, id_campanha),
	)
	return {"dia_atual": novo_dia, "minutos_do_dia": minutos_restantes, "clima": clima_final}


def _registrar_badge_rolagem(eventos_ui: list, titulo: str, detalhes: str, sucesso: bool | None = None, critico: bool = False):
	badge = {
		"titulo": titulo,
		"detalhes": detalhes,
		"sucesso": sucesso,
		"critico": critico,
	}
	eventos_ui.append({"tipo": "rolagem", "dados": badge})


def _sincronizar_pv_combatente_se_ativo(cur, id_campanha: int, nome: str, pv_atual: int, pv_maximo: int | None = None):
	combate = _buscar_combate_ativo(cur, id_campanha)
	if not combate:
		return
	for c in _buscar_combatentes(cur, combate["id_combate"]):
		if _corresponder_nome(nome, c["nome"]):
			novo_max = pv_maximo if pv_maximo is not None else c["pv_maximo"]
			cur.execute(
				"UPDATE combatentes SET pv_atual = %s, pv_maximo = %s, vivo = %s WHERE id_combatente = %s",
				(pv_atual, novo_max, pv_atual > 0, c["id_combatente"]),
			)


def _exec_configurar_personagem(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	atrib = args.get("atributos") or {}
	nivel = max(1, min(20, int(args.get("nivel", 1))))
	pv_max = max(1, int(args.get("pv_maximo", 10)))
	pericias = {
		"proficientes": args.get("pericias_proficientes") or [],
		"especializacao": args.get("pericias_especializacao") or [],
	}
	salvaguardas = args.get("salvaguardas_proficientes") or []
	idiomas = args.get("idiomas") or ["Comum"]
	tracos = args.get("tracos") or []

	cur.execute(
		"""
		UPDATE personagens
		SET nome = %s,
			especie = %s,
			antecedente = %s,
			classe = %s,
			subclasse = %s,
			nivel = %s,
			forca = %s,
			destreza = %s,
			constituicao = %s,
			inteligencia = %s,
			sabedoria = %s,
			carisma = %s,
			pv_atual = %s,
			pv_maximo = %s,
			ca = %s,
			deslocamento_m = %s,
			dado_vida = %s,
			dados_vida_disponiveis = %s,
			atributo_conjuracao = %s,
			pericias = %s::jsonb,
			salvaguardas = %s::jsonb,
			idiomas = %s::jsonb,
			tracos = %s::jsonb
		WHERE id_campanha = %s
		RETURNING *
		""",
		(
			args["nome"],
			args.get("especie", "Humano"),
			args.get("antecedente", "Aventureiro"),
			args["classe"],
			args.get("subclasse", ""),
			nivel,
			int(atrib.get("for", 10)),
			int(atrib.get("des", 10)),
			int(atrib.get("con", 10)),
			int(atrib.get("int", 10)),
			int(atrib.get("sab", 10)),
			int(atrib.get("car", 10)),
			pv_max,
			pv_max,
			int(args.get("ca", 10)),
			float(args.get("deslocamento_m", 9.0)),
			args.get("dado_vida", "d8"),
			nivel,
			args.get("atributo_conjuracao", ""),
			json.dumps(pericias, ensure_ascii=False),
			json.dumps(salvaguardas, ensure_ascii=False),
			json.dumps(idiomas, ensure_ascii=False),
			json.dumps(tracos, ensure_ascii=False),
			id_campanha,
		),
	)
	personagem = dict(cur.fetchone())

	if args.get("finalizar_sessao_zero"):
		cur.execute(
			"UPDATE campanhas SET modo_atual = 'exploracao', atualizada_em = CURRENT_TIMESTAMP WHERE id_campanha = %s",
			(id_campanha,),
		)

	eventos_ui.append({"tipo": "estado"})
	return {
		"status": "ok",
		"nome": personagem["nome"],
		"bonus_proficiencia": calcular_bonus_proficiencia(nivel),
		"cd_magia": calcular_cd_magia(personagem),
		"sessao_zero_finalizada": bool(args.get("finalizar_sessao_zero")),
	}


def _exec_gerenciar_magias_personagem(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	magias = list(personagem.get("magias") or [])
	acao = args["acao"]
	nome_magia = args["nome_magia"]
	encontrada = next((m for m in magias if _corresponder_nome(nome_magia, m["nome"])), None)

	if acao == "adicionar":
		if not encontrada:
			srd_hits = consultar_srd("magia", nome_magia, 1)
			info_srd = srd_hits[0] if srd_hits else {}
			magias.append(
				{
					"nome": info_srd.get("nome", nome_magia),
					"circulo": int(args.get("circulo", info_srd.get("nivel", 0))),
					"preparada": True,
					"ritual": bool(args.get("ritual", info_srd.get("ritual", False))),
					"concentracao": bool(args.get("concentracao", info_srd.get("concentracao", False))),
					"descricao_curta": args.get("descricao_curta") or info_srd.get("subtitulo", ""),
				}
			)
	elif acao == "remover" and encontrada:
		magias = [m for m in magias if not _corresponder_nome(nome_magia, m["nome"])]
	elif acao in ("preparar", "despreparar") and encontrada:
		encontrada["preparada"] = acao == "preparar"

	cur.execute(
		"UPDATE personagens SET magias = %s::jsonb WHERE id_campanha = %s",
		(json.dumps(magias, ensure_ascii=False), id_campanha),
	)
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "total_magias": len(magias)}


def _exec_definir_espacos_magia(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	espacos = dict(personagem.get("espacos_magia") or {"maximos": {}, "gastos": {}})
	novos_max = {str(k): int(v) for k, v in (args.get("espacos_maximos") or {}).items()}
	gastos_atuais = espacos.get("gastos") or {}
	espacos["maximos"] = novos_max
	espacos["gastos"] = {k: min(int(gastos_atuais.get(k, 0)), v) for k, v in novos_max.items()}
	cur.execute(
		"UPDATE personagens SET espacos_magia = %s::jsonb WHERE id_campanha = %s",
		(json.dumps(espacos, ensure_ascii=False), id_campanha),
	)
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "espacos_magia": espacos}


def _exec_gerenciar_recurso_classe(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	recursos = list(personagem.get("recursos_classe") or [])
	acao = args["acao"]
	nome = args["nome"]
	qtd = max(1, int(args.get("quantidade", 1)))
	encontrado = next((r for r in recursos if _corresponder_nome(nome, r["nome"])), None)

	if acao == "criar":
		maximo = max(1, int(args.get("maximo", 1)))
		recarga = args.get("recarga", "longo")
		if encontrado:
			encontrado["maximo"] = maximo
			encontrado["atual"] = maximo
			encontrado["recarga"] = recarga
		else:
			recursos.append({"nome": nome, "atual": maximo, "maximo": maximo, "recarga": recarga})
	elif acao == "gastar":
		if not encontrado:
			return {"erro": f"Recurso '{nome}' não encontrado na ficha."}
		if encontrado["atual"] < qtd:
			return {"erro": f"Recurso '{nome}' insuficiente ({encontrado['atual']}/{encontrado['maximo']})."}
		encontrado["atual"] -= qtd
	elif acao == "recuperar":
		if not encontrado:
			return {"erro": f"Recurso '{nome}' não encontrado na ficha."}
		encontrado["atual"] = min(encontrado["maximo"], encontrado["atual"] + qtd)

	cur.execute(
		"UPDATE personagens SET recursos_classe = %s::jsonb WHERE id_campanha = %s",
		(json.dumps(recursos, ensure_ascii=False), id_campanha),
	)
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "recursos_classe": recursos}


def _exec_subir_nivel(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	novo_nivel = max(1, min(20, int(args["novo_nivel"])))
	aumento_pv = max(1, int(args["aumento_pv"]))
	novo_pv_max = int(personagem["pv_maximo"]) + aumento_pv
	novo_pv_atual = int(personagem["pv_atual"]) + aumento_pv

	tracos = list(personagem.get("tracos") or [])
	for t in args.get("novos_tracos") or []:
		if t not in tracos:
			tracos.append(t)

	campos_atrib = {
		"forca": int(personagem["forca"]),
		"destreza": int(personagem["destreza"]),
		"constituicao": int(personagem["constituicao"]),
		"inteligencia": int(personagem["inteligencia"]),
		"sabedoria": int(personagem["sabedoria"]),
		"carisma": int(personagem["carisma"]),
	}
	for k, delta in (args.get("aumento_atributos") or {}).items():
		chave = ATRIBUTOS_SIGLAS.get(normalizar_chave(k))
		if chave:
			campos_atrib[chave] = min(30, campos_atrib[chave] + int(delta))

	espacos = dict(personagem.get("espacos_magia") or {"maximos": {}, "gastos": {}})
	if args.get("novos_espacos_magia"):
		espacos["maximos"] = {str(k): int(v) for k, v in args["novos_espacos_magia"].items()}
		for k in espacos["maximos"]:
			espacos["gastos"].setdefault(k, 0)

	cur.execute(
		"""
		UPDATE personagens
		SET nivel = %s, pv_maximo = %s, pv_atual = %s, dados_vida_disponiveis = %s,
			forca = %s, destreza = %s, constituicao = %s, inteligencia = %s, sabedoria = %s, carisma = %s,
			tracos = %s::jsonb, espacos_magia = %s::jsonb
		WHERE id_campanha = %s
		""",
		(
			novo_nivel,
			novo_pv_max,
			novo_pv_atual,
			novo_nivel,
			campos_atrib["forca"],
			campos_atrib["destreza"],
			campos_atrib["constituicao"],
			campos_atrib["inteligencia"],
			campos_atrib["sabedoria"],
			campos_atrib["carisma"],
			json.dumps(tracos, ensure_ascii=False),
			json.dumps(espacos, ensure_ascii=False),
			id_campanha,
		),
	)
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "nivel": novo_nivel, "pv_maximo": novo_pv_max, "bonus_proficiencia": calcular_bonus_proficiencia(novo_nivel)}


def _exec_rolar_dado(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	vantagem = args.get("vantagem", "normal")
	try:
		res = rolar_expressao(args["expressao"], vantagem=vantagem)
	except ValueError as erro:
		return {"erro": str(erro)}
	dados_txt = ", ".join(str(d["rolagens"]) if d["rolagens"] else d["termo"] for d in res["detalhes"])
	_registrar_badge_rolagem(
		eventos_ui,
		args["motivo"],
		f"{res['expressao']} ({dados_txt}) = {res['total']}",
	)
	return res


def _calcular_bonus_teste_personagem(personagem: dict, tipo: str, chave: str) -> tuple[int, int]:
	chave_norm = normalizar_chave(chave)
	nivel = int(personagem.get("nivel", 1))
	prof = calcular_bonus_proficiencia(nivel)
	exaustao = calcular_exaustao(int(personagem.get("nivel_exaustao", 0)))

	if tipo == "pericia":
		campo_atrib = PERICIAS_ATRIBUTOS.get(chave_norm)
		if not campo_atrib:
			raise ValueError(f"Perícia desconhecida: {chave}")
		mod = calcular_modificador(int(personagem.get(campo_atrib, 10)))
		pericias = personagem.get("pericias") or {}
		profs = [normalizar_chave(p) for p in pericias.get("proficientes", [])]
		specs = [normalizar_chave(p) for p in pericias.get("especializacao", [])]
		if chave_norm in specs:
			mod += prof * 2
		elif chave_norm in profs:
			mod += prof
		return mod + exaustao["penalidade_d20"], exaustao["penalidade_d20"]

	campo_atrib = ATRIBUTOS_SIGLAS.get(chave_norm)
	if not campo_atrib:
		raise ValueError(f"Atributo desconhecido: {chave}")
	mod = calcular_modificador(int(personagem.get(campo_atrib, 10)))
	if tipo == "salvaguarda":
		salvs = [normalizar_chave(s) for s in (personagem.get("salvaguardas") or [])]
		if chave_norm in salvs or ATRIBUTOS_SIGLAS.get(chave_norm) in [ATRIBUTOS_SIGLAS.get(s) for s in salvs]:
			mod += prof
	return mod + exaustao["penalidade_d20"], exaustao["penalidade_d20"]


def _exec_realizar_teste(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	tipo_alvo, registro = _resolver_alvo_combate_ou_ficha(cur, id_campanha, args["alvo"])
	vantagem = args.get("vantagem", "normal")
	bonus = 0
	penalidade_exaustao = 0

	if tipo_alvo == "personagem" and registro:
		bonus, penalidade_exaustao = _calcular_bonus_teste_personagem(registro, args["tipo"], args["chave"])

	d20_res = rolar_d20(vantagem)
	usou_inspiracao = False
	if args.get("usar_inspiracao_heroica") and tipo_alvo == "personagem" and registro and registro.get("inspiracao_heroica"):
		d20_res = rolar_d20(vantagem)
		cur.execute("UPDATE personagens SET inspiracao_heroica = FALSE WHERE id_campanha = %s", (id_campanha,))
		usou_inspiracao = True
		eventos_ui.append({"tipo": "estado"})

	total = d20_res["natural"] + bonus
	cd = args.get("cd")
	sucesso = total >= int(cd) if cd is not None else None

	sinal = "+" if bonus >= 0 else ""
	resumo_cd = f" vs CD {cd}" if cd is not None else ""
	status_txt = " · Sucesso" if sucesso is True else (" · Falha" if sucesso is False else "")
	_registrar_badge_rolagem(
		eventos_ui,
		f"{args['alvo']} · {args['chave']} ({args['motivo']})",
		f"1d20({d20_res['dados']}) {sinal}{bonus} = {total}{resumo_cd}{status_txt}",
		sucesso=sucesso,
		critico=d20_res["critico"],
	)

	return {
		"alvo": args["alvo"],
		"tipo": args["tipo"],
		"chave": args["chave"],
		"dados": d20_res["dados"],
		"natural": d20_res["natural"],
		"bonus": bonus,
		"penalidade_exaustao": penalidade_exaustao,
		"total": total,
		"cd": cd,
		"sucesso": sucesso,
		"critico": d20_res["critico"],
		"falha_critica": d20_res["falha_critica"],
		"usou_inspiracao_heroica": usou_inspiracao,
	}


def _aplicar_dano_no_registro(cur, id_campanha: int, tipo_alvo: str, registro: dict, dano: int, eventos_ui: list) -> dict:
	pv_temp = int(registro.get("pv_temporario", 0))
	pv_atual = int(registro.get("pv_atual", 0))
	pv_max = int(registro.get("pv_maximo", 1))
	dano_restante = max(0, int(dano))

	if pv_temp > 0:
		absorvido = min(pv_temp, dano_restante)
		pv_temp -= absorvido
		dano_restante -= absorvido

	novo_pv = max(0, pv_atual - dano_restante)
	dano_excedente = max(0, dano_restante - pv_atual)
	morte_instantanea = novo_pv == 0 and dano_excedente >= pv_max

	concentrando = registro.get("concentracao_magia", "")
	requer_concentracao = bool(concentrando and dano > 0 and novo_pv > 0)
	cd_concentracao = calcular_cd_concentracao(dano) if requer_concentracao else None
	concentracao_resultado = None
	conc_final = "" if novo_pv == 0 else concentrando

	if requer_concentracao:
		bonus_con = 0
		if tipo_alvo == "personagem":
			bonus_con, _ = _calcular_bonus_teste_personagem(registro, "salvaguarda", "con")
		elif tipo_alvo == "combatente" and registro.get("tipo") == "jogador":
			pers_conc = _buscar_personagem(cur, id_campanha)
			if pers_conc:
				bonus_con, _ = _calcular_bonus_teste_personagem(pers_conc, "salvaguarda", "con")
		d20_conc = rolar_d20("normal")
		total_conc = d20_conc["natural"] + bonus_con
		manteve_conc = total_conc >= cd_concentracao
		if not manteve_conc:
			conc_final = ""
		sinal_conc = "+" if bonus_con >= 0 else ""
		status_conc = "Manteve" if manteve_conc else "Perdeu"
		_registrar_badge_rolagem(
			eventos_ui,
			f"{registro.get('nome', 'Alvo')} · Concentração ({concentrando})",
			f"1d20({d20_conc['dados']}) {sinal_conc}{bonus_con} = {total_conc} vs CD {cd_concentracao} · {status_conc}",
			sucesso=manteve_conc,
			critico=d20_conc["critico"],
		)
		concentracao_resultado = {
			"magia": concentrando,
			"cd": cd_concentracao,
			"dados": d20_conc["dados"],
			"bonus": bonus_con,
			"total": total_conc,
			"manteve": manteve_conc,
		}

	if tipo_alvo == "personagem":
		cur.execute(
			"UPDATE personagens SET pv_atual = %s, pv_temporario = %s, concentracao_magia = %s WHERE id_campanha = %s",
			(novo_pv, pv_temp, conc_final, id_campanha),
		)
		_sincronizar_pv_combatente_se_ativo(cur, id_campanha, registro["nome"], novo_pv)
	elif tipo_alvo == "combatente":
		cur.execute(
			"UPDATE combatentes SET pv_atual = %s, vivo = %s, concentracao_magia = %s WHERE id_combatente = %s",
			(novo_pv, novo_pv > 0, conc_final, registro["id_combatente"]),
		)
		if registro["tipo"] == "jogador":
			cur.execute(
				"UPDATE personagens SET pv_atual = %s, concentracao_magia = %s WHERE id_campanha = %s",
				(novo_pv, conc_final, id_campanha),
			)
		elif registro["tipo"] == "aliado" and registro.get("ref_id"):
			cur.execute("UPDATE aliados SET pv_atual = %s WHERE id_aliado = %s", (novo_pv, registro["ref_id"]))
	elif tipo_alvo == "aliado":
		cur.execute("UPDATE aliados SET pv_atual = %s WHERE id_aliado = %s", (novo_pv, registro["id_aliado"]))
		_sincronizar_pv_combatente_se_ativo(cur, id_campanha, registro["nome"], novo_pv)

	eventos_ui.append({"tipo": "estado"})
	return {
		"pv_anterior": pv_atual,
		"pv_atual": novo_pv,
		"pv_maximo": pv_max,
		"dano_aplicado": dano,
		"morte_instantanea": morte_instantanea,
		"inconsciente": novo_pv == 0,
		"concentracao_resultado": concentracao_resultado,
	}


def _exec_realizar_ataque(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	tipo_alvo, registro_alvo = _resolver_alvo_combate_ou_ficha(cur, id_campanha, args["alvo"])
	if not registro_alvo:
		return {"erro": f"Alvo '{args['alvo']}' não encontrado."}

	ca_alvo = int(registro_alvo.get("ca", 10))
	bonus = int(args.get("bonus_ataque", 0))
	tipo_atacante, registro_atacante = _resolver_alvo_combate_ou_ficha(cur, id_campanha, args["atacante"])
	if tipo_atacante == "personagem" and registro_atacante:
		ex = calcular_exaustao(int(registro_atacante.get("nivel_exaustao", 0)))
		bonus += ex["penalidade_d20"]

	d20_res = rolar_d20(args.get("vantagem", "normal"))
	total_ataque = d20_res["natural"] + bonus
	acertou = d20_res["critico"] or (not d20_res["falha_critica"] and total_ataque >= ca_alvo)

	dano_res = None
	efeito_dano = None
	if acertou:
		dano_res = rolar_expressao(args["expressao_dano"], dobrar_dados=d20_res["critico"])
		dano_total = max(1, dano_res["total"])
		if args.get("aplicar_dano_automatico", True):
			efeito_dano = _aplicar_dano_no_registro(cur, id_campanha, tipo_alvo, registro_alvo, dano_total, eventos_ui)
		detalhe_txt = f"Acerto! Dano {dano_total} ({args['tipo_dano']})"
	else:
		detalhe_txt = "Erro!"

	sinal = "+" if bonus >= 0 else ""
	_registrar_badge_rolagem(
		eventos_ui,
		f"{args['atacante']} → {args['alvo']} ({args['nome_ataque']})",
		f"1d20({d20_res['dados']}) {sinal}{bonus} = {total_ataque} vs CA {ca_alvo} · {detalhe_txt}",
		sucesso=acertou,
		critico=d20_res["critico"],
	)

	return {
		"acertou": acertou,
		"critico": d20_res["critico"],
		"falha_critica": d20_res["falha_critica"],
		"total_ataque": total_ataque,
		"ca_alvo": ca_alvo,
		"maestria_arma": args.get("maestria_arma", ""),
		"dano": dano_res,
		"efeito_dano": efeito_dano,
	}


def _exec_alterar_pv(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	tipo_alvo, registro = _resolver_alvo_combate_ou_ficha(cur, id_campanha, args["alvo"])
	if not registro:
		return {"erro": f"Alvo '{args['alvo']}' não encontrado."}

	tipo = args["tipo"]
	delta = abs(int(args["delta"]))

	if tipo == "dano":
		return _aplicar_dano_no_registro(cur, id_campanha, tipo_alvo, registro, delta, eventos_ui)

	if tipo == "temporario":
		if tipo_alvo != "personagem":
			return {"erro": "PV temporário só está disponível na ficha do personagem principal."}
		novo_temp = max(int(registro.get("pv_temporario", 0)), delta)
		cur.execute("UPDATE personagens SET pv_temporario = %s WHERE id_campanha = %s", (novo_temp, id_campanha))
		eventos_ui.append({"tipo": "estado"})
		return {"pv_temporario": novo_temp}

	pv_max = int(registro.get("pv_maximo", 1))
	novo_pv = min(pv_max, int(registro.get("pv_atual", 0)) + delta)
	if tipo_alvo == "personagem":
		cur.execute(
			"UPDATE personagens SET pv_atual = %s, sucessos_morte = 0, falhas_morte = 0 WHERE id_campanha = %s",
			(novo_pv, id_campanha),
		)
		_sincronizar_pv_combatente_se_ativo(cur, id_campanha, registro["nome"], novo_pv)
	elif tipo_alvo == "combatente":
		cur.execute(
			"UPDATE combatentes SET pv_atual = %s, vivo = %s WHERE id_combatente = %s",
			(novo_pv, novo_pv > 0, registro["id_combatente"]),
		)
	elif tipo_alvo == "aliado":
		cur.execute("UPDATE aliados SET pv_atual = %s WHERE id_aliado = %s", (novo_pv, registro["id_aliado"]))
		_sincronizar_pv_combatente_se_ativo(cur, id_campanha, registro["nome"], novo_pv)

	eventos_ui.append({"tipo": "estado"})
	return {"pv_atual": novo_pv, "pv_maximo": pv_max, "cura": delta}


def _exec_gerenciar_condicao(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	tipo_alvo, registro = _resolver_alvo_combate_ou_ficha(cur, id_campanha, args["alvo"])
	if not registro:
		return {"erro": f"Alvo '{args['alvo']}' não encontrado."}

	condicao = args["condicao"].strip()
	ativo = bool(args["ativo"])

	if normalizar_chave(condicao) == "exaustao" and tipo_alvo == "personagem":
		nivel_ex = int(args.get("nivel_exaustao", 1 if ativo else 0))
		info_ex = calcular_exaustao(nivel_ex)
		cur.execute("UPDATE personagens SET nivel_exaustao = %s WHERE id_campanha = %s", (info_ex["nivel"], id_campanha))
		eventos_ui.append({"tipo": "estado"})
		return {"status": "ok", "exaustao": info_ex}

	condicoes = list(registro.get("condicoes") or [])
	if ativo and not any(_corresponder_nome(condicao, c) for c in condicoes):
		condicoes.append(condicao)
	elif not ativo:
		condicoes = [c for c in condicoes if not _corresponder_nome(condicao, c)]

	if tipo_alvo == "personagem":
		cur.execute(
			"UPDATE personagens SET condicoes = %s::jsonb WHERE id_campanha = %s",
			(json.dumps(condicoes, ensure_ascii=False), id_campanha),
		)
	elif tipo_alvo == "combatente":
		cur.execute(
			"UPDATE combatentes SET condicoes = %s::jsonb WHERE id_combatente = %s",
			(json.dumps(condicoes, ensure_ascii=False), registro["id_combatente"]),
		)
	elif tipo_alvo == "aliado":
		cur.execute(
			"UPDATE aliados SET condicoes = %s::jsonb WHERE id_aliado = %s",
			(json.dumps(condicoes, ensure_ascii=False), registro["id_aliado"]),
		)

	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "condicoes": condicoes}


def _exec_conjurar_magia(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	tipo_alvo, registro = _resolver_alvo_combate_ou_ficha(cur, id_campanha, args["conjurador"])
	circulo = int(args.get("circulo_usado", 0))
	concentracao = bool(args.get("concentracao", False))
	nome_magia = args["nome_magia"]
	espaco_restante = None

	if tipo_alvo == "personagem" and registro:
		espacos = dict(registro.get("espacos_magia") or {"maximos": {}, "gastos": {}})
		if circulo > 0:
			chave = str(circulo)
			max_c = int((espacos.get("maximos") or {}).get(chave, 0))
			gastos_c = int((espacos.get("gastos") or {}).get(chave, 0))
			if gastos_c >= max_c:
				return {"erro": f"Sem espaços de magia de {circulo}º círculo disponíveis ({gastos_c}/{max_c})."}
			espacos.setdefault("gastos", {})[chave] = gastos_c + 1
			espaco_restante = max_c - (gastos_c + 1)

		conc_atual = nome_magia if concentracao else registro.get("concentracao_magia", "")
		cur.execute(
			"UPDATE personagens SET espacos_magia = %s::jsonb, concentracao_magia = %s WHERE id_campanha = %s",
			(json.dumps(espacos, ensure_ascii=False), conc_atual, id_campanha),
		)
	elif tipo_alvo == "combatente" and registro and concentracao:
		cur.execute(
			"UPDATE combatentes SET concentracao_magia = %s WHERE id_combatente = %s",
			(nome_magia, registro["id_combatente"]),
		)

	eventos_ui.append({"tipo": "estado"})
	return {
		"status": "ok",
		"magia": nome_magia,
		"circulo_usado": circulo,
		"espacos_restantes": espaco_restante,
		"concentracao_ativa": nome_magia if concentracao else None,
	}


def _exec_teste_contra_morte(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	if int(personagem["pv_atual"]) > 0:
		return {"erro": "O personagem não está com 0 PV."}

	d20_res = rolar_d20(args.get("vantagem", "normal"))
	res = resolver_teste_morte(personagem["sucessos_morte"], personagem["falhas_morte"], d20_res["natural"])
	novo_pv = int(personagem["pv_atual"]) + res["pv_recuperado"]

	cur.execute(
		"UPDATE personagens SET sucessos_morte = %s, falhas_morte = %s, pv_atual = %s WHERE id_campanha = %s",
		(res["sucessos"], res["falhas"], novo_pv, id_campanha),
	)
	_registrar_badge_rolagem(
		eventos_ui,
		"Salvaguarda contra a Morte",
		f"1d20({d20_res['dados']}) = {d20_res['natural']} · Sucessos {res['sucessos']}/3, Falhas {res['falhas']}/3",
		sucesso=d20_res["natural"] >= 10,
		critico=d20_res["critico"],
	)
	eventos_ui.append({"tipo": "estado"})
	return res


def _exec_gerenciar_inspiracao_heroica(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	acao = args["acao"]
	if acao == "conceder":
		novo_valor = True
	else:
		if not personagem["inspiracao_heroica"]:
			return {"erro": "O personagem não possui Inspiração Heroica disponível."}
		novo_valor = False

	cur.execute("UPDATE personagens SET inspiracao_heroica = %s WHERE id_campanha = %s", (novo_valor, id_campanha))
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "inspiracao_heroica": novo_valor}


def _exec_realizar_descanso(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	tipo = args["tipo"]

	if tipo == "curto":
		res = aplicar_descanso_curto(personagem, int(args.get("dados_vida_gastos", 0)))
		cur.execute(
			"""
			UPDATE personagens
			SET pv_atual = %s, dados_vida_disponiveis = %s, recursos_classe = %s::jsonb
			WHERE id_campanha = %s
			""",
			(
				res["pv_atual"],
				res["dados_vida_restantes"],
				json.dumps(res["recursos_classe"], ensure_ascii=False),
				id_campanha,
			),
		)
		relogio = _avancar_relogio_campanha(cur, id_campanha, 60)
		if res["rolagens_cura"]:
			_registrar_badge_rolagem(
				eventos_ui,
				"Descanso Curto (Dados de Vida)",
				f"Recuperou {res['cura_efetiva']} PV ({res['dados_vida_gastos']} DV gastos)",
				sucesso=True,
			)
		eventos_ui.append({"tipo": "estado"})
		return {"tipo": "curto", **res, "relogio": relogio}

	res = aplicar_descanso_longo(personagem)
	cur.execute(
		"""
		UPDATE personagens
		SET pv_atual = %s, pv_temporario = 0, dados_vida_disponiveis = %s,
			nivel_exaustao = %s, sucessos_morte = 0, falhas_morte = 0,
			espacos_magia = %s::jsonb, recursos_classe = %s::jsonb
		WHERE id_campanha = %s
		""",
		(
			res["pv_atual"],
			res["dados_vida_disponiveis"],
			res["nivel_exaustao"],
			json.dumps(res["espacos_magia"], ensure_ascii=False),
			json.dumps(res["recursos_classe"], ensure_ascii=False),
			id_campanha,
		),
	)
	cur.execute("UPDATE aliados SET pv_atual = pv_maximo WHERE id_campanha = %s AND ativo = TRUE", (id_campanha,))
	relogio = _avancar_relogio_campanha(cur, id_campanha, 480)
	eventos_ui.append({"tipo": "estado"})
	return {"tipo": "longo", **res, "relogio": relogio}


def _exec_gerenciar_inventario(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	id_pers = personagem["id_personagem"]
	acao = args["acao"]
	nome = args["nome"].strip()
	qtd = max(1, int(args.get("quantidade", 1)))

	cur.execute(
		"SELECT * FROM itens_inventario WHERE id_personagem = %s AND LOWER(nome) = LOWER(%s) LIMIT 1",
		(id_pers, nome),
	)
	existente = cur.fetchone()

	if acao == "adicionar":
		if existente:
			cur.execute(
				"UPDATE itens_inventario SET quantidade = quantidade + %s WHERE id_item = %s",
				(qtd, existente["id_item"]),
			)
		else:
			cur.execute(
				"""
				INSERT INTO itens_inventario (id_personagem, nome, categoria, quantidade, equipado, propriedades)
				VALUES (%s, %s, %s, %s, FALSE, %s::jsonb)
				""",
				(
					id_pers,
					nome,
					args.get("categoria", "Equipamento"),
					qtd,
					json.dumps(args.get("propriedades") or {}, ensure_ascii=False),
				),
			)
	elif acao == "remover":
		if not existente:
			return {"erro": f"Item '{nome}' não encontrado no inventário."}
		nova_qtd = int(existente["quantidade"]) - qtd
		if nova_qtd <= 0:
			cur.execute("DELETE FROM itens_inventario WHERE id_item = %s", (existente["id_item"],))
		else:
			cur.execute("UPDATE itens_inventario SET quantidade = %s WHERE id_item = %s", (nova_qtd, existente["id_item"]))
	elif acao in ("equipar", "desequipar"):
		if not existente:
			return {"erro": f"Item '{nome}' não encontrado no inventário."}
		cur.execute("UPDATE itens_inventario SET equipado = %s WHERE id_item = %s", (acao == "equipar", existente["id_item"]))

	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "acao": acao, "item": nome}


def _exec_alterar_moedas(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	personagem = _buscar_personagem(cur, id_campanha)
	moedas = dict(personagem.get("moedas") or {"pc": 0, "pp": 0, "po": 0, "pl": 0})
	deltas = {
		"pc": int(args.get("delta_pc", 0)),
		"pp": int(args.get("delta_pp", 0)),
		"po": int(args.get("delta_po", 0)),
		"pl": int(args.get("delta_pl", 0)),
	}
	for chave, delta in deltas.items():
		novo_valor = int(moedas.get(chave, 0)) + delta
		if novo_valor < 0:
			return {"erro": f"Saldo insuficiente de {chave.upper()} (atual: {moedas.get(chave, 0)})."}
		moedas[chave] = novo_valor

	cur.execute(
		"UPDATE personagens SET moedas = %s::jsonb WHERE id_campanha = %s",
		(json.dumps(moedas, ensure_ascii=False), id_campanha),
	)
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "moedas": moedas}


def _exec_gerenciar_aliado(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	acao = args["acao"]
	nome = args["nome"].strip()
	cur.execute(
		"SELECT * FROM aliados WHERE id_campanha = %s AND LOWER(nome) = LOWER(%s) LIMIT 1",
		(id_campanha, nome),
	)
	existente = cur.fetchone()

	if acao == "remover":
		if existente:
			cur.execute("UPDATE aliados SET ativo = FALSE WHERE id_aliado = %s", (existente["id_aliado"],))
	elif acao == "adicionar" and not existente:
		pv_max = int(args.get("pv_maximo", 12))
		cur.execute(
			"""
			INSERT INTO aliados (id_campanha, nome, papel, pv_atual, pv_maximo, ca, deslocamento_m, bonus_ataque, dano_padrao, notas)
			VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
			""",
			(
				id_campanha,
				nome,
				args.get("papel", "Companheiro"),
				int(args.get("pv_atual", pv_max)),
				pv_max,
				int(args.get("ca", 13)),
				float(args.get("deslocamento_m", 9.0)),
				int(args.get("bonus_ataque", 3)),
				args.get("dano_padrao", "1d6+1"),
				args.get("notas", ""),
			),
		)
	elif existente:
		pv_max = int(args.get("pv_maximo", existente["pv_maximo"]))
		pv_atual = int(args.get("pv_atual", existente["pv_atual"]))
		cur.execute(
			"""
			UPDATE aliados
			SET papel = %s, pv_atual = %s, pv_maximo = %s, ca = %s, deslocamento_m = %s,
				bonus_ataque = %s, dano_padrao = %s, notas = %s, ativo = TRUE
			WHERE id_aliado = %s
			""",
			(
				args.get("papel", existente["papel"]),
				pv_atual,
				pv_max,
				int(args.get("ca", existente["ca"])),
				float(args.get("deslocamento_m", existente["deslocamento_m"])),
				int(args.get("bonus_ataque", existente["bonus_ataque"])),
				args.get("dano_padrao", existente["dano_padrao"]),
				args.get("notas", existente["notas"]),
				existente["id_aliado"],
			),
		)

	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "aliado": nome, "acao": acao}


def _exec_registrar_entidade(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	tipo = args["tipo"]
	nome = args["nome"].strip()
	descricao = args["descricao"]
	status = args.get("status", "ativo")
	palavras = args.get("palavras_chave") or [nome]

	cur.execute(
		"SELECT id_entidade FROM entidades_mundo WHERE id_campanha = %s AND tipo = %s AND LOWER(nome) = LOWER(%s) LIMIT 1",
		(id_campanha, tipo, nome),
	)
	existente = cur.fetchone()
	if existente:
		cur.execute(
			"""
			UPDATE entidades_mundo
			SET descricao = %s, status = %s, palavras_chave = %s, atualizada_em = CURRENT_TIMESTAMP
			WHERE id_entidade = %s
			""",
			(descricao, status, palavras, existente["id_entidade"]),
		)
	else:
		cur.execute(
			"""
			INSERT INTO entidades_mundo (id_campanha, tipo, nome, descricao, status, palavras_chave)
			VALUES (%s, %s, %s, %s, %s, %s)
			""",
			(id_campanha, tipo, nome, descricao, status, palavras),
		)

	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "tipo": tipo, "nome": nome, "entidade_status": status}


def _exec_avancar_tempo(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	relogio = _avancar_relogio_campanha(cur, id_campanha, int(args["minutos"]), args.get("novo_clima"))
	eventos_ui.append({"tipo": "estado"})
	return {"status": "ok", "relogio": relogio}


def _exec_iniciar_combate(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	combate_existente = _buscar_combate_ativo(cur, id_campanha)
	if combate_existente:
		cur.execute("UPDATE combates SET ativo = FALSE WHERE id_combate = %s", (combate_existente["id_combate"],))

	personagem = _buscar_personagem(cur, id_campanha)
	cur.execute("SELECT * FROM aliados WHERE id_campanha = %s AND ativo = TRUE", (id_campanha,))
	aliados = list(cur.fetchall())
	inimigos = args.get("inimigos") or []

	largura = max(6, min(24, int(args.get("largura_grid", 12))))
	altura = max(6, min(24, int(args.get("altura_grid", 12))))
	obstaculos = args.get("obstaculos") or []

	total_combatentes = 1 + len(aliados) + len(inimigos)
	modo = determinar_modo_combate(total_combatentes)

	cur.execute(
		"""
		INSERT INTO combates (id_campanha, ativo, modo, rodada, indice_turno, largura_grid, altura_grid, obstaculos)
		VALUES (%s, TRUE, %s, 1, 0, %s, %s, %s::jsonb)
		RETURNING id_combate
		""",
		(id_campanha, modo, largura, altura, json.dumps(obstaculos, ensure_ascii=False)),
	)
	id_combate = cur.fetchone()["id_combate"]

	lista_para_inserir = []
	mod_des = calcular_modificador(int(personagem["destreza"]))
	ex = calcular_exaustao(int(personagem.get("nivel_exaustao", 0)))
	init_jog = rolar_d20()["natural"] + mod_des + ex["penalidade_d20"]
	desl_jog = max(1.5, float(personagem["deslocamento_m"]) - ex["reducao_deslocamento_m"])
	lista_para_inserir.append(
		{
			"tipo": "jogador",
			"ref_id": personagem["id_personagem"],
			"nome": personagem["nome"],
			"iniciativa": init_jog,
			"pv_atual": int(personagem["pv_atual"]),
			"pv_maximo": int(personagem["pv_maximo"]),
			"ca": int(personagem["ca"]),
			"deslocamento_m": desl_jog,
			"pos_x": 1,
			"pos_y": altura // 2,
			"condicoes": personagem.get("condicoes") or [],
			"concentracao_magia": personagem.get("concentracao_magia", ""),
		}
	)

	for idx, ali in enumerate(aliados):
		init_ali = rolar_d20()["natural"] + 1
		lista_para_inserir.append(
			{
				"tipo": "aliado",
				"ref_id": ali["id_aliado"],
				"nome": ali["nome"],
				"iniciativa": init_ali,
				"pv_atual": int(ali["pv_atual"]),
				"pv_maximo": int(ali["pv_maximo"]),
				"ca": int(ali["ca"]),
				"deslocamento_m": float(ali["deslocamento_m"]),
				"pos_x": 1,
				"pos_y": max(0, min(altura - 1, (altura // 2) + idx + 1)),
				"condicoes": ali.get("condicoes") or [],
				"concentracao_magia": "",
			}
		)

	iniciativas_inimigos = [rolar_d20()["natural"] + int(ini.get("bonus_iniciativa", 0)) for ini in inimigos]
	media_iniciativa_inimigos = round(sum(iniciativas_inimigos) / len(iniciativas_inimigos)) if iniciativas_inimigos else 0

	for idx, ini in enumerate(inimigos):
		pos_x = int(ini.get("x", max(0, largura - 2)))
		pos_y = int(ini.get("y", max(0, min(altura - 1, (altura // 2) + idx - len(inimigos) // 2))))
		pv_max_ini = int(ini["pv_maximo"])
		lista_para_inserir.append(
			{
				"tipo": "inimigo",
				"ref_id": None,
				"nome": ini["nome"],
				"iniciativa": media_iniciativa_inimigos,
				"pv_atual": pv_max_ini,
				"pv_maximo": pv_max_ini,
				"ca": int(ini["ca"]),
				"deslocamento_m": float(ini.get("deslocamento_m", 9.0)),
				"pos_x": pos_x,
				"pos_y": pos_y,
				"condicoes": [],
				"concentracao_magia": "",
			}
		)

	for c in lista_para_inserir:
		cur.execute(
			"""
			INSERT INTO combatentes (
				id_combate, tipo, ref_id, nome, iniciativa, pv_atual, pv_maximo, ca,
				deslocamento_m, deslocamento_usado_m, pos_x, pos_y, condicoes, concentracao_magia, vivo
			)
			VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 0, %s, %s, %s::jsonb, %s, %s)
			""",
			(
				id_combate,
				c["tipo"],
				c["ref_id"],
				c["nome"],
				c["iniciativa"],
				c["pv_atual"],
				c["pv_maximo"],
				c["ca"],
				c["deslocamento_m"],
				c["pos_x"],
				c["pos_y"],
				json.dumps(c["condicoes"], ensure_ascii=False),
				c["concentracao_magia"],
				c["pv_atual"] > 0,
			),
		)

	cur.execute(
		"UPDATE campanhas SET modo_atual = %s, atualizada_em = CURRENT_TIMESTAMP WHERE id_campanha = %s",
		(modo, id_campanha),
	)
	ordenados = _buscar_combatentes(cur, id_combate)
	resumo_init = ", ".join(f"{c['nome']}: {c['iniciativa']}" for c in ordenados)
	_registrar_badge_rolagem(eventos_ui, f"Iniciativa ({modo})", resumo_init, sucesso=True)
	eventos_ui.append({"tipo": "estado"})

	return {
		"status": "ok",
		"modo": modo,
		"rodada": 1,
		"turno_atual": ordenados[0]["nome"] if ordenados else "",
		"ordem_iniciativa": [{"nome": c["nome"], "iniciativa": c["iniciativa"], "tipo": c["tipo"]} for c in ordenados],
	}


def _exec_controlar_combate(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	combate = _buscar_combate_ativo(cur, id_campanha)
	if not combate:
		return {"erro": "Não há combate ativo no momento."}

	acao = args["acao"]
	id_combate = combate["id_combate"]
	combatentes = _buscar_combatentes(cur, id_combate)

	if acao == "encerrar":
		cur.execute("UPDATE combates SET ativo = FALSE WHERE id_combate = %s", (id_combate,))
		cur.execute(
			"UPDATE campanhas SET modo_atual = 'exploracao', atualizada_em = CURRENT_TIMESTAMP WHERE id_campanha = %s",
			(id_campanha,),
		)
		eventos_ui.append({"tipo": "estado"})
		return {"status": "encerrado"}

	if acao == "proximo_turno":
		vivos = [c for c in combatentes if c["vivo"]]
		if not vivos:
			return {"erro": "Não há combatentes vivos."}
		novo_indice = (int(combate["indice_turno"]) + 1) % len(combatentes)
		nova_rodada = int(combate["rodada"]) + (1 if novo_indice == 0 else 0)
		tentativas = 0
		while not combatentes[novo_indice]["vivo"] and tentativas < len(combatentes):
			novo_indice = (novo_indice + 1) % len(combatentes)
			if novo_indice == 0:
				nova_rodada += 1
			tentativas += 1

		atual = combatentes[novo_indice]
		cur.execute("UPDATE combatentes SET deslocamento_usado_m = 0 WHERE id_combatente = %s", (atual["id_combatente"],))
		cur.execute(
			"UPDATE combates SET indice_turno = %s, rodada = %s WHERE id_combate = %s",
			(novo_indice, nova_rodada, id_combate),
		)
		eventos_ui.append({"tipo": "estado"})
		return {"status": "ok", "rodada": nova_rodada, "turno_atual": atual["nome"]}

	if acao == "mover":
		nome = args.get("combatente", "")
		alvo = next((c for c in combatentes if _corresponder_nome(nome, c["nome"])), None)
		if not alvo:
			return {"erro": f"Combatente '{nome}' não encontrado."}
		ocupados = [(c["pos_x"], c["pos_y"]) for c in combatentes if c["vivo"] and c["id_combatente"] != alvo["id_combatente"]]
		validacao = validar_movimento(
			alvo,
			int(args.get("x", 0)),
			int(args.get("y", 0)),
			combate["largura_grid"],
			combate["altura_grid"],
			combate["obstaculos"],
			ocupados,
		)
		if not validacao["valido"]:
			return {"erro": validacao["motivo"]}
		novo_usado = float(alvo["deslocamento_usado_m"]) + validacao["custo_m"]
		cur.execute(
			"UPDATE combatentes SET pos_x = %s, pos_y = %s, deslocamento_usado_m = %s WHERE id_combatente = %s",
			(int(args["x"]), int(args["y"]), novo_usado, alvo["id_combatente"]),
		)
		eventos_ui.append({"tipo": "estado"})
		return {"status": "ok", "combatente": alvo["nome"], "x": int(args["x"]), "y": int(args["y"]), **validacao}

	if acao == "adicionar_combatente":
		novo = args.get("novo_combatente") or {}
		init_val = rolar_d20()["natural"] + int(novo.get("bonus_iniciativa", 0))
		pv_max = int(novo.get("pv_maximo", 10))
		cur.execute(
			"""
			INSERT INTO combatentes (
				id_combate, tipo, ref_id, nome, iniciativa, pv_atual, pv_maximo, ca,
				deslocamento_m, deslocamento_usado_m, pos_x, pos_y, condicoes, concentracao_magia, vivo
			)
			VALUES (%s, %s, NULL, %s, %s, %s, %s, %s, %s, 0, %s, %s, '[]'::jsonb, '', TRUE)
			""",
			(
				id_combate,
				novo.get("tipo", "inimigo"),
				novo["nome"],
				init_val,
				pv_max,
				pv_max,
				int(novo.get("ca", 12)),
				float(novo.get("deslocamento_m", 9.0)),
				int(novo.get("x", combate["largura_grid"] - 1)),
				int(novo.get("y", combate["altura_grid"] // 2)),
			),
		)
		atualizados = _buscar_combatentes(cur, id_combate)
		novo_modo = determinar_modo_combate(len(atualizados))
		if novo_modo != combate["modo"]:
			cur.execute("UPDATE combates SET modo = %s WHERE id_combate = %s", (novo_modo, id_combate))
			cur.execute("UPDATE campanhas SET modo_atual = %s WHERE id_campanha = %s", (novo_modo, id_campanha))
		eventos_ui.append({"tipo": "estado"})
		return {"status": "ok", "nome": novo["nome"], "iniciativa": init_val, "modo": novo_modo}

	return {"erro": f"Ação de combate desconhecida: {acao}"}


def _exec_definir_campanha(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	titulo = (args.get("titulo") or "").strip()
	if not titulo:
		return {"erro": "O título da campanha não pode ser vazio."}
	premissa = (args.get("premissa") or "").strip()
	notas_cenario = (args.get("notas_cenario") or "").strip()
	clima = (args.get("clima") or "").strip()

	cur.execute(
		"""
		UPDATE campanhas
		SET titulo = %s,
			premissa = %s,
			notas_cenario = %s,
			clima = COALESCE(NULLIF(%s, ''), clima),
			campanha_pendente = FALSE,
			atualizada_em = CURRENT_TIMESTAMP
		WHERE id_campanha = %s
		RETURNING id_campanha, titulo, premissa, notas_cenario, clima, campanha_pendente
		""",
		(titulo, premissa, notas_cenario, clima, id_campanha),
	)
	atualizada = cur.fetchone()
	if not atualizada:
		return {"erro": "Campanha não encontrada."}
	eventos_ui.append({"tipo": "estado"})
	return dict(atualizada)


def _exec_consultar_srd(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	resultados = consultar_srd(args["categoria"], args["busca"], limite=4)
	return {"categoria": args["categoria"], "busca": args["busca"], "total": len(resultados), "resultados": resultados}


def _extrair_desfecho_passo(resultado: dict) -> bool | None:
	if not isinstance(resultado, dict):
		return None
	if "sucesso" in resultado and resultado["sucesso"] is not None:
		return bool(resultado["sucesso"])
	if "acertou" in resultado and resultado["acertou"] is not None:
		return bool(resultado["acertou"])
	return None


def _exec_executar_sequencia(cur, id_campanha: int, args: dict, eventos_ui: list) -> dict:
	passos = args.get("passos") or []
	resultados = []
	ultimo_desfecho = None

	for indice, passo in enumerate(passos):
		nome_ferramenta = (passo.get("ferramenta") or "").strip()
		condicao = (passo.get("condicao") or "sempre").strip()

		if condicao == "se_sucesso" and ultimo_desfecho is not True:
			resultados.append({"indice": indice, "ferramenta": nome_ferramenta, "ignorado": True, "motivo": "condicao_se_sucesso"})
			continue
		if condicao == "se_falha" and ultimo_desfecho is not False:
			resultados.append({"indice": indice, "ferramenta": nome_ferramenta, "ignorado": True, "motivo": "condicao_se_falha"})
			continue

		if nome_ferramenta == "executar_sequencia":
			resultados.append({"indice": indice, "ferramenta": nome_ferramenta, "erro": "Chamada recursiva não permitida."})
			ultimo_desfecho = None
			continue

		executor = EXECUTORES.get(nome_ferramenta)
		if not executor:
			resultados.append({"indice": indice, "ferramenta": nome_ferramenta, "erro": f"Ferramenta '{nome_ferramenta}' não existe."})
			ultimo_desfecho = None
			continue

		res_passo = executor(cur, id_campanha, passo.get("argumentos") or {}, eventos_ui)
		ultimo_desfecho = _extrair_desfecho_passo(res_passo)
		resultados.append({"indice": indice, "ferramenta": nome_ferramenta, "resultado": res_passo})

	return {"passos": resultados}


EXECUTORES = {
	"configurar_personagem": _exec_configurar_personagem,
	"gerenciar_magias_personagem": _exec_gerenciar_magias_personagem,
	"definir_espacos_magia": _exec_definir_espacos_magia,
	"gerenciar_recurso_classe": _exec_gerenciar_recurso_classe,
	"subir_nivel": _exec_subir_nivel,
	"rolar_dado": _exec_rolar_dado,
	"realizar_teste": _exec_realizar_teste,
	"realizar_ataque": _exec_realizar_ataque,
	"alterar_pv": _exec_alterar_pv,
	"gerenciar_condicao": _exec_gerenciar_condicao,
	"conjurar_magia": _exec_conjurar_magia,
	"teste_contra_morte": _exec_teste_contra_morte,
	"gerenciar_inspiracao_heroica": _exec_gerenciar_inspiracao_heroica,
	"realizar_descanso": _exec_realizar_descanso,
	"gerenciar_inventario": _exec_gerenciar_inventario,
	"alterar_moedas": _exec_alterar_moedas,
	"gerenciar_aliado": _exec_gerenciar_aliado,
	"registrar_entidade": _exec_registrar_entidade,
	"avancar_tempo": _exec_avancar_tempo,
	"iniciar_combate": _exec_iniciar_combate,
	"controlar_combate": _exec_controlar_combate,
	"definir_campanha": _exec_definir_campanha,
	"consultar_srd": _exec_consultar_srd,
	"executar_sequencia": _exec_executar_sequencia,
}


EXCLUIDAS_POR_MODO = {
	"sessao_zero": {"iniciar_combate", "controlar_combate", "teste_contra_morte"},
	"combate": {"definir_campanha", "configurar_personagem", "realizar_descanso"},
	"combate_grid": {"definir_campanha", "configurar_personagem", "realizar_descanso"},
	"exploracao": {"teste_contra_morte", "controlar_combate"},
}


def filtrar_ferramentas_por_modo(modo: str | None) -> list[dict]:
	excluidas = EXCLUIDAS_POR_MODO.get((modo or "exploracao").strip().lower(), set())
	if not excluidas:
		return list(DEFINICOES_FERRAMENTAS)
	return [f for f in DEFINICOES_FERRAMENTAS if f["name"] not in excluidas]


def executar_ferramenta(conn, id_campanha: int, nome: str, argumentos: dict) -> tuple[dict, list]:
	executor = EXECUTORES.get(nome)
	if not executor:
		return {"erro": f"Ferramenta '{nome}' não existe."}, []
	eventos_ui = []
	with conn.cursor() as cur:
		resultado = executor(cur, id_campanha, argumentos or {}, eventos_ui)
	conn.commit()
	return resultado, eventos_ui
