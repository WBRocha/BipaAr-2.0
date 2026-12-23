import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    login TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    perfil TEXT NOT NULL CHECK (perfil IN ('admin', 'operador')),
    ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS equipamentos (
    id INTEGER PRIMARY KEY,
    numero_serie TEXT NOT NULL UNIQUE,
    patrimonio TEXT DEFAULT '',
    modelo TEXT NOT NULL DEFAULT '',
    marca TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'EM_ESTOQUE'
        CHECK (status IN ('EM_ESTOQUE', 'NA_FILA', 'SAIU')),
    data_entrada TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    observacoes TEXT DEFAULT '',
    criado_por INTEGER REFERENCES usuarios(id),
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS fila_ar (
    id INTEGER PRIMARY KEY,
    equipamento_id INTEGER NOT NULL UNIQUE REFERENCES equipamentos(id) ON DELETE RESTRICT,
    adicionado_por INTEGER REFERENCES usuarios(id),
    adicionado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS movimentacoes (
    id INTEGER PRIMARY KEY,
    equipamento_id INTEGER NOT NULL REFERENCES equipamentos(id) ON DELETE RESTRICT,
    tipo TEXT NOT NULL CHECK (tipo IN ('ENTRADA', 'SAIDA', 'FILA')),
    data_entrada_ref TEXT,
    referencia_ar TEXT DEFAULT '',
    observacao TEXT DEFAULT '',
    usuario_id INTEGER REFERENCES usuarios(id),
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_equipamentos_serie ON equipamentos(numero_serie);
CREATE INDEX IF NOT EXISTS idx_movimentacoes_equip ON movimentacoes(equipamento_id);
"""


def conectar(db_path: Path) -> sqlite3.Connection:
    conexao = sqlite3.connect(db_path, timeout=15)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    conexao.execute("PRAGMA journal_mode = WAL")
    return conexao


@contextmanager
def transacao(db_path: Path):
    conexao = conectar(db_path)
    try:
        yield conexao
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


def iniciar_banco(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with transacao(db_path) as conexao:
        conexao.executescript(SCHEMA)


def gerar_hash(senha: str) -> str:
    salt = secrets.token_hex(16)
    derivado = hashlib.pbkdf2_hmac("sha256", senha.encode(
        "utf-8"), bytes.fromhex(salt), 200_000)
    return salt + "$" + derivado.hex()


def conferir_senha(senha: str, armazenada: str) -> bool:
    salt, digest = armazenada.split("$", 1)
    derivado = hashlib.pbkdf2_hmac("sha256", senha.encode(
        "utf-8"), bytes.fromhex(salt), 200_000)
    return secrets.compare_digest(derivado.hex(), digest)


def garantir_admin(db_path: Path) -> str | None:
    """Cria o administrador na primeira execução e devolve a senha só nesse momento."""
    with transacao(db_path) as conexao:
        if conexao.execute("SELECT id FROM usuarios LIMIT 1").fetchone():
            return None
        senha = secrets.token_urlsafe(9)
        conexao.execute(
            "INSERT INTO usuarios (nome, login, senha_hash, perfil) VALUES (?, ?, ?, 'admin')",
            ("Administrador", "admin", gerar_hash(senha)),
        )
        return senha
