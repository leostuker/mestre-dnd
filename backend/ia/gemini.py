import os
from typing import Callable, Iterator

from google import genai
from google.genai import types

from backend.ia.base import ProvedorIA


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


class ProvedorGemini(ProvedorIA):
	def __init__(
		self,
		modelo: str | None = None,
		api_key: str | None = None,
		thinking_level: str | None = None,
	):
		self.modelo = modelo or os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
		self.thinking_level = (
			thinking_level if thinking_level is not None else os.getenv("GEMINI_THINKING_LEVEL", "")
		).strip() or None
		chave = api_key or os.getenv("GEMINI_API_KEY")
		self.client = genai.Client(api_key=chave) if chave else genai.Client()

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

		for _ in range(10):
			partes_modelo = []
			chamadas = []
			stream = self.client.models.generate_content_stream(
				model=self.modelo,
				contents=conteudos,
				config=config,
			)
			for chunk in stream:
				for cand in chunk.candidates or []:
					conteudo_cand = getattr(cand, "content", None)
					for parte in (getattr(conteudo_cand, "parts", None) or []):
						partes_modelo.append(parte)
						if getattr(parte, "thought", False):
							continue
						if getattr(parte, "text", None):
							yield {"tipo": "texto", "conteudo": parte.text}
						elif getattr(parte, "function_call", None):
							fc = parte.function_call
							chamadas.append(fc)
							yield {"tipo": "ferramenta", "nome": fc.name}

			if not chamadas:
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
