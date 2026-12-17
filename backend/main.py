import asyncio
from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
import re

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.audio import sintetizar_narracao
from backend.banco import fechar_db_pool, get_db_connection, inicializar_banco
from backend.checkpoints import (
	capturar_estado_completo,
	salvar_checkpoint_turno,
	voltar_para_mensagem,
)
from backend.combate import validar_movimento
from backend.decisor import planejar_rota_turno
from backend.ferramentas import executar_ferramenta, filtrar_ferramentas_por_modo
from backend.ia import criar_provedor_ia
from backend.memoria import (
	atualizar_resumo_se_necessario,
	montar_contexto_turno,
	montar_snapshot_estado,
)
from backend.regras import rolar_expressao
from backend.srd import carregar_srd, consultar_srd

try:
	from dotenv import load_dotenv

	load_dotenv()
except ImportError:
	pass

logger = logging.getLogger("mestre_dnd")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
STATIC_DIR = FRONTEND_DIR / "static"


class NovaCampanhaBody(BaseModel):
	titulo: str = ""
	premissa: str = ""
	notas_cenario: str = ""
	estilo_mestre: str = "Equilibrado"
	modo_criacao: str = "manual"


class GerarIdeiaCampanhaBody(BaseModel):
	estilo_mestre: str = "Equilibrado"
	tema: str = ""


class NarrarTextoBody(BaseModel):
	texto: str


class EditarPersonagemBody(BaseModel):
	nome: str
	especie: str
	antecedente: str
	classe: str
	subclasse: str = ""
	nivel: int = 1
	forca: int = 10
	destreza: int = 10
	constituicao: int = 10
	inteligencia: int = 10
	sabedoria: int = 10
	carisma: int = 10
	pv_atual: int = 10
	pv_maximo: int = 10
	pv_temporario: int = 0
	ca: int = 10
	deslocamento_m: float = 9.0
	inspiracao_heroica: bool = False
	nivel_exaustao: int = 0
	concentracao_magia: str = ""


class AcaoJogadorBody(BaseModel):
	texto: str


class VoltarTurnoBody(BaseModel):
	id_mensagem: int | None = None


class RolarLivreBody(BaseModel):
	expressao: str
	vantagem: str = "normal"
	motivo: str = "Rolagem livre"


class MoverGridBody(BaseModel):
	x: int
	y: int


@asynccontextmanager
async def lifespan(app: FastAPI):
	carregar_srd()
	tentativas = 10
	for i in range(tentativas):
		try:
			inicializar_banco()
			break
		except Exception:
			if i < tentativas - 1:
				await asyncio.sleep(3)
	yield
	fechar_db_pool()


