#!/usr/bin/env python3
# See chat for full description.
import os, json, re, base64
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

import requests
from dotenv import load_dotenv

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
PROCESSED_STATE_FILE = "processed_threads.json"

SENT_QUERY_TEMPLATE = 'in:sent newer_than:{days}d ("apply" OR "application" OR "applied" OR "position" OR "resume" OR "cv" OR "submitted")'
REPLY_QUERY_TEMPLATE = 'in:inbox newer_than:{days}d -from:me'
ACK_QUERY_TEMPLATE = ( """in:inbox newer_than:40d -from:me ("thank you for your application" OR "we received your application" OR "application received" OR "Thank you for your interest" OR "your application to" OR subject:"application to" ) """
)

STATUS_RULES = [
    # (re.compile(r"\binterview|schedule|availability|meet(ing)?|call\b", re.I), "Interviewing"),
    # (re.compile(r"\boffer|compensation|package|accepted\b", re.I), "Offer"),
    (re.compile(r"\breject|unfortunately|reget|decided to move|not move forward\b", re.I), "Rejected"),
    # (re.compile(r"\bassessment|take-home|homework|exercise\b", re.I), "Assessment"),
]

def load_state() -> Dict[str, Any]:
    if os.path.exists(PROCESSED_STATE_FILE):
        with open(PROCESSED_STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"processed_threads": []}

