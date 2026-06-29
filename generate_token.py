"""One-time-per-day helper to generate an Upstox access token.

Run:  python generate_token.py
It prints a login URL. Log in, approve, then copy the `code` from the
redirected URL and paste it back here. The token is written into your .env.
"""
import re
import sys
import webbrowser
from urllib.parse import urlencode

import requests

import config

AUTH_URL = "https://api.upstox.com/v2/login/authorization/dialog"
TOKEN_URL = "https://api.upstox.com/v2/login/authorization/token"


def main():
    if not config.API_KEY or not config.API_SECRET:
        raise SystemExit("Set UPSTOX_API_KEY and UPSTOX_API_SECRET in .env first.")

    params = {
        "client_id": config.API_KEY,
        "redirect_uri": config.REDIRECT_URI,
        "response_type": "code",
    }
    login_url = f"{AUTH_URL}?{urlencode(params)}"

    # If the redirected URL / code is passed as an argument, skip the prompt.
    # This lets the two-step flow work in non-interactive shells:
    #   1) python generate_token.py            -> prints the login URL
    #   2) python generate_token.py "<url>"    -> exchanges the code for a token
    if len(sys.argv) > 1:
        pasted = sys.argv[1].strip()
    else:
        print("\n1) Open this URL and log in to Upstox:\n")
        print("   " + login_url + "\n")
        try:
            webbrowser.open(login_url)
        except Exception:
            pass
        print("2) After approving, your browser is redirected to your redirect URI")
        print("   with ?code=XXXX in the address bar.")
        print("   Then run:  python generate_token.py \"<paste the full redirected URL>\"\n")
        try:
            pasted = input("Or paste it here now: ").strip()
        except EOFError:
            raise SystemExit("\nNon-interactive shell detected. Re-run with the URL as an "
                             "argument:\n  python generate_token.py \"<redirected URL>\"")

    match = re.search(r"code=([^&]+)", pasted)
    code = match.group(1) if match else pasted

    resp = requests.post(TOKEN_URL, headers={
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    }, data={
        "code": code,
        "client_id": config.API_KEY,
        "client_secret": config.API_SECRET,
        "redirect_uri": config.REDIRECT_URI,
        "grant_type": "authorization_code",
    }, timeout=30)
    resp.raise_for_status()
    token = resp.json()["access_token"]

    _write_env_token(token)
    print("\n✓ Access token saved to .env. You can now run:  python main.py")


def _write_env_token(token):
    lines, found = [], False
    try:
        with open(".env") as fh:
            for line in fh:
                if line.startswith("UPSTOX_ACCESS_TOKEN="):
                    lines.append(f"UPSTOX_ACCESS_TOKEN={token}\n")
                    found = True
                else:
                    lines.append(line)
    except FileNotFoundError:
        pass
    if not found:
        lines.append(f"UPSTOX_ACCESS_TOKEN={token}\n")
    with open(".env", "w") as fh:
        fh.writelines(lines)


if __name__ == "__main__":
    main()
