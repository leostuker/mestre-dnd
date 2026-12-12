from html.parser import HTMLParser
import json
from pathlib import Path
import re

import requests

BASE_DIR = Path(__file__).resolve().parent
SAIDA_DIR = BASE_DIR / "srd_2024"
GITHUB_API_CONTENTS = "https://api.github.com/repos/downfallx/dnd-5e-srd-markdown/contents"


class LeitorTabelasHTML(HTMLParser):
	def __init__(self):
		super().__init__()
		self.tabelas = []
		self._tabela_atual = None
		self._linha_atual = None
		self._celula_atual = None

	def handle_starttag(self, tag, attrs):
		if tag == "table":
			self._tabela_atual = []
		elif tag == "tr" and self._tabela_atual is not None:
			self._linha_atual = []
		elif tag in ("td", "th") and self._linha_atual is not None:
			self._celula_atual = []

	def handle_endtag(self, tag):
		if tag in ("td", "th") and self._celula_atual is not None:
			texto = " ".join("".join(self._celula_atual).split())
			self._linha_atual.append(texto)
			self._celula_atual = None
		elif tag == "tr" and self._linha_atual is not None:
			if self._linha_atual:
				self._tabela_atual.append(self._linha_atual)
			self._linha_atual = None
		elif tag == "table" and self._tabela_atual is not None:
			self.tabelas.append(self._tabela_atual)
			self._tabela_atual = None

	def handle_data(self, data):
		if self._celula_atual is not None:
			self._celula_atual.append(data)


def limpar_markdown(texto: str) -> str:
	texto = re.sub(r"<br\s*/?>", "\n", texto)
	texto = re.sub(r"<hr\s*/?>", "\n---\n", texto)
	texto = re.sub(r"<[^>]+>", " ", texto)
	texto = re.sub(r"[ \t]+", " ", texto)
	texto = re.sub(r"\n{3,}", "\n\n", texto)
	return texto.strip()


def baixar_arquivos_srd() -> dict:
	resposta = requests.get(GITHUB_API_CONTENTS, timeout=20)
	resposta.raise_for_status()
	arquivos = {}
	alvos = {"spells.md", "monsters-A-Z.md", "animals.md", "equipment.md", "magic-items.md", "rules-glossary.md"}
	for item in resposta.json():
		nome = item.get("name")
		if nome in alvos:
			conteudo = requests.get(item["download_url"], timeout=30)
			conteudo.raise_for_status()
			arquivos[nome] = conteudo.text.lstrip("\ufeff")
	return arquivos


def parsear_secoes_h4(texto: str, marcador_inicio: str | None = None) -> list:
	trecho = texto
	if marcador_inicio and marcador_inicio in texto:
		trecho = texto.split(marcador_inicio, 1)[1]
	blocos = re.split(r"^####\s+(.+)$", trecho, flags=re.MULTILINE)
	resultados = []
	for i in range(1, len(blocos), 2):
		titulo = blocos[i].strip()
		corpo = blocos[i + 1].strip() if i + 1 < len(blocos) else ""
		resultados.append((titulo, corpo))
	return resultados


def parsear_magias(texto: str) -> list:
	magias = []
	for nome, corpo in parsear_secoes_h4(texto, "## Spell Descriptions"):
		linhas = [l.strip() for l in corpo.splitlines() if l.strip()]
		subtitulo = linhas[0].strip("_") if linhas and linhas[0].startswith("_") else ""
		nivel = 0
		if "Cantrip" in subtitulo:
			nivel = 0
		else:
			m = re.search(r"Level\s+(\d+)", subtitulo)
			if m:
				nivel = int(m.group(1))
		concentracao = "Concentration" in corpo
		ritual = "Ritual" in corpo
		magias.append(
			{
				"nome": nome,
				"nivel": nivel,
				"subtitulo": subtitulo,
				"concentracao": concentracao,
				"ritual": ritual,
				"descricao": limpar_markdown(corpo),
			}
		)
	return magias


def parsear_monstros(texto_az: str, texto_animais: str) -> list:
	monstros = []
	padrao_az = re.split(r"^###\s+(.+)$", texto_az, flags=re.MULTILINE)
	for i in range(1, len(padrao_az), 2):
		nome = padrao_az[i].strip()
		corpo = padrao_az[i + 1]
		if "**AC**" not in corpo or "**HP**" not in corpo:
			continue
		corpo_limpo = re.split(r"\n##\s+", corpo)[0]
		monstros.append(_montar_monstro(nome, corpo_limpo))

	padrao_animais = re.split(r"^##\s+(.+)$", texto_animais, flags=re.MULTILINE)
	for i in range(1, len(padrao_animais), 2):
		nome = padrao_animais[i].strip()
		corpo = padrao_animais[i + 1]
		if "**AC**" in corpo and "**HP**" in corpo:
			monstros.append(_montar_monstro(nome, corpo))
	return monstros


