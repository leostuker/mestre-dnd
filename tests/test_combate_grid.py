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


def test_iniciar_combate_iniciativa_media_inimigos(monkeypatch):
	from backend import ferramentas as mod_ferramentas

	class CursorCombateFalso:
		def __init__(self):
			self.inseridos = []
			self._ultimo = None
			self._todos = []

		def execute(self, sql, params=None):
			sql_norm = " ".join(sql.split())
			if "FROM combates WHERE id_campanha" in sql_norm:
				self._ultimo = None
			elif "FROM personagens WHERE id_campanha" in sql_norm:
				self._ultimo = {
					"id_personagem": 1,
					"nome": "Aldric",
					"destreza": 14,
					"nivel_exaustao": 0,
					"deslocamento_m": 9.0,
					"pv_atual": 20,
					"pv_maximo": 20,
					"ca": 16,
					"condicoes": [],
					"concentracao_magia": "",
				}
			elif "FROM aliados WHERE" in sql_norm:
				self._todos = []
			elif "INSERT INTO combates" in sql_norm:
				self._ultimo = {"id_combate": 10}
			elif "INSERT INTO combatentes" in sql_norm:
				self.inseridos.append(
					{
						"id_combatente": len(self.inseridos) + 1,
						"tipo": params[1],
						"nome": params[3],
						"iniciativa": params[4],
						"vivo": params[13],
					}
				)
			elif "FROM combatentes WHERE id_combate" in sql_norm:
				self._todos = sorted(self.inseridos, key=lambda c: (-c["iniciativa"], c["id_combatente"]))

		def fetchone(self):
			return self._ultimo

		def fetchall(self):
			return self._todos

	rolagens = iter([10, 8, 16])
	monkeypatch.setattr(mod_ferramentas, "rolar_d20", lambda: {"natural": next(rolagens)})

	cur = CursorCombateFalso()
	eventos = []
	res = mod_ferramentas._exec_iniciar_combate(
		cur,
		1,
		{
			"inimigos": [
				{"nome": "Goblin A", "pv_maximo": 7, "ca": 15, "bonus_iniciativa": 2},
				{"nome": "Goblin B", "pv_maximo": 7, "ca": 15, "bonus_iniciativa": 0},
			]
		},
		eventos,
	)
	inimigos_ordem = [c for c in res["ordem_iniciativa"] if c["tipo"] == "inimigo"]
	assert len(inimigos_ordem) == 2
	assert inimigos_ordem[0]["iniciativa"] == 13
	assert inimigos_ordem[1]["iniciativa"] == 13
	assert res["ordem_iniciativa"][0]["nome"] == "Goblin A"
	assert res["ordem_iniciativa"][-1]["nome"] == "Aldric"
