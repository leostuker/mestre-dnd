import io
import json
import urllib.request

from backend.decisor import PERGUNTAS_ROTEAMENTO, classificar_rota_turno, planejar_rota_turno
from backend.ia.gemini import ProvedorGemini
from backend.regras import ATRIBUTOS_SIGLAS, PERICIAS_ATRIBUTOS


def _respostas_base(
	p_complexa: float = 0.05,
	p_rolagem: float = 0.10,
	conf_rolagem: float = 0.90,
	tipo: str = "pericia",
	tipo_conf: float = 0.90,
	chave: str = "percepcao",
	chave_conf: float = 0.90,
	cd: str = "15",
	vantagem: str = "normal",
) -> dict:
	return {
		"precisa_ferramenta_complexa": {"type": "noul", "noul": p_complexa, "confidence": 0.95},
		"precisa_rolagem": {"type": "noul", "noul": p_rolagem, "confidence": conf_rolagem},
		"tipo_teste": {"type": "choice", "choice": tipo, "confidence": tipo_conf},
		"chave_teste": {"type": "choice", "choice": chave, "confidence": chave_conf},
		"dificuldade_cd": {"type": "choice", "choice": cd, "confidence": 0.85},
		"vantagem": {"type": "choice", "choice": vantagem, "confidence": 0.90},
	}


def test_chaves_perguntas_alinhadas_com_regras():
	chaves = set(PERGUNTAS_ROTEAMENTO["chave_teste"]["criteria"].keys())
	esperadas = set(PERICIAS_ATRIBUTOS.keys()) | {"for", "des", "con", "int", "sab", "car"}
	assert chaves == esperadas
	for chave in chaves:
		assert chave in PERICIAS_ATRIBUTOS or chave in ATRIBUTOS_SIGLAS


def test_classificar_rota_fallback_quando_nulo_ou_sessao_zero():
	assert classificar_rota_turno(None, "exploracao") == {"rota": "ferramentas"}
	assert classificar_rota_turno(_respostas_base(), "sessao_zero") == {"rota": "ferramentas"}


def test_classificar_rota_narracao_pura_exploracao():
	res = _respostas_base(p_complexa=0.05, p_rolagem=0.10, conf_rolagem=0.90)
	assert classificar_rota_turno(res, "exploracao") == {"rota": "narracao_pura"}


def test_classificar_rota_teste_simples_pericia_e_salvaguarda():
	res_pericia = _respostas_base(
		p_complexa=0.05,
		p_rolagem=0.92,
		conf_rolagem=0.92,
		tipo="pericia",
		chave="lidar com animais",
		cd="15",
		vantagem="vantagem",
	)
	assert classificar_rota_turno(res_pericia, "exploracao") == {
		"rota": "teste_simples",
		"tipo": "pericia",
		"chave": "lidar com animais",
		"cd": 15,
		"vantagem": "vantagem",
	}

	res_salv = _respostas_base(
		p_complexa=0.10,
		p_rolagem=0.88,
		conf_rolagem=0.88,
		tipo="salvaguarda",
		chave="des",
		cd="20",
		vantagem="desvantagem",
	)
	assert classificar_rota_turno(res_salv, "exploracao") == {
		"rota": "teste_simples",
		"tipo": "salvaguarda",
		"chave": "des",
		"cd": 20,
		"vantagem": "desvantagem",
	}


def test_classificar_rota_fallback_para_inconsistencia_baixa_confianca_e_complexidade():
	inconsistente = _respostas_base(p_rolagem=0.90, tipo="pericia", chave="for")
	assert classificar_rota_turno(inconsistente, "exploracao") == {"rota": "ferramentas"}

	baixa_conf = _respostas_base(p_rolagem=0.85, chave="percepcao", chave_conf=0.40)
	assert classificar_rota_turno(baixa_conf, "exploracao") == {"rota": "ferramentas"}

	complexa = _respostas_base(p_complexa=0.70, p_rolagem=0.85)
	assert classificar_rota_turno(complexa, "exploracao") == {"rota": "ferramentas"}


def test_classificar_rota_combate():
	combate_acao = _respostas_base(p_complexa=0.80, p_rolagem=0.90)
	assert classificar_rota_turno(combate_acao, "combate") == {"rota": "ferramentas"}

	combate_dialogo = _respostas_base(p_complexa=0.05, p_rolagem=0.10, conf_rolagem=0.85)
	assert classificar_rota_turno(combate_dialogo, "combate_grid") == {"rota": "narracao_pura"}


def test_planejar_rota_turno_usa_provedor():
	class ProvedorDecisorMock:
		def __init__(self):
			self.chamado = False

		def decidir(self, entrada, perguntas):
			self.chamado = True
			assert "explorar a porta" in entrada
			assert perguntas is PERGUNTAS_ROTEAMENTO
			return _respostas_base(p_rolagem=0.90, tipo="pericia", chave="investigacao", cd="10")

	prov = ProvedorDecisorMock()
	plano = planejar_rota_turno(prov, "CONTEXTO", "explorar a porta", "exploracao")
	assert prov.chamado is True
	assert plano["rota"] == "teste_simples"
	assert plano["chave"] == "investigacao"
	assert plano["cd"] == 10


def test_provedor_gemini_decidir_fallback_rest_e_desativado(monkeypatch):
	class RespostaHttpFalsa:
		def __init__(self, payload):
			self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

		def read(self):
			return self._buf.read()

		def __enter__(self):
			return self

		def __exit__(self, exc_type, exc, tb):
			return False

	capturado = {}

	def urlopen_falso(req, timeout=0):
		capturado["url"] = req.full_url
		capturado["body"] = json.loads(req.data.decode("utf-8"))
		capturado["api_key"] = req.headers.get("X-goog-api-key")
		return RespostaHttpFalsa(
			{
				"answers": {
					"precisa_rolagem": {"type": "noul", "noul": 0.91, "confidence": 0.91},
				}
			}
		)

	monkeypatch.setattr(urllib.request, "urlopen", urlopen_falso)
	monkeypatch.setenv("USAR_ROTEADOR_DECISION", "true")
	prov = ProvedorGemini(api_key="chave-teste")
	res = prov.decidir("texto entrada", {"precisa_rolagem": {"type": "noul", "instructions": "Teste?"}})
	assert capturado["url"].endswith("/v1beta/decisions")
	assert capturado["body"]["model"] == "gemini-decision-2"
	assert capturado["api_key"] == "chave-teste"
	assert res["precisa_rolagem"]["noul"] == 0.91

	monkeypatch.setenv("USAR_ROTEADOR_DECISION", "false")
	prov_off = ProvedorGemini(api_key="chave-teste")
	assert prov_off.decidir("texto entrada", {}) is None
