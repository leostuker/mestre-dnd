import os
import re

import edge_tts

VOZ_PADRAO = os.getenv("TTS_VOZ", "pt-BR-AntonioNeural")
VELOCIDADE_PADRAO = os.getenv("TTS_VELOCIDADE", "+10%")


def limpar_texto_para_narracao(texto: str) -> str:
	limpo = re.sub(r"```[\s\S]*?```", " ", texto or "")
	limpo = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", limpo)
	limpo = re.sub(r"[#*_`>~]+", "", limpo)
	limpo = re.sub(r"^\s*[-+]\s+", "", limpo, flags=re.MULTILINE)
	limpo = re.sub(r"\n{2,}", "\n", limpo)
	limpo = re.sub(r"[ \t]+", " ", limpo)
	return limpo.strip()


async def sintetizar_narracao_mp3(texto: str, voz: str | None = None, velocidade: str | None = None) -> bytes:
	texto_limpo = limpar_texto_para_narracao(texto)
	if not texto_limpo:
		raise ValueError("Texto vazio para narração.")
	comunicador = edge_tts.Communicate(
		texto_limpo,
		voz or VOZ_PADRAO,
		rate=velocidade or VELOCIDADE_PADRAO,
	)
	buffer = bytearray()
	async for chunk in comunicador.stream():
		if chunk.get("type") == "audio" and chunk.get("data"):
			buffer.extend(chunk["data"])
	return bytes(buffer)
