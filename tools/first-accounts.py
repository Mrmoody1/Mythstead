#!/usr/bin/env python3
"""Sets up the first account in each app, so buyers don't have to visit six setup pages.

    python3 first-accounts.py navidrome  URL
    python3 first-accounts.py jellyfin   URL MEDIA_DIR KEY_FILE
    python3 first-accounts.py actual     URL
    python3 first-accounts.py ghostfolio URL           (prints the security token as  TOKEN <token>)
    python3 first-accounts.py clio       URL MEDIA_DIR

The username and password come from the environment (MYTHSTEAD_USER, MYTHSTEAD_PASS), never the command line,
and are never written to disk. Each step only acts on an app that has no account yet, so it's safe to run
again: an app that's already set up is left alone (exit code 3).
Exit codes: 0 done, 3 already set up, 1 failed.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

USER = os.environ.get("MYTHSTEAD_USER", "")
PASS = os.environ.get("MYTHSTEAD_PASS", "")
ALREADY = 3


def call(method, url, body=None, headers=None, form=False, timeout=30):
    h = dict(headers or {})
    data = None
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode(); h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            data = json.dumps(body).encode(); h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        t = r.read()
    try:
        return json.loads(t) if t else {}
    except ValueError:
        return {"_text": t.decode(errors="replace")}


def wait_for(url, seconds=120):
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=5).read(); return True
        except urllib.error.HTTPError:
            return True                      # it answered, even if with an error page
        except Exception:
            time.sleep(2)
    return False


def navidrome(url):
    if not wait_for(url + "/ping"):
        print("Navidrome isn't answering"); return 1
    try:
        call("POST", url + "/auth/createAdmin", {"username": USER, "password": PASS})
        print("Music account made"); return 0
    except urllib.error.HTTPError as e:
        if e.code == 403:
            print("Music already has an account (kept)"); return ALREADY
        print(f"Navidrome said no ({e.code})"); return 1


JF_AUTH = 'MediaBrowser Client="Mythstead", Device="installer", DeviceId="mythstead-installer", Version="1"'


def jellyfin(url, media, keyfile):
    if not wait_for(url + "/System/Info/Public", 600):
        print("Jellyfin isn't answering"); return 1
    info = call("GET", url + "/System/Info/Public")
    made = False
    if not info.get("StartupWizardCompleted"):
        lang = (os.environ.get("LANG") or "en_GB").split(".")[0]      # en_GB
        country = lang.split("_")[1] if "_" in lang else "GB"
        call("POST", url + "/Startup/Configuration", {"UICulture": lang.replace("_", "-"), "MetadataCountryCode": country,
                                                      "PreferredMetadataLanguage": lang.split("_")[0]})
        call("GET", url + "/Startup/User")                              # makes the first user exist
        call("POST", url + "/Startup/User", {"Name": USER, "Password": PASS})
        call("POST", url + "/Startup/RemoteAccess", {"EnableRemoteAccess": True})
        call("POST", url + "/Startup/Complete")
        made = True
    # Sign in (works only if it's our account, so an existing install with another login is left alone)
    try:
        auth = call("POST", url + "/Users/AuthenticateByName", {"Username": USER, "Pw": PASS},
                    headers={"Authorization": JF_AUTH})
    except urllib.error.HTTPError:
        print("Films already has an account (kept)"); return ALREADY
    h = {"Authorization": JF_AUTH + f', Token="{auth["AccessToken"]}"'}
    have = {f.get("Name") for f in call("GET", url + "/Library/VirtualFolders", headers=h) or []}
    for name, kind, sub in (("Movies", "movies", "movies"), ("Shows", "tvshows", "shows")):
        if name not in have:
            q = urllib.parse.urlencode({"name": name, "collectionType": kind, "paths": os.path.join(media, sub), "refreshLibrary": "true"})
            call("POST", url + "/Library/VirtualFolders?" + q, {"LibraryOptions": {"PathInfos": [{"Path": os.path.join(media, sub)}]}}, headers=h)
    # A key so the films inbox can tell Jellyfin about new films straight away
    if not os.path.exists(keyfile):
        k = call("POST", url + "/Auth/Keys?app=" + urllib.parse.quote("Mythstead inbox"), headers=h)
        key = k.get("AccessToken")
        if not key:
            items = call("GET", url + "/Auth/Keys", headers=h).get("Items", [])
            key = next((i["AccessToken"] for i in items if i.get("AppName") == "Mythstead inbox"), None)
        if key:
            os.makedirs(os.path.dirname(keyfile), exist_ok=True)
            fd = os.open(keyfile, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(key + "\n")
    print("Films account made, with Movies and Shows libraries" if made else "Films libraries checked")
    return 0 if made else ALREADY


def actual(url):
    if not wait_for(url + "/account/needs-bootstrap"):
        print("Budget isn't answering"); return 1
    if call("GET", url + "/account/needs-bootstrap").get("data", {}).get("bootstrapped"):
        print("Budget already has a password (kept)"); return ALREADY
    r = call("POST", url + "/account/bootstrap", {"password": PASS})
    if r.get("status") != "ok":
        print("Budget said no: " + str(r)[:120]); return 1
    print("Budget password set"); return 0


def ghostfolio(url):
    if not wait_for(url + "/api/v1/health", 180):
        print("Investments isn't answering"); return 1
    try:
        r = call("POST", url + "/api/v1/user", {})
    except urllib.error.HTTPError as e:
        if e.code == 403:
            print("Investments already has an account (sign-ups are closed)"); return ALREADY
        print(f"Investments said no ({e.code}); open it and click Get started instead"); return 1
    if r.get("role") != "ADMIN":
        print("Investments already had an account; this new one isn't the admin, so set it up by hand"); return 1
    print("TOKEN " + r["accessToken"])
    try:   # nobody else can sign up now
        call("PUT", url + "/api/v1/admin/settings/IS_USER_SIGNUP_ENABLED", {"value": "false"},
             headers={"Authorization": "Bearer " + r["authToken"]})
    except urllib.error.HTTPError as e:
        print(f"Couldn't close sign-ups ({e.code}): avatar → Admin Control → Settings → turn off User sign up"); return 0
    return 0


def clio(url, media):
    if not wait_for(url + "/status"):
        print("Clio isn't answering"); return 1
    if call("GET", url + "/status").get("isInit"):
        print("Books already has an account (kept)"); return ALREADY
    call("POST", url + "/init", {"newRoot": {"username": USER, "password": PASS}})
    try:   # libraries, best effort: the folders are mounted at /audiobooks, /ebooks, /podcasts
        u = call("POST", url + "/login", {"username": USER, "password": PASS}).get("user", {})
        tok = u.get("accessToken") or u.get("token")
        h = {"Authorization": "Bearer " + tok}
        for name, folder, kind in (("Audiobooks", "/audiobooks", "book"), ("E-books", "/ebooks", "book"), ("Podcasts", "/podcasts", "podcast")):
            call("POST", url + "/api/libraries", {"name": name, "folders": [{"fullPath": folder}], "mediaType": kind}, headers=h)
        print("Books account made, with Audiobooks, E-books and Podcasts libraries")
    except Exception:
        print("Books account made (add the libraries in Settings → Libraries)")
    return 0


def main():
    if len(sys.argv) < 3 or not USER or not PASS:
        print(__doc__); return 1
    what, url = sys.argv[1], sys.argv[2].rstrip("/")
    try:
        if what == "navidrome": return navidrome(url)
        if what == "jellyfin": return jellyfin(url, sys.argv[3], sys.argv[4])
        if what == "actual": return actual(url)
        if what == "ghostfolio": return ghostfolio(url)
        if what == "clio": return clio(url, sys.argv[3])
    except urllib.error.HTTPError as e:
        print(f"{what} said no ({e.code})"); return 1
    except Exception as e:
        print(f"{what}: {e}"); return 1
    print(__doc__); return 1


if __name__ == "__main__":
    sys.exit(main())
