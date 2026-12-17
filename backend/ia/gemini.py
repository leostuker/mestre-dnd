import json
import logging
import os
from typing import Callable, Iterator
import urllib.request

from google import genai
from google.genai import types

from backend.ia.base import ProvedorIA

logger = logging.getLogger("mestre_dnd.gemini")


def normalizar_mime_audio(mime_type: str) -> str:
	base = (mime_type or "").split(";", 1)[0].strip().lower()
	equivalentes = {
		"audio/mp4": "audio/m4a",
		"audio/x-m4a": "audio/m4a",
		"audio/x-wav": "audio/wav",
	}
	base = equivalentes.get(base, base)
	if not base or not base.startswith("audio/"):
		return "audio/webm"
	return base


def _converter_ferramentas(ferramentas: list[dict]) -> list[types.Tool]:
	if not ferramentas:
		return []
	declaracoes = [
		types.FunctionDeclaration(
			name=f["name"],
			description=f.get("description", ""),
			parameters_json_schema=f.get("parameters"),
		)
		for f in ferramentas
	]
	return [types.Tool(function_declarations=declaracoes)]


def _montar_thinking_config(thinking_level: str | None) -> types.ThinkingConfig | None:
	nivel = (thinking_level or "").strip().upper()
	if not nivel:
		return None
	return types.ThinkingConfig(thinking_level=nivel)


def _normalizar_respostas_decisao(answers) -> dict:
	if not answers:
		return {}
	normalizado = {}
	itens = answers.items() if isinstance(answers, dict) else dict(answers).items()
	for chave, valor in itens:
		if isinstance(valor, dict):
			normalizado[chave] = {
				"type": valor.get("type"),
				"noul": valor.get("noul"),
				"choice": valor.get("choice"),
				"score": valor.get("score"),
				"confidence": valor.get("confidence"),
				"probabilities": valor.get("probabilities"),
			}
		else:
			normalizado[chave] = {
				"type": getattr(valor, "type", None),
				"noul": getattr(valor, "noul", None),
				"choice": getattr(valor, "choice", None),
				"score": getattr(valor, "score", None),
				"confidence": getattr(valor, "confidence", None),
				"probabilities": getattr(valor, "probabilities", None),
			}
	return normalizado


