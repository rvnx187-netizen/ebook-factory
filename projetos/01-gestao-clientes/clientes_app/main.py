from __future__ import annotations

import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .database import connect, init_db, row_to_dict


EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class ClientInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    phone: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=1000)

    @field_validator("name", "email", "phone", "notes", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> str:
        if value is None:
            return ""
        return str(value).strip()

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.lower()
        if not EMAIL_PATTERN.fullmatch(normalized):
            raise ValueError("informe um e-mail válido")
        return normalized


class Client(ClientInput):
    id: int
    created_at: str
    updated_at: str


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Gestão de Clientes", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse("app/static/index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/clients", response_model=list[Client])
def list_clients(search: str = Query(default="", max_length=120)) -> list[dict[str, object]]:
    pattern = f"%{search.strip()}%"
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT id, name, email, phone, notes, created_at, updated_at
            FROM clients
            WHERE name LIKE ? OR email LIKE ? OR phone LIKE ?
            ORDER BY name COLLATE NOCASE
            """,
            (pattern, pattern, pattern),
        ).fetchall()
    return [row_to_dict(row) for row in rows]


@app.post("/api/clients", response_model=Client, status_code=201)
def create_client(payload: ClientInput) -> dict[str, object]:
    try:
        with connect() as connection:
            cursor = connection.execute(
                "INSERT INTO clients (name, email, phone, notes) VALUES (?, ?, ?, ?)",
                (payload.name, payload.email, payload.phone, payload.notes),
            )
            row = connection.execute(
                "SELECT id, name, email, phone, notes, created_at, updated_at FROM clients WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
    except sqlite3.IntegrityError as error:
        if "UNIQUE" in str(error).upper():
            raise HTTPException(status_code=409, detail="já existe um cliente com este e-mail") from error
        raise HTTPException(status_code=400, detail="não foi possível cadastrar o cliente") from error
    assert row is not None
    return row_to_dict(row)


@app.get("/api/clients/{client_id}", response_model=Client)
def get_client(client_id: int) -> dict[str, object]:
    with connect() as connection:
        row = connection.execute(
            "SELECT id, name, email, phone, notes, created_at, updated_at FROM clients WHERE id = ?",
            (client_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="cliente não encontrado")
    return row_to_dict(row)


@app.put("/api/clients/{client_id}", response_model=Client)
def update_client(client_id: int, payload: ClientInput) -> dict[str, object]:
    try:
        with connect() as connection:
            cursor = connection.execute(
                """
                UPDATE clients
                SET name = ?, email = ?, phone = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (payload.name, payload.email, payload.phone, payload.notes, client_id),
            )
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="cliente não encontrado")
            row = connection.execute(
                "SELECT id, name, email, phone, notes, created_at, updated_at FROM clients WHERE id = ?",
                (client_id,),
            ).fetchone()
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="já existe um cliente com este e-mail") from error
    assert row is not None
    return row_to_dict(row)


@app.delete("/api/clients/{client_id}", status_code=204)
def delete_client(client_id: int) -> None:
    with connect() as connection:
        cursor = connection.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="cliente não encontrado")
