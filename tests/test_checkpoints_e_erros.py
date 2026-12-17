from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend import checkpoints
from backend import main as app_main
from backend.ia.gemini import ProvedorGemini


class CursorBancoFalso:
	def __init__(self, estado):
		self.estado = estado
		self._resultados = []

	def __enter__(self):
		return self

	def __exit__(self, exc_type, exc, tb):
		return False

	def execute(self, sql, params=None):
		s = " ".join(sql.split())
		p = params or ()
		self._resultados = []

		if s.startswith("SELECT 1 FROM campanhas"):
			cid = p[0]
			self._resultados = [{"1": 1}] if cid in self.estado["campanhas"] else []
		elif s.startswith("SELECT titulo, premissa, notas_cenario"):
			cid = p[0]
			camp = self.estado["campanhas"].get(cid)
			self._resultados = [dict(camp)] if camp else []
		elif s.startswith("SELECT * FROM personagens"):
			cid = p[0]
			pers = self.estado["personagens"].get(cid)
			self._resultados = [dict(pers)] if pers else []
		elif s.startswith("SELECT nome, categoria, quantidade, equipado, propriedades FROM itens_inventario"):
			pid = p[0]
			self._resultados = [dict(i) for i in self.estado["itens"] if i["id_personagem"] == pid]
		elif s.startswith("SELECT id_aliado, nome, papel"):
			cid = p[0]
			self._resultados = [dict(a) for a in self.estado["aliados"] if a["id_campanha"] == cid]
		elif s.startswith("SELECT tipo, nome, descricao, status, palavras_chave, atualizada_em FROM entidades_mundo"):
			cid = p[0]
			self._resultados = [dict(e) for e in self.estado["entidades"] if e["id_campanha"] == cid]
		elif s.startswith("SELECT * FROM combates"):
			cid = p[0]
			self._resultados = [dict(c) for c in self.estado["combates"] if c["id_campanha"] == cid]
		elif s.startswith("SELECT tipo, ref_id, nome, iniciativa"):
			comb_id = p[0]
			self._resultados = [dict(c) for c in self.estado["combatentes"] if c["id_combate"] == comb_id]
		elif s.startswith("INSERT INTO checkpoints_turno"):
			cid, id_msg, json_estado = p
			self.estado["seq_cp"] += 1
			cp_id = self.estado["seq_cp"]
			self.estado["checkpoints"].append(
				{
					"id_checkpoint": cp_id,
					"id_campanha": cid,
					"id_mensagem_jogador": id_msg,
					"estado_anterior": json.loads(json_estado),
				}
			)
			self._resultados = [{"id_checkpoint": cp_id}]
		elif s.startswith("DELETE FROM checkpoints_turno"):
			cid, _, limite = p
			do_cid = sorted(
				[c for c in self.estado["checkpoints"] if c["id_campanha"] == cid],
				key=lambda x: (x["id_mensagem_jogador"], x["id_checkpoint"]),
				reverse=True,
			)
			manter = {c["id_checkpoint"] for c in do_cid[:limite]}
			self.estado["checkpoints"] = [
				c for c in self.estado["checkpoints"] if c["id_campanha"] != cid or c["id_checkpoint"] in manter
			]
		elif "FROM mensagens WHERE id_campanha = %s AND papel = 'jogador'" in s:
			cid = p[0]
			msgs = [m for m in self.estado["mensagens"] if m["id_campanha"] == cid and m["papel"] == "jogador"]
			msgs.sort(key=lambda x: x["id_mensagem"], reverse=True)
			self._resultados = [dict(msgs[0])] if msgs else []
		elif "FROM mensagens WHERE id_campanha = %s AND id_mensagem = %s AND papel = 'jogador'" in s:
			cid, mid = p
			msgs = [
				m
				for m in self.estado["mensagens"]
				if m["id_campanha"] == cid and m["id_mensagem"] == mid and m["papel"] == "jogador"
			]
			self._resultados = [dict(msgs[0])] if msgs else []
		elif s.startswith("SELECT estado_anterior FROM checkpoints_turno"):
			cid, mid = p
			cps = [
				c
				for c in self.estado["checkpoints"]
				if c["id_campanha"] == cid and c["id_mensagem_jogador"] == mid
			]
			cps.sort(key=lambda x: x["id_checkpoint"], reverse=True)
			self._resultados = [{"estado_anterior": cps[0]["estado_anterior"]}] if cps else []
		elif s.startswith("UPDATE campanhas SET titulo = %s"):
			(titulo, premissa, notas, estilo, resumo, modo, pend, dia, mins, clima, cid) = p
			camp = self.estado["campanhas"][cid]
			camp.update(
				{
					"titulo": titulo,
					"premissa": premissa,
					"notas_cenario": notas,
					"estilo_mestre": estilo,
					"resumo_historia": resumo,
					"modo_atual": modo,
					"campanha_pendente": pend,
					"dia_atual": dia,
					"minutos_do_dia": mins,
					"clima": clima,
				}
			)
		elif s.startswith("UPDATE campanhas SET atualizada_em"):
			pass
		elif s.startswith("UPDATE personagens SET nome = %s"):
			cid = p[-1]
			pers = self.estado["personagens"][cid]
			pers["nome"] = p[0]
			pers["pv_atual"] = p[13]
			pers["pv_maximo"] = p[14]
			pers["moedas"] = json.loads(p[26])
			self._resultados = [{"id_personagem": pers["id_personagem"]}]
		elif s.startswith("DELETE FROM itens_inventario"):
			pid = p[0]
			self.estado["itens"] = [i for i in self.estado["itens"] if i["id_personagem"] != pid]
		elif s.startswith("INSERT INTO itens_inventario"):
			pid, nome, cat, qtd, equip, props = p
			self.estado["itens"].append(
				{
					"id_personagem": pid,
					"nome": nome,
					"categoria": cat,
					"quantidade": qtd,
					"equipado": equip,
					"propriedades": json.loads(props),
				}
			)
		elif s.startswith("DELETE FROM aliados"):
			cid = p[0]
			self.estado["aliados"] = [a for a in self.estado["aliados"] if a["id_campanha"] != cid]
		elif s.startswith("INSERT INTO aliados"):
			id_al, cid, nome, papel, pv, pv_max, ca, desl, b_atk, dano, cond, ativo, notas = p
			self.estado["aliados"].append(
				{
					"id_aliado": id_al,
					"id_campanha": cid,
					"nome": nome,
					"papel": papel,
					"pv_atual": pv,
					"pv_maximo": pv_max,
					"ca": ca,
					"deslocamento_m": desl,
					"bonus_ataque": b_atk,
					"dano_padrao": dano,
					"condicoes": json.loads(cond),
					"ativo": ativo,
					"notas": notas,
				}
			)
		elif s.startswith("SELECT setval("):
			pass
		elif s.startswith("DELETE FROM entidades_mundo"):
			cid = p[0]
			self.estado["entidades"] = [e for e in self.estado["entidades"] if e["id_campanha"] != cid]
		elif s.startswith("INSERT INTO entidades_mundo"):
			cid, tipo, nome, desc, st, pk, at_em = p
			self.estado["entidades"].append(
				{
					"id_campanha": cid,
					"tipo": tipo,
					"nome": nome,
					"descricao": desc,
					"status": st,
					"palavras_chave": list(pk),
					"atualizada_em": at_em or datetime(2026, 12, 16, 12, 0, 0),
				}
			)
		elif s.startswith("DELETE FROM combates"):
			cid = p[0]
			ids_comb = {c["id_combate"] for c in self.estado["combates"] if c["id_campanha"] == cid}
			self.estado["combates"] = [c for c in self.estado["combates"] if c["id_campanha"] != cid]
			self.estado["combatentes"] = [ct for ct in self.estado["combatentes"] if ct["id_combate"] not in ids_comb]
		elif s.startswith("INSERT INTO combates"):
			cid, ativo, modo, rodada, idx_t, lg, ag, obs, cr = p
			self.estado["seq_comb"] += 1
			cid_novo = self.estado["seq_comb"]
			self.estado["combates"].append(
				{
					"id_combate": cid_novo,
					"id_campanha": cid,
					"ativo": ativo,
					"modo": modo,
					"rodada": rodada,
					"indice_turno": idx_t,
					"largura_grid": lg,
					"altura_grid": ag,
					"obstaculos": json.loads(obs),
					"criado_em": cr or datetime(2026, 12, 16, 12, 0, 0),
				}
			)
			self._resultados = [{"id_combate": cid_novo}]
		elif s.startswith("INSERT INTO combatentes"):
			id_c, tipo, ref_id, nome, init, pv, pv_max, ca, desl, used, px, py, cond, conc, vivo = p
			self.estado["combatentes"].append(
				{
					"id_combate": id_c,
					"tipo": tipo,
					"ref_id": ref_id,
					"nome": nome,
					"iniciativa": init,
					"pv_atual": pv,
					"pv_maximo": pv_max,
					"ca": ca,
					"deslocamento_m": desl,
					"deslocamento_usado_m": used,
					"pos_x": px,
					"pos_y": py,
					"condicoes": json.loads(cond),
					"concentracao_magia": conc,
					"vivo": vivo,
				}
			)
		elif s.startswith("DELETE FROM mensagens"):
			cid, mid = p
			removidas = [m for m in self.estado["mensagens"] if m["id_campanha"] == cid and m["id_mensagem"] >= mid]
			ids_rem = {m["id_mensagem"] for m in removidas}
			self.estado["mensagens"] = [
				m for m in self.estado["mensagens"] if not (m["id_campanha"] == cid and m["id_mensagem"] >= mid)
			]
			self.estado["checkpoints"] = [
				c for c in self.estado["checkpoints"] if not (c["id_campanha"] == cid and c["id_mensagem_jogador"] in ids_rem)
			]
			self._resultados = [{"id_mensagem": m["id_mensagem"]} for m in removidas]
		elif s.startswith("SELECT id_mensagem, papel, conteudo, rolagens, criada_em FROM mensagens"):
			cid = p[0]
			msgs = [dict(m) for m in self.estado["mensagens"] if m["id_campanha"] == cid]
			msgs.sort(key=lambda x: x["id_mensagem"])
			self._resultados = msgs
		elif s.startswith("SELECT modo_atual FROM campanhas"):
			cid = p[0]
			camp = self.estado["campanhas"].get(cid)
			self._resultados = [{"modo_atual": camp["modo_atual"]}] if camp else []
		elif s.startswith("INSERT INTO mensagens"):
			cid, texto = p
			self.estado["seq_msg"] += 1
			mid = self.estado["seq_msg"]
			self.estado["mensagens"].append(
				{
					"id_mensagem": mid,
					"id_campanha": cid,
					"papel": "jogador",
					"conteudo": texto,
					"rolagens": [],
					"criada_em": datetime(2026, 12, 16, 23, 0, 0),
				}
			)
			self._resultados = [{"id_mensagem": mid}]

	def fetchone(self):
		return self._resultados[0] if self._resultados else None

	def fetchall(self):
		return list(self._resultados)


