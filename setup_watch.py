
from processing.email_parser import (
    ACCOUNTS,
    start_gmail_watch
)
from creds.config import PUBSUB_TOPIC

for account_key in ACCOUNTS:

    print(f"\nRegistering watch for: {account_key}")
    print("DEBUG - PUBSUB_TOPIC:", repr(PUBSUB_TOPIC))

    start_gmail_watch(account_key,PUBSUB_TOPIC)

print("\nAll Gmail watches registered.")
