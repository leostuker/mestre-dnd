import pytest

from backend.regras import (
	aplicar_descanso_curto,
	aplicar_descanso_longo,
	calcular_bonus_proficiencia,
	calcular_cd_concentracao,
	calcular_cd_magia,
	calcular_exaustao,
	calcular_modificador,
	resolver_teste_morte,
	rolar_expressao,
)


def test_modificadores_e_proficiencia():
	assert calcular_modificador(10) == 0
	assert calcular_modificador(8) == -1
	assert calcular_modificador(15) == 2
	assert calcular_modificador(20) == 5
	assert calcular_bonus_proficiencia(1) == 2
	assert calcular_bonus_proficiencia(5) == 3
	assert calcular_bonus_proficiencia(9) == 4
	assert calcular_bonus_proficiencia(17) == 6


def test_exaustao_2024():
	ex0 = calcular_exaustao(0)
	assert ex0["penalidade_d20"] == 0
	assert ex0["reducao_deslocamento_m"] == 0
	assert ex0["morto"] is False

	ex3 = calcular_exaustao(3)
	assert ex3["penalidade_d20"] == -6
	assert ex3["reducao_deslocamento_m"] == 4.5
	assert ex3["morto"] is False

	ex6 = calcular_exaustao(6)
	assert ex6["morto"] is True


def test_cd_concentracao_e_magia():
	assert calcular_cd_concentracao(6) == 10
	assert calcular_cd_concentracao(25) == 12
	pers = {"atributo_conjuracao": "INT", "inteligencia": 16, "nivel": 5}
	assert calcular_cd_magia(pers) == 14


def test_rolar_expressao_basica_e_critico():
	res = rolar_expressao("2d6+3")
	assert len(res["detalhes"][0]["rolagens"]) == 2
	assert 5 <= res["total"] <= 15

	res_crit = rolar_expressao("1d8+4", dobrar_dados=True)
	assert len(res_crit["detalhes"][0]["rolagens"]) == 2
	assert 6 <= res_crit["total"] <= 20

	with pytest.raises(ValueError):
		rolar_expressao("invalido")


def test_rolar_expressao_modificadores_keep_drop():
	res_kh = rolar_expressao("4d6kh3")
	det_kh = res_kh["detalhes"][0]
	assert len(det_kh["rolagens"]) == 4
	assert len(det_kh["mantidos"]) == 3
	assert det_kh["mantidos"] == sorted(det_kh["rolagens"])[-3:]
	assert res_kh["total"] == sum(det_kh["mantidos"])
	assert 3 <= res_kh["total"] <= 18

	res_dl = rolar_expressao("4d6dl1+2")
	det_dl = res_dl["detalhes"][0]
	assert len(det_dl["rolagens"]) == 4
	assert len(det_dl["mantidos"]) == 3
	assert det_dl["mantidos"] == sorted(det_dl["rolagens"])[1:]
	assert res_dl["total"] == sum(det_dl["mantidos"]) + 2

	res_kl = rolar_expressao("2d20kl1")
	det_kl = res_kl["detalhes"][0]
	assert det_kl["mantidos"] == [min(det_kl["rolagens"])]
	assert res_kl["total"] == min(det_kl["rolagens"])

	with pytest.raises(ValueError):
		rolar_expressao("4d6kh5")


def test_teste_contra_morte():
	assert resolver_teste_morte(0, 0, 20)["pv_recuperado"] == 1
	assert resolver_teste_morte(1, 1, 1)["falhas"] == 3
	assert resolver_teste_morte(1, 1, 1)["morto"] is True
	assert resolver_teste_morte(2, 0, 12)["estabilizado"] is True


def test_descanso_curto_e_longo_2024():
	pers = {
		"pv_atual": 10,
		"pv_maximo": 30,
		"nivel": 4,
		"constituicao": 14,
		"dado_vida": "d10",
		"dados_vida_disponiveis": 2,
		"nivel_exaustao": 2,
		"espacos_magia": {"maximos": {"1": 4, "2": 2}, "gastos": {"1": 3, "2": 1}},
		"recursos_classe": [
			{"nome": "Retomar o Fôlego", "atual": 0, "maximo": 2, "recarga": "curto"},
			{"nome": "Canalizar Divindade", "atual": 0, "maximo": 1, "recarga": "longo"},
		],
	}
	curto = aplicar_descanso_curto(pers, 2)
	assert curto["dados_vida_gastos"] == 2
	assert curto["dados_vida_restantes"] == 0
	assert curto["pv_atual"] > 10
	assert curto["recursos_classe"][0]["atual"] == 2
	assert curto["recursos_classe"][1]["atual"] == 0

	longo = aplicar_descanso_longo(pers)
	assert longo["pv_atual"] == 30
	assert longo["dados_vida_disponiveis"] == 4
	assert longo["nivel_exaustao"] == 1
	assert longo["espacos_magia"]["gastos"] == {"1": 0, "2": 0}
	assert longo["recursos_classe"][1]["atual"] == 1
