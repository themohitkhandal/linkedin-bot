"""
linkedin_auth.py — Run this ONCE to get your LinkedIn access token + person URN.
After running, copy the values printed at the end into your .env file.

Steps:
  1. Create a LinkedIn app at https://developer.linkedin.com
  2. Add "Sign In with LinkedIn using OpenID Connect" AND "Share on LinkedIn" products
  3. Set redirect URI to: http://localhost:8000/callback
  4. Fill CLIENT_ID and CLIENT_SECRET in .env
  5. Run: python linkedin_auth.py
"""

import os
import json
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, urlencode
import urllib.request
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID     = os.getenv("LINKEDIN_CLIENT_ID")
CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET")
REDIRECT_URI  = "http://localhost:8000/callback"
SCOPE         = "openid profile w_member_social"

auth_code_holder = {}


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        if "code" in params:
            auth_code_holder["code"] = params["code"][0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<h2>Authorization successful! Return to terminal.</h2>")
        else:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"<h2>Error: no code received.</h2>")

    def log_message(self, *args):
        pass  # Suppress server logs


def get_auth_url():
    params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPE,
        "state": "linkedin_bot_setup",
    }
    return f"https://www.linkedin.com/oauth/v2/authorization?{urlencode(params)}"


def exchange_code_for_token(code):
    data = urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }).encode()
    req = urllib.request.Request(
        "https://www.linkedin.com/oauth/v2/accessToken",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def get_person_urn(access_token):
    req = urllib.request.Request(
        "https://api.linkedin.com/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read())
    sub = data.get("sub")  # This is the person ID
    return f"urn:li:person:{sub}"


def main():
    if not CLIENT_ID or not CLIENT_SECRET:
        print("❌ Set LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET in your .env first.")
        return

    auth_url = get_auth_url()
    print(f"\n🔗 Opening LinkedIn authorization in your browser...")
    print(f"   If it doesn't open, visit:\n   {auth_url}\n")
    webbrowser.open(auth_url)

    print("⏳ Waiting for LinkedIn to redirect back...")
    server = HTTPServer(("localhost", 8000), CallbackHandler)
    while "code" not in auth_code_holder:
        server.handle_request()

    code = auth_code_holder["code"]
    print(f"✅ Got authorization code.\n")

    print("🔄 Exchanging code for access token...")
    token_data = exchange_code_for_token(code)
    access_token = token_data.get("access_token")
    expires_in   = token_data.get("expires_in", "N/A")

    print("👤 Fetching your LinkedIn Person URN...")
    person_urn = get_person_urn(access_token)

    print("\n" + "="*60)
    print("✅ SUCCESS! Add these to your .env file:\n")
    print(f"LINKEDIN_ACCESS_TOKEN={access_token}")
    print(f"LINKEDIN_PERSON_URN={person_urn}")
    print(f"\n⚠️  Token expires in {expires_in} seconds (~{int(expires_in)//86400} days)")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
