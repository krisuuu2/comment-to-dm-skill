"""The bot's logic against a fake Instagram. No network, sends nothing. Run: python test_bot.py"""
import os
from datetime import datetime, timezone

os.environ.update(META_APP_ID="1", META_APP_SECRET="s", CONNECT_KEY="k" * 20)
os.environ.pop("TELEGRAM_TOKEN", None)
import bot as b

REQ, IG_CALL = b._req, b.ig
NOW = [1_800_000_000.0]
LINK = "https://x.y"
REEL = {"id": "M", "permalink": "https://www.instagram.com/reel/ABC/"}
OTHER = {"id": "O", "permalink": "https://www.instagram.com/reel/ZZZ/", "comments_count": 9}
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


class Resp:
    text = ""
    def __init__(self, status, body): self.status_code, self.ok, self.body = status, status < 400, body
    def json(self): return self.body


err = lambda code, sub=None: b.IGError("POST", Resp(400, {"error": {"code": code, "error_subcode": sub, "message": "x"}}))


class IG:
    """Comments and conversations newest first, paged like the real API."""
    def __init__(self):
        self.comments, self.convs, self.sent, self.public, self.fail, self.follows = [], [], [], [], {}, set()
        self.reads, self.nodes = [], []
    def comment(self, cid, user, text="prompt", age=0, parent=None):
        self.comments.append({"id": cid, "text": text, "timestamp": iso(NOW[0] - age), "from": {"id": user, "username": user}, "parent_id": parent})
        self.comments.sort(key=lambda c: c["timestamp"], reverse=True)
    def says(self, user):
        self.convs.insert(0, {"updated_time": iso(NOW[0]), "messages": {"data": [{"from": {"id": user}, "created_time": iso(NOW[0])}]}})
    def __call__(self, method, path, token=None, **p):
        if method == "POST":
            to = p.get("recipient")
            key = (to.get("comment_id") or to["id"]) if to else path
            if key in self.fail: raise err(*self.fail[key])
            if not to: self.public.append(path); return {}
            self.sent.append((key, p["message"])); self.nodes.append((path, token))
            return {"recipient_id": next((c["from"]["id"] for c in self.comments if c["id"] == key), key)}
        if path.endswith("/media"): return {"data": [{**REEL, "comments_count": len(self.comments)}, OTHER]}
        if path.endswith(("/comments", "/conversations")):
            self.reads.append(path)
            rows, i = (self.comments if path == "M/comments" else self.convs), int(p.get("after", 0))
            j = {"data": rows[i:i + p["limit"]]}
            if i + p["limit"] < len(rows): j["paging"] = {"next": "u", "cursors": {"after": str(i + p["limit"])}}
            return j
        return {"is_user_follow_business": path in self.follows}


def fresh(login="instagram", **cfg):
    fake = IG()
    b.CFG.update(live=True, dms_per_minute=4, follow_first=True, username="me", reels={REEL["permalink"]: {"link": LINK, "words": ["valley"]}})
    b.CFG.update(cfg)
    b.state, b.ig = {}, fake
    b.auth = {"account": {"login": login, "id": "ME", "username": "me", "token": "t", "page_id": "PAGE", "page_token": "pt", "refreshed": NOW[0] + 1e9}}
    b.time.time = lambda: NOW[0]
    tick()
    return fake


def tick(n=1):
    for _ in range(n):
        start = NOW[0]; b.tick.local(); NOW[0] = start + 60


def nap(seconds):
    NOW[0] += seconds
    while during_nap: during_nap.pop()()
during_nap = []         # what people do while the bot waits between two looks at the DMs
b.time.sleep = nap


dms = lambda f: [k for k, _ in f.sent]
texts = lambda f: [m.get("text") for _, m in f.sent]
log = lambda kind: b.state.get(f"log:{kind}") or []
GOT = f"{b.CFG['texts']['link_dm']}\n{LINK}"

# old and already answered comments are left alone; one DM per person per reel; reels outside config.json are never read
f = fresh(); f.comment("old", "u0", age=600); f.comment("done", "u1"); f.comment("r", "ME", parent="done")
f.comment("c", "u2"); f.comment("c2", "u2"); tick(3)
assert len(f.sent) == 1 and len(f.public) == 1 and dms(f)[0] in ("c", "c2"), f.sent
assert "O/comments" not in f.reads

# the pace holds: 250 comments in one minute all get exactly one DM, dms_per_minute at a time
f = fresh(dms_per_minute=1)
for i in range(250): f.comment(f"v{i}", f"w{i}")
for i in range(1, 6): tick(); assert len(f.sent) == i
b.CFG["dms_per_minute"] = 4; tick(70)
assert len(set(dms(f))) == len(f.sent) == 250 and not log("error"), len(f.sent)