class ConexaoBancoFalsa:
	def __init__(self, estado):
		self.estado = estado
		self.commitado = False

	def cursor(self):
		return CursorBancoFalso(self.estado)

	def commit(self):
		self.commitado = True


def _criar_estado_base():
	return {
		"seq_cp": 0,
		"seq_comb": 1,
		"seq_msg": 3,
		"campanhas": {
			2: {
				"id_campanha": 2,
				"titulo": "As Cinzas de Vaelen",
				"premissa": "Explorar o Capitólio",
				"notas_cenario": "Cidade antiga",
				"estilo_mestre": "Equilibrado",
				"resumo_historia": "Chegou ao átrio.",
				"modo_atual": "exploracao",
				"campanha_pendente": False,
				"dia_atual": 1,
				"minutos_do_dia": 600,
				"clima": "Nublado",
			}
		},
		"personagens": {
			2: {
				"id_personagem": 10,
				"id_campanha": 2,
				"nome": "Kael",
				"especie": "Humano",
				"antecedente": "Eremita",
				"classe": "Mago",
				"subclasse": "",
				"nivel": 2,
				"xp": 300,
				"forca": 8,
				"destreza": 14,
				"constituicao": 12,
				"inteligencia": 16,
				"sabedoria": 13,
				"carisma": 10,
				"pv_atual": 12,
				"pv_maximo": 12,
				"pv_temporario": 0,
				"ca": 12,
				"deslocamento_m": Decimal("9.0"),
				"dado_vida": "d6",
				"dados_vida_disponiveis": 2,
				"atributo_conjuracao": "int",
				"inspiracao_heroica": False,
				"nivel_exaustao": 0,
				"sucessos_morte": 0,
				"falhas_morte": 0,
				"concentracao_magia": "",
				"moedas": {"pc": 0, "pp": 5, "po": 10, "pl": 0},
				"pericias": {"proficientes": ["arcanismo"], "especializacao": []},
				"salvaguardas": ["int", "sab"],
				"espacos_magia": {"maximos": {"1": 3}, "gastos": {"1": 0}},
				"magias": ["Mísseis Mágicos"],
				"recursos_classe": [],
				"condicoes": [],
				"tracos": [],
				"idiomas": ["Comum"],
			}
		},
		"itens": [
			{
				"id_personagem": 10,
				"nome": "Grimório",
				"categoria": "Equipamento",
				"quantidade": 1,
				"equipado": True,
				"propriedades": {},
			}
		],
		"aliados": [
			{
				"id_aliado": 7,
				"id_campanha": 2,
				"nome": "Corvo",
				"papel": "Familiar",
				"pv_atual": 2,
				"pv_maximo": 2,
				"ca": 12,
				"deslocamento_m": Decimal("3.0"),
				"bonus_ataque": 4,
				"dano_padrao": "1",
				"condicoes": [],
				"ativo": True,
				"notas": "",
			}
		],
		"entidades": [
			{
				"id_campanha": 2,
				"tipo": "npc",
				"nome": "Escriba",
				"descricao": "Guardião da entrada",
				"status": "ativo",
				"palavras_chave": ["escriba"],
				"atualizada_em": datetime(2026, 12, 16, 20, 0, 0),
			}
		],
		"combates": [
			{
				"id_combate": 1,
				"id_campanha": 2,
				"ativo": True,
				"modo": "combate_teatro",
				"rodada": 1,
				"indice_turno": 0,
				"largura_grid": 12,
				"altura_grid": 12,
				"obstaculos": [],
				"criado_em": datetime(2026, 12, 16, 20, 0, 0),
			}
		],
		"combatentes": [
			{
				"id_combate": 1,
				"tipo": "jogador",
				"ref_id": 10,
				"nome": "Kael",
				"iniciativa": 15,
				"pv_atual": 12,
				"pv_maximo": 12,
				"ca": 12,
				"deslocamento_m": Decimal("9.0"),
				"deslocamento_usado_m": Decimal("0.0"),
				"pos_x": 0,
				"pos_y": 0,
				"condicoes": [],
				"concentracao_magia": "",
				"vivo": True,
			}
		],
		"mensagens": [
			{
				"id_mensagem": 1,
				"id_campanha": 2,
				"papel": "mestre",
				"conteudo": "Bem-vindo ao átrio.",
				"rolagens": [],
				"criada_em": datetime(2026, 12, 16, 20, 0, 0),
			},
			{
				"id_mensagem": 2,
				"id_campanha": 2,
				"papel": "jogador",
				"conteudo": "Vou até a lousa.",
				"rolagens": [],
				"criada_em": datetime(2026, 12, 16, 20, 1, 0),
			},
			{
				"id_mensagem": 3,
				"id_campanha": 2,
				"papel": "mestre",
				"conteudo": "Você vê três editais.",
				"rolagens": [],
				"criada_em": datetime(2026, 12, 16, 20, 2, 0),
			},
		],
		"checkpoints": [],
	}


