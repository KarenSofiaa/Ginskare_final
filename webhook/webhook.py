import os
import json
import stripe
import pika
from fastapi import FastAPI, Request, HTTPException
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
QUEUE_NAME = "stripe_events"

stripe.api_key = os.getenv("STRIPE_SECRET_KEY")


def get_rabbitmq_channel():
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(host=RABBITMQ_HOST)
    )
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)
    return connection, channel


def publish_to_rabbitmq(message: dict):
    connection, channel = get_rabbitmq_channel()
    try:
        channel.basic_publish(
            exchange="",
            routing_key=QUEUE_NAME,
            body=json.dumps(message),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        print(f"[webhook] Mensagem publicada: {message.get('type')}")
    finally:
        connection.close()


@app.post("/webhook")
async def stripe_webhook(request: Request):
    payload = await request.body()
    stripe_signature = request.headers.get("stripe-signature")
    
    if not stripe_signature:
        raise HTTPException(status_code=400, detail="Missing stripe-signature header")
    
    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, STRIPE_WEBHOOK_SECRET
        )
        print(f"[webhook] Evento recebido: {event['type']} - ID: {event['id']}")
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    supported_events = {
        "checkout.session.completed",
        "payment_intent.succeeded",
        "payment_intent.payment_failed",
    }
    
    if event["type"] not in supported_events:
        return {"status": "ignored", "type": event["type"]}
    
    message = {
        "id": event["id"],
        "type": event["type"],
        "data": event["data"]["object"],
    }
    
    publish_to_rabbitmq(message)
    
    return {"status": "received", "event_id": event["id"], "type": event["type"]}


@app.get("/health")
def health():
    return {"status": "ok"}