from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "financeiro.db"


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db() -> None:
    with connect() as c:
        c.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))


class TransactionInput(BaseModel):
    description: str = Field(min_length=2, max_length=160)
    amount_cents: int = Field(gt=0)
    kind: str
    occurred_on: str = Field(min_length=10, max_length=10)

    @field_validator("kind")
    @classmethod
    def valid_kind(cls, value: str) -> str:
        if value not in {"income", "expense"}:
            raise ValueError("tipo deve ser income ou expense")
        return value


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Controle financeiro", version="1.0.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> str:
    return """<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Financeiro</title><style>body{font:16px system-ui;max-width:800px;margin:2rem auto;padding:0 1rem;background:#f5f7fa}.box{background:white;padding:1rem;margin:1rem 0;border-radius:12px}form{display:grid;gap:.6rem}input,select,button{padding:.65rem;font:inherit}button{background:#1769aa;color:white;border:0;border-radius:6px}.income{color:green}.expense{color:#a33}.item{border-top:1px solid #ddd;padding:.8rem 0}</style><main><h1>Controle financeiro</h1><section class='box'><form id='f'><input id='description' placeholder='Descrição' required><input id='amount_cents' type='number' min='1' placeholder='Valor em centavos' required><select id='kind'><option value='income'>Receita</option><option value='expense'>Despesa</option></select><input id='occurred_on' type='date' required><button>Registrar</button></form><p id='m'></p></section><section class='box'><h2 id='balance'>Saldo: R$ 0,00</h2><div id='list'></div></section></main><script>const q=s=>document.querySelector(s),f=q('#f'),list=q('#list'),m=q('#m');const money=v=>(v/100).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});async function load(){let d=await(await fetch('/api/transactions')).json();let b=d.reduce((s,x)=>s+(x.kind==='income'?x.amount_cents:-x.amount_cents),0);q('#balance').textContent='Saldo: '+money(b);list.innerHTML=d.map(x=>`<div class='item ${x.kind}'><b>${x.description}</b> — ${money(x.amount_cents)} (${x.kind==='income'?'receita':'despesa'})<br>${x.occurred_on}</div>`).join('')||'<p>Nenhum lançamento.</p>'}f.onsubmit=async e=>{e.preventDefault();let p=Object.fromEntries(new FormData(f));p.amount_cents=Number(p.amount_cents);let r=await fetch('/api/transactions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});m.textContent=r.ok?'Lançamento salvo.':(await r.json()).detail||'Erro';if(r.ok){f.reset();load()}};load();</script></html>"""


@app.get("/api/transactions")
def list_transactions() -> list[dict[str, object]]:
    with connect() as c:
        rows = c.execute("SELECT * FROM transactions ORDER BY occurred_on DESC, id DESC").fetchall()
    return [dict(row) for row in rows]


@app.get("/api/summary")
def summary() -> dict[str, int]:
    with connect() as c:
        income = c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE kind='income'").fetchone()[0]
        expense = c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE kind='expense'").fetchone()[0]
    return {"income_cents": income, "expense_cents": expense, "balance_cents": income - expense}


@app.post("/api/transactions", status_code=201)
def create_transaction(payload: TransactionInput) -> dict[str, object]:
    with connect() as c:
        cursor = c.execute("INSERT INTO transactions (description, amount_cents, kind, occurred_on) VALUES (?, ?, ?, ?)", (payload.description.strip(), payload.amount_cents, payload.kind, payload.occurred_on))
        row = c.execute("SELECT * FROM transactions WHERE id=?", (cursor.lastrowid,)).fetchone()
    assert row is not None
    return dict(row)


@app.delete("/api/transactions/{transaction_id}", status_code=204)
def delete_transaction(transaction_id: int) -> None:
    with connect() as c:
        cursor = c.execute("DELETE FROM transactions WHERE id=?", (transaction_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="lançamento não encontrado")
