from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.orm import Session

from database import engine, get_db, Base, SessionLocal
from models import Product

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Product Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Schemas ----------

class ProductResponse(BaseModel):
    id: int
    name: str
    sub: Optional[str] = None
    description: Optional[str] = None
    price: float
    price_id: Optional[str] = None
    icon_url: Optional[str] = None
    category: Optional[str] = None
    badge: Optional[str] = None
    stock: int

    class Config:
        from_attributes = True


class ProductCreate(BaseModel):
    name: str
    sub: Optional[str] = None
    description: Optional[str] = None
    price: float
    price_id: Optional[str] = None
    icon_url: Optional[str] = None
    category: Optional[str] = None
    badge: Optional[str] = None
    stock: int = 50


# ---------- Seed (produtos Ginskare) ----------

SEED_PRODUCTS = [
    dict(name="Sérum Facial Vitamina C", sub="Iluminador & Antioxidante",
         description="Fórmula concentrada com 20% vitamina C estabilizada, ácido hialurónico e extracto de rosa mosqueta. Ilumina e uniformiza o tom.",
         price=42.90, icon_url="images/serum facial vitamina c.webp", category="rosto", badge="best"),
    dict(name="Creme Hidratante Aloe", sub="Hidratação 24h",
         description="Textura leve com aloe vera orgânico, ceramidas vegetais e manteiga de karité. Ideal para peles sensíveis e secas.",
         price=34.90, icon_url="images/creme hidratante aloe.webp", category="rosto", badge="bio"),
    dict(name="Óleo Facial de Rosas", sub="Nutritivo & Regenerador",
         description="Blend de 7 óleos botânicos com rosa damascena, jojoba e argão. Penetração rápida, sem oleosidade.",
         price=58.90, icon_url="images/oleo facial de rosas.webp", category="rosto", badge="new"),
    dict(name="Esfoliante Facial Bambu", sub="Renovação celular suave",
         description="Micropartículas de bambu e argila caulim para uma esfoliação gentil. Remove células mortas e purifica os poros.",
         price=28.50, icon_url="images/esfoliante facial bambu.webp", category="rosto", badge=None),
    dict(name="Contorno de Olhos", sub="Anti-fadiga & Anti-olheiras",
         description="Fórmula rica em cafeína, péptidos e extracto de camomila. Reduz inchaço e olheiras em 4 semanas.",
         price=47.90, icon_url="images/contorno de olhos.webp", category="olhos", badge="best"),
    dict(name="Patches Hidrogel Olhos", sub="Efeito imediato 20min",
         description="Máscara em hidrogel com colágeno marinho, ouro coloidal e ácido hialurónico. Resultados visíveis instantaneamente.",
         price=22.90, icon_url="images/patches hidrogel olhos.jpg", category="olhos", badge="new"),
    dict(name="Óleo Corporal Argan", sub="Hidratação profunda",
         description="Óleo de argan marroquino prensado a frio, com vitamina E e extracto de lavanda. Absorção rápida e perfume suave.",
         price=36.90, icon_url="images/oleo corporal argan.webp", category="corpo", badge="bio"),
    dict(name="Esfoliante Corporal Sal", sub="Renovação & Luminosidade",
         description="Sal do Mar Morto, óleo de coco e extracto de menta-pimenta. Esfoliação profunda com efeito tonificante.",
         price=26.90, icon_url="images/esfoliante corporal sal.webp", category="corpo", badge=None),
    dict(name="Loção Corporal Lavanda", sub="Relaxante & Nutritiva",
         description="Textura em mousse com lavanda orgânica, manteiga de karité e aloé vera. Absorção rápida, pele suave o dia todo.",
         price=29.90, icon_url="images/locao corporal lavanda.webp", category="corpo", badge=None),
    dict(name="Sérum Anti-Manchas", sub="Acção correctora",
         description="Alpha-arbutin 2% e niacinamida 10% para correcção de manchas e hiperpigmentação. Resultados visíveis em 8 semanas.",
         price=52.90, icon_url="images/serum anti-manchas.webp", category="rosto", badge="new"),
    dict(name="Água Micelar Botânica", sub="Limpeza suave & completa",
         description="Remove maquilhagem e impurezas com extractos de pepino, camomila e aloe vera. Zero resíduos, zero esforço.",
         price=18.90, icon_url="images/agua micelar botanica.jpeg", category="essencial", badge=None),
    dict(name="Protetor Solar SPF50+", sub="Protecção & Hidratação",
         description="Filtros minerais de óxido de zinco com textura invisible finish. Fotoproteção total sem deixar resíduos brancos.",
         price=38.90, icon_url="images/protetor solar fps 50.webp", category="essencial", badge="best"),
]


@app.on_event("startup")
def seed_products():
    db: Session = SessionLocal()
    try:
        if db.query(Product).count() == 0:
            for item in SEED_PRODUCTS:
                db.add(Product(**item))
            db.commit()
            print(f"[product_service] {len(SEED_PRODUCTS)} produtos semeados em products.db")
    finally:
        db.close()


# ---------- Endpoints ----------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/products", response_model=list[ProductResponse])
def list_products(category: Optional[str] = None, db: Session = Depends(get_db)):
    """10-11. GET products.db (com filtro opcional de categoria)."""
    query = db.query(Product)
    if category and category != "all":
        query = query.filter(Product.category == category)
    return query.all()


@app.get("/products/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)):
    """12. {product_id, name, icon_url, price_id, price, stock} — usado pelo order_service."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Produto não encontrado")
    return product


@app.post("/products", response_model=ProductResponse, status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    """Endpoint auxiliar para adicionar novos produtos (ex.: via Postman/Swagger)."""
    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product
