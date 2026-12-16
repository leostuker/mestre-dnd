from backend.regras import ATRIBUTOS_SIGLAS, PERICIAS_ATRIBUTOS

PERGUNTAS_ROTEAMENTO = {
	"precisa_ferramenta_complexa": {
		"type": "noul",
		"instructions": "A última ação do jogador exige ferramentas complexas de estado, combate, magia, inventário, SRD ou múltiplas rolagens encadeadas?",
		"criteria": {
			"true_description": "Envolve ataque, combate, iniciativa, conjurar magia, gasto de espaço ou recurso, alterar PV, inventário, moedas, consultar SRD, descanso longo/curto, avanço de tempo, registrar entidade no Codex ou várias ações em sequência.",
			"false_description": "É apenas narração/diálogo sem mudança mecânica de estado, ou exige no máximo um único teste simples de perícia, atributo ou salvaguarda do jogador.",
		},
	},
	"precisa_rolagem": {
		"type": "noul",
		"instructions": "A última ação do jogador tem resultado incerto e exige rolagem de d20?",
		"criteria": {
			"true_description": "Tentativa de mentir, blefar, persuadir, intimidar, investigar, perceber algo oculto, se esconder, escalar, arrombar, saltar, resistir a efeito ou qualquer ação com chance real de falha.",
			"false_description": "Diálogo casual sem resistência, movimento seguro, pergunta simples ao mestre ou observação óbvia sem risco nem incerteza.",
		},
	},
	"tipo_teste": {
		"type": "choice",
		"instructions": "Se exigir um único teste simples do jogador, qual é o tipo do teste?",
		"criteria": {
			"pericia": "Teste de uma das 18 perícias de D&D 2024.",
			"atributo": "Teste puro de atributo sem perícia aplicável.",
			"salvaguarda": "Teste de resistência (salvaguarda) para evitar ou reduzir efeito.",
			"outro": "Não se aplica, ataque, magia ou ação múltipla.",
		},
	},
	"chave_teste": {
		"type": "choice",
		"instructions": "Qual perícia ou atributo corresponde ao teste principal da ação do jogador?",
		"criteria": {
			"acrobacia": "Equilíbrio, pirueta, escapar de agarrão ou manobra ágil.",
			"arcanismo": "Conhecimento arcano, runas, itens mágicos ou planos.",
			"atletismo": "Escalar, nadar, saltar, empurrar ou agarrar pela força.",
			"atuacao": "Disfarce teatral, música, dança ou entreter público.",
			"enganacao": "Mentir, blefar, disfarçar intenções ou usar identidade falsa.",
			"furtividade": "Esconder-se, mover-se em silêncio ou passar despercebido.",
			"historia": "Fatos antigos, linhagens, reinos ou eventos históricos.",
			"intimidacao": "Ameaçar, coagir ou impor medo a alguém.",
			"intuicao": "Perceber mentiras, intenções ocultas ou estado emocional.",
			"investigacao": "Procurar pistas, deduzir mecanismos ou examinar detalhes de perto.",
			"lidar com animais": "Acalmar, montar, treinar ou conduzir animais.",
			"medicina": "Estabilizar feridos, diagnosticar venenos ou doenças.",
			"natureza": "Flora, fauna, clima, terreno ou criaturas naturais.",
			"percepcao": "Notar perigos, emboscadas, sons ou detalhes à distância.",
			"persuasao": "Convencer, negociar ou pedir favor com diplomacia.",
			"prestidigitacao": "Punga, truque de mãos, abrir fechaduras ou desarmar armadilhas.",
			"religiao": "Divindades, rituais sagrados, símbolos religiosos ou cultos.",
			"sobrevivencia": "Rastrear, caçar, orientar-se em ermos ou prever tempo.",
			"for": "Teste puro de Força física bruta.",
			"des": "Teste puro de Destreza, reflexo ou coordenação.",
			"con": "Teste puro de Constituição, fôlego ou resistência física.",
			"int": "Teste puro de Inteligência, lógica ou memória.",
			"sab": "Teste puro de Sabedoria ou força de vontade.",
			"car": "Teste puro de Carisma ou presença pessoal.",
		},
	},
	"dificuldade_cd": {
		"type": "choice",
		"instructions": "Qual é a Classe de Dificuldade (CD) mais adequada para essa ação em D&D 2024?",
		"criteria": {
			"5": "Muito fácil, quase automático.",
			"10": "Fácil, desafio cotidiano simples.",
			"15": "Média, desafio padrão com risco real.",
			"20": "Difícil, exige perícia treinada ou sorte.",
			"25": "Muito difícil, feito heroico ou alvo muito resistente.",
		},
	},
	"vantagem": {
		"type": "choice",
		"instructions": "As circunstâncias da cena concedem vantagem ou desvantagem nessa rolagem?",
		"criteria": {
			"normal": "Condições normais sem favorecimento nem prejuízo claro.",
			"vantagem": "Ajuda direta, posição muito favorável ou condição que concede vantagem.",
			"desvantagem": "Obscuridade, ferimento severo, distração ou condição que impõe desvantagem.",
		},
	},
}


