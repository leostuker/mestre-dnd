import base64
import json
import os
from typing import Callable, Iterator

from google import genai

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


class ProvedorGemini(ProvedorIA):
	def __init__(self, modelo: str | None = None, api_key: str | None = None):
		self.modelo = modelo or os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
		chave = api_key or os.getenv("GEMINI_API_KEY")
		self.client = genai.Client(api_key=chave) if chave else genai.Client()

	def gerar_texto_simples(self, prompt: str) -> str:
		interacao = self.client.interactions.create(
			model=self.modelo,
			input=prompt,
		)
		return interacao.output_text or ""

	def transcrever_audio(self, audio_bytes: bytes, mime_type: str) -> str:
		audio_b64 = base64.b64encode(audio_bytes).decode("ascii")
		interacao = self.client.interactions.create(
			model=self.modelo,
			input=[
				{
					"type": "text",
					"text": (
						"Transcreva fielmente em Português Brasileiro o áudio a seguir de um jogador de D&D. "
						"Retorne apenas o texto falado, sem aspas, sem explicações e sem formatação extra."
					),
				},
				{
					"type": "audio",
					"data": audio_b64,
					"mime_type": normalizar_mime_audio(mime_type),
				},
			],
		)
		return (interacao.output_text or "").strip()

	def executar_turno_stream(
		self,
		system_instruction: str,
		prompt_usuario: str,
		ferramentas: list[dict],
		executor_ferramenta: Callable[[str, dict], tuple[dict, list]],
	) -> Iterator[dict]:
		entrada_atual = prompt_usuario
		interacao_anterior_id = None
		max_rodadas_ferramentas = 10

		for _ in range(max_rodadas_ferramentas):
			kwargs = {
				"model": self.modelo,
				"input": entrada_atual,
				"system_instruction": system_instruction,
				"tools": ferramentas,
				"stream": True,
			}
			if interacao_anterior_id:
				kwargs["previous_interaction_id"] = interacao_anterior_id

			chamadas_por_indice = {}
			interacao_id_atual = None
			interacao_final = None

			stream = self.client.interactions.create(**kwargs)
			for evento in stream:
				tipo_ev = getattr(evento, "event_type", None)

				if tipo_ev == "interaction.created":
					interacao = getattr(evento, "interaction", None)
					if interacao and getattr(interacao, "id", None):
						interacao_id_atual = interacao.id

				elif tipo_ev == "step.start":
					passo = getattr(evento, "step", None)
					idx = getattr(evento, "index", 0)
					if passo and getattr(passo, "type", None) == "function_call":
						chamadas_por_indice[idx] = {
							"id": getattr(passo, "id", "") or "",
							"name": getattr(passo, "name", "") or "",
							"args_buffer": "",
							"arguments": getattr(passo, "arguments", None),
						}
						yield {"tipo": "ferramenta", "nome": chamadas_por_indice[idx]["name"]}

				elif tipo_ev == "step.delta":
					delta = getattr(evento, "delta", None)
					idx = getattr(evento, "index", 0)
					if not delta:
						continue
					tipo_delta = getattr(delta, "type", None)
					if tipo_delta == "text":
						texto = getattr(delta, "text", "") or ""
						if texto:
							yield {"tipo": "texto", "conteudo": texto}
					elif tipo_delta == "arguments_delta" and idx in chamadas_por_indice:
						pedaco = getattr(delta, "arguments", "") or ""
						chamadas_por_indice[idx]["args_buffer"] += pedaco

				elif tipo_ev == "interaction.completed":
					interacao_final = getattr(evento, "interaction", None)
					if interacao_final and getattr(interacao_final, "id", None):
						interacao_id_atual = interacao_final.id

			chamadas_prontas = self._extrair_chamadas(chamadas_por_indice, interacao_final)
			if not chamadas_prontas:
				return

			resultados_steps = []
			for chamada in chamadas_prontas:
				resultado, eventos_ui = executor_ferramenta(chamada["name"], chamada["arguments"])
				for ev_ui in eventos_ui:
					yield ev_ui
				resultados_steps.append(
					{
						"type": "function_result",
						"call_id": chamada["id"],
						"name": chamada["name"],
						"result": [{"type": "text", "text": json.dumps(resultado, ensure_ascii=False)}],
					}
				)

			interacao_anterior_id = interacao_id_atual
			entrada_atual = resultados_steps

	def _extrair_chamadas(self, chamadas_por_indice: dict, interacao_final) -> list[dict]:
		passos_finais = getattr(interacao_final, "steps", None) if interacao_final else None
		if passos_finais:
			lista = []
			for passo in passos_finais:
				if getattr(passo, "type", None) == "function_call":
					lista.append(
						{
							"id": getattr(passo, "id", ""),
							"name": getattr(passo, "name", ""),
							"arguments": getattr(passo, "arguments", {}) or {},
						}
					)
			if lista:
				return lista

		chamadas = []
		for idx in sorted(chamadas_por_indice.keys()):
			item = chamadas_por_indice[idx]
			args = item["arguments"]
			if not isinstance(args, dict):
				buf = item["args_buffer"].strip()
				args = json.loads(buf) if buf else {}
			chamadas.append({"id": item["id"], "name": item["name"], "arguments": args})
		return chamadas