app = FastAPI(title="Mestre D&D 2024", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def adicionar_cabecalhos_seguranca(request: Request, call_next):
	response = await call_next(request)
	response.headers["X-Content-Type-Options"] = "nosniff"
	response.headers["X-Frame-Options"] = "DENY"
	response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
	response.headers["Content-Security-Policy"] = (
		"default-src 'self'; "
		"style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
		"font-src 'self' https://fonts.gstatic.com; "
		"script-src 'self'; "
		"img-src 'self' data:; "
		"media-src 'self' blob:;"
	)
	caminho = request.url.path
	if caminho == "/" or caminho.startswith("/static/") or caminho.startswith("/mesa/"):
		response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
		response.headers["Pragma"] = "no-cache"
	return response


@app.get("/health")
def verificar_saude():
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute("SELECT 1 AS ok")
			cur.fetchone()
	return {"status": "ok"}


@app.get("/")
def pagina_lobby():
	return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/mesa/{id_campanha}")
def pagina_mesa(id_campanha: int):
	return FileResponse(str(FRONTEND_DIR / "mesa.html"))


@app.get("/api/campanhas")
def listar_campanhas():
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute(
				"""
				SELECT c.id_campanha, c.titulo, c.premissa, c.estilo_mestre, c.modo_atual,
					c.dia_atual, c.minutos_do_dia, c.atualizada_em,
					p.nome AS nome_personagem, p.classe, p.nivel
				FROM campanhas c
				LEFT JOIN personagens p ON p.id_campanha = c.id_campanha
				ORDER BY c.atualizada_em DESC
				"""
			)
			return {"campanhas": [dict(r) for r in cur.fetchall()]}


@app.post("/api/campanhas")
def criar_campanha(body: NovaCampanhaBody):
	modo_criacao = body.modo_criacao.strip().lower()
	if modo_criacao == "personagem_primeiro":
		titulo = "Nova Campanha (A definir)"
		premissa = ""
		notas_cenario = ""
		campanha_pendente = True
		mensagem_inicial = (
			"Bem-vindo à Sessão Zero (D&D 2024).\n\n"
			"Vamos criar o seu personagem primeiro, antes de definir o mundo e a história. "
			"Me diga que tipo de herói você quer interpretar (conceito, espécie, classe, antecedente ou estilo de combate), "
			"ou peça para eu sugerir uma ficha pronta. Assim que o personagem estiver pronto, eu gero uma campanha sob medida para ele!"
		)
	else:
		titulo = body.titulo.strip()
		if not titulo:
			raise HTTPException(status_code=400, detail="O título da campanha é obrigatório.")
		premissa = body.premissa.strip()
		notas_cenario = body.notas_cenario.strip()
		campanha_pendente = False
		mensagem_inicial = (
			f"Bem-vindo à Sessão Zero de **{titulo}** (D&D 2024).\n\n"
			"Antes de começarmos a aventura, vamos montar o seu personagem juntos. "
			"Me diga que tipo de herói você quer interpretar (conceito, espécie, classe, antecedente ou estilo de combate), "
			"ou peça para eu sugerir uma ficha pronta para começarmos rápido!"
		)

	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute(
				"""
				INSERT INTO campanhas (titulo, premissa, notas_cenario, estilo_mestre, modo_atual, campanha_pendente)
				VALUES (%s, %s, %s, %s, 'sessao_zero', %s)
				RETURNING id_campanha
				""",
				(titulo, premissa, notas_cenario, body.estilo_mestre.strip(), campanha_pendente),
			)
			id_campanha = cur.fetchone()["id_campanha"]

			cur.execute(
				"INSERT INTO personagens (id_campanha) VALUES (%s)",
				(id_campanha,),
			)

			cur.execute(
				"INSERT INTO mensagens (id_campanha, papel, conteudo) VALUES (%s, 'mestre', %s)",
				(id_campanha, mensagem_inicial),
			)
		conn.commit()

	return {"id_campanha": id_campanha}


def _extrair_json_resposta(texto: str) -> dict:
	limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip(), flags=re.IGNORECASE | re.MULTILINE)
	inicio = limpo.find("{")
	fim = limpo.rfind("}")
	if inicio != -1 and fim != -1 and fim > inicio:
		limpo = limpo[inicio : fim + 1]
	return json.loads(limpo)


@app.post("/api/campanhas/gerar-ideia")
def gerar_ideia_campanha(body: GerarIdeiaCampanhaBody):
	tema_txt = f" Tema desejado pelo jogador: {body.tema.strip()}." if body.tema.strip() else ""
	prompt = (
		"Crie uma ideia original de campanha solo de Dungeons & Dragons 2024 (SRD 5.2) em Português Brasileiro.\n"
		f"Estilo do Mestre: {body.estilo_mestre.strip()}.{tema_txt}\n"
		"Responda APENAS com um JSON válido contendo exatamente as chaves:\n"
		'- "titulo": título curto e marcante (máximo 8 palavras)\n'
		'- "premissa": 2 a 3 frases apresentando o conflito inicial e o gancho para um aventureiro solo\n'
		'- "notas_cenario": 1 parágrafo curto com região inicial, 1 ou 2 facções/NPCs e atmosfera do cenário'
	)
	provedor = criar_provedor_ia()
	try:
		bruto = provedor.gerar_texto_simples(prompt)
		dados = _extrair_json_resposta(bruto)
	except Exception as erro:
		raise HTTPException(status_code=502, detail=f"Não foi possível gerar a ideia da campanha: {erro}")

	titulo = str(dados.get("titulo") or "").strip()
	premissa = str(dados.get("premissa") or "").strip()
	notas_cenario = str(dados.get("notas_cenario") or "").strip()
	if not titulo or not premissa:
		raise HTTPException(status_code=502, detail="A IA retornou dados incompletos para a campanha.")
	return {
		"titulo": titulo,
		"premissa": premissa,
		"notas_cenario": notas_cenario,
	}


