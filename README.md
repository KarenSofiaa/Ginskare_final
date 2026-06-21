# Ginskare — E-commerce com Microsserviços (Projeto Final de Sistemas Distribuídos)

E-commerce de skincare com login Google (OAuth 2.0), catálogo de produtos,
checkout real via Stripe, webhook + fila de mensagens (RabbitMQ) e worker
assíncrono — conforme o diagrama do projeto.

## Arquitetura

```
frontend/           Site Ginskare (HTML/CSS/JS puro)
auth_service/        :8000   Login Google (OAuth 2.0) + JWT + users.db
product_service/      :9000   Catálogo de produtos + products.db
order_service/        :3000   Encomendas + Stripe Checkout + orders.db
webhook/              :8001   Recebe eventos do Stripe → publica no RabbitMQ
webhook/worker.py     —       Consome o RabbitMQ → atualiza orders.db
nginx/                :8080   Proxy reverso (opcional, para expor tudo com 1 só túnel ngrok)
```

Fluxo: Login → Dashboard → Produtos → Carrinho → Checkout (Stripe) →
Webhook → RabbitMQ → Worker → `orders.db` atualizada para `PAID`.

---

## Pré-requisitos

- Python 3.11+
- Docker (para o RabbitMQ) — ou RabbitMQ instalado localmente
- Conta Stripe em modo teste (https://dashboard.stripe.com)
- Conta/projeto Google Cloud com OAuth Client ID configurado
- Stripe CLI (https://stripe.com/docs/stripe-cli) **ou** ngrok, para receber
  webhooks do Stripe localmente
- Extensão "Live Server" no VS Code (ou qualquer servidor HTTP estático)
  para abrir o `frontend/index.html`

---

## 1. Instalar dependências (um ambiente virtual por serviço, recomendado)

```bash
cd auth_service     && python -m venv venv && source venv/bin/activate && pip install -r requirements.txt && deactivate && cd ..
cd product_service  && python -m venv venv && source venv/bin/activate && pip install -r requirements.txt && deactivate && cd ..
cd order_service    && python -m venv venv && source venv/bin/activate && pip install -r requirements.txt && deactivate && cd ..
cd webhook          && python -m venv venv && source venv/bin/activate && pip install -r requirements.txt && deactivate && cd ..
```

No Windows, troca `source venv/bin/activate` por `venv\Scripts\activate`.

## 2. Configurar variáveis de ambiente

Em **cada** uma destas pastas, copia `.env.example` para `.env` e preenche:

- `auth_service/.env` → `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `JWT_SECRET`
- `order_service/.env` → `STRIPE_SECRET_KEY`
- `webhook/.env` → `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`

> ⚠️ As chaves antigas (Stripe e Google) que existiam nos ficheiros originais
> ficaram expostas durante o desenvolvimento — **gera chaves novas** no
> Stripe Dashboard e na Google Cloud Console antes de continuar.

### Google Cloud Console

Em **APIs & Services → Credentials → o teu OAuth Client ID**, em
"Authorized redirect URIs", adiciona:

```
http://localhost:8000/auth/callback
```

## 3. Arrancar tudo (cada comando num terminal separado)

```bash
# 1. RabbitMQ
docker run -it --rm --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:4.0-management

# 2. Auth Service
cd auth_service && venv\Scripts\activate && uvicorn main:app --port 8000 --reload

# 3. Product Service
cd product_service && venv\Scripts\activate && uvicorn main:app --port 9000 --reload

# 4. Order Service
cd order_service && venv\Scripts\activate && uvicorn main:app --port 3000 --reload

# 5. Webhook
cd webhook && venv\Scripts\activate && uvicorn webhook:app --port 8001 --reload

# 6. Worker
cd webhook && venv\Scripts\activate && python worker.py

# 7. Frontend — abre frontend/index.html com o Live Server do VS Code
#    (normalmente fica em http://localhost:5500/index.html)

# 8. Receber webhooks do Stripe localmente (escolhe um):
stripe listen --forward-to localhost:8001/webhook
# ou, com ngrok + nginx:
# C:\nginx\nginx.exe -c nginx\nginx.conf
# ngrok http 8080
```

O `stripe listen` imprime um `whsec_...` — usa-o como `STRIPE_WEBHOOK_SECRET`
no `webhook/.env`.

## 4. Testar o fluxo completo

1. Abre o site, clica **"Entrar com Google"**
2. Adiciona produtos ao carrinho
3. **"Finalizar encomenda" → "Pagar com Stripe"** — és redirecionado para a
   página real do Stripe
4. Usa o cartão de teste `4242 4242 4242 4242`, validade futura, CVC qualquer
5. Após pagar, és redirecionado de volta ao site, que mostra o estado da
   encomenda (com polling automático até aparecer `PAID`)

## Endpoints principais

| Serviço | Método | Rota | Descrição |
|---|---|---|---|
| auth_service | GET | `/auth/login` | Inicia o login Google |
| auth_service | GET | `/auth/callback` | Recebe o `code`, cria o utilizador, emite JWT |
| auth_service | GET | `/auth/me` | Dados do utilizador autenticado |
| product_service | GET | `/products` | Lista produtos (semeados automaticamente) |
| product_service | GET | `/products/{id}` | Detalhe de um produto |
| order_service | POST | `/checkout` | Cria a order + Stripe Checkout Session |
| order_service | GET | `/orders/{id}` | Consulta uma encomenda |
| order_service | PUT | `/orders/{id}` | Atualiza estado (usado pelo worker) |
| webhook | POST | `/webhook` | Recebe eventos do Stripe |

## Notas

- Cada serviço usa SQLite (`*.db`), criado automaticamente no arranque.
- `product_service` semeia 12 produtos Ginskare automaticamente na primeira vez que corre.
- Em produção, troca `allow_origins=["*"]` (CORS) pelo domínio real do frontend.
