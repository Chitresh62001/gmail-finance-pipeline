# investment_rag.py

import re
import os
import numpy as np
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from dotenv import load_dotenv
from langchain_community.vectorstores import FAISS
import torch

load_dotenv('../creds/.env')

CONFIDENCE_THRESHOLD = 0.70
PERSIST_DIRECTORY = './finance_vec'
MODEL = 'mixedbread-ai/mxbai-embed-large-v1'

embedding = HuggingFaceEmbeddings(
    model_name=MODEL,
    encode_kwargs={"normalize_embeddings": True}
)

CONFIDENCE_THRESHOLD = 0.95

# -----------------------------
# Finance Subject Knowledge Base
# -----------------------------
FINANCE_SUBJECT_KB = [
    {
        "intent": "UPI_DEBIT",
        "examples": [
            "greetings from hdfc bank rs is debited from your account ending 3777 towards on  upi transaction reference no "
        ]
    },
    {
        "intent": "CC_SPEND",
        "examples": [
           "greetings from hdfc bank we would like to inform you that rs has been debited from your hdfc bank credit card ending towards",
           "were sharing this alert to help you quickly check a recent upi transaction made using your rupay credit card transaction details rs has been debited from your rupay credit card ending 5755"
        ]
    },
    {
        "intent": "BANK_CREDIT",
        "examples": [
            "greetings from hdfc bank were writing to inform you that rs has been successfully credited to your hdfc bank account ending in 3777 transaction details a date sender  vpa  upi reference no"
        ]
    },
    {
        "intent":"SALARY_CREDIT",
        "examples": [
            "dear customer greetings from hdfc bank your salary of rs inr has been added in your account ending xx3777 on from cdaccdac the available balance in your account is rs inr "
        ]
    }
]
# -----------------------------
# Normalization
# -----------------------------
def normalize_subject(text: str) -> str:
    text = text.lower()
    text = re.sub(r'[^a-zA-Z0-9\s]', '', text)   # mask → card
    text = re.sub(r'\s+', ' ', text).strip()
    return text

# -----------------------------
# Model & Index
# -----------------------------
def create_vector_store():
    documents = []
    for category in FINANCE_SUBJECT_KB:
        for example in category['examples']:
            example = normalize_subject(example)
            documents.append(Document(
                page_content=example,
                metadata={
                    "intent":category['intent']
                }
            ))

    vector_db = FAISS.from_documents(
        documents=documents,
        embedding=embedding)
    
    os.makedirs(PERSIST_DIRECTORY, exist_ok=True)

    vector_db.save_local(PERSIST_DIRECTORY)

def load_fin_vec(subject):
    vector_db = FAISS.load_local(
            PERSIST_DIRECTORY,
            embedding,
            allow_dangerous_deserialization=True
        )
    
    results = vector_db.similarity_search_with_relevance_scores(subject,k=1)
    confidence = float(results[0][1])
    intent = results[0][0].metadata['intent']
    return confidence,intent

def predict_transaction(subject):
    if os.path.exists(PERSIST_DIRECTORY):
        confidence,intent = load_fin_vec(subject)
    else:
        create_vector_store()
        confidence,intent = load_fin_vec(subject)
    if confidence > 0.8:
        return confidence,intent
    else:
        return 0,'UNKNOWN'

if __name__ == '__main__':
    confidence,intent = predict_transaction("""
""")
    print(confidence,intent)