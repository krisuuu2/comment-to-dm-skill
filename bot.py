"""Comment on a reel -> DM with a button -> follow check -> link. Official Meta API, runs on Modal, no database.

Every minute `tick` does three things:
  1. poll_replies   reads the conversations: who tapped the button or wrote back? -> follow check -> link
  2. scan_comments  reads new comments on the reels listed in config.json -> queue
  3. process_queue  sends the first DM to the next person in the queue, at the pace in config.json
For 10 minutes after a DM or a tap it reads the conversations every few seconds, so the answer to a tap comes quickly.

Taps are read from the conversation on purpose. Meta apps made since October 2026 often never deliver the
"button tapped" webhook, and the conversation shows the tap within seconds.
A comment leaves the queue only after it was handled, so an error or a crash loses nobody.

    modal secret create comment-to-dm --from-dotenv .env --force
    modal deploy bot.py                      first time, and after every change in config.json
    modal run bot.py::status                 is everything connected, who is waiting, what went wrong
    modal run bot.py::backlog --days 3       also answer older comments (Meta allows 7 days at most)
    python test_bot.py                       the logic against a fake Instagram, sends nothing
"""
import functools
import html
import json
import os
import random
import re
import secrets
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
if not CONFIG.exists():
    CONFIG = HERE / "config.example.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))

for _url, _o in CFG["reels"].items():      # a typo here should stop the deploy, not the bot at 3 am
    if not re.search(r"/(?:reel|reels|p)/[^/?#]+", _url) or not str(_o.get("link", "")).startswith("https://"):
        raise SystemExit(f"config.json: {_url} needs a post address with /reel/ or /p/ in it, and a link that starts with https://")

app = modal.App("comment-to-dm")
image = (modal.Image.debian_slim(python_version="3.12").pip_install("requests", "fastapi")
         .add_local_file(str(CONFIG), "/root/config.json"))
secret = modal.Secret.from_name("comment-to-dm")
# a dry run has its own memory, so it never "uses up" a real comment
state = modal.Dict.from_name("comment-to-dm" + ("" if CFG["live"] else "-dry"), create_if_missing=True)
auth = modal.Dict.from_name("comment-to-dm-auth", create_if_missing=True)

API_VER = "v25.0"
PRIVATE_REPLY_DAYS = 7      # Meta: one private reply per comment, within 7 days
CHECKS_PER_MINUTE = 3       # follow checks count against the app's own budget, about 200 calls an hour on new apps
# "Too fast": app / user / page limits, private reply cap, and 2534001 = IG refuses more new conversations for now
LIMIT_CODES, LIMIT_SUBS = (4, 17, 32, 613, 80002, 80006), (2534001, 2534040)
ASK_WORD = re.compile(r"\b(prom?pts?|skills?|links?|codes?|repo|folder|guide|send|dm|pls|plz|please)\b", re.I)

# People do write "don't dm me": anything that sounds like a no, or like trolling, goes to a person
NO_WORD = re.compile(r"\b(don'?t|do not|not|never|no|nope|stop|minor|underage|number|mom|mum|wife|girlfriend)\b", re.I)


# ---------- small clients ----------
@functools.cache
def _session():
    import requests
    return requests.Session()


def _req(method, url, **kw):
    import requests
    for attempt in range(4):
        try:
            r = _session().request(method, url, timeout=30, **kw)
        except requests.RequestException as e:      # its text can contain the URL with the token: never pass it on
            if method == "GET" and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"{method} {url.split('/')[2]}: {type(e).__name__}") from None
        if r.status_code >= 500 and method == "GET" and attempt < 3:    # a repeated POST could send twice
            time.sleep(2 ** attempt)
            continue
        return r


class IGError(RuntimeError):
    def __init__(self, where, r):
        try:
            e = r.json()["error"]
        except (ValueError, KeyError, TypeError):
            e = {"message": r.text[:200]}
        self.code, self.sub = e.get("code"), e.get("error_subcode")
        self.rate_limited = r.status_code == 429 or self.code in LIMIT_CODES or self.sub in LIMIT_SUBS
        super().__init__(f"{where} -> {r.status_code} code {self.code}/{self.sub}: {e.get('message')}")


def me():
    a = auth.get("account")
    if not a:
        raise RuntimeError("Instagram is not connected yet: open the connect link (SETUP.md, step 8)")
    return a