@app.post("/api/audio/transcrever")
async def transcrever_audio_jogador(arquivo: UploadFile = File(...)):
	audio_bytes = await arquivo.read()
	if not audio_bytes:
		raise HTTPException(status_code=400, detail="O arquivo de áudio está vazio.")
	if len(audio_bytes) > 15 * 1024 * 1024:
		raise HTTPException(status_code=413, detail="O áudio ultrapassa o limite de 15 MB.")

	provedor = criar_provedor_ia()
	try:
		texto = await asyncio.to_thread(
			provedor.transcrever_audio,
			audio_bytes,
			arquivo.content_type or "audio/webm",
		)
	except Exception as erro:
		raise HTTPException(status_code=502, detail=f"Erro ao transcrever áudio: {erro}")

	return {"texto": texto}


@app.post("/api/audio/narrar")
async def narrar_texto_mestre(body: NarrarTextoBody):
	texto = body.texto.strip()
	if not texto:
		raise HTTPException(status_code=400, detail="O texto para narração está vazio.")
	if len(texto) > 8000:
		raise HTTPException(status_code=400, detail="Texto muito longo para narração (máximo 8000 caracteres).")

	try:
		audio_bytes, media_type = await sintetizar_narracao(texto)
	except ValueError as erro:
		raise HTTPException(status_code=400, detail=str(erro))
	except Exception as erro:
		raise HTTPException(status_code=502, detail=f"Erro ao gerar áudio da narração: {erro}")

	return Response(content=audio_bytes, media_type=media_type)


@app.get("/api/campanhas/{id_campanha}")
def obter_campanha(id_campanha: int):
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute("SELECT 1 FROM campanhas WHERE id_campanha = %s", (id_campanha,))
			if not cur.fetchone():
				raise HTTPException(status_code=404, detail="Campanha não encontrada.")
			cur.execute(
				"""
				SELECT id_mensagem, papel, conteudo, rolagens, criada_em
				FROM mensagens
				WHERE id_campanha = %s
				ORDER BY id_mensagem ASC
				""",
				(id_campanha,),
			)
			mensagens = [dict(r) for r in cur.fetchall()]
		estado = montar_snapshot_estado(conn, id_campanha)
	return {**estado, "mensagens": mensagens}


@app.delete("/api/campanhas/{id_campanha}")
def excluir_campanha(id_campanha: int):
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute("DELETE FROM campanhas WHERE id_campanha = %s RETURNING id_campanha", (id_campanha,))
			removida = cur.fetchone()
		conn.commit()
	if not removida:
		raise HTTPException(status_code=404, detail="Campanha não encontrada.")
	return {"removida": True}


