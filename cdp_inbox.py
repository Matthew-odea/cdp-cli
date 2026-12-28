"""The codes and links sites send while you sign in. From Mail and Messages on a Mac, from Thunderbird's inboxes on Linux and Windows, and
everywhere from the IMAP inboxes named in the config file. Nothing is marked as read, and nothing here prints or logs a message."""
import contextlib, email, email.policy, email.utils, glob, html, imaplib, itertools, os, re, sqlite3, ssl, subprocess, time, urllib.parse
import cdp_host, cdp_secrets

MAIL = os.path.expanduser("~/Library/Mail")
TEXTS = os.path.expanduser("~/Library/Messages/chat.db")
THUNDERBIRD = [os.path.join(os.environ.get("APPDATA", ""), "Thunderbird", "Profiles")] if cdp_host.WINDOWS else [
    os.path.expanduser(p) for p in ("~/.thunderbird", "~/snap/thunderbird/common/.thunderbird", "~/.var/app/org.mozilla.Thunderbird/.thunderbird")]


def _host(url):
    """The host a browser would open, or "". A browser takes a \\ for a /, so evil.test\\@shop.com is evil.test."""
    if re.search("[ßẞς\u1806\u200c\u200d]", url):  # Python and browsers disagree on the address these make
        return ""
    try:
        parts = urllib.parse.urlparse(url.strip().replace("\\", "/"))
        host = (parts.hostname or "").encode("idna").decode()
    except ValueError:
        return ""
    bad = "[" in parts.netloc and ":" not in host  # only a number can stand in brackets, which older Pythons don't check
    return host.removeprefix("www.").rstrip(".") if re.fullmatch(r"[a-z0-9._:-]+", host) and not bad else ""


def _within(host, sites):
    return any(host == s or host.endswith("." + s) for s in sites if s)


# Addresses whose subdomains belong to different people
SHARED = ("github.io", "gitlab.io", "pages.dev", "workers.dev", "vercel.app", "netlify.app", "herokuapp.com", "web.app", "firebaseapp.com", "azurewebsites.net",
          "cloudfront.net", "onrender.com", "fly.dev", "myshopify.com", "blogspot.com", "wordpress.com", "tumblr.com", "webflow.io", "notion.site", "weebly.com", "squarespace.com", "neocities.org", "carrd.co",
          "ngrok.io", "ngrok-free.app")
# Sites whose emails come from another address
SENDS = {"live.com": "microsoft.com", "microsoftonline.com": "microsoft.com", "outlook.com": "microsoft.com", "office.com": "microsoft.com"}


def _own(site):
    """The part of an address its owner registered: login.figma.com -> figma.com"""
    parts = site.split(".")
    country = len(parts[-1]) == 2 and parts[-2:-1] and parts[-2] in ("co", "com", "org", "net", "ac", "edu", "gov", "govt", "gouv", "go", "or", "ne")
    return ".".join(parts[-3 if country or ".".join(parts[-2:]) in SHARED else -2:])


def _covers(name, host):
    """Whether what is stored for the address `name` may be typed on `host`: there, or on an address under it that has the same owner."""
    name = name.lower().removeprefix("www.")
    return host == name or "." in name and _within(host, [name]) and _own(host) == _own(name)


def _raw(mail, name):
    """A header as it was sent, or "" if it is too long to be a real one, since those can take seconds to read."""
    raw = " ".join(str(v) for k, v in mail.raw_items() if k.lower() == name).strip()
    return raw if len(raw) < 2000 else ""


def _from(raw, own):
    """Whether an email's From line is the site's. Every address in it has to be, as the words before the real one can say anything."""
    domains = re.findall(r"""@([\w.-]+)(?=[\s<>()\[\],;"']|$)""", raw.lower())
    return bool(domains) and raw.count("@") == len(domains) and all(_within(d, own) for d in domains)


def _says(site, text):
    """Whether a text has this address in it, and not as a part of a longer one."""
    return re.search(rf"(?<![\w-]){re.escape(site)}(?![\w-]|\.\w)", text, re.I)


CODE = re.compile(r"(?<![\w.#/-])(?:[A-Z]-)?(\d{3}[ -]\d{3}|(?<![A-Z]{2} )\d{5}|\d{4}|\d{6,8}|[A-Z0-9]{3,4}-[A-Z0-9]{3,4}|(?=\d*[A-Z])(?=[A-Z]*\d)[A-Z0-9]{5,8})(?![\w/-])")