def ig(method, path, token=None, **params):
    a = me()
    url = f"https://{'graph.facebook.com' if a['login'] == 'unified' else 'graph.instagram.com'}/{API_VER}/{path}"
    token = token or a["token"]
    r = (_req("GET", url, params={**params, "access_token": token}) if method == "GET"
         else _req("POST", url, json=params, headers={"Authorization": f"Bearer {token}"}))
    if not r.ok:
        raise IGError(f"{method} {path}", r)
    return r.json()


def pages(path, token=None, **params):
    after = {}
    while True:
        j = ig("GET", path, token, **params, **after)
        yield j.get("data", [])
        if not (j.get("paging") or {}).get("next"):
            return
        after = {"after": j["paging"]["cursors"]["after"]}


def inbox():
    """New apps: DMs are read and sent through the linked Page. As the account they use up the app's ~200 calls an hour."""
    a = me()
    return (a["page_id"], a["page_token"]) if a["login"] == "unified" else (a["id"], None)


def send(recipient, message):
    if not CFG["live"]:
        note("dry", f"would DM {recipient}: {json.dumps(message, ensure_ascii=False)[:300]}")
        return None
    node, token = inbox()
    return ig("POST", f"{node}/messages", token, recipient=recipient, message=message).get("recipient_id")


def button(text, title):
    return {"attachment": {"type": "template", "payload": {"template_type": "button", "text": text,
            "buttons": [{"type": "postback", "title": title, "payload": title}]}}}


def mine(x):
    f, a = x.get("from") or {}, me()
    return f.get("id") == a["id"] or (f.get("username") or "").lower() == a["username"].lower()


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp()


def note(kind, text):
    """Last 100 notes of each kind (dry / error / needs_you). `status` prints them."""
    state[f"log:{kind}"] = ((state.get(f"log:{kind}") or []) + [{"at": time.time(), "text": text}])[-100:]
    if kind != "dry":
        tok, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if tok and chat:
            _req("POST", f"https://api.telegram.org/bot{tok}/sendMessage", data={"chat_id": chat, "text": f"comment-to-dm, {kind}: {text}"[:4000]})


def refresh_token():
    """Older apps (Instagram login) get a 60-day token: renew it weekly. New apps get one that doesn't expire."""
    a = me()
    if a["login"] == "instagram" and time.time() - a["refreshed"] > 7 * 86400:
        r = _req("GET", "https://graph.instagram.com/refresh_access_token",
                 params={"grant_type": "ig_refresh_token", "access_token": a["token"]})
        if not r.ok:
            raise IGError("token refresh", r)
        auth["account"] = {**a, "token": r.json()["access_token"], "refreshed": time.time()}


def shortcode(url):
    m = re.search(r"/(?:reel|reels|p)/([^/?#]+)", url or "")
    return m and m[1]


def offer(permalink):
    code = shortcode(permalink)
    return next((o for url, o in CFG["reels"].items() if code and shortcode(url) == code), None)


def wants_it(text, o):
    """True = send the DM, False = a person should read it. Short comments ("prompt", "🔥") get the DM."""
    text, words = text.replace("\u2019", "'").strip(), [w.casefold() for w in o.get("words", [])]
    tag = re.match(r"@([\w.]+)", text)
    if NO_WORD.search(text) or tag and tag[1].lower() != CFG["username"].lstrip("@").lower():     # @someone = talking to another viewer
        return False
    asked = ASK_WORD.search(text) or any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text.casefold()) for w in words)
    return "?" not in text and (len(text.split()) <= 3 or bool(asked) and len(text.split()) <= 12) or text.strip(" ?!.").casefold() in words


# ---------- comments -> queue ----------
def scan_comments():
    now = time.time()
    if not state.get("start"):
        state["start"] = now        # comments from before the bot went live: only through `backlog`
    cutoff = max(state["start"], now - PRIVATE_REPLY_DAYS * 86400)
    counts, scanned = state.get("counts") or {}, state.get("scanned") or {}
    for m in ig("GET", f"{me()['id']}/media", fields="id,permalink,comments_count", limit=50)["data"]:
        if not offer(m.get("permalink")) or counts.get(m["id"]) == m.get("comments_count"):
            continue
        horizon = max(cutoff, scanned.get(m["id"], 0) - 300)
        found, answered, newest = [], set(), scanned.get(m["id"], 0)
        for page in pages(f"{m['id']}/comments", fields="id,text,timestamp,username,from,parent_id", limit=100):
            for c in page:          # newest first; our own replies are in the same flat list, with parent_id
                newest = max(newest, ts(c["timestamp"]))
                if mine(c):
                    answered.add(c.get("parent_id"))
                elif ts(c["timestamp"]) >= horizon:
                    found.append(c)
            if page and ts(page[-1]["timestamp"]) < horizon:
                break
        queue = state.get("queue") or []
        new = [c for c in found if c["id"] not in answered and not state.get(f"c:{c['id']}")]
        if new:
            state["queue"] = queue + [{"c": c, "m": m, "tries": 0, "due": 0} for c in new]
            for c in new:
                state[f"c:{c['id']}"] = "queued"
        counts[m["id"]], scanned[m["id"]] = m.get("comments_count"), newest
        state["counts"], state["scanned"] = counts, scanned


