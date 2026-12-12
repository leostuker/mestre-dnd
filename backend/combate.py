def determinar_modo_combate(total_combatentes: int) -> str:
	if int(total_combatentes) > 3:
		return "combate_grid"
	return "combate_teatro"


def calcular_distancia_grid(x1: int, y1: int, x2: int, y2: int) -> float:
	return float(max(abs(int(x1) - int(x2)), abs(int(y1) - int(y2))) * 1.5)


def verificar_linha_de_visao(x1: int, y1: int, x2: int, y2: int, obstaculos: list) -> bool:
	bloqueadores = {
		(int(obs["x"]), int(obs["y"]))
		for obs in (obstaculos or [])
		if obs.get("tipo") in ("parede", "pilar")
	}

	cx, cy = int(x1), int(y1)
	tx, ty = int(x2), int(y2)
	dx = abs(tx - cx)
	dy = abs(ty - cy)
	sx = 1 if cx < tx else -1
	sy = 1 if cy < ty else -1
	erro = dx - dy

	while (cx, cy) != (tx, ty):
		if (cx, cy) != (int(x1), int(y1)) and (cx, cy) in bloqueadores:
			return False
		e2 = 2 * erro
		if e2 > -dy:
			erro -= dy
			cx += sx
		if e2 < dx:
			erro += dx
			cy += sy

	return True


def validar_movimento(
	combatente: dict,
	destino_x: int,
	destino_y: int,
	largura: int,
	altura: int,
	obstaculos: list,
	ocupados: list,
) -> dict:
	dx = int(destino_x)
	dy = int(destino_y)
	if dx < 0 or dy < 0 or dx >= int(largura) or dy >= int(altura):
		return {"valido": False, "motivo": "Destino fora dos limites do grid."}

	origem_x = int(combatente.get("pos_x", 0))
	origem_y = int(combatente.get("pos_y", 0))
	if dx == origem_x and dy == origem_y:
		return {"valido": False, "motivo": "Combatente já está nessa posição."}

	mapa_obstaculos = {(int(o["x"]), int(o["y"])): o.get("tipo", "parede") for o in (obstaculos or [])}
	tipo_celula = mapa_obstaculos.get((dx, dy))
	if tipo_celula in ("parede", "pilar", "agua_profunda"):
		return {"valido": False, "motivo": f"Célula bloqueada por {tipo_celula}."}

	if (dx, dy) in set(ocupados or []):
		return {"valido": False, "motivo": "Célula já ocupada por outro combatente."}

	distancia = calcular_distancia_grid(origem_x, origem_y, dx, dy)
	custo_m = distancia * 2.0 if tipo_celula == "dificil" else distancia
	restante = float(combatente.get("deslocamento_m", 9.0)) - float(combatente.get("deslocamento_usado_m", 0.0))

	if custo_m > restante + 0.01:
		return {
			"valido": False,
			"motivo": f"Deslocamento insuficiente: precisa de {custo_m:.1f}m, restam {restante:.1f}m.",
		}

	return {
		"valido": True,
		"custo_m": custo_m,
		"deslocamento_restante_m": round(restante - custo_m, 1),
	}
