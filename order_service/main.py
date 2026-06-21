import os
import json
import uuid
from typing import Optional, List

import requests
import stripe
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import engine, get_db, Base
from models import Order

load_dotenv()

# Cria as tabelas ao iniciar
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Orders Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
PRODUCT_API_URL = os.getenv("PRODUCT_API_URL", "http://localhost:9000")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5500/index.html")


# ---------- Schemas Pydantic ----------

class OrderCreate(BaseModel):
    customer_id: str


class OrderUpdate(BaseModel):
    status: str
    stripe_event_id: Optional[str] = None


class OrderResponse(BaseModel):
    id: str
    customer_id: str
    status: str
    stripe_event_id: Optional[str]
    stripe_session_id: Optional[str] = None
    total: Optional[str] = None
    created_at: Optional[str]

    class Config:
        from_attributes = True


class CheckoutItem(BaseModel):
    product_id: int
    quantity: int = 1


class CheckoutRequest(BaseModel):
    customer_id: str  # email do utilizador autenticado
    items: List[CheckoutItem]


# ---------- Endpoints ----------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/orders", response_model=OrderResponse, status_code=201)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    """Cria uma nova encomenda com status PENDING."""
    order = Order(
        id=str(uuid.uuid4()),
        customer_id=payload.customer_id,
        status="PENDING",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return _to_response(order)


@app.get("/orders", response_model=list[OrderResponse])
def list_orders(db: Session = Depends(get_db)):
    """Lista todas as encomendas."""
    orders = db.query(Order).all()
    return [_to_response(o) for o in orders]


@app.post("/checkout")
def checkout(payload: CheckoutRequest, db: Session = Depends(get_db)):
    """
    Implementa os passos 13-19 do diagrama:
    13. recebe { product_id, price_id, price } (via product_service) e cria a order
    14-15. cria a Stripe Checkout Session ({ customer_id, session_id })
    16. grava a order em orders.db com status PENDING
    17-19. devolve o URL da Stripe Checkout Page para o frontend redirecionar
    """
    if not payload.items:
        raise HTTPException(status_code=400, detail="O carrinho está vazio")

    line_items = []
    items_snapshot = []
    total = 0.0

    for item in payload.items:
        # 12-13. Vai buscar os dados oficiais do produto ao Product Service
        # (nunca confiamos no preço vindo do frontend)
        try:
            resp = requests.get(f"{PRODUCT_API_URL}/products/{item.product_id}", timeout=5)
        except requests.exceptions.RequestException:
            raise HTTPException(status_code=502, detail="Product Service indisponível")

        if resp.status_code != 200:
            raise HTTPException(status_code=404, detail=f"Produto {item.product_id} não encontrado")

        product = resp.json()
        quantity = max(1, item.quantity)
        subtotal = product["price"] * quantity
        total += subtotal

        items_snapshot.append({
            "product_id": product["id"],
            "name": product["name"],
            "price": product["price"],
            "quantity": quantity,
        })

        line_items.append({
            "price_data": {
                "currency": "eur",
                "product_data": {"name": product["name"]},
                "unit_amount": int(round(product["price"] * 100)),  # Stripe usa cêntimos
            },
            "quantity": quantity,
        })

    # 16. Cria a order em orders.db com status PENDING
    order = Order(
        id=str(uuid.uuid4()),
        customer_id=payload.customer_id,
        status="PENDING",
        items_json=json.dumps(items_snapshot),
        total=f"{total:.2f}",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    # 14-15. Cria a Stripe Checkout Session, com o order_id nos metadados
    # (assim o webhook/worker conseguem ligar o evento do Stripe de volta a esta order)
    try:
        session = stripe.checkout.Session.create(
            mode="payment",
            payment_method_types=["card"],
            customer_email=payload.customer_id,
            line_items=line_items,
            success_url=f"{FRONTEND_URL}?status=success&order_id={order.id}",
            cancel_url=f"{FRONTEND_URL}?status=cancel&order_id={order.id}",
            metadata={"order_id": order.id},
            payment_intent_data={"metadata": {"order_id": order.id}},
        )
    except Exception as e:
        order.status = "FAILED"
        db.commit()
        raise HTTPException(status_code=502, detail=f"Erro ao criar sessão Stripe: {e}")

    order.stripe_session_id = session.id
    db.commit()
    db.refresh(order)

    # 17-19. Devolve o URL da Stripe Checkout Page para o frontend redirecionar
    return {
        "order_id": order.id,
        "checkout_url": session.url,
        "session_id": session.id,
    }


@app.get("/orders/{order_id}", response_model=OrderResponse)
def get_order(order_id: str, db: Session = Depends(get_db)):
    """Retorna uma encomenda pelo ID."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order não encontrada")
    return _to_response(order)


@app.put("/orders/{order_id}", response_model=OrderResponse)
def update_order(order_id: str, payload: OrderUpdate, db: Session = Depends(get_db)):
    """Atualiza o status e o stripe_event_id de uma encomenda."""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order não encontrada")

    order.status = payload.status.upper()
    if payload.stripe_event_id:
        order.stripe_event_id = payload.stripe_event_id

    db.commit()
    db.refresh(order)
    print(f"[orders_api] Order {order_id} → status: {order.status}")
    return _to_response(order)


# ---------- Helper ----------

def _to_response(order: Order) -> dict:
    return {
        "id": order.id,
        "customer_id": order.customer_id,
        "status": order.status,
        "stripe_event_id": order.stripe_event_id,
        "stripe_session_id": order.stripe_session_id,
        "total": order.total,
        "created_at": str(order.created_at) if order.created_at else None,
    }