# ---------- queue -> first DM ----------
def slow_down(now):
    """Instagram said "too fast": 1 h break, then 2, 4, 8 h if it says so again within a day. Retrying sooner makes it worse."""
    hits = [t for t in state.get("limit_hits") or [] if now - t < 86400] + [now]
    state["limit_hits"] = hits
    state["pause_until"] = now + 3600 * min(8, 2 ** (len(hits) - 1))


def process_queue():
    """Newest comments first: those people are still in the app."""
    now, stop = time.time(), time.time() + 40
    if (state.get("pause_until") or 0) > now:
        return
    queue = sorted(state.get("queue") or [], key=lambda q: ts(q["c"]["timestamp"]), reverse=True)
    left, budget = list(queue), CFG["dms_per_minute"]
    try:
        for q in queue:
            if budget <= 0 or time.time() > stop:
                break
            if q["due"] > now:
                continue
            c = q["c"]
            if ts(c["timestamp"]) < now - PRIVATE_REPLY_DAYS * 86400:
                left.remove(q)
                continue
            try:
                budget -= handle_comment(q)
            except IGError as e:
                if e.code == 190:       # dead token: not this comment's fault
                    raise
                if e.rate_limited:
                    slow_down(now)
                    raise
                q["tries"] += 1
                q["due"] = now + 120 * 2 ** q["tries"]
                if q["tries"] >= 3:
                    note("needs_you", f"DM failed 3 times ({e}): {who(q)}")
                    left.remove(q)
                    state[f"c:{c['id']}"] = "done"
                if e.code in (3, 10, 200):      # maybe a missing permission: don't try everybody
                    raise
                continue
            except Exception:           # network: keep this comment, let the next one go first
                q["due"] = now + 300
                raise
            left.remove(q)
            state[f"c:{c['id']}"] = "done"
    finally:
        state["queue"] = left


def who(q):
    c = q["c"]
    return f"@{(c.get('from') or {}).get('username') or c.get('username', '?')} \"{(c.get('text') or '')[:200]}\" {q['m'].get('permalink', '')}"


def handle_comment(q):
    """-> True when a DM went out."""
    c, m, o = q["c"], q["m"], offer(q["m"].get("permalink"))
    uid, text = (c.get("from") or {}).get("id"), (c.get("text") or "").strip()
    if not o or state.get(f"u:{uid}:{m['id']}"):
        return False                    # one DM per person per reel, however many comments they leave
    if not wants_it(text, o):
        note("needs_you", who(q))
        return False
    t, fresh, rid = CFG["texts"], True, uid
    try:
        rid = send({"comment_id": c["id"]}, button(random.choice(t["first_dm"]), t["button"])) or uid
    except IGError as e:
        if e.code != 10900:             # 10900 = this comment already got its one private reply (ours or another tool's)
            raise
        fresh = False
    state[f"u:{uid}:{m['id']}"] = 1
    p = state.get(f"p:{rid}") or {"links": [], "asked": 0}
    if o["link"] not in p["links"]:
        p["links"].append(o["link"])
    p["last"] = time.time()             # only messages after this DM count as an answer
    state[f"p:{rid}"] = p
    state["fast_until"] = time.time() + 600
    if fresh and CFG["live"]:
        try:                            # after the DM, so "check your DMs" is never a lie
            ig("POST", f"{c['id']}/replies", message=random.choice(t["public_reply"]))
        except IGError as e:
            print(f"public reply: {e}")
    return True