class ProvedorGemini(ProvedorIA):
	def __init__(
		self,
		modelo: str | None = None,
		api_key: str | None = None,
		thinking_level: str | None = None,
		modelo_decisao: str | None = None,
	):
		self.modelo = modelo or os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
		self.modelo_decisao = modelo_decisao or os.getenv("GEMINI_DECISION_MODEL", "gemini-decision-2")
		self.usar_roteador_decisao = os.getenv("USAR_ROTEADOR_DECISION", "true").strip().lower() not in {
			"0",
			"false",
			"nao",
			"não",
			"off",
		}
		self.thinking_level = (
			thinking_level if thinking_level is not None else os.getenv("GEMINI_THINKING_LEVEL", "")
		).strip() or None
		chave = api_key or os.getenv("GEMINI_API_KEY")
		self._api_key = chave
		self.client = genai.Client(api_key=chave) if chave else genai.Client()

	def decidir(self, entrada: str, perguntas: dict) -> dict | None:
		if not self.usar_roteador_decisao:
			return None
		try:
			client_v1beta = (
				genai.Client(api_key=self._api_key, http_options={"api_version": "v1beta"})
				if self._api_key
				else genai.Client(http_options={"api_version": "v1beta"})
			)
			if hasattr(client_v1beta, "decisions"):
				resposta = client_v1beta.decisions.create(
					model=self.modelo_decisao,
					input=entrada,
					questions=perguntas,
				)
				return _normalizar_respostas_decisao(getattr(resposta, "answers", None))
			chave = self._api_key or os.getenv("GEMINI_API_KEY")
			if not chave:
				return None
			corpo = json.dumps(
				{
					"model": self.modelo_decisao,
					"input": entrada,
					"questions": perguntas,
				},
				ensure_ascii=False,
			).encode("utf-8")
			requisicao = urllib.request.Request(
				"https://generativelanguage.googleapis.com/v1beta/decisions",
				data=corpo,
				headers={
					"Content-Type": "application/json",
					"x-goog-api-key": chave,
				},
				method="POST",
			)
			with urllib.request.urlopen(requisicao, timeout=8) as resp:
				payload = json.loads(resp.read().decode("utf-8"))
			return _normalizar_respostas_decisao(payload.get("answers") or {})
		except Exception as erro:
			logger.warning("Falha no roteador Gemini Decision (%s): %s", self.modelo_decisao, erro)
			return None

	def gerar_texto_simples(self, prompt: str) -> str:
		resposta = self.client.models.generate_content(
			model=self.modelo,
			contents=prompt,
		)
		return (resposta.text or "").strip()

	def transcrever_audio(self, audio_bytes: bytes, mime_type: str) -> str:
		resposta = self.client.models.generate_content(
			model=self.modelo,
			contents=[
				(
					"Transcreva fielmente em Português Brasileiro o áudio a seguir de um jogador de D&D. "
					"Retorne apenas o texto falado, sem aspas, sem explicações e sem formatação extra."
				),
				types.Part.from_bytes(
					data=audio_bytes,
					mime_type=normalizar_mime_audio(mime_type),
				),
			],
		)
		return (resposta.text or "").strip()

	def executar_turno_stream(
		self,
		system_instruction: str,
		prompt_usuario: str,
		ferramentas: list[dict],
		executor_ferramenta: Callable[[str, dict], tuple[dict, list]],
	) -> Iterator[dict]:
		tools_gemini = _converter_ferramentas(ferramentas)
		thinking_config = _montar_thinking_config(self.thinking_level)
		config = types.GenerateContentConfig(
			system_instruction=system_instruction,
			tools=tools_gemini or None,
			thinking_config=thinking_config,
		)
		conteudos = [
			types.Content(
				role="user",
				parts=[types.Part.from_text(text=prompt_usuario)],
			)
		]

		emitiu_texto = False
		for _ in range(10):
			partes_modelo = []
			chamadas = []
			ultimo_finish_reason = None
			ultimo_block_reason = None
			stream = self.client.models.generate_content_stream(
				model=self.modelo,
				contents=conteudos,
				config=config,
			)
			for chunk in stream:
				prompt_feedback = getattr(chunk, "prompt_feedback", None)
				block_reason = getattr(prompt_feedback, "block_reason", None)
				if block_reason:
					ultimo_block_reason = str(block_reason)
				for cand in chunk.candidates or []:
					finish_reason = getattr(cand, "finish_reason", None)
					if finish_reason:
						ultimo_finish_reason = str(finish_reason)
					conteudo_cand = getattr(cand, "content", None)
					for parte in (getattr(conteudo_cand, "parts", None) or []):
						partes_modelo.append(parte)
						if getattr(parte, "thought", False):
							continue
						if getattr(parte, "text", None):
							emitiu_texto = True
							yield {"tipo": "texto", "conteudo": parte.text}
						elif getattr(parte, "function_call", None):
							fc = parte.function_call
							chamadas.append(fc)
							yield {"tipo": "ferramenta", "nome": fc.name}

			if not chamadas:
				if not emitiu_texto:
					motivos = []
					if ultimo_block_reason:
						motivos.append(f"bloqueio={ultimo_block_reason}")
					if ultimo_finish_reason:
						motivos.append(f"finish_reason={ultimo_finish_reason}")
					detalhe = ", ".join(motivos) if motivos else "resposta vazia da IA"
					raise RuntimeError(f"A IA não retornou texto de narração ({detalhe}).")
				return

			conteudos.append(types.Content(role="model", parts=partes_modelo))
			partes_resposta = []
			for fc in chamadas:
				resultado, eventos_ui = executor_ferramenta(fc.name, dict(fc.args or {}))
				for ev_ui in eventos_ui:
					yield ev_ui
				partes_resposta.append(
					types.Part.from_function_response(
						name=fc.name,
						response={"result": resultado},
					)
				)
			conteudos.append(types.Content(role="user", parts=partes_resposta))

		if not emitiu_texto:
			raise RuntimeError("A IA excedeu o limite de chamadas de ferramentas sem concluir a narração.")
