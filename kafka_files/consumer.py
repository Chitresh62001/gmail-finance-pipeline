from kafka import KafkaConsumer
import json
import psycopg2
from processing.email_parser import mark_email_processed
from datetime import datetime

txn_date = data.get("Date")

current_time = datetime.now().strftime("%H:%M:%S")

txn_datetime = f"{txn_date} {current_time}"

consumer = KafkaConsumer(
    'transactions',
    bootstrap_servers='127.0.0.1:9092',
    group_id = 'finance-group',
    value_deserializer=lambda x: json.loads(x.decode('utf-8')),
    auto_offset_reset='earliest',
    enable_auto_commit=True
)

conn = psycopg2.connect(
    dbname="postgres",
    user="postgres",
    password="postgres",
    host="127.0.0.1",
    port="5432"
)

cursor = conn.cursor()

for msg in consumer:
    data = msg.value
    print(data)
    try:
        cursor.execute("""
            INSERT INTO transactions (account, amount, counterparty, intent, category, txn_date)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            data.get('Account'),
            data.get("Amount"),
            data.get("Recipent"),
            data.get("Intent"),
            data.get("Category"),
            txn_datetime
        ))
    except psycopg2.errors.UniqueViolation as e:
        conn.rollback()
        print(e)
    except Exception as e:
        conn.rollback()
        print(e)
    mark_email_processed(message_id=data.get('message_id'))
    conn.commit()
    print("Inserted:", data)