@app.put("/api/campanhas/{id_campanha}/personagem")
def editar_personagem_manual(id_campanha: int, body: EditarPersonagemBody):
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute(
				"""
				UPDATE personagens
				SET nome = %s, especie = %s, antecedente = %s, classe = %s, subclasse = %s,
					nivel = %s, forca = %s, destreza = %s, constituicao = %s,
					inteligencia = %s, sabedoria = %s, carisma = %s,
					pv_atual = %s, pv_maximo = %s, pv_temporario = %s, ca = %s,
					deslocamento_m = %s, inspiracao_heroica = %s, nivel_exaustao = %s,
					concentracao_magia = %s
				WHERE id_campanha = %s
				RETURNING id_personagem
				""",
				(
					body.nome.strip(),
					body.especie.strip(),
					body.antecedente.strip(),
					body.classe.strip(),
					body.subclasse.strip(),
					max(1, min(20, body.nivel)),
					body.forca,
					body.destreza,
					body.constituicao,
					body.inteligencia,
					body.sabedoria,
					body.carisma,
					max(0, body.pv_atual),
					max(1, body.pv_maximo),
					max(0, body.pv_temporario),
					max(1, body.ca),
					max(1.5, body.deslocamento_m),
					body.inspiracao_heroica,
					max(0, min(6, body.nivel_exaustao)),
					body.concentracao_magia.strip(),
					id_campanha,
				),
			)
			atualizado = cur.fetchone()
		conn.commit()
	if not atualizado:
		raise HTTPException(status_code=404, detail="Personagem não encontrado.")
	with get_db_connection() as conn:
		return montar_snapshot_estado(conn, id_campanha)


@app.post("/api/campanhas/{id_campanha}/rolar")
def rolar_dado_livre(id_campanha: int, body: RolarLivreBody):
	try:
		res = rolar_expressao(body.expressao, vantagem=body.vantagem)
	except ValueError as erro:
		raise HTTPException(status_code=400, detail=str(erro))

	dados_txt = ", ".join(str(d["rolagens"]) if d["rolagens"] else d["termo"] for d in res["detalhes"])
	badge = {
		"titulo": body.motivo,
		"detalhes": f"{res['expressao']} ({dados_txt}) = {res['total']}",
		"sucesso": None,
		"critico": False,
	}
	texto_msg = f"Rolagem manual ({body.motivo}): {badge['detalhes']}"

	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute(
				"INSERT INTO mensagens (id_campanha, papel, conteudo, rolagens) VALUES (%s, 'sistema', %s, %s::jsonb)",
				(id_campanha, texto_msg, json.dumps([badge], ensure_ascii=False)),
			)
		conn.commit()
	return {"resultado": res, "badge": badge}


@app.post("/api/campanhas/{id_campanha}/combate/mover")
def mover_jogador_grid(id_campanha: int, body: MoverGridBody):
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute(
				"SELECT * FROM combates WHERE id_campanha = %s AND ativo = TRUE ORDER BY id_combate DESC LIMIT 1",
				(id_campanha,),
			)
			combate = cur.fetchone()
			if not combate or combate["modo"] != "combate_grid":
				raise HTTPException(status_code=400, detail="Nenhum grid de combate ativo.")

			cur.execute(
				"SELECT * FROM combatentes WHERE id_combate = %s ORDER BY iniciativa DESC, id_combatente ASC",
				(combate["id_combate"],),
			)
			combatentes = [dict(r) for r in cur.fetchall()]
			jogador = next((c for c in combatentes if c["tipo"] == "jogador"), None)
			if not jogador:
				raise HTTPException(status_code=404, detail="Token do jogador não encontrado no combate.")

			ocupados = [(c["pos_x"], c["pos_y"]) for c in combatentes if c["vivo"] and c["id_combatente"] != jogador["id_combatente"]]
			validacao = validar_movimento(
				jogador,
				body.x,
				body.y,
				combate["largura_grid"],
				combate["altura_grid"],
				combate["obstaculos"],
				ocupados,
			)
			if not validacao["valido"]:
				raise HTTPException(status_code=400, detail=validacao["motivo"])

			novo_usado = float(jogador["deslocamento_usado_m"]) + validacao["custo_m"]
			cur.execute(
				"UPDATE combatentes SET pos_x = %s, pos_y = %s, deslocamento_usado_m = %s WHERE id_combatente = %s",
				(body.x, body.y, novo_usado, jogador["id_combatente"]),
			)
			cur.execute(
				"INSERT INTO mensagens (id_campanha, papel, conteudo) VALUES (%s, 'sistema', %s)",
				(
					id_campanha,
					f"{jogador['nome']} moveu-se no grid para ({body.x}, {body.y}) gastando {validacao['custo_m']:.1f}m.",
				),
			)
		conn.commit()
		estado = montar_snapshot_estado(conn, id_campanha)
	return {"validacao": validacao, "estado": estado}


