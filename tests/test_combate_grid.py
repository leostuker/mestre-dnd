from backend.combate import (
	calcular_distancia_grid,
	determinar_modo_combate,
	validar_movimento,
	verificar_linha_de_visao,
)


def test_modo_combate_condicional():
	assert determinar_modo_combate(2) == "combate_teatro"
	assert determinar_modo_combate(3) == "combate_teatro"
	assert determinar_modo_combate(4) == "combate_grid"
	assert determinar_modo_combate(6) == "combate_grid"


def test_distancia_e_linha_de_visao():
	assert calcular_distancia_grid(1, 1, 4, 3) == 4.5
	assert verificar_linha_de_visao(0, 0, 4, 4, []) is True
	obstaculos = [{"x": 2, "y": 2, "tipo": "parede"}]
	assert verificar_linha_de_visao(0, 0, 4, 4, obstaculos) is False
	assert verificar_linha_de_visao(0, 0, 4, 0, obstaculos) is True


def test_validar_movimento_grid():
	comb = {"pos_x": 1, "pos_y": 1, "deslocamento_m": 9.0, "deslocamento_usado_m": 0.0}
	obstaculos = [
		{"x": 3, "y": 1, "tipo": "parede"},
		{"x": 2, "y": 2, "tipo": "dificil"},
	]
	ocupados = [(1, 2)]

	ok = validar_movimento(comb, 2, 1, 12, 12, obstaculos, ocupados)
	assert ok["valido"] is True
	assert ok["custo_m"] == 1.5

	dificil = validar_movimento(comb, 2, 2, 12, 12, obstaculos, ocupados)
	assert dificil["valido"] is True
	assert dificil["custo_m"] == 3.0

	bloqueado = validar_movimento(comb, 3, 1, 12, 12, obstaculos, ocupados)
	assert bloqueado["valido"] is False

	ocupado = validar_movimento(comb, 1, 2, 12, 12, obstaculos, ocupados)
	assert ocupado["valido"] is False

	longe = validar_movimento(comb, 10, 10, 12, 12, obstaculos, ocupados)
	assert longe["valido"] is False