def _code(text):
    """The code in a message: whatever looks like one and stands nearest to a word for it."""
    text = re.sub(r"\s+", " ", text)[:20_000]
    words = [m.start() for m in re.finditer(r"\b(code|passcode|pin|otp|password|verification|verify)\b", text, re.I)]
    found = [(min(abs(m.start() - w) for w in words), m[1]) for m in CODE.finditer(text) if words and not re.fullmatch(r"(19|20)\d\d", m[1])]
    if not found or min(found)[0] > 150:
        return ""
    best = min(found)[1]
    return re.sub(r"\D", "", best) if re.fullmatch(r"[\d -]+", best) else best


def _link(page, sites, trusted):
    """The sign-in link in an email: on the site itself, or anywhere if the site sent the email."""
    for url, label in re.findall(r"""<a\b[^<>]*?href=["']([^"'<>]+)["'][^<>]*>(.{0,3000}?)</a>""", page, re.I | re.S) + [(u, u) for u in re.findall(r"""(?<!["'=(])https://[^\s<>"']+""", page)]:
        url, label = html.unescape(url), re.sub(r"<[^>]+>|\s+", " ", label)
        if (url.startswith("https://") and (trusted or _within(_host(url), sites)) and not re.search(r"unsubscribe|privacy|terms|help|support", label + url, re.I)
                and re.search(r"(sign|log)[ _-]?in|verif|confirm|magic|continue|activate|token|auth", label + " " + url, re.I)):
            return url


def arrived(sites, since, only=False):
    """(id, code, link) for each email and text from these sites since then, newest first in each inbox. A site's name will do, and so will a
    text that names none, unless `only` those with one of these addresses are wanted: a name can be another site's too."""
    own = {_own(s) for s in sites if s}
    own |= {SENDS[o] for o in own if o in SENDS}
    names = [] if only else [o.split(".")[0] for o in own]
    for key, sender, mail in itertools.chain(_mail_app(since) if cdp_host.MAC else _thunderbird(since), _imap(since)):
        with contextlib.suppress(Exception):  # one email nobody can read must not hide the next
            found = _read(mail, own, names, sender)
            if found:
                yield _raw(mail, "message-id") or key, *found
    if cdp_host.MAC:
        rows = _rows(TEXTS, "select ROWID, text, attributedBody from message where is_from_me = 0 and date >= ? order by date desc limit 20", int((since - 978307200) * 1e9))
        texts = [(n, text or _body(body or b"")) for n, text, body in rows]
        squash = lambda x: re.sub(r"[\W_]", "", x.lower())
        named = lambda text: any(squash(x) in squash(text) if len(x) > 3 else re.search(rf"\b{re.escape(x)}\b", text, re.I) for x in names)
        world = lambda site: re.sub(r"\.com?\.[a-z]{2}$", ".com", site)  # what shop.com.au sends can say shop.com
        for n, text in sorted(texts, key=lambda t: not named(t[1])):  # the ones that name the site first
            # the last line can say which site a code is for: "@shop.com #123456"
            meant = re.search(r"^@([\w.-]+) #", text, re.M)
            if meant:
                fits = _own(meant[1].lower()) in own or not only and world(_own(meant[1].lower())) in map(world, own)
            else:
                fits = any(_says(o, text) for o in own) if only else named(text) or not re.search(PAYS, text, re.I)
            if fits:
                yield f"text {n}", _code(text), None


PAYS = r"\b(bank|card|pay(ing|ment)?|transfer|transaction|purchase|withdraw(al)?|approve)\b"
PLAIN = ("code", "login", "account", "verify", "secure", "security", "mail", "email")  # words any subject can have, and some sites are called


def _read(mail, own, names, sender):
    """The code and the link in an email, or None if it has neither for this site."""
    raw = _raw(mail, "from")
    header, subject = str(mail["from"]) if raw else "", str(mail["subject"]) if _raw(mail, "subject") else ""
    page = "\n".join(p.get_content() for p in mail.walk() if p.get_content_type() in ("text/html", "text/plain"))[:150_000]
    text = subject + " \n " + html.unescape(re.sub(r"<(style|script|head)\b.*?(</\1>|\Z)|<[^<>]*>", " ", page, flags=re.I | re.S))
    trusted = _from(raw, own) if sender is None else _within(sender.rpartition("@")[2].lower(), own)
    # by its full address, or by its name in the subject or the sender's. Neither a name in the text nor a link proves anything: "Hey" is a
    # greeting and hey.com, and many emails end in links to other sites
    words = re.sub(r"https?://\S+", " ", f"{header} {text}")
    about = (trusted or any(_says(o, words) for o in own)
             or any(len(x) > 3 and x not in PLAIN and re.search(rf"\b{re.escape(x)}\b", f"{header} {subject}", re.I) for x in names))
    found = _code(text) if about else "", _link(page, own, trusted)
    return found if any(found) else None