@app.get("/api/srd")
def buscar_srd(categoria: str = "magia", busca: str = ""):
	if not busca.strip():
		return {"resultados": []}
	return {"resultados": consultar_srd(categoria, busca, limite=8)}


def _formatar_sse(evento: str, dados: dict) -> str:
	dados_serializaveis = jsonable_encoder(dados)
	return f"event: {evento}\ndata: {json.dumps(dados_serializaveis, ensure_ascii=False)}\n\n"


@app.post("/api/campanhas/{id_campanha}/voltar")
def voltar_turno_campanha(id_campanha: int, body: VoltarTurnoBody = VoltarTurnoBody()):
	with get_db_connection() as conn:
		try:
			resultado = voltar_para_mensagem(conn, id_campanha, body.id_mensagem)
		except LookupError as erro:
			raise HTTPException(status_code=404, detail=str(erro))

		with conn.cursor() as cur:
			cur.execute(
				"""
				SELECT id_mensagem, papel, conteudo, rolagens, criada_em
				FROM mensagens
				WHERE id_campanha = %s
				ORDER BY id_mensagem ASC
				""",
				(id_campanha,),
			)
			mensagens = [dict(r) for r in cur.fetchall()]
		estado = montar_snapshot_estado(conn, id_campanha)
	return {**resultado, "estado": {**estado, "mensagens": mensagens}}