def _montar_monstro(nome: str, corpo: str) -> dict:
	ac_match = re.search(r"\*\*AC\*\*\s*(\d+)", corpo)
	hp_match = re.search(r"\*\*HP\*\*\s*(\d+)\s*\(([^)]+)\)", corpo)
	cr_match = re.search(r"\*\*CR\*\*\s*([^\n<]+)", corpo)
	speed_match = re.search(r"\*\*Speed\*\*\s*([^\n<]+)", corpo)
	init_match = re.search(r"\*\*Initiative\*\*\s*([+-]?\d+)", corpo)

	leitor = LeitorTabelasHTML()
	leitor.feed(corpo)
	resumo_atributos = []
	if leitor.tabelas:
		for linha in leitor.tabelas[0][1:]:
			resumo_atributos.append(" ".join(linha))

	texto_sem_html = limpar_markdown(re.sub(r"<table>.*?</table>", "", corpo, flags=re.DOTALL))
	return {
		"nome": nome,
		"ca": int(ac_match.group(1)) if ac_match else 10,
		"pv": int(hp_match.group(1)) if hp_match else 10,
		"dados_pv": hp_match.group(2).strip() if hp_match else "",
		"iniciativa": int(init_match.group(1)) if init_match else 0,
		"deslocamento": speed_match.group(1).strip() if speed_match else "",
		"cr": cr_match.group(1).strip() if cr_match else "",
		"atributos": " | ".join(resumo_atributos),
		"descricao": texto_sem_html,
	}


def parsear_equipamentos(texto: str) -> list:
	equipamentos = []
	leitor = LeitorTabelasHTML()
	leitor.feed(texto)
	for tabela in leitor.tabelas:
		if not tabela or len(tabela) < 2:
			continue
		cabecalho = [c.lower() for c in tabela[0]]
		if "damage" in cabecalho or "mastery" in cabecalho:
			categoria = "Arma"
		elif "armor class" in " ".join(cabecalho) or "stealth" in cabecalho:
			categoria = "Armadura"
		elif "cost" in cabecalho or "weight" in cabecalho:
			categoria = "Equipamento"
		else:
			continue
		for linha in tabela[1:]:
			if len(linha) < 2:
				continue
			nome = linha[0].strip()
			if not nome or nome.lower() in ("light armor", "medium armor", "heavy armor", "shield", "simple melee weapons", "simple ranged weapons", "martial melee weapons", "martial ranged weapons"):
				continue
			detalhes = {tabela[0][idx]: linha[idx] for idx in range(min(len(tabela[0]), len(linha))) if tabela[0][idx]}
			equipamentos.append(
				{
					"nome": nome,
					"categoria": categoria,
					"detalhes": detalhes,
					"descricao": " | ".join(f"{k}: {v}" for k, v in detalhes.items() if v),
				}
			)

	for titulo, corpo in parsear_secoes_h4(texto, "## Adventuring Gear"):
		nome = re.sub(r"\s*\([^)]+\)$", "", titulo).strip()
		equipamentos.append(
			{
				"nome": nome,
				"categoria": "Equipamento de Aventura",
				"detalhes": {"titulo_original": titulo},
				"descricao": limpar_markdown(corpo),
			}
		)
	return equipamentos


def parsear_itens_magicos(texto: str) -> list:
	itens = []
	for nome, corpo in parsear_secoes_h4(texto, "## Magic Items A–Z"):
		linhas = [l.strip() for l in corpo.splitlines() if l.strip()]
		subtitulo = linhas[0].strip("_") if linhas and linhas[0].startswith("_") else ""
		itens.append(
			{
				"nome": nome,
				"subtitulo": subtitulo,
				"descricao": limpar_markdown(corpo),
			}
		)
	return itens


def parsear_regras_e_condicoes(texto: str) -> tuple[list, list]:
	condicoes = []
	regras = []
	for titulo, corpo in parsear_secoes_h4(texto):
		desc = limpar_markdown(corpo)
		if "[Condition]" in titulo:
			nome_limpo = titulo.replace("[Condition]", "").strip()
			condicoes.append({"nome": nome_limpo, "titulo": titulo, "descricao": desc})
		else:
			regras.append({"nome": titulo, "descricao": desc})
	return condicoes, regras


def salvar_json(nome_arquivo: str, dados: list):
	SAIDA_DIR.mkdir(parents=True, exist_ok=True)
	caminho = SAIDA_DIR / nome_arquivo
	caminho.write_text(json.dumps(dados, ensure_ascii=False, indent="\t"), encoding="utf-8")


def main():
	arquivos = baixar_arquivos_srd()
	magias = parsear_magias(arquivos["spells.md"])
	monstros = parsear_monstros(arquivos["monsters-A-Z.md"], arquivos["animals.md"])
	equipamentos = parsear_equipamentos(arquivos["equipment.md"])
	itens_magicos = parsear_itens_magicos(arquivos["magic-items.md"])
	condicoes, regras = parsear_regras_e_condicoes(arquivos["rules-glossary.md"])

	salvar_json("magias.json", magias)
	salvar_json("monstros.json", monstros)
	salvar_json("equipamentos.json", equipamentos)
	salvar_json("itens_magicos.json", itens_magicos)
	salvar_json("condicoes.json", condicoes)
	salvar_json("regras.json", regras)

	print(
		json.dumps(
			{
				"magias": len(magias),
				"monstros": len(monstros),
				"equipamentos": len(equipamentos),
				"itens_magicos": len(itens_magicos),
				"condicoes": len(condicoes),
				"regras": len(regras),
			},
			ensure_ascii=False,
		)
	)


if __name__ == "__main__":
	main()
