from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "estoque.db"
SCHEMA = ROOT / "schema.sql"


def connect() -> sqlite3.Connection:
    DB.parent.mkdir(exist_ok=True)
    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with connect() as connection:
        connection.executescript(SCHEMA.read_text(encoding="utf-8"))


class ProductInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    sku: str = Field(min_length=1, max_length=40)
    quantity: int = Field(default=0, ge=0)
    minimum_quantity: int = Field(default=0, ge=0)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Controle de estoque", version="1.0.0", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home() -> str:
    return """<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Estoque</title><style>body{font:16px system-ui;max-width:850px;margin:2rem auto;padding:0 1rem;background:#f5f7fa;color:#17202a}.box{background:white;padding:1rem;margin:1rem 0;border-radius:12px}form{display:grid;gap:.6rem}input,button{padding:.65rem;font:inherit}button{background:#1769aa;color:white;border:0;border-radius:6px}.row{display:flex;justify-content:space-between;border-top:1px solid #ddd;padding:1rem 0}.low{color:#a33;font-weight:bold}</style><main><h1>Controle de estoque</h1><section class='box'><form id='form'><input id='name' placeholder='Produto' required minlength='2'><input id='sku' placeholder='SKU' required><input id='quantity' type='number' min='0' placeholder='Quantidade'><input id='minimum_quantity' type='number' min='0' placeholder='Estoque mínimo'><button>Salvar produto</button></form><p id='msg'></p></section><section class='box'><input id='search' placeholder='Pesquisar produto ou SKU' style='width:100%;box-sizing:border-box'><div id='list'></div></section></main><script>const q=s=>document.querySelector(s),form=q('#form'),list=q('#list'),msg=q('#msg');async function load(){let r=await fetch('/api/products?search='+encodeURIComponent(q('#search').value)),a=await r.json();list.innerHTML=a.length?a.map(p=>`<div class='row'><span><b>${p.name}</b> (${p.sku})<br><span class='${p.quantity<=p.minimum_quantity?'low':''}'>Quantidade: ${p.quantity} | mínimo: ${p.minimum_quantity}</span></span><button onclick='del(${p.id})'>Excluir</button></div>`).join(''):'<p>Nenhum produto.</p>'}form.onsubmit=async e=>{e.preventDefault();let p=Object.fromEntries(new FormData(form));p.quantity=Number(p.quantity||0);p.minimum_quantity=Number(p.minimum_quantity||0);let r=await fetch('/api/products',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});msg.textContent=r.ok?'Produto salvo.':(await r.json()).detail||'Erro';if(r.ok){form.reset();load()}};window.del=async id=>{if(confirm('Excluir produto?')){await fetch('/api/products/'+id,{method:'DELETE'});load()}};q('#search').oninput=load;load();</script></html>"""


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/products")
def list_products(search: str = Query(default="", max_length=80)) -> list[dict[str, object]]:
    like = f"%{search.strip()}%"
    with connect() as c:
        rows = c.execute("SELECT * FROM products WHERE name LIKE ? OR sku LIKE ? ORDER BY name", (like, like)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/products", status_code=201)
def create_product(payload: ProductInput) -> dict[str, object]:
    try:
        with connect() as c:
            cursor = c.execute("INSERT INTO products (name, sku, quantity, minimum_quantity) VALUES (?, ?, ?, ?)", (payload.name.strip(), payload.sku.strip().upper(), payload.quantity, payload.minimum_quantity))
            row = c.execute("SELECT * FROM products WHERE id = ?", (cursor.lastrowid,)).fetchone()
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="SKU já cadastrado") from error
    assert row is not None
    return dict(row)


@app.put("/api/products/{product_id}")
def update_product(product_id: int, payload: ProductInput) -> dict[str, object]:
    try:
        with connect() as c:
            cursor = c.execute("UPDATE products SET name=?, sku=?, quantity=?, minimum_quantity=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (payload.name.strip(), payload.sku.strip().upper(), payload.quantity, payload.minimum_quantity, product_id))
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="produto não encontrado")
            row = c.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="SKU já cadastrado") from error
    assert row is not None
    return dict(row)


@app.delete("/api/products/{product_id}", status_code=204)
def delete_product(product_id: int) -> None:
    with connect() as c:
        cursor = c.execute("DELETE FROM products WHERE id=?", (product_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="produto não encontrado")