# "too fast": 1 h break, then 2 h, then 4 h; nobody lost or blamed; the same error is told once
for bad in ((613, 2534040), (100, 2534001), (4,)):
    f = fresh(); f.comment("l", "u4"); f.fail["l"] = bad; tick()
    for hours in (1, 2, 4):
        assert round((b.state["pause_until"] - NOW[0] + 60) / 3600) == hours, (bad, hours)
        NOW[0] = b.state["pause_until"] + 1; tick()
    assert b.state["queue"][0]["tries"] == 0
    f.fail.clear(); NOW[0] = b.state["pause_until"] + 1; tick(); assert dms(f) == ["l"] and not b.state["queue"]

# a failed send says nothing in public and goes out later; a hopeless one is given up after 3 tries and blocks nobody
f = fresh(); f.comment("f", "u3"); f.fail["f"] = (1,); tick(2)
assert not f.sent and not f.public and len(b.state["queue"]) == 1
f.fail.clear(); tick(10); assert dms(f) == ["f"]
f = fresh(); f.comment("bad", "u5"); f.fail["bad"] = (10,); tick(); f.comment("good", "u6"); tick(40)
assert dms(f) == ["good"] and not b.state["queue"] and "failed 3 times" in log("needs_you")[0]["text"]

# dead token: nothing lost, one note
f = fresh(); f.comment("t", "u7"); f.fail["t"] = (190,); tick(30)
assert len(log("error")) == 1 and b.state["queue"][0]["tries"] == 0

# network trouble on one comment: the others go first, it goes out later
f = fresh(dms_per_minute=1); real = b.send
def flaky(to, msg):
    if to.get("comment_id") == "n1": raise RuntimeError("POST x: ReadTimeout")
    return real(to, msg)
f.comment("n0", "u30", age=1); f.comment("n1", "u31"); NOW[0] += 1; b.send = flaky; tick(3); assert dms(f) == ["n0"]
b.send = real; tick(6); assert dms(f) == ["n0", "n1"]

# follower taps -> the link, once
f = fresh(); f.comment("a", "u9"); tick(); f.follows.add("u9"); f.says("u9"); tick(5)
assert texts(f)[1:] == [GOT] and "p:u9" not in b.state

# never follows, or Instagram shows the follow late: one reminder at once, the second answer gets the link anyway
f = fresh(); f.comment("a", "u9"); tick(); f.says("u9"); tick(); assert len(f.sent) == 2
tick(6); assert len(f.sent) == 2 and "attachment" in f.sent[1][1]
f.says("u9"); tick(3); assert texts(f)[2:] == [GOT]

# follow_first off: the link right after the tap
f = fresh(follow_first=False); f.comment("a", "u9"); tick(); f.says("u9"); tick(); assert texts(f)[1:] == [GOT]

# you already answered in the thread -> the bot stays out
f = fresh(); f.comment("a", "u9"); tick(); f.follows.add("u9"); f.says("u9")
f.convs[0]["messages"]["data"].insert(0, {"from": {"id": "other-id", "username": "me"}, "created_time": iso(NOW[0])}); tick(3); assert len(f.sent) == 1

# link send fails -> retried; private reply already used by another tool -> no second DM, but an answer still gets the link
f = fresh(); f.comment("a", "u9"); tick(); f.follows.add("u9"); f.says("u9"); f.fail["u9"] = (1,); tick(); f.fail.clear(); tick(5)
assert dms(f) == ["a", "u9"]
f = fresh(); f.comment("m", "u10"); f.fail["m"] = (10900,); tick(); assert not f.sent and not f.public
f.follows.add("u10"); f.says("u10"); tick(2); assert texts(f) == [GOT]

# a reel added later: its comments since the bot went live still get the DM
f = fresh(reels={}); f.comment("n", "x"); tick(3); assert not f.sent
b.CFG["reels"] = {"https://instagram.com/someone/reel/ABC/?igsh=1": {"link": LINK}}; tick(2); assert dms(f) == ["n"]

# who gets the DM and who needs a person
o = {"link": LINK, "words": ["valley"]}
for text, yes in (("Prompt", 1), ("🔥", 1), ("VALLEY please, this is great", 1), ("could you send me the link", 1), ("valley?", 1),
                  ("does the link work on Mac?", 0), ("how?", 0), ("@me prompt please", 1),
                  ("Dont dm me, im underage", 0), ("don\u2019t dm me", 0), ("Please send me your mom's number", 0), ("@friend send this to dad", 0), ("I tried this and it was a complete waste of time", 0)):
    assert b.wants_it(text, o) == bool(yes), text
f = fresh(); f.comment("q", "u11", "how does it work with blender?"); tick(3); assert not f.sent and "blender" in log("needs_you")[0]["text"]

# backlog takes older unanswered comments, not the answered ones, never beyond 7 days
f = fresh(); f.comment("o1", "u13", age=86400); f.comment("o2", "u14", age=86400); f.comment("r", "ME", age=80000, parent="o2")
f.comment("o3", "u15", age=9 * 86400); tick(2); assert not f.sent
b.backlog.local(days=30); tick(3); assert dms(f) == ["o1"]