def test_checkpoint_captura_restaura_e_volta_com_estado():
	estado = _criar_estado_base()
	conn = ConexaoBancoFalsa(estado)
	with conn.cursor() as cur:
		snap = checkpoints.capturar_estado_completo(cur, 2)
		assert snap["personagem"]["deslocamento_m"] == 9.0
		assert len(snap["combates"]) == 1
		assert len(snap["combates"][0]["combatentes"]) == 1
		checkpoints.salvar_checkpoint_turno(cur, 2, 2, snap, limite_por_campanha=30)

	estado["campanhas"][2]["minutos_do_dia"] = 720
	estado["personagens"][2]["pv_atual"] = 3
	estado["personagens"][2]["moedas"]["po"] = 99
	estado["itens"].append(
		{
			"id_personagem": 10,
			"nome": "Adaga Amaldiçoada",
			"categoria": "Arma",
			"quantidade": 1,
			"equipado": False,
			"propriedades": {},
		}
	)
	estado["entidades"].append(
		{
			"id_campanha": 2,
			"tipo": "missao",
			"nome": "Missão Fantasma",
			"descricao": "Gravada por engano",
			"status": "ativo",
			"palavras_chave": [],
			"atualizada_em": datetime(2026, 12, 16, 20, 5, 0),
		}
	)

	res = checkpoints.voltar_para_mensagem(conn, 2, None)
	assert conn.commitado is True
	assert res["id_mensagem_desfeita"] == 2
	assert res["texto_restaurado"] == "Vou até a lousa."
	assert res["mensagens_removidas"] == 2
	assert res["estado_restaurado"] is True
	assert estado["campanhas"][2]["minutos_do_dia"] == 600
	assert estado["personagens"][2]["pv_atual"] == 12
	assert estado["personagens"][2]["moedas"]["po"] == 10
	assert [i["nome"] for i in estado["itens"]] == ["Grimório"]
	assert [e["nome"] for e in estado["entidades"]] == ["Escriba"]
	assert len(estado["mensagens"]) == 1


