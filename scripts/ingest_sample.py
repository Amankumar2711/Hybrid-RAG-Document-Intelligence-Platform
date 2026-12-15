"""Developer utility: ingest a sample document and ask a verification question via the API."""

import argparse
import sys
import time
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload and query a sample document against the running API.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="FastAPI base URL")
    parser.add_argument("--username", default="demo_user", help="Username to register or log in")
    parser.add_argument("--password", default="demo_pass_123", help="Account password")
    parser.add_argument("--file", type=Path, default=None, help="Optional path to a local file to upload")
    args = parser.parse_args()

    with httpx.Client(base_url=args.base_url, timeout=30.0) as client:
        # Try register, fallback to login
        resp = client.post("/auth/register", json={"username": args.username, "password": args.password})
        if resp.status_code == 409:
            resp = client.post("/auth/login", json={"username": args.username, "password": args.password})
        resp.raise_for_status()
        token = resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        if args.file and args.file.exists():
            file_name = args.file.name
            file_bytes = args.file.read_bytes()
        else:
            file_name = "sample_handbook.md"
            file_bytes = (
                b"# Employee Handbook\n"
                b"Full-time employees receive 24 days of annual paid leave.\n"
                b"Remote work is permitted up to 3 days per week with manager approval.\n"
            )

        up = client.post(
            "/documents",
            headers=headers,
            files={"file": (file_name, file_bytes, "application/octet-stream")},
        )
        up.raise_for_status()
        doc_id = up.json()["document_id"]
        print(f"Uploaded {file_name} -> document_id={doc_id}")

        for _ in range(30):
            meta = client.get(f"/documents/{doc_id}", headers=headers)
            meta.raise_for_status()
            status = meta.json()["status"]
            if status == "completed":
                print(f"Indexing completed: chunks={meta.json()['chunk_count']}")
                break
            if status == "failed":
                print(f"Indexing failed: {meta.json().get('error_message')}", file=sys.stderr)
                sys.exit(1)
            time.sleep(0.5)

        chat = client.post(
            "/chat",
            headers=headers,
            json={"question": "How many days of annual leave do employees receive?", "document_ids": [doc_id]},
        )
        chat.raise_for_status()
        print("Chat Response:")
        print(chat.json())


if __name__ == "__main__":
    main()