@app.post("/api/campanhas/{id_campanha}/acao")
def enviar_acao_jogador(id_campanha: int, body: AcaoJogadorBody):
	texto_jogador = body.texto.strip()
	if not texto_jogador:
		raise HTTPException(status_code=400, detail="A ação não pode ser vazia.")

	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute("SELECT modo_atual FROM campanhas WHERE id_campanha = %s", (id_campanha,))
			campanha_row = cur.fetchone()
			if not campanha_row:
				raise HTTPException(status_code=404, detail="Campanha não encontrada.")
			modo_atual = campanha_row["modo_atual"]
			estado_antes = capturar_estado_completo(cur, id_campanha)
			cur.execute(
				"""
				INSERT INTO mensagens (id_campanha, papel, conteudo)
				VALUES (%s, 'jogador', %s)
				RETURNING id_mensagem
				""",
				(id_campanha, texto_jogador),
			)
			id_mensagem_jogador = int(cur.fetchone()["id_mensagem"])
			salvar_checkpoint_turno(cur, id_campanha, id_mensagem_jogador, estado_antes)
		conn.commit()

	def gerar_stream():
		provedor = criar_provedor_ia()
		texto_acumulado = []
		rolagens_turno = []
		estado_mudou = False

		try:
			yield _formatar_sse("inicio", {"id_mensagem_jogador": id_mensagem_jogador})
			yield _formatar_sse("status", {"mensagem": "O Mestre está pensando..."})

			with get_db_connection() as conn:
				system_instruction, prompt_usuario = montar_contexto_turno(conn, id_campanha)

				def executar_no_turno(nome_tool: str, args_tool: dict):
					return executar_ferramenta(conn, id_campanha, nome_tool, args_tool)

				plano = planejar_rota_turno(provedor, prompt_usuario, texto_jogador, modo_atual)
				if plano["rota"] == "narracao_pura":
					ferramentas_turno = []
				elif plano["rota"] == "teste_simples":
					yield _formatar_sse("ferramenta", {"nome": "realizar_teste"})
					resultado_teste, eventos_teste = executar_no_turno(
						"realizar_teste",
						{
							"alvo": "jogador",
							"tipo": plano["tipo"],
							"chave": plano["chave"],
							"cd": plano["cd"],
							"vantagem": plano["vantagem"],
							"motivo": texto_jogador[:80],
						},
					)
					for ev_teste in eventos_teste:
						if ev_teste["tipo"] == "rolagem":
							rolagens_turno.append(ev_teste["dados"])
							yield _formatar_sse("rolagem", ev_teste["dados"])
						elif ev_teste["tipo"] == "estado":
							estado_mudou = True
					prompt_usuario = (
						f"{prompt_usuario}\n\n=== RESULTADO DA ROLAGEM JÁ EXECUTADA PELO SISTEMA ===\n"
						f"{json.dumps(resultado_teste, ensure_ascii=False)}\n"
						"Narre a cena e as consequências com base nesse resultado sem citar números de dados ou CD."
					)
					ferramentas_turno = []
				else:
					ferramentas_turno = filtrar_ferramentas_por_modo(modo_atual)

				for evento in provedor.executar_turno_stream(
					system_instruction=system_instruction,
					prompt_usuario=prompt_usuario,
					ferramentas=ferramentas_turno,
					executor_ferramenta=executar_no_turno,
				):
					tipo = evento["tipo"]
					if tipo == "texto":
						texto_acumulado.append(evento["conteudo"])
						yield _formatar_sse("texto", {"conteudo": evento["conteudo"]})
					elif tipo == "ferramenta":
						yield _formatar_sse("ferramenta", {"nome": evento["nome"]})
					elif tipo == "rolagem":
						rolagens_turno.append(evento["dados"])
						yield _formatar_sse("rolagem", evento["dados"])
					elif tipo == "estado":
						estado_mudou = True

				resposta_final = "".join(texto_acumulado).strip()
				if not resposta_final:
					logger.error(
						"Turno da campanha %s encerrado sem texto (id_mensagem_jogador=%s)",
						id_campanha,
						id_mensagem_jogador,
					)
					if estado_mudou:
						estado_novo = montar_snapshot_estado(conn, id_campanha)
						yield _formatar_sse("estado", estado_novo)
					yield _formatar_sse(
						"erro",
						{
							"mensagem": "O Mestre não retornou nenhuma resposta neste turno. Use 'Voltar turno' para desfazer se necessário."
						},
					)
					yield _formatar_sse("fim", {"ok": False})
					return

				with conn.cursor() as cur:
					cur.execute(
						"""
						INSERT INTO mensagens (id_campanha, papel, conteudo, rolagens)
						VALUES (%s, 'mestre', %s, %s::jsonb)
						""",
						(id_campanha, resposta_final, json.dumps(rolagens_turno, ensure_ascii=False)),
					)
					cur.execute(
						"UPDATE campanhas SET atualizada_em = CURRENT_TIMESTAMP WHERE id_campanha = %s",
						(id_campanha,),
					)
				conn.commit()

				if estado_mudou:
					estado_novo = montar_snapshot_estado(conn, id_campanha)
					yield _formatar_sse("estado", estado_novo)

				atualizar_resumo_se_necessario(conn, id_campanha, provedor)

			yield _formatar_sse("fim", {"ok": True})
		except Exception as erro:
			logger.exception(
				"Erro ao processar turno da campanha %s (id_mensagem_jogador=%s)",
				id_campanha,
				id_mensagem_jogador,
			)
			yield _formatar_sse("erro", {"mensagem": f"Erro ao gerar resposta do Mestre: {erro}"})
			yield _formatar_sse("fim", {"ok": False})

	return StreamingResponse(
		gerar_stream(),
		media_type="text/event-stream",
		headers={
			"Cache-Control": "no-cache, no-transform",
			"Connection": "keep-alive",
			"X-Accel-Buffering": "no",
		},
	)
