# finance_rag.py

import re
import os
import numpy as np
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from dotenv import load_dotenv
from langchain_community.vectorstores import FAISS
import torch
#from sentence_transformers import SentenceTransformer

load_dotenv('../creds/.env')

CONFIDENCE_THRESHOLD = 0.70
PERSIST_DIRECTORY = './categories_vec'
MODEL = 'mixedbread-ai/mxbai-embed-large-v1'

embedding = HuggingFaceEmbeddings(
    model_name=MODEL,
    encode_kwargs={"normalize_embeddings": True}
)

# -----------------------------
# Finance Subject Knowledge Base
# -----------------------------
FINANCE_SUBJECT_KB = [
    {
        "intent": "FOOD",
        "examples": [
            "caterers", "caters", "food", "restaurants", "hospitality", "fastfood", 
            "foodcourt", "cafe", "restaurant", "snacks", "snack", "dining",
            "dining at restaurant", "food and beverages", "eating out",
            "zomato", "swiggy", "mcdonalds", "dominos", "kfc", "starbucks", "subway",
            "pizzahut", "barbequenation", "haldiram",'ASHAPCATERERSRASTAPE'
        ]
    },
    {
        "intent": "ENTERTAINMENT",
        "examples": [
            "movies", "movie", "cinema", "cinemas", "theatre", "theatres", "entertainment", 
            "entertainment_hub", "fun", "games", "gaming", "gaming_zone", "funzone", 
            "fun_zone", "pvr", "inox", "cinemax", "multiplex", "bookmyshow",
            "movie tickets", "watching a movie", "entertainment and fun",
            "netflix", "primevideo", "hotstar", "disneyplus", "sonyliv", "zee5", "spotify"
        ]
    },
    {
        "intent": "TRANSPORT",
        "examples": [
            "transport", "transportation", "travel", "travelling", "ride", "rideshare", 
            "cab", "taxi", "metro", "bus", "train", "flight", "airline", "petrol", 
            "fuel", "uber", "ola", "airport", "indigo", "vistara", "airindia", "airport", 
            "petroleum", "petrolium", "petrolbunk", "bike",
            "booking a cab", "flight tickets", "refueling car at petrol pump", "train tickets",
            "booking a ride",
            "makemytrip", "goibibo", "yatra", "irctc", "redbus", "rapido", "nmmc", "bestbus",
            "hpcl", "bpcl", "indianoil", "nayara", "bharatpetroleum"
        ]
    },
    {
        "intent": "BILL_PAYMENT",
        "examples": [
            "billpayment", "billpay", "utilitybill", "utilitybillpayment", "electricitybill", 
            "electricitybillpayment", "electricity", "waterbill", "waterbillpayment", 
            "gasbill", "gasbillpayment", "phonebill", "phonebillpayment", "mobilebill", 
            "mobilebillpayment", "internetbill", "internetbillpayment", "dthbill", 
            "dthbillpayment", "mobilebill", "mobilebillpayment",
            "electricity bill payment", "utility bill payment", "paying the water bill",
            "recharging mobile", "broadband bill",
            "pzelectricity", "paytmelectricity", "bdelectricity", "billdesk", "payu",
            "ccavenue", "razorpay", "payzapp", "mobikwik", "freecharge", "jio", "airtel",
            "vi", "bsnl", "bescom", "mahavitaran", "adaniapp", "tata sky"
        ]
    },
    {
        "intent": "MUTUAL_FUND_SIP",
        "examples": [
            "nifty50indexfund", "midcapfund", "directplan", "growthplan", "hybridfund", 
            "nifty50", "sensex", "midcap", "smallcap",
            "mutual fund sip installment", "investing in index fund", "sip deduction",
            "zerodha", "upstox", "groww", "angelone", "icicidirect", "hdfcsec",
            "jio blackrock", "blackrock", "sbi mutual fund", "nippon india", "axis mutual",
            "quant mutual", "parag parikh"
        ]
    }
]

def create_vector_store():
    documents = []
    for category in FINANCE_SUBJECT_KB:
        for example in category['examples']:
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


def load_cat_vec(subject):
    vector_db = FAISS.load_local(
            PERSIST_DIRECTORY,
            embedding,
            allow_dangerous_deserialization=True
        )
    
    results = vector_db.similarity_search_with_relevance_scores(subject,k=1)
    confidence = float(results[0][1])
    intent = results[0][0].metadata['intent']
    return confidence,intent

def predict_category(subject):
    if os.path.exists(PERSIST_DIRECTORY):
        confidence,intent = load_cat_vec(subject)
        print(confidence,intent)
    else:
        create_vector_store()
        confidence,intent = load_cat_vec(subject)
        print(confidence,intent)
    if confidence > 0.75:
        return intent
    else:
        return 'MISCELLANEOUS'

if __name__ == '__main__':
    subject = "ASHAPCATERERSRASTAPE"
    predict_category(subject.lower())