def wake():
    """Have Mail open and looking for new mail now, not at its next turn a minute or two away. The other inboxes need no help.
    shortcut: English menu names, and only from an app that may use System Events. Otherwise mail just takes longer."""
    if not cdp_host.MAC:
        return
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if subprocess.run(["pgrep", "-x", "Mail"], capture_output=True).returncode:
            subprocess.run(["open", "-gj", "-a", "Mail"])  # hidden, behind everything: mail only arrives while it is open
        # its menu can be used from behind, without focus
        subprocess.run(["osascript", "-e", 'tell application "System Events" to tell process "Mail" to click menu item "Get All New Mail" of menu 1 of menu bar item "Mailbox" of menu bar 1'],
                       capture_output=True, timeout=10)


def readable():
    """Whether there is an inbox to wait for: on a Mac always, elsewhere one that didn't fail when it was last read."""
    return cdp_host.MAC or bool(_inboxes()) or any(box not in _WHY for box in _boxes())


def why_none():
    """One sentence on why nothing may have come, or "" if everything could be read."""
    if _WHY:
        return next(iter(_WHY.values()))
    if cdp_host.MAC:
        if not _rows(TEXTS, "select 1 from message limit 1"):
            return "Mail and Messages can't be read from the app this was started in: it needs Full Disk Access in System Settings"
        if not _rows(TEXTS, "select 1 from message where service <> 'iMessage' limit 1"):
            return "Texts don't reach this Mac: on the iPhone, Settings > Apps > Messages > Text Message Forwarding turns that on"
    elif not _boxes() and not _inboxes():
        return (f'No inbox is set up: add "imap": [{{"host": "imap.example.com", "user": "you@example.com"}}] to {cdp_host.CONFIG_FILE}, '
                f"and store its password in the {cdp_secrets.store()} under the host's name")
    return ""


# Mail and Messages

def _mail_app(since):
    """(id, sender, email) from what Mail keeps on this Mac."""
    # V10 and so on: the number goes up with some versions of macOS
    root = max(glob.glob(f"{MAIL}/V[0-9]*"), key=lambda p: int(re.match(r"\d+", os.path.basename(p)[1:])[0]), default=MAIL)
    for n, sender in _rows(f"{root}/MailData/Envelope Index", "select m.ROWID, a.address from messages m join addresses a on a.ROWID = m.sender "
                           "where m.date_received >= ? order by m.date_received desc, m.ROWID desc limit 40", since):
        at = f"Data/{'/'.join(reversed(str(n // 1000)))}/Messages/{n}.*emlx"
        for path in (glob.glob(f"{root}/*/*.mbox/*/{at}") + glob.glob(f"{root}/*/*.mbox/*.mbox/*/{at}"))[:1]:
            with contextlib.suppress(OSError, ValueError), open(path, "rb") as f:
                raw = f.read(int(f.readline()))
                yield n, sender, _parse(raw)


def _parse(raw):
    if re.search(rb"(?im)^content-type:(?:[^\n]|\n[ \t]){2000}", raw):  # not a real one, and it could take seconds to read
        raw = b""
    try:
        return email.message_from_bytes(raw, policy=email.policy.default)
    except RecursionError:  # parts inside parts, far deeper than in any real email
        return email.message_from_bytes(b"", policy=email.policy.default)


def _rows(path, query, *args):
    """Nothing, if the app this was started from has no Full Disk Access."""
    try:
        with contextlib.closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)) as db:
            return db.execute(query, args).fetchall()
    except sqlite3.OperationalError:
        return []


def _body(blob):
    """The words in a stored text: after "NSString" and a "+" come the length, then that many bytes."""
    rest = blob.partition(b"NSString")[2].partition(b"+")[2]
    size, at = (int.from_bytes(rest[1:3], "little"), 3) if rest[:1] == b"\x81" else (rest[0] if rest else 0, 1)
    return rest[at:at + size].decode("utf-8", "ignore")


# IMAP

_OPEN = {}  # (host, user): the connection, kept open between looks, or False after a refusal, as trying again could lock the account
_WHY = {}  # (host, user): why its last look failed


