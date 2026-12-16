from backend.ferramentas import DEFINICOES_FERRAMENTAS, EXECUTORES, executar_ferramenta, filtrar_ferramentas_por_modo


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


def test_todas_24_ferramentas_declaradas():
	nomes_definidos = {f["name"] for f in DEFINICOES_FERRAMENTAS}
	assert len(DEFINICOES_FERRAMENTAS) == 24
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


def test_concentracao_automatica_ao_sofrer_dano():
	personagem_mock = {
		"id_personagem": 1,
		"nome": "Elara",
		"nivel": 3,
		"constituicao": 14,
		"nivel_exaustao": 0,
		"pv_atual": 20,
		"pv_maximo": 20,
		"pv_temporario": 0,
		"concentracao_magia": "Bênção",
		"pericias": {"proficientes": [], "especializacao": []},
		"salvaguardas": ["CON"],
	}
	cur = CursorFalso(resultados_fila=[personagem_mock])
	conn = ConexaoFalsa(cur)
	res, eventos = executar_ferramenta(
		conn,
		1,
		"alterar_pv",
		{"alvo": "jogador", "tipo": "dano", "delta": 6, "motivo": "Flecha"},
	)
	assert res["pv_atual"] == 14
	assert res["concentracao_resultado"] is not None
	assert res["concentracao_resultado"]["magia"] == "Bênção"
	assert res["concentracao_resultado"]["cd"] == 10
	assert res["concentracao_resultado"]["bonus"] == 4
	assert any(e["tipo"] == "rolagem" and "Concentração" in e["dados"]["titulo"] for e in eventos)


def test_executar_sequencia_condicional():
	personagem_mock = {
		"id_personagem": 1,
		"nome": "Lyra",
		"nivel": 3,
		"destreza": 16,
		"nivel_exaustao": 0,
		"inspiracao_heroica": False,
		"pericias": {"proficientes": ["Furtividade"], "especializacao": []},
		"salvaguardas": ["DES"],
	}
	cur = CursorFalso(resultados_fila=[personagem_mock])
	conn = ConexaoFalsa(cur)
	res, eventos = executar_ferramenta(
		conn,
		1,
		"executar_sequencia",
		{
			"passos": [
				{
					"ferramenta": "realizar_teste",
					"argumentos": {
						"alvo": "jogador",
						"tipo": "pericia",
						"chave": "Furtividade",
						"cd": 100,
						"motivo": "Teste impossível",
					},
				},
				{
					"ferramenta": "rolar_dado",
					"condicao": "se_sucesso",
					"argumentos": {"expressao": "1d6", "motivo": "Não deve rodar"},
				},
				{
					"ferramenta": "rolar_dado",
					"condicao": "se_falha",
					"argumentos": {"expressao": "1d4", "motivo": "Deve rodar na falha"},
				},
			]
		},
	)
	passos = res["passos"]
	assert len(passos) == 3
	assert passos[0]["resultado"]["sucesso"] is False
	assert passos[1]["ignorado"] is True
	assert passos[2]["resultado"]["total"] >= 1
	assert len(eventos) == 2


def test_filtrar_ferramentas_por_modo():
	combate_nomes = {f["name"] for f in filtrar_ferramentas_por_modo("combate")}
	assert "realizar_ataque" in combate_nomes
	assert "controlar_combate" in combate_nomes
	assert "definir_campanha" not in combate_nomes
	assert "realizar_descanso" not in combate_nomes

	sessao_zero_nomes = {f["name"] for f in filtrar_ferramentas_por_modo("sessao_zero")}
	assert "configurar_personagem" in sessao_zero_nomes
	assert "iniciar_combate" not in sessao_zero_nomes

	exploracao_nomes = {f["name"] for f in filtrar_ferramentas_por_modo("exploracao")}
	assert "iniciar_combate" in exploracao_nomes
	assert "controlar_combate" not in exploracao_nomes
