import os
from google.auth.transport.requests import Request
from email.utils import parseaddr
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from processing.transaction_extractor import extract_transaction_details
from rags.finance_rag import predict_transaction
from rags.categories_rag import predict_category
from kafka_files.producer import send_transaction
from bs4 import BeautifulSoup
from datetime import datetime
import time
import base64
import re
import json
import psycopg2
from pathlib import Path
from creds.config import PUBSUB_TOPIC,PUBSUB_SUBSCRIPTION_ID,PUBSUB_TOPIC_ID,EMAIL_ID


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EMAIL_BASE_DIR = BASE_DIR + '/processing/saved_emails'
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/pubsub"
]

STATE_FILE = os.path.join(
    BASE_DIR,
    "processing",
    "gmail_state.json"
)

ACCOUNTS = {    
    "finance": {
        "token": f"{BASE_DIR}/creds/token_finance.json",
        "rag": predict_transaction,
        "label": "HDFC_ALERTS",
        "query": "from:alerts.hdfc@gmail.com",
        "email_address":EMAIL_ID
    }
}

# ACCOUNTS = {
#     "investment": {
#         "token":  os.path.join(BASE_DIR, "creds", "token_investment.json"),
#         "query": "from:upstox OR trading OR order"
#     },
#     "finance": {
#         "token": os.path.join(BASE_DIR, "creds", "token_finance.json"),
#         "query": "upi OR credit card OR debit OR credited"
#     }
# }

def save_email(msg_data):

    folder = EMAIL_BASE_DIR

    msg_id = msg_data["id"]

    file_path = folder + f"/{msg_id}.json"

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(msg_data, f, indent=2, ensure_ascii=False)

    return file_path 


def load_saved_emails():

    folder = Path(EMAIL_BASE_DIR)
    emails = []

    for file_path in folder.glob("*.json"):

        with open(file_path, "r", encoding="utf-8") as f:
            emails.append(json.load(f))

    return emails

def parse_gmail_date(date_str):
    # remove (IST) or any timezone in brackets
    date_str = re.sub(r"\s*\(.*?\)", "", date_str)
    return date_str.strip()

def authenticate(token_file):
    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                os.path.join(BASE_DIR, "creds", "credentials.json"), SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(token_file, "w") as f:
            f.write(creds.to_json())

    return creds

def get_gmail_service(account_key):

    acc = ACCOUNTS[account_key]

    creds = authenticate(acc["token"])

    return build(
        "gmail",
        "v1",
        credentials=creds
    )

def load_history_id(account_key):

    if not os.path.exists(STATE_FILE):
        return None

    with open(STATE_FILE, "r") as f:
        state = json.load(f)

    return state.get(account_key)

def save_history_id(account_key, history_id):

    # Create only the parent directory
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)

    state = {}

    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            state = json.load(f)

    state[account_key] = str(history_id)

    # Create/write the JSON file
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)
        

def get_label_id(service, label_name):

    labels = service.users().labels().list(
        userId="me"
    ).execute()

    for label in labels.get("labels", []):
        if label["name"] == label_name:
            return label["id"]

    raise ValueError(
        f"Gmail label '{label_name}' not found"
    )

def start_gmail_watch(account_key,PUBSUB_TOPIC):

    acc = ACCOUNTS[account_key]

    service = get_gmail_service(account_key)

    label_id = get_label_id(
        service,
        acc["label"]
    )

    watch_body = {
    "topicName": PUBSUB_TOPIC,
    "labelIds": [label_id],
    "labelFilterBehavior": "INCLUDE"
    }

    request = service.users().watch(
        userId="me",
        body=watch_body
    )

    response = request.execute()

    print("Watch registered successfully:", response)

    # Initialize checkpoint only if it doesn't exist.
    if not load_history_id(account_key):
        save_history_id(
            account_key,
            response["historyId"]
        )

    print(
        f"{account_key} Gmail watch registered. "
        f"Expiration: {response.get('expiration')}"
    )

    return response



def get_email_body(msg_data):

    payload = msg_data.get("payload", {})

    html_parts = []
    text_parts = []

    def extract_parts(part):

        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data")

        if data and mime in ("text/html", "text/plain"):

            decoded = base64.urlsafe_b64decode(
                data + "=" * (-len(data) % 4)
            ).decode("utf-8", errors="replace")

            if mime == "text/html":
                html_parts.append(decoded)
            else:
                text_parts.append(decoded)

        for child in part.get("parts", []):
            extract_parts(child)

    extract_parts(payload)

    if html_parts:
        return " ".join(html_parts)

    return " ".join(text_parts)

def html_to_text(html):
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text(separator=",")

def parse_gmail_date(date_str):

    return date_str.strip() if date_str else None

