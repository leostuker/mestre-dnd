from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
import json

from fastapi.testclient import TestClient

from backend import main as app_main
from backend.audio import limpar_texto_para_narracao
from backend.ferramentas import DEFINICOES_FERRAMENTAS
from backend.ia.gemini import _converter_ferramentas, _montar_thinking_config, normalizar_mime_audio
from backend.memoria import montar_system_instruction


class CursorEndpointFalso:
	def __init__(self, retorno_fetchone=None):
		self.retorno_fetchone = retorno_fetchone
		self.executados = []

	def __enter__(self):
		return self

	def __exit__(self, exc_type, exc, tb):
		return False

	def execute(self, sql, params=None):
		self.executados.append((sql, params))

	def fetchone(self):
		return self.retorno_fetchone


class ConexaoEndpointFalsa:
	def __init__(self, cursor):
		self._cursor = cursor
		self.commitado = False

	def cursor(self):
		return self._cursor

	def commit(self):
		self.commitado = True


class ProvedorFalso:
	def __init__(self):
		self.ultimo_audio = None

	def gerar_texto_simples(self, prompt: str) -> str:
		return (
			'```json\n'
			'{"titulo": "Ecos de Valdris", '
			'"premissa": "Uma torre antiga desperta.", '
			'"notas_cenario": "Região portuária cercada por neblina."}\n'
			'```'
		)

	def transcrever_audio(self, audio_bytes: bytes, mime_type: str) -> str:
		self.ultimo_audio = (audio_bytes, mime_type)
		return "Eu abro a porta com cuidado."


def test_limpar_texto_para_narracao():
	bruto = "# Cena\n**O goblin** ataca! Veja [o mapa](https://exemplo.com).\n```python\nprint(1)\n```\n- Corre para trás."
	limpo = limpar_texto_para_narracao(bruto)
	assert "**" not in limpo
	assert "#" not in limpo
	assert "print(1)" not in limpo
	assert "o mapa" in limpo
	assert "https://exemplo.com" not in limpo


def test_normalizar_mime_audio():
	assert normalizar_mime_audio("audio/webm;codecs=opus") == "audio/webm"
	assert normalizar_mime_audio("audio/mp4") == "audio/m4a"
	assert normalizar_mime_audio("audio/x-wav;rate=48000") == "audio/wav"
	assert normalizar_mime_audio("") == "audio/webm"


def test_system_instruction_sessao_zero_pendente():
	inst_pendente = montar_system_instruction(
		{"titulo": "Nova Campanha (A definir)", "estilo_mestre": "Sombrio e Letal", "modo_atual": "sessao_zero", "campanha_pendente": True}
	)
	assert "PERSONAGEM PRIMEIRO" in inst_pendente
	assert "definir_campanha" in inst_pendente

	inst_normal = montar_system_instruction(
		{"titulo": "Valdris", "estilo_mestre": "Equilibrado", "modo_atual": "sessao_zero", "campanha_pendente": False}
	)
	assert "PERSONAGEM PRIMEIRO" not in inst_normal
	assert "Nunca cite resultados de dados" in inst_normal
	assert "sem listar sugestões" in inst_normal


def test_endpoint_criar_campanha_personagem_primeiro(monkeypatch):
	cur = CursorEndpointFalso(retorno_fetchone={"id_campanha": 42})
	conn = ConexaoEndpointFalsa(cur)

	@contextmanager
	def fake_conn():
		yield conn

	monkeypatch.setattr(app_main, "get_db_connection", fake_conn)
	cliente = TestClient(app_main.app)
	resp = cliente.post(
		"/api/campanhas",
		json={"estilo_mestre": "Heróico e Épico", "modo_criacao": "personagem_primeiro"},
	)
	assert resp.status_code == 200
	assert resp.json() == {"id_campanha": 42}
	assert conn.commitado is True
	sql_insert, params_insert = cur.executados[0]
	assert "campanha_pendente" in sql_insert
	assert params_insert[0] == "Nova Campanha (A definir)"
	assert params_insert[4] is True


def test_endpoint_gerar_ideia_campanha(monkeypatch):
	monkeypatch.setattr(app_main, "criar_provedor_ia", lambda: ProvedorFalso())
	cliente = TestClient(app_main.app)
	resp = cliente.post("/api/campanhas/gerar-ideia", json={"estilo_mestre": "Investigação e Intriga"})
	assert resp.status_code == 200
	dados = resp.json()
	assert dados["titulo"] == "Ecos de Valdris"
	assert dados["premissa"] == "Uma torre antiga desperta."
	assert "neblina" in dados["notas_cenario"]


