from contextlib import contextmanager
import os
from pathlib import Path

from fastapi import HTTPException, status
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"

db_pool = None


def criar_db_pool():
	return ThreadedConnectionPool(
		1,
		20,
		host=os.getenv("DB_HOST", "localhost"),
		port=os.getenv("DB_PORT", "5432"),
		user=os.getenv("DB_USER", "mestre_dnd"),
		password=os.getenv("DB_PASS", "mestre_dnd"),
		dbname=os.getenv("DB_NAME", "mestre_dnd"),
		cursor_factory=RealDictCursor,
	)


@contextmanager
def get_db_connection():
	global db_pool
	if db_pool is None:
		try:
			db_pool = criar_db_pool()
		except Exception as erro:
			raise HTTPException(
				status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
				detail=f"Banco de dados não disponível: {erro}",
			)
	conn = None
	try:
		conn = db_pool.getconn()
	except Exception as erro:
		raise HTTPException(
			status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
			detail=f"Não foi possível obter conexão: {erro}",
		)
	try:
		yield conn
	except Exception:
		if conn:
			conn.rollback()
		raise
	finally:
		if conn:
			db_pool.putconn(conn)


def inicializar_banco():
	sql_schema = SCHEMA_PATH.read_text(encoding="utf-8")
	with get_db_connection() as conn:
		with conn.cursor() as cur:
			cur.execute(sql_schema)
		conn.commit()


def fechar_db_pool():
	global db_pool
	if db_pool is not None:
		db_pool.closeall()
		db_pool = None


def escapar_like(texto: str) -> str:
	return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