def test_voltar_para_mensagem_sem_checkpoint_remove_mensagens():
	estado = _criar_estado_base()
	estado["mensagens"].append(
		{
			"id_mensagem": 4,
			"id_campanha": 2,
			"papel": "jogador",
			"conteudo": "Tentativa travada 1",
			"rolagens": [],
			"criada_em": datetime(2026, 12, 16, 20, 3, 0),
		}
	)
	estado["mensagens"].append(
		{
			"id_mensagem": 5,
			"id_campanha": 2,
			"papel": "jogador",
			"conteudo": "Tentativa travada 2",
			"rolagens": [],
			"criada_em": datetime(2026, 12, 16, 20, 4, 0),
		}
	)
	conn = ConexaoBancoFalsa(estado)
	res = checkpoints.voltar_para_mensagem(conn, 2, 4)
	assert res["id_mensagem_desfeita"] == 4
	assert res["texto_restaurado"] == "Tentativa travada 1"
	assert res["mensagens_removidas"] == 2
	assert res["estado_restaurado"] is False
	assert [m["id_mensagem"] for m in estado["mensagens"]] == [1, 2, 3]


def test_endpoint_voltar_turno(monkeypatch):
	estado = _criar_estado_base()
	conn = ConexaoBancoFalsa(estado)
	with conn.cursor() as cur:
		snap = checkpoints.capturar_estado_completo(cur, 2)
		checkpoints.salvar_checkpoint_turno(cur, 2, 2, snap)
	estado["personagens"][2]["pv_atual"] = 1

	@contextmanager
	def fake_conn():
		yield conn

	monkeypatch.setattr(app_main, "get_db_connection", fake_conn)
	monkeypatch.setattr(
		app_main,
		"montar_snapshot_estado",
		lambda _conn, cid: {"campanha": dict(estado["campanhas"][cid]), "personagem": dict(estado["personagens"][cid])},
	)

	cliente = TestClient(app_main.app)
	resp = cliente.post("/api/campanhas/2/voltar", json={"id_mensagem": 2})
	assert resp.status_code == 200
	dados = resp.json()
	assert dados["id_mensagem_desfeita"] == 2
	assert dados["estado_restaurado"] is True
	assert dados["estado"]["personagem"]["pv_atual"] == 12
	assert len(dados["estado"]["mensagens"]) == 1

	resp_404 = cliente.post("/api/campanhas/2/voltar", json={})
	assert resp_404.status_code == 404