def montar_entrada_decisao(prompt_usuario: str, texto_jogador: str, modo_atual: str) -> str:
	return (
		f"MODO ATUAL DA CAMPANHA: {modo_atual}\n"
		f"ÚLTIMA AÇÃO DO JOGADOR: {texto_jogador}\n\n"
		f"{prompt_usuario}"
	)


def classificar_rota_turno(respostas: dict | None, modo_atual: str) -> dict:
	modo = (modo_atual or "exploracao").strip().lower()
	if modo == "sessao_zero" or not respostas:
		return {"rota": "ferramentas"}

	complexa = respostas.get("precisa_ferramenta_complexa") or {}
	rolagem = respostas.get("precisa_rolagem") or {}

	p_complexa = float(complexa.get("noul") or 0.0)
	p_rolagem = float(rolagem.get("noul") or 0.0)
	conf_rolagem = float(rolagem.get("confidence") or 0.0)

	if modo in ("combate", "combate_grid"):
		if p_complexa < 0.25 and p_rolagem < 0.25 and conf_rolagem >= 0.70:
			return {"rota": "narracao_pura"}
		return {"rota": "ferramentas"}

	if p_complexa >= 0.45:
		return {"rota": "ferramentas"}

	if p_rolagem < 0.45 and conf_rolagem >= 0.65:
		return {"rota": "narracao_pura"}

	if p_rolagem >= 0.55:
		tipo_ans = respostas.get("tipo_teste") or {}
		chave_ans = respostas.get("chave_teste") or {}
		cd_ans = respostas.get("dificuldade_cd") or {}
		vant_ans = respostas.get("vantagem") or {}

		tipo_val = (tipo_ans.get("choice") or "").strip()
		tipo_conf = float(tipo_ans.get("confidence") or 0.0)
		chave_val = (chave_ans.get("choice") or "").strip()
		chave_conf = float(chave_ans.get("confidence") or 0.0)

		if tipo_val not in ("pericia", "atributo", "salvaguarda") or tipo_conf < 0.60 or chave_conf < 0.55:
			return {"rota": "ferramentas"}

		if tipo_val == "pericia" and chave_val not in PERICIAS_ATRIBUTOS:
			return {"rota": "ferramentas"}
		if tipo_val in ("atributo", "salvaguarda") and chave_val not in ATRIBUTOS_SIGLAS:
			return {"rota": "ferramentas"}

		cd_raw = str(cd_ans.get("choice") or "15").strip()
		cd_val = int(cd_raw) if cd_raw.isdigit() else 15

		vant_raw = (vant_ans.get("choice") or "normal").strip()
		vant_val = vant_raw if vant_raw in ("normal", "vantagem", "desvantagem") else "normal"

		return {
			"rota": "teste_simples",
			"tipo": tipo_val,
			"chave": chave_val,
			"cd": cd_val,
			"vantagem": vant_val,
		}

	return {"rota": "ferramentas"}


def planejar_rota_turno(provedor, prompt_usuario: str, texto_jogador: str, modo_atual: str) -> dict:
	if (modo_atual or "exploracao").strip().lower() == "sessao_zero":
		return {"rota": "ferramentas"}
	entrada = montar_entrada_decisao(prompt_usuario, texto_jogador, modo_atual)
	respostas = provedor.decidir(entrada, PERGUNTAS_ROTEAMENTO)
	return classificar_rota_turno(respostas, modo_atual)
