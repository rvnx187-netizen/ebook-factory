from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "integrada.db"


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init_db() -> None:
    with connect() as c:
        c.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))


class ClientInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)


class ProductInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    sku: str = Field(min_length=1, max_length=40)
    quantity: int = Field(default=0, ge=0)


class TransactionInput(BaseModel):
    description: str = Field(min_length=2, max_length=160)
    amount_cents: int = Field(gt=0)
    kind: str


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Gestão integrada", version="1.0.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> str:
    return """<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Gestão integrada</title><style>body{font:16px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem;background:#f5f7fa}.cards{display:flex;gap:1rem;flex-wrap:wrap}.card{background:#fff;border-radius:12px;padding:1rem;min-width:180px;flex:1}.card b{font-size:2rem;color:#1769aa}button{padding:.6rem;background:#1769aa;color:white;border:0;border-radius:6px}input,select{padding:.6rem;margin:.2rem}</style><main><h1>Gestão integrada</h1><div id='cards' class='cards'></div><section class='card'><h2>Cadastro rápido</h2><input id='name' placeholder='Nome/descrição'><input id='email' placeholder='E-mail ou SKU'><select id='type'><option value='client'>Cliente</option><option value='product'>Produto</option><option value='income'>Receita</option><option value='expense'>Despesa</option></select><input id='amount' type='number' placeholder='Quantidade/centavos'><button onclick='save()'>Salvar</button><p id='m'></p></section></main><script>const q=s=>document.querySelector(s);async function load(){let d=await(await fetch('/api/dashboard')).json();q('#cards').innerHTML=`<article class='card'>Clientes<br><b>${d.clients}</b></article><article class='card'>Produtos<br><b>${d.products}</b></article><article class='card'>Estoque total<br><b>${d.stock_units}</b></article><article class='card'>Saldo (centavos)<br><b>${d.balance_cents}</b></article>`}async function save(){let type=q('#type').value,name=q('#name').value,email=q('#email').value,amount=Number(q('#amount').value||0);let url=type==='client'?'/api/clients':type==='product'?'/api/products':'/api/transactions';let body=type==='client'?{name,email}:type==='product'?{name,sku:email,quantity:amount}:{description:name,amount_cents:amount,kind:type};let r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});q('#m').textContent=r.ok?'Salvo.':(await r.json()).detail||'Erro';if(r.ok){q('#name').value='';q('#email').value='';q('#amount').value='';load()}}load();</script></html>"""


@app.get("/api/dashboard")
def dashboard() -> dict[str, int]:
    with connect() as c:
        clients = c.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
        products = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        stock_units = c.execute("SELECT COALESCE(SUM(quantity),0) FROM products").fetchone()[0]
        income = c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE kind='income'").fetchone()[0]
        expense = c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE kind='expense'").fetchone()[0]
    return {"clients": clients, "products": products, "stock_units": stock_units, "balance_cents": income - expense}


@app.post("/api/clients", status_code=201)
def create_client(payload: ClientInput) -> dict[str, object]:
    try:
        with connect() as c:
            cursor = c.execute("INSERT INTO clients (name,email) VALUES (?,?)", (payload.name.strip(), payload.email.lower().strip()))
            row = c.execute("SELECT * FROM clients WHERE id=?", (cursor.lastrowid,)).fetchone()
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="e-mail já cadastrado") from error
    assert row is not None
    return dict(row)


@app.post("/api/products", status_code=201)
def create_product(payload: ProductInput) -> dict[str, object]:
    try:
        with connect() as c:
            cursor = c.execute("INSERT INTO products (name,sku,quantity) VALUES (?,?,?)", (payload.name.strip(), payload.sku.strip().upper(), payload.quantity))
            row = c.execute("SELECT * FROM products WHERE id=?", (cursor.lastrowid,)).fetchone()
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="SKU já cadastrado") from error
    assert row is not None
    return dict(row)


@app.post("/api/transactions", status_code=201)
def create_transaction(payload: TransactionInput) -> dict[str, object]:
    if payload.kind not in {"income", "expense"}:
        raise HTTPException(status_code=422, detail="tipo inválido")
    with connect() as c:
        cursor = c.execute("INSERT INTO transactions (description,amount_cents,kind) VALUES (?,?,?)", (payload.description.strip(), payload.amount_cents, payload.kind))
        row = c.execute("SELECT * FROM transactions WHERE id=?", (cursor.lastrowid,)).fetchone()
    assert row is not None
    return dict(row)
