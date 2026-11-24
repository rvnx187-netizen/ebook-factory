from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "agenda.db"


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db() -> None:
    with connect() as c:
        c.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))


class AppointmentInput(BaseModel):
    customer: str = Field(min_length=2, max_length=120)
    service: str = Field(min_length=2, max_length=120)
    starts_at: str
    status: str = "scheduled"
    notes: str = Field(default="", max_length=500)

    @field_validator("starts_at")
    @classmethod
    def valid_date(cls, value: str) -> str:
        try:
            datetime.fromisoformat(value)
        except ValueError as error:
            raise ValueError("use data e hora ISO, por exemplo 2026-12-01T09:00") from error
        return value

    @field_validator("status")
    @classmethod
    def valid_status(cls, value: str) -> str:
        if value not in {"scheduled", "done", "cancelled"}:
            raise ValueError("status inválido")
        return value


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Agendamentos", version="1.0.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> str:
    return """<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Agendamentos</title><style>body{font:16px system-ui;max-width:800px;margin:2rem auto;padding:0 1rem;background:#f5f7fa}.box{background:white;padding:1rem;margin:1rem 0;border-radius:12px}form{display:grid;gap:.6rem}input,select,button{padding:.65rem;font:inherit}button{background:#1769aa;color:white;border:0;border-radius:6px}.item{border-top:1px solid #ddd;padding:1rem 0}</style><main><h1>Agendamentos</h1><section class='box'><form id='f'><input id='customer' placeholder='Cliente' required><input id='service' placeholder='Serviço' required><input id='starts_at' type='datetime-local' required><textarea id='notes' placeholder='Observações'></textarea><button>Agendar</button></form><p id='m'></p></section><section class='box'><div id='list'></div></section></main><script>const q=s=>document.querySelector(s),f=q('#f'),list=q('#list'),m=q('#m');async function load(){let a=await (await fetch('/api/appointments')).json();list.innerHTML=a.length?a.map(x=>`<article class='item'><b>${x.starts_at}</b> — ${x.customer}<br>${x.service} <small>(${x.status})</small><br><button onclick='cancel(${x.id})'>Cancelar</button></article>`).join(''):'<p>Agenda vazia.</p>'}f.onsubmit=async e=>{e.preventDefault();let p=Object.fromEntries(new FormData(f));let r=await fetch('/api/appointments',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});m.textContent=r.ok?'Agendado.':(await r.json()).detail||'Erro';if(r.ok){f.reset();load()}};window.cancel=async id=>{await fetch('/api/appointments/'+id,{method:'DELETE'});load()};load();</script></html>"""


@app.get("/api/appointments")
def list_appointments(status: str | None = Query(default=None)) -> list[dict[str, object]]:
    with connect() as c:
        rows = c.execute("SELECT * FROM appointments WHERE (? IS NULL OR status = ?) ORDER BY starts_at", (status, status)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/appointments", status_code=201)
def create_appointment(payload: AppointmentInput) -> dict[str, object]:
    try:
        with connect() as c:
            cursor = c.execute("INSERT INTO appointments (customer, service, starts_at, status, notes) VALUES (?, ?, ?, ?, ?)", (payload.customer.strip(), payload.service.strip(), payload.starts_at, payload.status, payload.notes.strip()))
            row = c.execute("SELECT * FROM appointments WHERE id=?", (cursor.lastrowid,)).fetchone()
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="já existe um agendamento nesse horário") from error
    assert row is not None
    return dict(row)


@app.delete("/api/appointments/{appointment_id}", status_code=204)
def cancel_appointment(appointment_id: int) -> None:
    with connect() as c:
        cursor = c.execute("UPDATE appointments SET status='cancelled' WHERE id=?", (appointment_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="agendamento não encontrado")
