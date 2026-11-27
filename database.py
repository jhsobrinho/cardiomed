"""Camada de acesso ao banco local (SQLite) das pendências da Cardiomed."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "pendencias.db"
MEDIA_DIR = BASE_DIR / "midias"
VIDEOS_DIR = MEDIA_DIR  # retrocompatibilidade

# Data de atualização do documento Pendências.docx
DOC_DATE = date(2026, 11, 27)

SITUACOES = [
    "Aberto",
    "Em andamento",
    "Aguardando fornecedor",
    "Em validação",
    "Resolvido",
    "Cancelado",
]

SEED = [
    (
        "Telefonia",
        "Caixa postal",
        "Ligações realizadas pela clínica são encerradas sem sinalização de caixa "
        "postal. Ao realizar o teste pelo telefone particular, a chamada é "
        "direcionada para a caixa postal.",
    ),
    (
        "Telefonia",
        "Demora no sinal de chamada",
        "Pacientes relatam demora excessiva para ouvir o sinal de chamada ao ligar "
        "para a clínica.",
    ),
    (
        "Telefonia",
        "Número inexistente",
        "Pacientes relatam receber a informação de que o número da clínica é "
        "inexistente ao tentarem contato telefônico.",
    ),
    (
        "Telefonia",
        "Mensagem de chamada em espera",
        "Funcionalidade ainda não está operando corretamente. O paciente ouve "
        "apenas uma música, sem a reprodução da nossa mensagem personalizada de "
        "espera.",
    ),
    (
        "Telefonia",
        "Mensagem de fora do expediente",
        "Inserir gravação informando o horário de funcionamento da clínica quando "
        "o paciente ligar fora do expediente, inclusive nos dias sem atendimento.",
    ),
    (
        "WhatsApp",
        "Envio de comprovantes de agendamento",
        "Falha intermitente no envio dos comprovantes, tanto nos agendamentos "
        "realizados por telefone quanto pelo WhatsApp, inclusive com a janela de "
        "conversa aberta.",
    ),
    (
        "WhatsApp",
        "Encaminhamento indevido para a fila",
        "Quando ocorre falha no envio da mensagem padronizada de comprovante de "
        "agendamento, em alguns casos, o atendimento retorna indevidamente para "
        "a fila, gerando um registro de atendimento ativo sem demanda real do "
        "paciente.",
    ),
    (
        "WhatsApp",
        "Inclusão de novos contatos",
        "Em algumas situações, não conseguimos adicionar o contato do paciente "
        "para iniciar uma conversa pelo WhatsApp. Necessário identificar e "
        "corrigir a falha.",
    ),
    (
        "WhatsApp",
        "Excesso de etapas para iniciar atendimento ativo",
        "O processo para iniciar contato com o paciente exige muitas etapas, "
        "tornando o atendimento demorado e comprometendo a produtividade da "
        "equipe. Necessário simplificar e otimizar esse fluxo.",
    ),
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    MEDIA_DIR.mkdir(exist_ok=True)
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pendencias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                categoria TEXT NOT NULL,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                responsavel TEXT NOT NULL DEFAULT '',
                data_abertura TEXT,
                data_abertura_documento INTEGER NOT NULL DEFAULT 0,
                protocolo TEXT NOT NULL DEFAULT '',
                prazo TEXT,
                situacao TEXT NOT NULL DEFAULT 'Aberto',
                data_resolucao TEXT,
                confirmado INTEGER NOT NULL DEFAULT 0,
                observacoes TEXT NOT NULL DEFAULT '',
                video_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS historico (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pendencia_id INTEGER NOT NULL REFERENCES pendencias(id) ON DELETE CASCADE,
                data TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                situacao TEXT NOT NULL,
                observacao TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS notas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pendencia_id INTEGER NOT NULL REFERENCES pendencias(id) ON DELETE CASCADE,
                data TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                autor TEXT NOT NULL DEFAULT '',
                ip TEXT NOT NULL DEFAULT '',
                texto TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS midias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pendencia_id INTEGER NOT NULL REFERENCES pendencias(id) ON DELETE CASCADE,
                data TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                tipo TEXT NOT NULL,
                path TEXT NOT NULL
            );
            """
        )

        # Migra a pasta videos/ -> midias/ (se existir)
        antiga = BASE_DIR / "videos"
        if antiga.exists() and antiga != MEDIA_DIR:
            for f in antiga.iterdir():
                if f.is_file():
                    f.rename(MEDIA_DIR / f.name)

        # Migra a coluna video_path para a tabela midias
        if conn.execute("SELECT COUNT(*) FROM midias").fetchone()[0] == 0:
            com_video = conn.execute(
                "SELECT id, video_path, updated_at FROM pendencias "
                "WHERE video_path != ''"
            ).fetchall()
            for row in com_video:
                conn.execute(
                    "INSERT INTO midias (pendencia_id, data, tipo, path) "
                    "VALUES (?, ?, 'video', ?)",
                    (row["id"], row["updated_at"], row["video_path"]),
                )
                conn.execute(
                    "UPDATE pendencias SET video_path = '' WHERE id = ?",
                    (row["id"],),
                )

        # Migra observações antigas (campo único) para o log de notas
        if conn.execute("SELECT COUNT(*) FROM notas").fetchone()[0] == 0:
            antigas = conn.execute(
                "SELECT id, observacoes, updated_at FROM pendencias "
                "WHERE observacoes != ''"
            ).fetchall()
            for row in antigas:
                conn.execute(
                    "INSERT INTO notas (pendencia_id, data, autor, ip, texto) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (row["id"], row["updated_at"], "(registro anterior)", "",
                     row["observacoes"]),
                )
                conn.execute(
                    "UPDATE pendencias SET observacoes = '' WHERE id = ?",
                    (row["id"],),
                )
        if conn.execute("SELECT COUNT(*) FROM pendencias").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO pendencias
                    (categoria, titulo, descricao, data_abertura,
                     data_abertura_documento, situacao)
                VALUES (?, ?, ?, ?, 1, 'Aberto')
                """,
                [(cat, tit, desc, DOC_DATE.isoformat()) for cat, tit, desc in SEED],
            )


def list_pendencias() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM pendencias ORDER BY categoria, id"
        ).fetchall()
    return [dict(r) for r in rows]


def get_pendencia(pid: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM pendencias WHERE id = ?", (pid,)).fetchone()
    return dict(row) if row else None


def update_pendencia(pid: int, fields: dict) -> None:
    fields = dict(fields)
    fields["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cols = ", ".join(f"{k} = ?" for k in fields)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE pendencias SET {cols} WHERE id = ?",
            (*fields.values(), pid),
        )


def add_historico(pid: int, situacao: str, observacao: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO historico (pendencia_id, situacao, observacao) VALUES (?, ?, ?)",
            (pid, situacao, observacao),
        )


def list_historico(pid: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM historico WHERE pendencia_id = ? ORDER BY id DESC",
            (pid,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_nota(pid: int, autor: str, texto: str, ip: str = "") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO notas (pendencia_id, autor, ip, texto) VALUES (?, ?, ?, ?)",
            (pid, autor, ip, texto),
        )


def list_notas(pid: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM notas WHERE pendencia_id = ? ORDER BY id DESC",
            (pid,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_midia(pid: int, tipo: str, path: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO midias (pendencia_id, tipo, path) VALUES (?, ?, ?)",
            (pid, tipo, path),
        )


def list_midias(pid: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM midias WHERE pendencia_id = ? ORDER BY id",
            (pid,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_midia(mid: int) -> str | None:
    with get_conn() as conn:
        row = conn.execute("SELECT path FROM midias WHERE id = ?", (mid,)).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM midias WHERE id = ?", (mid,))
        return row["path"]
