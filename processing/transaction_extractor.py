
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, pipeline
from langchain_huggingface import HuggingFacePipeline
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import JsonOutputParser
import psycopg2


MODEL_NAME = "Qwen/Qwen2.5-3B-Instruct"

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

model = AutoModelForCausalLM.from_pretrained(
    MODEL_NAME,
    torch_dtype="auto",
    device_map="auto"
)

hf_pipeline = pipeline(
    "text-generation",
    model=model,
    tokenizer=tokenizer,
    max_new_tokens=300,
    do_sample=False,
    return_full_text=False
)

llm = HuggingFacePipeline(pipeline=hf_pipeline)

conn = psycopg2.connect(
    dbname="postgres",
    user="postgres",
    password="postgres",
    host="127.0.0.1",
    port="5432"
)

cursor = conn.cursor()

cursor.execute('SELECT DISTINCT counterparty FROM transactions;')

counterparty_list = cursor.fetchall()

parser = JsonOutputParser()


prompt = PromptTemplate(
    template="""
You are a financial transaction extraction assistant.

Extract transaction details from the email.

Existing classified intent: {intent}

Return ONLY a valid JSON object with these fields:

{{
    "amount": null,
    "counterparty": null,
    "mode": null,
    "intent": "{intent}",
    "transaction_date": null,
    "reference_number": null,
    "currency": "INR"
}}

Rules:
1. Extract the actual transaction amount.
2. Do not confuse transaction amount with account balance,
   available balance, credit limit, NAV or units.
3. Counterparty can be a merchant, recipient, sender or fund name.
4. Identify payment mode: UPI, CREDIT_CARD, NEFT, IMPS,
   RTGS, BANK_TRANSFER, INVESTMENT or TRANSFER.
5. Preserve the existing intent unless the email clearly
   contradicts it.
6. Extract date in YYYY-MM-DD format where possible.
7. Never invent missing information. Return null.
8. Return JSON only without markdown or explanation.
9. The Counterparty can be a name followed by VPA.
10. Use {counterparty_list} strictly only for reference to fetch counterparty from email.

Email:
{email_text}

{format_instructions}
""",
    input_variables=["intent", "email_text","counterparty_list"],
    partial_variables={
        "format_instructions": parser.get_format_instructions()
    }
)

extraction_chain = prompt | llm | parser


def extract_transaction_details(text: str, intent: str):

    if not text:
        return {
            "amount": None,
            "counterparty": None,
            "mode": None,
            "intent": intent,
            "transaction_date": None,
            "reference_number": None,
            "currency": "INR"
        }

    try:
        result = extraction_chain.invoke({
            "intent": intent,
            "email_text": text
        })

        result["intent"] = result.get("intent") or intent

        return result

    except Exception as e:
        print("Transaction extraction error:", e)

        return {
            "amount": None,
            "counterparty": None,
            "mode": None,
            "intent": intent,
            "transaction_date": None,
            "reference_number": None,
            "currency": "INR"
        }