def _boxes():
    try:
        return [(b["host"], b["user"]) for b in cdp_host.CONFIG.get("imap", [])]
    except (KeyError, TypeError):
        raise SystemExit(f'"imap" in {cdp_host.CONFIG_FILE} should be a list such as [{{"host": "imap.example.com", "user": "you@example.com"}}]')


def _imap(since):
    for host, user in _boxes():
        if (box := _OPEN.get((host, user))) is False:
            continue
        try:
            box = _OPEN[host, user] = box or _connect(host, user)
            mails = _look(box, since)
            _WHY.pop((host, user), None)
        except (OSError, imaplib.IMAP4.abort):  # unreachable, or the connection dropped: the next look starts over
            _OPEN[host, user], _WHY[host, user] = None, f"{host} could not be reached over IMAP"
            continue
        except imaplib.IMAP4.error as e:
            _OPEN[host, user], _WHY[host, user] = False, str(e)
            continue
        for n, mail in mails:
            yield f"{host} {n}", None, mail


def _connect(host, user):
    password = cdp_secrets.find(host, user)
    if not password:
        raise imaplib.IMAP4.error(f"The {cdp_secrets.store()} has no password for {user} at {host}, so that inbox was not read")
    box = imaplib.IMAP4_SSL(host, ssl_context=ssl.create_default_context(), timeout=10)  # imaplib's own default checks no certificate
    try:
        box.login(user, password)
    except imaplib.IMAP4.abort:
        raise
    except (imaplib.IMAP4.error, UnicodeError):
        raise imaplib.IMAP4.error(f"{host} refused the stored password for {user}. Many mail services want an app password there, made in the account's security settings") from None
    box.seen = {}  # number: the email, or None if it is older than the sign-in
    return box


def _look(box, since):
    """(number, email) for what came since then, newest first. EXAMINE and BODY.PEEK leave every email as unread as it was."""
    if box.select("INBOX", readonly=True)[0] != "OK":
        raise imaplib.IMAP4.error(f"{box.host} did not open the inbox")
    day = time.strftime("%d-%b-%Y", time.gmtime(since - 86400))  # SINCE takes a day, in the server's time zone, so ask for one more
    typ, data = box.uid("SEARCH", "SINCE", day)
    recent = (data[0] or b"").split()[-20:] if typ == "OK" else []
    if new := [n for n in recent if n not in box.seen]:
        for line in filter(lambda x: isinstance(x, bytes), box.uid("FETCH", b",".join(new), "(INTERNALDATE)")[1]):
            number, at = re.search(rb"\bUID (\d+)", line), imaplib.Internaldate2tuple(line)
            if number and at:
                parts = box.uid("FETCH", number[1], "(BODY.PEEK[]<0.1000000>)")[1] if time.mktime(at) >= since else []
                box.seen[number[1]] = next((_parse(p[1]) for p in parts if isinstance(p, tuple)), None)
    return [(n.decode(), box.seen[n]) for n in reversed(recent) if box.seen.get(n)]


# Thunderbird

def _inboxes():
    return [p for root in THUNDERBIRD for p in glob.glob(glob.escape(root) + "/*/*Mail/*/[Ii][Nn][Bb][Oo][Xx]") if os.path.isfile(p)]


def _thunderbird(since):
    """(id, "", email) from the inboxes Thunderbird keeps here. Without a sender, because a file of emails end to end can't prove where
    one stops: words inside an email could pass for the next one, so only links on the site itself are taken.
    shortcut: the last 2 MB, and only its usual format of one file per folder. IMAP covers the rest."""
    for path in _inboxes():
        try:
            if os.path.getmtime(path) < since:
                continue
            with open(path, "rb") as f:
                f.seek(max(0, os.path.getsize(path) - 2_000_000))
                mails = re.split(rb"^From .*\n", f.read(), flags=re.M)[1:]
        except OSError:
            continue
        for mail in map(_parse, reversed(mails[-20:])):
            if _received(mail) >= since:
                yield _first_received(mail), "", mail


def _first_received(mail):
    return next((str(v) for k, v in mail.raw_items() if k.lower() == "received"), "")


def _received(mail):
    """When an email reached its mail server: the first Received line is that server's own."""
    try:
        return email.utils.mktime_tz(email.utils.parsedate_tz(_first_received(mail).rpartition(";")[2].strip()))
    except (TypeError, ValueError):
        return 0
