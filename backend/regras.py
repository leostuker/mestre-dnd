import math
import random
import re

PERICIAS_ATRIBUTOS = {
	"acrobacia": "destreza",
	"arcanismo": "inteligencia",
	"atletismo": "forca",
	"atuacao": "carisma",
	"enganacao": "carisma",
	"furtividade": "destreza",
	"historia": "inteligencia",
	"intimidacao": "carisma",
	"intuicao": "sabedoria",
	"investigacao": "inteligencia",
	"lidar com animais": "sabedoria",
	"medicina": "sabedoria",
	"natureza": "inteligencia",
	"percepcao": "sabedoria",
	"persuasao": "carisma",
	"prestidigitacao": "destreza",
	"religiao": "inteligencia",
	"sobrevivencia": "sabedoria",
}

ATRIBUTOS_SIGLAS = {
	"for": "forca",
	"forca": "forca",
	"str": "forca",
	"des": "destreza",
	"destreza": "destreza",
	"dex": "destreza",
	"con": "constituicao",
	"constituicao": "constituicao",
	"int": "inteligencia",
	"inteligencia": "inteligencia",
	"sab": "sabedoria",
	"sabedoria": "sabedoria",
	"wis": "sabedoria",
	"car": "carisma",
	"carisma": "carisma",
	"cha": "carisma",
}

TABELA_XP_NIVEL = {
	1: 0,
	2: 300,
	3: 900,
	4: 2700,
	5: 6500,
	6: 14000,
	7: 23000,
	8: 34000,
	9: 48000,
	10: 64000,
	11: 85000,
	12: 100000,
	13: 120000,
	14: 140000,
	15: 165000,
	16: 195000,
	17: 225000,
	18: 265000,
	19: 305000,
	20: 355000,
}


def normalizar_chave(texto: str) -> str:
	mapa = str.maketrans("áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ", "aaaaaeeeeiiiiooooouuuucaaaaaeeeeiiiiooooouuuuc")
	return texto.strip().lower().translate(mapa)


def calcular_modificador(valor: int) -> int:
	return math.floor((valor - 10) / 2)


