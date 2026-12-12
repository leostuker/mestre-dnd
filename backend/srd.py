import json
from pathlib import Path

from backend.regras import normalizar_chave

BASE_DIR = Path(__file__).resolve().parent.parent
SRD_DIR = BASE_DIR / "dados" / "srd_2024"

MAPA_PT_EN = {
	"bola de fogo": "fireball",
	"misseis magicos": "magic missile",
	"escudo arcano": "shield",
	"curar ferimentos": "cure wounds",
	"palavra curativa": "healing word",
	"bencao": "bless",
	"perdicao": "bane",
	"marca do cacador": "hunter's mark",
	"passo nebuloso": "misty step",
	"contramagica": "counterspell",
	"dissipar magia": "dispel magic",
	"voo": "fly",
	"velocidade": "haste",
	"invisibilidade": "invisibility",
	"detectar magia": "detect magic",
	"identificar": "identify",
	"teia": "web",
	"sono": "sleep",
	"maos flamejantes": "burning hands",
	"raio de fogo": "fire bolt",
	"rajada mistica": "eldritch blast",
	"luz": "light",
	"armadura arcana": "mage armor",
	"revivificar": "revivify",
	"espada longa": "longsword",
	"espada curta": "shortsword",
	"espada larga": "greatsword",
	"machado grande": "greataxe",
	"arco longo": "longbow",
	"arco curto": "shortbow",
	"besta leve": "light crossbow",
	"adaga": "dagger",
	"cajado": "quarterstaff",
	"escudo": "shield",
	"cota de malha": "chain mail",
	"armadura de placas": "plate armor",
	"couro batido": "studded leather armor",
	"pocao de cura": "potion of healing",
	"mochila de explorador": "explorer's pack",
	"agarrado": "grappled",
	"amedrontado": "frightened",
	"atordoado": "stunned",
	"caido": "prone",
	"cego": "blinded",
	"enfeiticado": "charmed",
	"envenenado": "poisoned",
	"exaustao": "exhaustion",
	"incapacitado": "incapacitated",
	"inconsciente": "unconscious",
	"invisivel": "invisible",
	"paralisado": "paralyzed",
	"petrificado": "petrified",
	"contido": "restrained",
	"surdo": "deafened",
	"concentracao": "concentration",
	"vantagem": "advantage",
	"desvantagem": "disadvantage",
	"esconder": "hide",
	"esquivar": "dodge",
	"desengajar": "disengage",
	"disparada": "dash",
	"ajudar": "help",
	"descanso curto": "short rest",
	"descanso longo": "long rest",
	"goblin": "goblin",
	"esqueleto": "skeleton",
	"zumbi": "zombie",
	"lobo": "wolf",
	"urso": "bear",
	"dragao vermelho": "red dragon",
	"ogro": "ogre",
	"orc": "orc",
	"troll": "troll",
	"aranha gigante": "giant spider",
	"rato gigante": "giant rat",
	"bandido": "bandit",
	"guarda": "guard",
	"cultista": "cultist",
}

ARQUIVOS_CATEGORIAS = {
	"magia": "magias.json",
	"monstro": "monstros.json",
	"equipamento": "equipamentos.json",
	"item_magico": "itens_magicos.json",
	"condicao": "condicoes.json",
	"regra": "regras.json",
}

_cache_srd: dict[str, list] = {}


def carregar_srd() -> dict[str, list]:
	global _cache_srd
	if _cache_srd:
		return _cache_srd
	for categoria, nome_arquivo in ARQUIVOS_CATEGORIAS.items():
		caminho = SRD_DIR / nome_arquivo
		if caminho.exists():
			_cache_srd[categoria] = json.loads(caminho.read_text(encoding="utf-8"))
		else:
			_cache_srd[categoria] = []
	return _cache_srd


def _traduzir_termo(busca: str) -> list[str]:
	chave = normalizar_chave(busca)
	termos = [chave]
	if chave in MAPA_PT_EN:
		termos.append(MAPA_PT_EN[chave])
	for pt, en in MAPA_PT_EN.items():
		if pt in chave and en not in termos:
			termos.append(en)
	return [t for t in termos if t]


def consultar_srd(categoria: str, busca: str, limite: int = 5) -> list[dict]:
	catalogo = carregar_srd()
	cat_norm = normalizar_chave(categoria)
	aliases_cat = {
		"magias": "magia",
		"monstros": "monstro",
		"equipamentos": "equipamento",
		"itens_magicos": "item_magico",
		"item magico": "item_magico",
		"condicoes": "condicao",
		"regras": "regra",
	}
	cat_real = aliases_cat.get(cat_norm, cat_norm)
	if cat_real not in catalogo:
		return []

	termos = _traduzir_termo(busca)
	if not termos:
		return []

	exatos = []
	parciais_nome = []
	parciais_desc = []

	for item in catalogo[cat_real]:
		nome_norm = normalizar_chave(item.get("nome", ""))
		desc_norm = normalizar_chave(item.get("descricao", ""))
		if any(t == nome_norm for t in termos):
			exatos.append(item)
		elif any(t in nome_norm for t in termos):
			parciais_nome.append(item)
		elif any(t in desc_norm for t in termos):
			parciais_desc.append(item)

	combinados = exatos + parciais_nome + parciais_desc
	return combinados[: max(1, min(10, int(limite)))]
