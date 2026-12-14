import asyncio
import json
import os
import re
import socket
import urllib.parse
import urllib.request

import edge_tts

VOZ_PADRAO = os.getenv("TTS_VOZ", "pt-BR-AntonioNeural")
VELOCIDADE_PADRAO = os.getenv("TTS_VELOCIDADE", "+10%")
TTS_GPU_URL = os.getenv("TTS_GPU_URL", "").strip()
TTS_GPU_VOZ = os.getenv("TTS_GPU_VOZ", "Ige Behringer")
TTS_GPU_VELOCIDADE = float(os.getenv("TTS_GPU_VELOCIDADE", "1.5"))
TTS_GPU_TIMEOUT = float(os.getenv("TTS_GPU_TIMEOUT", "60"))


def limpar_texto_para_narracao(texto: str) -> str:
	limpo = re.sub(r"```[\s\S]*?```", " ", texto or "")
	limpo = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", limpo)
	limpo = re.sub(r"[#*_`>~]+", "", limpo)
	limpo = re.sub(r"^\s*[-+]\s+", "", limpo, flags=re.MULTILINE)
	limpo = re.sub(r"\n{2,}", "\n", limpo)
	limpo = re.sub(r"[ \t]+", " ", limpo)
	return limpo.strip()


def _requisitar_gpu_wav(texto: str, url: str) -> bytes:
	parsed = urllib.parse.urlparse(url)
	porta = parsed.port or (443 if parsed.scheme == "https" else 80)
	with socket.create_connection((parsed.hostname, porta), timeout=2):
		pass

	carga = json.dumps({
		"texto": texto,
		"voz": TTS_GPU_VOZ,
		"velocidade": TTS_GPU_VELOCIDADE,
	}).encode("utf-8")
	req = urllib.request.Request(
		url,
		data=carga,
		headers={"Content-Type": "application/json"},
		method="POST",
	)
	with urllib.request.urlopen(req, timeout=TTS_GPU_TIMEOUT) as resp:
		if resp.status != 200:
			raise RuntimeError(f"Servidor TTS GPU retornou status {resp.status}")
		dados = resp.read()
	if not dados:
		raise RuntimeError("Servidor TTS GPU retornou áudio vazio.")
	return dados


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


async def sintetizar_narracao(texto: str, voz: str | None = None, velocidade: str | None = None) -> tuple[bytes, str]:
	texto_limpo = limpar_texto_para_narracao(texto)
	if not texto_limpo:
		raise ValueError("Texto vazio para narração.")

	url_gpu = os.getenv("TTS_GPU_URL", TTS_GPU_URL).strip()
	if url_gpu:
		try:
			wav_bytes = await asyncio.to_thread(_requisitar_gpu_wav, texto_limpo, url_gpu)
			return wav_bytes, "audio/wav"
		except Exception:
			pass

	mp3_bytes = await sintetizar_narracao_mp3(texto_limpo, voz=voz, velocidade=velocidade)
	return mp3_bytes, "audio/mpeg"