def calcular_bonus_proficiencia(nivel: int) -> int:
	nivel_limpo = max(1, min(20, int(nivel)))
	return 2 + ((nivel_limpo - 1) // 4)


def calcular_exaustao(nivel_exaustao: int) -> dict:
	nivel = max(0, min(6, int(nivel_exaustao)))
	return {
		"nivel": nivel,
		"penalidade_d20": -2 * nivel,
		"reducao_deslocamento_m": 1.5 * nivel,
		"morto": nivel >= 6,
	}


def calcular_cd_concentracao(dano: int) -> int:
	return max(10, int(dano) // 2)


def calcular_cd_magia(personagem: dict) -> int:
	attr = normalizar_chave(personagem.get("atributo_conjuracao", ""))
	campo = ATRIBUTOS_SIGLAS.get(attr, "")
	if not campo:
		return 0
	mod = calcular_modificador(int(personagem.get(campo, 10)))
	prof = calcular_bonus_proficiencia(int(personagem.get("nivel", 1)))
	return 8 + prof + mod


def rolar_d20(vantagem: str = "normal") -> dict:
	d1 = random.randint(1, 20)
	modo = (vantagem or "normal").strip().lower()
	if modo in ("vantagem", "desvantagem"):
		d2 = random.randint(1, 20)
		escolhido = max(d1, d2) if modo == "vantagem" else min(d1, d2)
		return {
			"dados": [d1, d2],
			"natural": escolhido,
			"vantagem": modo,
			"critico": escolhido == 20,
			"falha_critica": escolhido == 1,
		}
	return {
		"dados": [d1],
		"natural": d1,
		"vantagem": "normal",
		"critico": d1 == 20,
		"falha_critica": d1 == 1,
	}


def rolar_expressao(expressao: str, vantagem: str = "normal", dobrar_dados: bool = False) -> dict:
	limpa = expressao.replace(" ", "").lower()
	padrao = re.compile(r"([+-]?)(\d*d\d+(?:(?:kh|kl|dh|dl|k)\d*)?|\d+)")
	partes = padrao.findall(limpa)
	if not partes or "".join(s + t for s, t in partes) != limpa:
		raise ValueError(f"Expressão de dado inválida: {expressao}")

	detalhes = []
	total = 0
	for sinal, termo in partes:
		fator = -1 if sinal == "-" else 1
		if "d" in termo:
			match = re.fullmatch(r"(\d*)d(\d+)(?:(kh|kl|dh|dl|k)(\d*))?", termo)
			if not match:
				raise ValueError(f"Expressão de dado inválida: {expressao}")
			qtd_str, lados_str, mod_op, mod_n = match.groups()
			qtd = int(qtd_str) if qtd_str else 1
			lados = int(lados_str)
			if qtd <= 0 or qtd > 100 or lados <= 0 or lados > 1000:
				raise ValueError(f"Quantidade ou lados fora do limite: {termo}")
			if dobrar_dados:
				qtd *= 2
			if qtd == 1 and lados == 20 and vantagem in ("vantagem", "desvantagem") and fator == 1 and not mod_op:
				res_d20 = rolar_d20(vantagem)
				rolagens = res_d20["dados"]
				subtotal = res_d20["natural"]
				detalhes.append({"termo": f"{sinal}{qtd}d{lados}", "rolagens": rolagens, "subtotal": fator * subtotal})
			elif mod_op:
				n = int(mod_n) if mod_n else 1
				if mod_op in ("kh", "k", "kl") and (n <= 0 or n > qtd):
					raise ValueError(f"Modificador fora do limite: {termo}")
				if mod_op in ("dh", "dl") and (n <= 0 or n >= qtd):
					raise ValueError(f"Modificador fora do limite: {termo}")
				rolagens = [random.randint(1, lados) for _ in range(qtd)]
				ordenadas = sorted(rolagens)
				if mod_op in ("kh", "k"):
					mantidos = ordenadas[-n:]
				elif mod_op == "kl":
					mantidos = ordenadas[:n]
				elif mod_op == "dh":
					mantidos = ordenadas[:-n]
				else:
					mantidos = ordenadas[n:]
				subtotal = sum(mantidos)
				detalhes.append(
					{
						"termo": f"{sinal}{qtd}d{lados}{mod_op}{n}",
						"rolagens": rolagens,
						"mantidos": mantidos,
						"subtotal": fator * subtotal,
					}
				)
			else:
				rolagens = [random.randint(1, lados) for _ in range(qtd)]
				subtotal = sum(rolagens)
				detalhes.append({"termo": f"{sinal}{qtd}d{lados}", "rolagens": rolagens, "subtotal": fator * subtotal})
			total += fator * subtotal
		else:
			valor = int(termo)
			total += fator * valor
			detalhes.append({"termo": f"{sinal}{valor}", "rolagens": [], "subtotal": fator * valor})

	return {
		"expressao": expressao,
		"vantagem": vantagem,
		"dobrar_dados": dobrar_dados,
		"detalhes": detalhes,
		"total": total,
	}


def resolver_teste_morte(sucessos: int, falhas: int, valor_d20: int) -> dict:
	novos_sucessos = int(sucessos)
	novas_falhas = int(falhas)
	pv_recuperado = 0
	estabilizado = False
	morto = False

	if valor_d20 == 20:
		pv_recuperado = 1
		novos_sucessos = 0
		novas_falhas = 0
	elif valor_d20 == 1:
		novas_falhas += 2
	elif valor_d20 >= 10:
		novos_sucessos += 1
	else:
		novas_falhas += 1

	if novas_falhas >= 3:
		morto = True
	elif novos_sucessos >= 3 and pv_recuperado == 0:
		estabilizado = True
		novos_sucessos = 0
		novas_falhas = 0

	return {
		"valor_d20": valor_d20,
		"sucessos": novos_sucessos,
		"falhas": novas_falhas,
		"pv_recuperado": pv_recuperado,
		"estabilizado": estabilizado,
		"morto": morto,
	}


def aplicar_descanso_curto(personagem: dict, dados_vida_gastos: int) -> dict:
	disponiveis = int(personagem.get("dados_vida_disponiveis", 0))
	gastar = max(0, min(int(dados_vida_gastos), disponiveis))
	dado_vida = personagem.get("dado_vida", "d8")
	mod_con = calcular_modificador(int(personagem.get("constituicao", 10)))
	pv_atual = int(personagem.get("pv_atual", 0))
	pv_maximo = int(personagem.get("pv_maximo", 1))

	rolagens_cura = []
	cura_total = 0
	for _ in range(gastar):
		rol = rolar_expressao(f"1{dado_vida}")
		ganho = max(1, rol["total"] + mod_con)
		cura_total += ganho
		rolagens_cura.append({"dado": rol["detalhes"][0]["rolagens"][0], "con": mod_con, "cura": ganho})

	novo_pv = min(pv_maximo, pv_atual + cura_total)
	recursos = list(personagem.get("recursos_classe") or [])
	recursos_recuperados = []
	for rec in recursos:
		if rec.get("recarga") == "curto":
			rec["atual"] = rec.get("maximo", 0)
			recursos_recuperados.append(rec.get("nome"))

	return {
		"dados_vida_gastos": gastar,
		"dados_vida_restantes": disponiveis - gastar,
		"rolagens_cura": rolagens_cura,
		"cura_efetiva": novo_pv - pv_atual,
		"pv_atual": novo_pv,
		"recursos_classe": recursos,
		"recursos_recuperados": recursos_recuperados,
	}


def aplicar_descanso_longo(personagem: dict) -> dict:
	pv_maximo = int(personagem.get("pv_maximo", 1))
	nivel = int(personagem.get("nivel", 1))
	exaustao_atual = int(personagem.get("nivel_exaustao", 0))
	nova_exaustao = max(0, exaustao_atual - 1)

	espacos = dict(personagem.get("espacos_magia") or {"maximos": {}, "gastos": {}})
	espacos["gastos"] = {k: 0 for k in (espacos.get("maximos") or {})}

	recursos = list(personagem.get("recursos_classe") or [])
	for rec in recursos:
		if rec.get("recarga") in ("curto", "longo"):
			rec["atual"] = rec.get("maximo", 0)

	return {
		"pv_atual": pv_maximo,
		"pv_temporario": 0,
		"dados_vida_disponiveis": nivel,
		"nivel_exaustao": nova_exaustao,
		"sucessos_morte": 0,
		"falhas_morte": 0,
		"espacos_magia": espacos,
		"recursos_classe": recursos,
	}
