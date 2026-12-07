from google.cloud import pubsub_v1
from google.oauth2.credentials import Credentials
from creds.config import PROJECT_ID

TOKEN_FILE = "creds/token_investment.json"

credentials = Credentials.from_authorized_user_file(
    TOKEN_FILE
)

publisher = pubsub_v1.PublisherClient(
    credentials=credentials
)

project_path = f"projects/{PROJECT_ID}"

print("Project:", project_path)
print("-" * 60)

try:
    topics = publisher.list_topics(
        request={"project": project_path}
    )

    for topic in topics:
        print("Topic:", topic.name)

except Exception as e:
    print("Error:", e)