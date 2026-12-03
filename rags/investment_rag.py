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
PERSIST_DIRECTORY = './investment_vec'
MODEL = 'mixedbread-ai/mxbai-embed-large-v1'

embedding = HuggingFaceEmbeddings(
    model_name=MODEL,
    encode_kwargs={"normalize_embeddings": True}
)

# -----------------------------
# Investment Subject Knowledge Base
# -----------------------------
INVESTMENT_SUBJECT_KB = [
    {
        "intent": "INVESTMENT_DEBIT",
        "examples": [
            "rs has been debited from hdfc bank account number xxxxxxxxxx3777 towards indian clearing corp ltd3rccj8 with umrn hdfc7030505252031675 ",
            "view account update for your hdfc bank ac hdfc bank dear customerref uh account noxxxxxxxx4917 transaction have placed the following order in your hdfc bank online mutual fund accountorder typesystematic investmentfund name order would be processed and nav applicable would be as per the cutoff time"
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
    for category in INVESTMENT_SUBJECT_KB:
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

def load_inv_vec(subject):
    vector_db = FAISS.load_local(
            PERSIST_DIRECTORY,
            embedding,
            allow_dangerous_deserialization=True
        )
    
    results = vector_db.similarity_search_with_relevance_scores(subject,k=1)
    confidence = float(results[0][1])
    intent = results[0][0].metadata['intent']
    return confidence,intent

def predict_investment(subject):
    if os.path.exists(PERSIST_DIRECTORY):
        confidence,intent = load_inv_vec(subject)
    else:
        create_vector_store()
        confidence,intent = load_inv_vec(subject)

    if confidence > 0.8:
        return confidence,intent
    else:
        return 0,'UNKNOWN'

if __name__ == '__main__':
    confidence,intent = predict_investment(""" """)
    print(confidence,intent)