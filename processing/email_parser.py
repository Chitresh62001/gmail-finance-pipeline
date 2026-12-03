import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from processing.transaction_extractor import extract_transaction_details
from rags.investment_rag import predict_investment
from rags.finance_rag import predict_transaction
from rags.categories_rag import predict_category
#from producer import send_transaction
from bs4 import BeautifulSoup
from datetime import datetime
import time
import base64
import re
import json
from pathlib import Path


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EMAIL_BASE_DIR = BASE_DIR + '/processing/saved_emails'
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


ACCOUNTS = {
    "investment": {
        "token": f"{BASE_DIR}/creds/token_investment.json",
        "rag": predict_investment,
        "query": "from:upstox OR trading OR order"
    },
    "finance": {
        "token": f"{BASE_DIR}/creds/token_finance.json",
        "rag": predict_transaction,
        "query": "from:alerts.hdfc@gmail.com"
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


def get_email_body(msg_data):
    payload = msg_data.get("payload", {})

    def extract_parts(parts):
        for part in parts:
            mime = part.get("mimeType")

            # 🔥 Prefer HTML
            if mime == "text/html":
                data = part["body"].get("data")
                if data:
                    return base64.urlsafe_b64decode(data).decode("utf-8")

            # fallback plain text
            if mime == "text/plain":
                data = part["body"].get("data")
                if data:
                    return base64.urlsafe_b64decode(data).decode("utf-8")

            # recursive (important)
            if part.get("parts"):
                result = extract_parts(part["parts"])
                if result:
                    return result

        return None

    return extract_parts(payload.get("parts", [])) or ""

def html_to_text(html):
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text(separator=",")

def read_account(account_key, max_results=50):
    acc = ACCOUNTS[account_key]
    creds = authenticate(acc["token"])
    service = build("gmail", "v1", credentials=creds)
    # Fetch messages since April 1st
    query = f"{acc['query']} newer_than:20d"
    results = service.users().messages().list(
        userId="me",
        q=query,
        maxResults=max_results
    ).execute()
    txn_data = []
    for msg in results.get("messages", []):
        msg_data = service.users().messages().get(
            userId="me",
            id=msg["id"],
            format="full"
        ).execute()
        headers = {h["name"]: h["value"] for h in msg_data["payload"]["headers"]}
        subject = headers.get("Subject", "")
        body = get_email_body(msg_data=msg_data)
        #save_email(msg_data=msg_data)
        clean_text = html_to_text(body)
        text = subject + ' ' + clean_text
        confidence,intent = acc["rag"](text)
        print(confidence,intent)
        if intent != 'UNKNOWN':
            transaction_details = extract_transaction_details(text, intent)
            if not transaction_details:
                continue
                
            counterparty = transaction_details.get('counterparty') or "Unknown"
            
            data = {
                "Account": account_key.upper(),
                "From": headers.get("From"),
                "Subject": subject,
                "Intent": transaction_details.get('intent', 'UNKNOWN'),
                "Category": predict_category(counterparty),
                "Date": parse_gmail_date(headers.get("Date")),
                "Amount": transaction_details.get('amount', 0),
                "Recipent": counterparty
            }

            print("Sending to Kafka:", data)

        # ✅ SEND EACH MESSAGE
            send_transaction(data)
            #txn_data.append(data)

if __name__ == "__main__":
    read_account("investment", max_results=500)
    read_account("finance", max_results=500)
    #txn_data = txn_data_investment.extend(txn_data_finance)
    #print(txn_data)
    #print("Sending to Kafka:", txn_data)
    #send_transaction(txn_data)
