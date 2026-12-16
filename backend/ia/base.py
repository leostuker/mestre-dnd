from abc import ABC, abstractmethod
import os
from typing import Callable, Iterator


class ProvedorIA(ABC):
	@abstractmethod
	def executar_turno_stream(
		self,
		system_instruction: str,
		prompt_usuario: str,
		ferramentas: list[dict],
		executor_ferramenta: Callable[[str, dict], tuple[dict, list]],
	) -> Iterator[dict]:
		pass

	@abstractmethod
	def gerar_texto_simples(self, prompt: str) -> str:
		pass

	@abstractmethod
	def transcrever_audio(self, audio_bytes: bytes, mime_type: str) -> str:
		pass

	def decidir(self, entrada: str, perguntas: dict) -> dict | None:
		return None


def criar_provedor_ia() -> ProvedorIA:
	provedor = os.getenv("PROVEDOR_IA", "gemini").strip().lower()
	if provedor == "gemini":
		from backend.ia.gemini import ProvedorGemini

		return ProvedorGemini()
	raise ValueError(f"Provedor de IA não suportado no momento: {provedor}")
