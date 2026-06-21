import pika, json, sys

order_id = sys.argv[1] if len(sys.argv) > 1 else input("order_id: ")

message = {
    "id": "evt_test_manual",
    "type": "payment_intent.succeeded",
    "data": {
        "id": "pi_test_manual",
        "metadata": {"order_id": order_id}
    }
}

connection = pika.BlockingConnection(pika.ConnectionParameters(host="localhost"))
channel = connection.channel()
channel.queue_declare(queue="stripe_events", durable=True)
channel.basic_publish(
    exchange="",
    routing_key="stripe_events",
    body=json.dumps(message),
    properties=pika.BasicProperties(delivery_mode=2),
)
print(f"Mensagem publicada para a order {order_id}")
connection.close()