import os
import json
import requests

API_KEY = os.environ["BUFFER_API_KEY"]
URL = "https://api.buffer.com"

def query(q):
    response = requests.post(
        URL,
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        },
        json={"query": q},
        timeout=30
    )
    response.raise_for_status()
    result = response.json()

    if result.get("errors"):
        raise RuntimeError(result["errors"])

    return result["data"]

def main():
    data = query("""
        query {
            account {
                organizations {
                    id
                    name
                }
            }
        }
    """)

    found = False

    for org in data["account"]["organizations"]:
        org_id = json.dumps(org["id"])

        channels = query("""
            query {
                channels(input: {
                    organizationId: %s
                }) {
                    id
                    name
                    service
                }
            }
        """ % org_id)

        for channel in channels["channels"]:
            if channel["service"].lower() == "tiktok":
                print("TikTok connected successfully!")
                print("Channel:", channel["name"])
                print("Channel ID:", channel["id"])
                found = True

    if not found:
        raise RuntimeError("TikTok channel not found")

if __name__ == "__main__":
    main()
