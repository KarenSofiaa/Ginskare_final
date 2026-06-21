import os
import json
import pika
import requests
from dotenv import load_dotenv

load_dotenv()

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
QUEUE_NAME = "stripe_events"
ORDERS_API_URL = os.getenv("ORDERS_API_URL", "http://localhost:9000")

# Mapeamento de eventos Stripe → status da Order
EVENT_STATUS_MAP = {
    "payment_intent.succeeded": "PAID",
    "checkout.session.completed": "COMPLETED",
    "payment_intent.payment_failed": "FAILED",
}


def update_order(order_id: str, status: str, stripe_event_id: str):
    """Envia HTTP PUT para a Orders API atualizando o estado da encomenda."""
    url = f"{ORDERS_API_URL}/orders/{order_id}"
    payload = {"status": status, "stripe_event_id": stripe_event_id}

    try:
        response = requests.put(url, json=payload, timeout=5)
        if response.status_code == 200:
            print(f"[worker] Order {order_id} atualizada para '{status}'")
        else:
            print(f"[worker] Falha ao atualizar order {order_id}: {response.status_code} {response.text}")
    except requests.exceptions.RequestException as e:
        print(f"[worker] Erro de conexão com Orders API: {e}")


def extract_order_id(event_type: str, data: dict) -> str | None:
    """
    Tenta extrair o order_id dos metadados do evento Stripe.
    Stripe permite enviar metadados customizados no momento do pagamento.
    """
    metadata = data.get("metadata", {})
    order_id = metadata.get("order_id")

    if not order_id:
        # Fallback: tenta pegar do campo 'id' do próprio objeto Stripe
        print(f"[worker] Aviso: metadata.order_id não encontrado no evento '{event_type}'. Usando id do objeto Stripe.")
        order_id = data.get("id")

    return order_id


def process_message(ch, method, properties, body):
    """Callback chamado para cada mensagem consumida da fila."""
    try:
        message = json.loads(body)
        event_type = message.get("type")
        event_id = message.get("id")
        data = message.get("data", {})

        print(f"[worker] Processando evento: {event_type} | id: {event_id}")

        status = EVENT_STATUS_MAP.get(event_type)
        if not status:
            print(f"[worker] Evento sem mapeamento de status: {event_type}. Ignorando.")
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        order_id = extract_order_id(event_type, data)
        if not order_id:
            print(f"[worker] Não foi possível determinar o order_id. Descartando mensagem.")
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        update_order(order_id, status, event_id)

        # Confirma processamento ao RabbitMQ (remove da fila)
        ch.basic_ack(delivery_tag=method.delivery_tag)

    except Exception as e:
        print(f"[worker] Erro ao processar mensagem: {e}")
        # Recoloca na fila em caso de erro
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)


def start_worker():
    print(f"[worker] Conectando ao RabbitMQ em '{RABBITMQ_HOST}'...")
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(host=RABBITMQ_HOST)
    )
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)

    # Processa uma mensagem de cada vez (fair dispatch)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=QUEUE_NAME, on_message_callback=process_message)

    print(f"[worker] Aguardando mensagens na fila '{QUEUE_NAME}'... (Ctrl+C para parar)")
    channel.start_consuming()


if __name__ == "__main__":
    start_worker()