# ---------- answers in DMs -> link ----------
def handle_reply(uid, p):
    if CFG["follow_first"] and not p["asked"]:
        if not ig("GET", uid, fields="is_user_follow_business").get("is_user_follow_business"):
            send({"id": uid}, button(CFG["texts"]["not_following_yet"], CFG["texts"]["button_again"]))
            state[f"p:{uid}"] = {**p, "asked": 1}
            return                      # one reminder; the next answer gets the link either way (a fresh follow shows up 20-70 s late)
    while p["links"]:
        send({"id": uid}, {"text": f"{CFG['texts']['link_dm']}\n{p['links'][0]}"[:1000]})
        p["links"].pop(0)
        state[f"p:{uid}"] = p           # a failure halfway must not resend the first link
    state.pop(f"p:{uid}")


def poll_replies():
    now = time.time()
    since = state.get("conv_since") or now
    todo = state.get("todo") or {}      # person -> {"due", "tries"}
    newest = since
    node, token = inbox()
    for page in pages(f"{node}/conversations", token, platform="instagram",
                      fields="updated_time,messages.limit(1){from,created_time}", limit=5):     # Meta needs 6 s for 5 of them, 8 s for 20
        for cv in page:
            newest = max(newest, ts(cv["updated_time"]))
            msg = ((cv.get("messages") or {}).get("data") or [{}])[0]
            uid = (msg.get("from") or {}).get("id")
            # the newest message is ours = you (or another tool) already answered: stay out
            if not uid or mine(msg) or ts(msg["created_time"]) <= since - 120:
                continue
            p = state.get(f"p:{uid}")
            if p and ts(msg["created_time"]) > p["last"]:
                state[f"p:{uid}"] = {**p, "last": ts(msg["created_time"])}
                todo[uid] = {"due": 0, "tries": 0}
                state["fast_until"] = now + 600
        if not page or ts(page[-1]["updated_time"]) < since - 120:
            break
    state["todo"] = todo                # saved before conv_since moves: nobody is lost if we crash below
    state["conv_since"] = newest
    if (state.get("dm_pause") or 0) > now:
        return
    checks = [t for t in state.get("checks") or [] if now - t < 60]
    try:
        for uid, t in list(todo.items()):
            if t["due"] > now:
                continue
            if len(checks) >= (CHECKS_PER_MINUTE if me()["login"] == "unified" else 50):
                break
            checks.append(now)
            state["checks"] = checks
            p = state.get(f"p:{uid}")
            try:
                if p:
                    handle_reply(uid, p)
                del todo[uid]
            except IGError as e:
                if e.rate_limited:
                    state["dm_pause"] = now + 900
                if e.code == 190 or e.rate_limited:
                    raise
                t["tries"] += 1
                t["due"] = now + 60 * 2 ** t["tries"]
                if t["tries"] >= 4:
                    del todo[uid]
                    note("needs_you", f"somebody asked for the link and it could not be sent (Instagram user {uid}): {e}")
    finally:
        state["todo"] = todo


# ---------- what runs on Modal ----------
def attempt(step):
    try:
        step()
        return True
    except Exception as e:
        msg, now = f"{step.__name__}: {e}", time.time()
        told = {m: t for m, t in (state.get("told") or {}).items() if now - t < 6 * 3600}
        if msg not in told:             # the same error once per 6 h, not every minute
            note("error", msg)
            state["told"] = {**told, msg: now}


@app.function(image=image, secrets=[secret], schedule=modal.Period(minutes=1), timeout=600, max_containers=1)
def tick():
    if not auth.get("account"):
        return                          # deployed, not connected yet
    end = time.time() + 54              # the next tick starts at 60 s
    for step in (refresh_token, poll_replies, scan_comments, process_queue):
        attempt(step)
    # only new apps: there the Page has its own large budget for reading DMs
    while me()["login"] == "unified" and time.time() < min(end, state.get("fast_until") or 0):
        time.sleep(4)
        if not attempt(poll_replies):
            state["fast_until"] = 0     # trouble: back to once a minute until the next DM or tap


@app.function(image=image, secrets=[secret])
def backlog(days: float = 3):
    """Also take unanswered comments from the last N days. They wait behind new comments, at the same pace."""
    days = min(days, PRIVATE_REPLY_DAYS)
    state["start"] = time.time() - days * 86400
    state["counts"], state["scanned"] = {}, {}
    print(f"Comments from the last {days:g} days join the queue within a minute.")


