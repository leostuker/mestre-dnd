from backend.ferramentas import DEFINICOES_FERRAMENTAS, EXECUTORES, executar_ferramenta


class CursorFalso:
	def __init__(self, resultados_fila=None):
		self.resultados_fila = list(resultados_fila or [])
		self.executados = []

	def __enter__(self):
		return self

	def __exit__(self, exc_type, exc, tb):
		return False

	def execute(self, sql, params=None):
		self.executados.append((sql, params))

	def fetchone(self):
		if self.resultados_fila:
			return self.resultados_fila.pop(0)
		return None

	def fetchall(self):
		if self.resultados_fila:
			return self.resultados_fila.pop(0)
		return []


class ConexaoFalsa:
	def __init__(self, cursor):
		self._cursor = cursor
		self.commitado = False

	def cursor(self):
		return self._cursor

	def commit(self):
		self.commitado = True


def test_todas_23_ferramentas_declaradas():
	nomes_definidos = {f["name"] for f in DEFINICOES_FERRAMENTAS}
	assert len(DEFINICOES_FERRAMENTAS) == 23
	assert nomes_definidos == set(EXECUTORES.keys())


def test_executar_rolar_dado_e_consultar_srd():
	conn = ConexaoFalsa(CursorFalso())
	res_dado, ev_dado = executar_ferramenta(conn, 1, "rolar_dado", {"expressao": "2d6+2", "motivo": "Teste de dano"})
	assert conn.commitado is True
	assert 4 <= res_dado["total"] <= 14
	assert len(ev_dado) == 1
	assert ev_dado[0]["tipo"] == "rolagem"

	res_srd, ev_srd = executar_ferramenta(conn, 1, "consultar_srd", {"categoria": "magia", "busca": "fireball"})
	assert res_srd["total"] >= 1
	assert ev_srd == []


def test_executar_realizar_teste_com_ficha_mock():
	personagem_mock = {
		"id_personagem": 1,
		"nome": "Lyra",
		"nivel": 3,
		"destreza": 16,
		"nivel_exaustao": 1,
		"inspiracao_heroica": True,
		"pericias": {"proficientes": ["Furtividade"], "especializacao": []},
		"salvaguardas": ["DES"],
	}
	cur = CursorFalso(resultados_fila=[personagem_mock])
	conn = ConexaoFalsa(cur)
	res, eventos = executar_ferramenta(
		conn,
		1,
		"realizar_teste",
		{
			"alvo": "jogador",
			"tipo": "pericia",
			"chave": "Furtividade",
			"cd": 12,
			"usar_inspiracao_heroica": True,
			"motivo": "Passar pelos guardas",
		},
	)
	assert res["bonus"] == 3
	assert res["penalidade_exaustao"] == -2
	assert res["usou_inspiracao_heroica"] is True
	assert eventos[0]["tipo"] == "estado"
	assert eventos[1]["tipo"] == "rolagem"


def test_executar_definir_campanha():
	retorno_mock = {
		"id_campanha": 1,
		"titulo": "A Coroa Quebrada",
		"premissa": "Um reino em ruínas.",
		"notas_cenario": "Vila inicial.",
		"clima": "Neblina densa",
		"campanha_pendente": False,
	}
	cur = CursorFalso(resultados_fila=[retorno_mock])
	conn = ConexaoFalsa(cur)
	res, eventos = executar_ferramenta(
		conn,
		1,
		"definir_campanha",
		{
			"titulo": "A Coroa Quebrada",
			"premissa": "Um reino em ruínas.",
			"notas_cenario": "Vila inicial.",
			"clima": "Neblina densa",
		},
	)
	assert conn.commitado is True
	assert res["titulo"] == "A Coroa Quebrada"
	assert res["campanha_pendente"] is False
	assert eventos == [{"tipo": "estado"}]
	sql, params = cur.executados[0]
	assert "campanha_pendente = FALSE" in sql
	assert params[0] == "A Coroa Quebrada"