def save_state(state: Dict[str, Any]) -> None:
    with open(PROCESSED_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

def gmail_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("C:/Users/DMG15/Downloads/credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)

def gmail_list_messages(service, query: str, max_results: int = 300):
    try:
        results = service.users().messages().list(userId="me", q=query, maxResults=max_results).execute()
        return results.get("messages", [])
    except HttpError as e:
        print(f"Gmail API error: {e}")
        return []

def gmail_get_message(service, msg_id: str):
    return service.users().messages().get(userId="me", id=msg_id, format="full").execute()

def parse_header(headers, name: str) -> Optional[str]:
    for h in headers or []:
        if h.get("name", "").lower() == name.lower():
            return h.get("value")
    return None

def gmail_thread_link(thread_id: str) -> str:
    return f"https://mail.google.com/mail/u/0/#inbox/{thread_id}"

def decode_body(part) -> str:
    body = part.get("body", {}).get("data")
    if not body:
        return ""
    return base64.urlsafe_b64decode(body.encode("utf-8")).decode("utf-8", errors="ignore")

def extract_plain_text(payload) -> str:
    if "parts" in payload:
        for p in payload["parts"]:
            if p.get("mimeType") == "text/plain":
                return decode_body(p)
        for p in payload["parts"]:
            if p.get("mimeType") == "text/html":
                return decode_body(p)
    return decode_body(payload)

def guess_company_from_recipients(to_header: str) -> Optional[str]:
    if not to_header:
        return None
    m = re.search(r"<([^>]+)>", to_header) or re.search(r"([\w\.-]+@[\w\.-]+)", to_header)
    if not m:
        return None
    domain = m.group(1).split("@")[-1].lower()
    domain = re.sub(r"^(careers|jobs|hr|apply|noreply|do[-_.]?not[-_.]?reply)\.", "", domain)
    parts = domain.split(".")
    if len(parts) >= 2:
        return parts[-2].capitalize()
    return None

def hyphenate_uuid(s: str) -> str:
    s2 = s.replace("-", "")
    if len(s2) == 32:
        return f"{s2[0:8]}-{s2[8:12]}-{s2[12:16]}-{s2[16:20]}-{s2[20:32]}"
    return s

class Notion:
    def __init__(self, token: str, database_id: str):
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": f"Bearer {token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        })
        self.database_id = hyphenate_uuid(database_id)

    def _query(self, payload):
        url = f"https://api.notion.com/v1/databases/{self.database_id}/query"
        r = self.s.post(url, json=payload, timeout=30)
        if r.status_code == 200:
            return r.json()
        else:
            try:
                print("Notion query error:", r.status_code, r.json())
            except Exception:
                print("Notion query error:", r.status_code, r.text)
            return None

    def query_by_thread(self, thread_id: str) -> Optional[str]:
        thread_url = gmail_thread_link(thread_id)
        data = self._query({"filter": {"property": "Email Thread", "url": {"equals": thread_url}}, "page_size": 1})
        if data and data.get("results"):
            return data["results"][0]["id"]
        data = self._query({"filter": {"property": "Thread ID", "rich_text": {"equals": thread_id}}, "page_size": 1})
        if data and data.get("results"):
            return data["results"][0]["id"]
        return None

    def create_page(self, props):
        url = "https://api.notion.com/v1/pages"
        payload = {"parent": {"database_id": self.database_id}, "properties": props}
        r = self.s.post(url, json=payload, timeout=30)
        if r.status_code != 200:
            print(f"Notion API error: {r.status_code}")
            print(f"Response: {r.text}")
            return None
        r.raise_for_status()
        return r.json()["id"]

    def update_page(self, page_id: str, props):
        url = f"https://api.notion.com/v1/pages/{page_id}"
        r = self.s.patch(url, json={"properties": props}, timeout=30)
        r.raise_for_status()
    
    def get_database_schema(self):
        """Get the database schema to understand required properties"""
        url = f"https://api.notion.com/v1/databases/{self.database_id}"
        r = self.s.get(url, timeout=30)
        if r.status_code == 200:
            return r.json()
        else:
            print(f"Failed to get database schema: {r.status_code} - {r.text}")
            return None

def notion_props_for_application(title: str, company: Optional[str], applied_dt: datetime, thread_id: str, thread_url: str, source: Optional[str] = None, status: str = "Applied", subject: Optional[str] = None):
    props = {
        "Job Title": {"title": [{"text": {"content": title or "(no subject)"}}]},
        "Status": {"select": {"name": status}},
        "Date Applied": {"date": {"start": applied_dt.date().isoformat()}},
        "Email Thread": {"url": thread_url},
        "Thread ID": {"rich_text": [{"text": {"content": thread_id}}]},
    }
    
    # Only add properties if they have valid content
    if company and company.strip():
        props["Company"] = {"rich_text": [{"text": {"content": company.strip()}}]}
    
    if subject and subject.strip():
        props["Subject"] = {"rich_text": [{"text": {"content": subject.strip()}}]}
    
    if source and source.strip():
        props["Source"] = {"select": {"name": source.strip()}}
    
    return props

RE_SUBJECT_COMPANY = re.compile(r"application to ([\w .&'/-]+)", re.I)
RE_BODY_TITLE_COMPANY = re.compile(r"for the (.+?) at ([\w .&'/-]+)[\.\!\n]", re.I)
RE_BODY_COMPANY_ONLY = re.compile(r"thank you for your application to ([\w .&'/-]+)[\.\!\n]", re.I)

def extract_company_and_title(subject: str, body: str) -> Tuple[Optional[str], Optional[str]]:
    subj = subject or ""
    txt = body or ""
    m = RE_SUBJECT_COMPANY.search(subj)
    company = m.group(1).strip() if m else None
    title = None
    m2 = RE_BODY_TITLE_COMPANY.search(txt)
    if m2:
        title = m2.group(1).strip()
        if not company:
            company = m2.group(2).strip()
    if not company:
        m3 = RE_BODY_COMPANY_ONLY.search(txt)
        if m3:
            company = m3.group(1).strip()
    return company, title

def bump_status_from_text(current_status: str, text: str) -> str:
    for pattern, new_status in STATUS_RULES:
        if pattern.search(text or ""):
            precedence = {"Applied": 1, "Assessment": 2, "Interviewing": 3, "Offer": 4, "Rejected": 0}
            if precedence.get(new_status, 0) >= precedence.get(current_status, 0):
                return new_status
    return current_status

def email_date_to_datetime(date_str: str) -> Optional[datetime]:
    if not date_str:
        return None
    try:
        import email.utils as eut
        dt = eut.parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None

def main(days: int = 40):
    env_file = os.getenv("ENV_FILE", "C:/Users/DMG15/Downloads/.env")
    load_dotenv(env_file)

    notion_token = os.getenv("NOTION_TOKEN")
    notion_db = os.getenv("NOTION_DATABASE_ID")
    if not notion_token or not notion_db:
        raise SystemExit(f"Missing NOTION_TOKEN or NOTION_DATABASE_ID in env (loaded from {env_file})")

    notion = Notion(notion_token, notion_db)
    
    # Debug: Check database schema
    print("Checking database schema...")
    schema = notion.get_database_schema()
    if schema:
        print("Database properties:")
        for prop_name, prop_info in schema.get("properties", {}).items():
            prop_type = prop_info.get("type", "unknown")
            print(f"  - {prop_name}: {prop_type}")
    else:
        print("Warning: Could not retrieve database schema")
    
    service = gmail_service()
    state = load_state()

    # 1) Sent applications
    sent = gmail_list_messages(service, SENT_QUERY_TEMPLATE.format(days=days), max_results=150)
    print(f"Found {len(sent)} sent application candidates")
    for item in sent:
        msg = gmail_get_message(service, item["id"])
        payload = msg.get("payload", {})
        headers = payload.get("headers", [])
        subject = parse_header(headers, "Subject") or ""
        to_header = parse_header(headers, "To") or ""
        date_header = parse_header(headers, "Date") or ""
        thread_id = msg.get("threadId")
        if thread_id in state["processed_threads"]:
            continue
        company = guess_company_from_recipients(to_header)
        applied_dt = email_date_to_datetime(date_header) or datetime.now(timezone.utc)
        thread_url = gmail_thread_link(thread_id)
        page_id = notion.query_by_thread(thread_id)
        props = notion_props_for_application(subject.strip(), company, applied_dt, thread_id, thread_url, source="Email", status="Applied")
        if page_id:
            notion.update_page(page_id, props)
            print(f"Updated Notion page for thread {thread_id}")
        else:
            created_page_id = notion.create_page(props)
            if created_page_id:
                print(f"Created Notion page for thread {thread_id}")
            else:
                print(f"Failed to create Notion page for thread {thread_id}")
                continue
        state["processed_threads"].append(thread_id)
        save_state(state)

    # 2) Replies & Acknowledgements
    for q, purpose in [(REPLY_QUERY_TEMPLATE.format(days=days), "REPLIES"),
                       (ACK_QUERY_TEMPLATE.format(days=days), "ACKS")]:
        msgs = gmail_list_messages(service, q, max_results=300)
        print(f"{purpose}: {len(msgs)} messages")
        for item in msgs:
            msg = gmail_get_message(service, item["id"])
            payload = msg.get("payload", {})
            headers = payload.get("headers", [])
            subject = parse_header(headers, "Subject") or ""
            from_header = parse_header(headers, "From") or ""
            date_header = parse_header(headers, "Date") or ""
            thread_id = msg.get("threadId")
            body_text = extract_plain_text(payload)
            thread_url = gmail_thread_link(thread_id)
            applied_dt = email_date_to_datetime(date_header) or datetime.now(timezone.utc)
            page_id = notion.query_by_thread(thread_id)

            if purpose == "ACKS" and not page_id:
                company, title = extract_company_and_title(subject, body_text)
                if not title:
                    title = subject.strip() or "(Unknown Role)"
                props = notion_props_for_application(title, company, applied_dt, thread_id, thread_url, source="Email", status="Applied", subject=subject)
                created_page_id = notion.create_page(props)
                if created_page_id:
                    print(f"Created Notion page from ACK thread {thread_id} ({from_header})")
                    state["processed_threads"].append(thread_id)   
                    save_state(state)
                else:
                    print(f"Failed to create Notion page from ACK thread {thread_id}")
                    continue
            else:
                if not page_id:
                    continue
                current_status = "Applied"
                new_status = bump_status_from_text(current_status, f"{subject}\n{body_text}")
                if new_status != current_status:
                    props = {"Status": {"select": {"name": new_status}}}
                    notion.update_page(page_id, props)
                    print(f"Bumped status to {new_status} for thread {thread_id} ({from_header})")

if __name__ == "__main__":
    main(days=int(os.getenv("LOOKBACK_DAYS", "14")))