@app.function(image=image, secrets=[secret])
def status():
    now = time.time()
    ago = lambda t: f"{(now - t) / 60:.0f} min ago"
    print(f"mode: {'LIVE' if CFG['live'] else 'DRY RUN, nothing is sent'} · {CFG['dms_per_minute']} first DM(s) a minute · {len(CFG['reels'])} reel(s) in config.json")
    a = auth.get("account")
    if not a:
        url = modal.Function.from_name("comment-to-dm", "web").get_web_url()     # web.get_web_url() gives a temporary -dev address under `modal run`
        return print(f"NOT CONNECTED. Open: {url}/connect?key=<CONNECT_KEY from .env>")
    try:
        ig("GET", a["id"], fields="username")
        print(f"OK   connected as @{a['username']} ({a['login']} login)")
        media = ig("GET", f"{a['id']}/media", fields="id,permalink,comments_count", limit=50)["data"]
        full = max(media, key=lambda m: m.get("comments_count") or 0, default={})
        if full.get("comments_count"):
            seen = ig("GET", f"{full['id']}/comments", fields="id", limit=5)["data"]
            print("OK   Meta lets the bot read comments" if seen else
                  "FAIL a reel has comments and Meta returns none: publish the Meta app (SETUP.md, step 6) and accept the tester invite (step 7)")
        known = {shortcode(m.get("permalink")) for m in media}
        for url in CFG["reels"]:
            if shortcode(url) not in known:
                print(f"WARN not among your last 50 posts, check the address: {url}")
        node, token = inbox()
        convs = ig("GET", f"{node}/conversations", token, platform="instagram", limit=1)["data"]
        print("OK   Meta lets the bot read DMs" if convs else "WARN no conversations visible: normal on an account without DMs, otherwise accept the tester invite (step 7)")
    except (IGError, RuntimeError) as e:
        print(f"FAIL {e}")
        if "disabled access to Instagram Direct" in str(e):
            print("     Fix: in the Instagram app, on this account, switch on Allow access to messages (SETUP.md, step 2)")
    queue, pause = state.get("queue") or [], state.get("pause_until") or 0
    print(f"waiting for their first DM: {len(queue)} · tapped, link on its way: {len(state.get('todo') or {})}")
    if pause > now:
        print(f"PAUSED for {(pause - now) / 60:.0f} more min: Instagram said it was too fast. Nobody is lost, leave it alone.")
    for kind, title in (("error", "errors"), ("needs_you", "comments a person should answer"), ("dry", "what it would have sent")):
        rows = [r for r in state.get(f"log:{kind}") or [] if now - r["at"] < 3 * 86400]
        if rows:
            print(f"\n{title}, last 3 days ({len(rows)}):")
            for r in rows[-20:]:
                print(f"  {ago(r['at'])}: {r['text']}")


# ---------- the few web pages Meta asks for ----------
def login_url(base, nonce):
    env, back = os.environ, f"{base}/callback"
    if env.get("META_CONFIG_ID"):
        return "https://www.facebook.com/dialog/oauth?" + urllib.parse.urlencode({
            "client_id": env["META_APP_ID"], "config_id": env["META_CONFIG_ID"], "redirect_uri": back, "response_type": "code", "state": nonce})
    return "https://www.instagram.com/oauth/authorize?" + urllib.parse.urlencode({
        "client_id": env["META_APP_ID"], "redirect_uri": back, "response_type": "code", "state": nonce,
        "scope": "instagram_business_basic,instagram_business_manage_comments,instagram_business_manage_messages"})