def test_endpoint_transcrever_audio(monkeypatch):
	provedor = ProvedorFalso()
	monkeypatch.setattr(app_main, "criar_provedor_ia", lambda: provedor)
	cliente = TestClient(app_main.app)
	resp = cliente.post(
		"/api/audio/transcrever",
		files={"arquivo": ("fala.webm", b"bytes-audio-teste", "audio/webm;codecs=opus")},
	)
	assert resp.status_code == 200
	assert resp.json() == {"texto": "Eu abro a porta com cuidado."}
	assert provedor.ultimo_audio == (b"bytes-audio-teste", "audio/webm;codecs=opus")


def test_endpoint_narrar_e_csp(monkeypatch):
	async def fake_sintetizar(texto: str):
		return b"RIFF-wav-falso", "audio/wav"

	monkeypatch.setattr(app_main, "sintetizar_narracao", fake_sintetizar)
	cliente = TestClient(app_main.app)
	resp = cliente.post("/api/audio/narrar", json={"texto": "**O dragão** ruge na caverna!"})
	assert resp.status_code == 200
	assert resp.headers["content-type"].startswith("audio/wav")
	assert resp.content == b"RIFF-wav-falso"
	assert "media-src 'self' blob:" in resp.headers.get("Content-Security-Policy", "")


def test_sintetizar_narracao_gpu_e_fallback(monkeypatch):
	import asyncio
	from backend import audio as mod_audio

	monkeypatch.setenv("TTS_GPU_URL", "http://192.168.0.115:18765/gerar-bytes")
	monkeypatch.setattr(mod_audio, "_requisitar_gpu_wav", lambda texto, url: b"RIFF-gpu")

	dados_gpu, mime_gpu = asyncio.run(mod_audio.sintetizar_narracao("**Olá** aventureiro!"))
	assert dados_gpu == b"RIFF-gpu"
	assert mime_gpu == "audio/wav"

	def falhar_gpu(texto, url):
		raise ConnectionError("PC desligado")

	async def fake_mp3(texto, voz=None, velocidade=None):
		return b"ID3-fallback"

	monkeypatch.setattr(mod_audio, "_requisitar_gpu_wav", falhar_gpu)
	monkeypatch.setattr(mod_audio, "sintetizar_narracao_mp3", fake_mp3)

	dados_fb, mime_fb = asyncio.run(mod_audio.sintetizar_narracao("Olá aventureiro!"))
	assert dados_fb == b"ID3-fallback"
	assert mime_fb == "audio/mpeg"


def test_sem_cache_em_assets_e_paginas():
	cliente = TestClient(app_main.app)
	for caminho in ("/", "/static/lobby.js"):
		resp = cliente.get(caminho)
		assert resp.status_code == 200
		cache_ctrl = resp.headers.get("Cache-Control", "")
		assert "no-cache" in cache_ctrl
		assert "no-store" in cache_ctrl


def test_converter_ferramentas_gemini():
	tools = _converter_ferramentas(DEFINICOES_FERRAMENTAS)
	assert len(tools) == 1
	assert len(tools[0].function_declarations) == 24


def test_formatar_sse_serializa_datetime_e_decimal():
	payload = {
		"campanha": {"atualizada_em": datetime(2026, 12, 14, 17, 46, 0)},
		"personagem": {"deslocamento_m": Decimal("9.0")},
	}
	sse = app_main._formatar_sse("estado", payload)
	assert sse.startswith("event: estado\ndata: ")
	assert sse.endswith("\n\n")
	dados = json.loads(sse.split("data: ", 1)[1])
	assert dados["campanha"]["atualizada_em"] == "2026-12-14T17:46:00"
	assert dados["personagem"]["deslocamento_m"] == 9.0


def test_montar_thinking_config():
	assert _montar_thinking_config(None) is None
	assert _montar_thinking_config("") is None
	cfg_low = _montar_thinking_config("low")
	assert cfg_low is not None
	assert cfg_low.thinking_level.value == "LOW"
	cfg_high = _montar_thinking_config("HIGH")
	assert cfg_high is not None
	assert cfg_high.thinking_level.value == "HIGH"