def test_endpoint_acao_emite_inicio_status_e_erro_em_resposta_vazia_ou_excecao(monkeypatch):
	estado = _criar_estado_base()
	conn = ConexaoBancoFalsa(estado)

	@contextmanager
	def fake_conn():
		yield conn

	class ProvedorVazio:
		def decidir(self, entrada, perguntas):
			return None

		def executar_turno_stream(self, **kwargs):
			return iter([])

	class ProvedorComErro:
		def decidir(self, entrada, perguntas):
			return None

		def executar_turno_stream(self, **kwargs):
			raise RuntimeError("503 UNAVAILABLE")
			yield

	monkeypatch.setattr(app_main, "get_db_connection", fake_conn)
	monkeypatch.setattr(app_main, "montar_contexto_turno", lambda _conn, _cid: ("sys", "prompt"))
	monkeypatch.setattr(app_main, "criar_provedor_ia", lambda: ProvedorVazio())

	cliente = TestClient(app_main.app)
	resp_vazio = cliente.post("/api/campanhas/2/acao", json={"texto": "olho a lousa"})
	assert resp_vazio.status_code == 200
	assert resp_vazio.headers.get("X-Accel-Buffering") == "no"
	assert "no-cache" in resp_vazio.headers.get("Cache-Control", "")
	assert "event: inicio" in resp_vazio.text
	assert "event: status" in resp_vazio.text
	assert "event: erro" in resp_vazio.text
	assert "O Mestre não retornou nenhuma resposta neste turno" in resp_vazio.text
	assert '"ok": false' in resp_vazio.text
	assert len(estado["checkpoints"]) == 1

	monkeypatch.setattr(app_main, "criar_provedor_ia", lambda: ProvedorComErro())
	resp_erro = cliente.post("/api/campanhas/2/acao", json={"texto": "tento novamente"})
	assert resp_erro.status_code == 200
	assert "event: erro" in resp_erro.text
	assert "503 UNAVAILABLE" in resp_erro.text
	assert '"ok": false' in resp_erro.text


def test_gemini_executar_turno_stream_levanta_erro_se_nao_emitir_texto(monkeypatch):
	monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")
	provedor = ProvedorGemini(modelo="gemini-3.8-flash", thinking_level="low")

	parte_pensamento = SimpleNamespace(thought=True, text="raciocinio interno", function_call=None)
	cand = SimpleNamespace(finish_reason="STOP", content=SimpleNamespace(parts=[parte_pensamento]))
	chunk = SimpleNamespace(prompt_feedback=None, candidates=[cand])

	class ModelsFalso:
		def generate_content_stream(self, **kwargs):
			return iter([chunk])

	provedor.client = SimpleNamespace(models=ModelsFalso())

	with pytest.raises(RuntimeError) as exc_info:
		list(
			provedor.executar_turno_stream(
				system_instruction="sys",
				prompt_usuario="prompt",
				ferramentas=[],
				executor_ferramenta=lambda _n, _a: ({}, []),
			)
		)
	assert "finish_reason=STOP" in str(exc_info.value)
