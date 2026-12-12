from backend.srd import carregar_srd, consultar_srd


def test_carregar_srd_completo():
	catalogo = carregar_srd()
	assert len(catalogo["magia"]) > 200
	assert len(catalogo["monstro"]) > 200
	assert len(catalogo["equipamento"]) > 100
	assert len(catalogo["item_magico"]) > 100
	assert len(catalogo["condicao"]) >= 14
	assert len(catalogo["regra"]) > 50


def test_consultar_srd_pt_e_en():
	bola = consultar_srd("magia", "bola de fogo")
	assert bola
	assert bola[0]["nome"].lower() == "fireball"

	goblin = consultar_srd("monstro", "Goblin")
	assert goblin
	assert any("goblin" in m["nome"].lower() for m in goblin)

	cond = consultar_srd("condicao", "Agarrado")
	assert cond
	assert cond[0]["nome"].lower() == "grappled"

	espada = consultar_srd("equipamento", "espada longa")
	assert espada
	assert any("longsword" in e["nome"].lower() for e in espada)