def compare_processed_emails(message_ids):
    
    conn = psycopg2.connect(
    dbname="postgres",
    user="postgres",
    password="postgres",
    host="127.0.0.1",
    port="5432"
    )

    cursor = conn.cursor()

    cursor.execute("""
        SELECT gmail_message_id
        FROM processed_emails
    """)

    processed_ids = {
        row[0] for row in cursor.fetchall()
    }

    pending_ids = [
        msg_id for msg_id in message_ids
        if msg_id not in processed_ids
    ]

    already_processed = [
        msg_id for msg_id in message_ids
        if msg_id in processed_ids
    ]

    cursor.close()
    conn.close()
    return pending_ids

def mark_email_processed(message_id):

    conn = psycopg2.connect(
    dbname="postgres",
    user="postgres",
    password="postgres",
    host="127.0.0.1",
    port="5432"
    )

    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO processed_emails (gmail_message_id)
        VALUES (%s)
        ON CONFLICT (gmail_message_id) DO NOTHING
    """, (message_id,))

    conn.commit()
    cursor.close()

def process_email(account_key, service, message_id):

    acc = ACCOUNTS[account_key]

    msg_data = service.users().messages().get(
        userId="me",
        id=message_id,
        format="full"
    ).execute()

    headers = {
        h["name"].lower(): h["value"]
        for h in msg_data.get("payload", {}).get("headers", [])
    }

    sender = parseaddr(
        headers.get("from", "")
    )[1].lower()

    # Check configured sender filter
    allowed_senders = acc.get("allowed_senders")

    if allowed_senders and sender not in allowed_senders:
        print(f"Skipping sender {sender} for {account_key}")
        return

    # Ensure message belongs to the configured Gmail label
    label_id = get_label_id(service, acc["label"])

    if label_id not in msg_data.get("labelIds", []):
        print("Message does not have expected label. Skipping.")
        return

    subject = headers.get("subject", "")

    body = get_email_body(msg_data)

    clean_text = html_to_text(body)

    text = subject + " " + clean_text
    # 1. Account-specific RAG classification
    confidence, intent = acc["rag"](text)

    print(
        f"Account: {account_key} | "
        f"Confidence: {confidence} | Intent: {intent}"
    )

    if intent == "UNKNOWN":
        print("Unknown intent. Skipping.")
        return

    # 2. Local Hugging Face LLM extraction
    transaction_details = extract_transaction_details(
        text,
        intent
    )

    if not transaction_details:
        raise ValueError("Transaction extraction failed")

    counterparty = (
        transaction_details.get("counterparty") or "Unknown"
    )
    if intent == 'INVESTMENT_DEBIT':
        accnt = 'INVESTMENT'
    else:
        accnt = 'TRANSACTIONAL'
    # 3. Category classification
    category = predict_category(counterparty)
    # 4. Kafka message
    data = {
        "message_id": message_id,
        "Account": accnt,
        "From": sender,
        "Subject": subject,
        "Intent": transaction_details.get("intent") or intent,
        "Category": category,
        "Date": transaction_details.get(
            "transaction_date"
        ) or parse_gmail_date(headers.get("date")),
        "Amount": transaction_details.get("amount"),
        "Recipent": counterparty,
        "Mode": transaction_details.get("mode"),
        "ReferenceNumber": transaction_details.get(
            "reference_number"
        )
    }

    print("Publishing to Kafka:", data)


    send_transaction(data)

    print(f"{account_key} email processed: {message_id}")


def process_new_emails(account_key, service):

    start_id = load_history_id(account_key)

    if not start_id:
        raise ValueError(f"History ID missing for {account_key}")

    # Get HDFC_ALERTS label ID
    label_id = get_label_id(service, ACCOUNTS[account_key]["label"])

    message_ids = set()
    page_token = None
    latest_history_id = start_id

    while True:

        response = service.users().history().list(
            userId="me",
            startHistoryId=str(start_id),
            historyTypes=["messageAdded"],
            labelId=label_id,
            pageToken=page_token
        ).execute()

        latest_history_id = response.get(
            "historyId", latest_history_id
        )

        for history in response.get("history", []):
            for item in history.get("messagesAdded", []):
                message_id = item["message"].get("id")

                if message_id:
                    message_ids.add(message_id)

        page_token = response.get("nextPageToken")

        if not page_token:
            break

    print(f"{account_key}: {len(message_ids)} new messages found")

    pending_ids = compare_processed_emails(message_ids)

    for message_id in pending_ids:

        try:
            process_email(account_key, service, message_id)

        except HttpError as e:

            if e.resp.status == 404:
                print(
                    f"Message no longer available: {message_id}. "
                    "Skipping this history event."
                )
                continue

            # Other HTTP errors must stop processing.
            raise

    # Advance checkpoint only after all messages have been handled.
    save_history_id(account_key, latest_history_id)

    print(
        f"{account_key}: history checkpoint updated "
        f"to {latest_history_id}"
    )

if __name__ == "__main__":
    for account in ACCOUNTS:
        acc = ACCOUNTS[acc]
        authenticate(acc['token'])
        
    #txn_data = txn_data_investment.extend(txn_data_finance)
    #print(txn_data)
    #print("Sending to Kafka:", txn_data)
    #send_transaction(txn_data)