def connect_account(base, code):
    """Login code -> token, saved in Modal. It never passes through your computer or your AI agent."""
    env, handle = os.environ, CFG["username"].lstrip("@").lower()
    app_keys = {"client_id": env["META_APP_ID"], "client_secret": env["META_APP_SECRET"], "redirect_uri": f"{base}/callback", "code": code}

    def ask(method, url, **kw):
        r = _req(method, url, **kw)
        if not r.ok:
            try:
                why = r.json()
                why = (why.get("error") or {}).get("message") if isinstance(why.get("error"), dict) else why.get("error_message")
            except ValueError:
                why = None
            raise RuntimeError(f"Meta refused the login: {why or r.status_code}")
        return r.json()

    if env.get("META_CONFIG_ID"):
        fb = f"https://graph.facebook.com/{API_VER}"
        token = ask("GET", f"{fb}/oauth/access_token", params=app_keys)["access_token"]
        head = {"Authorization": f"Bearer {token}"}
        accounts = ask("GET", f"{fb}/me/assigned_instagram_accounts", params={"fields": "id,username"}, headers=head).get("data", [])
        if not accounts:
            raise RuntimeError("Meta shared no Instagram account. The login configuration needs business_management (SETUP.md, step 5).")
        a = next((x for x in accounts if x.get("username", "").lower() == handle), None)
        if not a:
            raise RuntimeError(f"Meta shared another Instagram account, not @{handle} from config.json.")
        shared = ask("GET", f"{fb}/me/assigned_pages", params={"fields": "id,access_token,instagram_business_account", "limit": 100}, headers=head).get("data", [])
        page = next((x for x in shared if (x.get("instagram_business_account") or {}).get("id") == a["id"] and x.get("access_token")), None)
        if not page:
            raise RuntimeError("The Facebook Page linked to your Instagram was not shared. Log in again and pick it too: "
                               "without it Meta stops your DMs after about 200 calls an hour (SETUP.md, step 2).")
        found = {"login": "unified", "id": a["id"], "username": a["username"], "token": token, "page_id": page["id"], "page_token": page["access_token"]}
    else:
        short = ask("POST", "https://api.instagram.com/oauth/access_token", data={**app_keys, "grant_type": "authorization_code"})["access_token"]
        token = ask("GET", "https://graph.instagram.com/access_token",
                    params={"grant_type": "ig_exchange_token", "client_secret": env["META_APP_SECRET"], "access_token": short})["access_token"]
        a = ask("GET", f"https://graph.instagram.com/{API_VER}/me", params={"fields": "user_id,username", "access_token": token})
        if a["username"].lower() != handle:
            raise RuntimeError(f"You logged in as @{a['username']}, and config.json says @{handle}.")
        found = {"login": "instagram", "id": str(a["user_id"]), "username": a["username"], "token": token}
    auth["account"] = {**found, "refreshed": time.time()}
    return found["username"]


@app.function(image=image, secrets=[secret], max_containers=1)
@modal.asgi_app()
def web():
    from fastapi import FastAPI, Request
    from fastapi.responses import HTMLResponse, RedirectResponse
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    owner, mail = html.escape(CFG["username"].lstrip("@")), html.escape(CFG["contact_email"])
    page = lambda title, body, code=200: HTMLResponse(
        f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>{title}</title>"
        f"<body style='font:17px/1.6 system-ui;max-width:40rem;margin:3rem auto;padding:0 1rem'><h1>{title}</h1>{body}", code)
    base = lambda r: f"https://{r.url.netloc}"

    @site.get("/")
    @site.get("/privacy")
    def privacy():
        return page("Privacy", f"<p>This small app answers comments on the Instagram account @{owner}. When you comment on a post that offers a link, "
                    "it sends you one direct message. If you answer, it checks whether you follow the account and sends the link.</p>"
                    "<p>It uses your Instagram ID and username, your comment, and the time of your answer. The data is used only for that, "
                    "stays in the account owner's private storage at Modal, and is never sold or shared.</p>"
                    f"<p>Want your data deleted, or have a question? Write to {mail}.</p>")

    @site.get("/terms")
    def terms():
        return page("Terms", f"<p>The app sends the link you asked for, free and without any guarantee. Questions: {mail}.</p>")

    @site.get("/data-deletion")
    def deletion():
        return page("Data deletion", f"<p>Send your Instagram username to {mail} and your data will be deleted within 30 days.</p>")

    @site.get("/connect")
    def connect(request: Request, key: str = ""):
        if not secrets.compare_digest(key.encode(), os.environ["CONNECT_KEY"].encode()) or len(key) < 16:
            return page("Wrong key", "<p>Use the connect link with the CONNECT_KEY from your .env file.</p>", 403)
        nonce = secrets.token_urlsafe(24)
        auth["login_try"] = {"nonce": nonce, "at": time.time()}
        return RedirectResponse(login_url(base(request), nonce))

    @site.get("/callback")
    def callback(request: Request, code: str = "", state: str = "", error_description: str = ""):
        want = auth.get("login_try") or {}
        if not state or state != want.get("nonce") or time.time() - want["at"] > 1800:
            return page("Link expired", "<p>Open the connect link again.</p>", 403)
        auth.pop("login_try")
        if not code:
            return page("Not connected", f"<p>{html.escape(error_description or 'Meta sent no login code.')}</p>", 400)
        try:
            name = connect_account(base(request), code)
        except RuntimeError as e:
            return page("Not connected", f"<p>{html.escape(str(e))}</p>", 400)
        return page("Connected", f"<p>@{html.escape(name)} is connected. You can close this tab.</p>")

    return site
