
import os
import json
import base64
from pathlib import Path

from google.cloud import pubsub_v1
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.errors import HttpError
from creds.config import (
    PROJECT_ID,
    PUBSUB_SUBSCRIPTION_ID,
    GMAIL_TOKEN_FILE
)

from processing.email_parser import (
    get_gmail_service,
    process_new_emails,
    ACCOUNTS
)


BASE_DIR = Path(__file__).resolve().parent

ACCOUNT_KEY = "finance"

ACCOUNT_EMAIL = ACCOUNTS[ACCOUNT_KEY]["email_address"].lower()


def get_pubsub_credentials():

    credentials = Credentials.from_authorized_user_file(
        str(GMAIL_TOKEN_FILE)
    )

    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

        # Save refreshed token
        with open(GMAIL_TOKEN_FILE, "w") as f:
            f.write(credentials.to_json())

    return credentials


def callback(message):

    try:
        # Decode Pub/Sub notification
        notification = json.loads(
            message.data.decode("utf-8")
        )

        email_address = notification.get("emailAddress", "").lower()
        notification_history_id = notification.get("historyId")

        print("\n========== GMAIL NOTIFICATION ==========")
        print("Email:", email_address)
        print("Notification History ID:", notification_history_id)
        print("========================================")

        # Verify that notification belongs to our mailbox
        if email_address != ACCOUNT_EMAIL:
            print("Unknown Gmail account. Ignoring notification.")
            message.ack()
            return

        # Process new emails using Gmail History API
        service = get_gmail_service(ACCOUNT_KEY)

        process_new_emails(
            ACCOUNT_KEY,
            service
        )

        # Acknowledge only after successful processing
        message.ack()

        print("Notification processed successfully.")

    except Exception as e:

        print("Error processing notification:", str(e))

        # Allow Pub/Sub to retry
        message.nack()


def main():

    credentials = get_pubsub_credentials()

    subscriber = pubsub_v1.SubscriberClient(
        credentials=credentials
    )

    subscription_path = subscriber.subscription_path(
        PROJECT_ID,
        PUBSUB_SUBSCRIPTION_ID
    )

    print("Starting Gmail subscriber...")
    print("Account:", ACCOUNT_KEY)
    print("Email:", ACCOUNT_EMAIL)
    print("Subscription:", subscription_path)

    streaming_pull_future = subscriber.subscribe(
        subscription_path,
        callback=callback,
        flow_control=pubsub_v1.types.FlowControl(
            max_messages=1
        )
    )

    print("Listening for Gmail notifications...")

    try:
        streaming_pull_future.result()

    except KeyboardInterrupt:
        streaming_pull_future.cancel()
        subscriber.close()
        print("Subscriber stopped.")


if __name__ == "__main__":
    main()
    