# new apps: DMs go through the Page with its token, and follow checks are rationed
f = fresh("unified"); f.comment("a", "u9"); tick(); assert f.nodes == [("PAGE/messages", "pt")]
f = fresh("unified", dms_per_minute=9)
for i in range(9): f.comment(f"k{i}", f"s{i}"); f.follows.add(f"s{i}")
tick()
for i in range(9): f.says(f"s{i}")
got = lambda: texts(f).count(GOT)
tick(); assert got() == 3; tick(2); assert got() == 9
f = fresh(); f.comment("a", "u9"); tick(); assert f.nodes == [("ME/messages", None)]

# new apps: a tap is answered within seconds, in the same minute; trouble while reading fast = back to once a minute
f = fresh("unified"); f.comment("a", "u9"); f.follows.add("u9"); t0 = NOW[0]; at = []
during_nap.append(lambda: f.says("u9")); real = b.send
b.send = lambda to, msg: (at.append(NOW[0] - t0), real(to, msg))[1]
tick(); b.send = real; assert texts(f)[1:] == [GOT] and at[-1] < 10 and "PAGE/conversations" in f.reads, at
n = len(f.reads); NOW[0] += 900; tick(); assert len(f.reads) - n == 1      # nobody around: one look a minute
f = fresh("unified"); f.comment("a", "u9"); real = b.poll_replies; looks = []
def broken():
    looks.append(1)
    if len(looks) > 1: raise RuntimeError("x")
broken.__name__ = "poll_replies"; b.poll_replies = broken; tick(); b.poll_replies = real
assert len(looks) == 2 and len(log("error")) == 1

# dry run posts nothing and says what it would do
f = fresh(live=False); f.comment("d", "u16"); tick(2); assert not f.sent and not f.public and "would DM" in log("dry")[0]["text"]

# a network blip on a GET is retried quietly, a POST is never repeated, and no error text holds the token
import requests
b.time.sleep = lambda s: None
class Net:
    def __init__(self, fails): self.n, self.fails = 0, fails
    def request(self, *x, **k):
        self.n += 1
        if self.n <= self.fails: raise requests.ReadTimeout("https://x/?access_token=SECRET")
        return Resp(200, {})
for method, fails, calls, ok in (("GET", 1, 2, True), ("GET", 9, 4, False), ("POST", 1, 1, False)):
    net = Net(fails); b._session = lambda: net
    try: REQ(method, "https://x.y/z"); got_it = True
    except RuntimeError as e: got_it = False; assert "SECRET" not in str(e)
    assert (net.n, got_it) == (calls, ok), (method, net.n)

# connecting: right host and account per login type, clear refusals
def meta(**answers):
    calls = []
    def req(method, url, **k):
        calls.append(url)
        return next(Resp(200, v) for part, v in answers.items() if part in url)
    b._req = req
    return calls
def refused(word):
    try: b.connect_account("https://h", "code")
    except RuntimeError as e: assert word in str(e), e; return
    raise AssertionError(f"should be refused: {word}")
b.auth = {}; b.CFG["username"] = "@Me"; os.environ["META_CONFIG_ID"] = "7"
acc, pg = {"data": [{"id": "9", "username": "me"}]}, {"data": [{"id": "P", "access_token": "pt", "instagram_business_account": {"id": "9"}}]}
meta(oauth={"access_token": "t"}, assigned_instagram={"data": []}); refused("business_management")
meta(oauth={"access_token": "t"}, assigned_instagram={"data": [{"id": "9", "username": "someone"}]}); refused("another Instagram")
meta(oauth={"access_token": "t"}, assigned_instagram=acc, assigned_pages={"data": []}); refused("Page")
assert not b.auth
meta(oauth={"access_token": "t"}, assigned_instagram=acc, assigned_pages=pg); b.connect_account("https://h", "c")
assert b.auth["account"]["page_token"] == "pt" and b.auth["account"]["login"] == "unified"
assert b.login_url("https://h", "n").startswith("https://www.facebook.com/dialog/oauth?") and "config_id=7" in b.login_url("https://h", "n")
b.ig = IG_CALL; calls = meta(graph={}); b.ig("GET", "x"); assert calls[0].startswith("https://graph.facebook.com/")
os.environ["META_CONFIG_ID"] = ""
meta(**{"api.instagram.com": {"access_token": "s"}, "graph.instagram.com/access_token": {"access_token": "L"}, "/me": {"user_id": 5, "username": "me"}})
b.connect_account("https://h", "c"); assert b.auth["account"]["id"] == "5" and b.auth["account"]["token"] == "L"
calls = meta(graph={}); b.ig("GET", "x"); assert calls[0].startswith("https://graph.instagram.com/")
print("OK")
