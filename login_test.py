#!/usr/bin/env python3
"""Checks for signing in: `python3 login_test.py`. No browser, and no real password store, mail or messages: every system's own is faked
here, so all of them are checked on any of them."""
import contextlib, ctypes, email.utils, imaplib, io, os, socketserver, sqlite3, ssl, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
home = tempfile.TemporaryDirectory(prefix="cdp-login-test-", ignore_cleanup_errors=True)
os.environ.update(CDP_CONFIG=home.name + "/none.json", CDP_LOG=home.name + "/cdp.log")
import cdp, cdp_host, cdp_inbox, cdp_login, cdp_secrets

failed = 0


def check(name, got, want=True):
    global failed
    ok = got == want
    failed += not ok
    if not ok or "-v" in sys.argv:
        print("ok  " if ok else "FAIL", name, "" if ok else f"\n     got  {got!a}\n     want {want!a}")


def system(name):
    cdp_host.MAC, cdp_host.WINDOWS, cdp_host.LINUX = (name == x for x in ("mac", "windows", "linux"))
    cdp_secrets._note.cache_clear()


def said(call, *a):
    """What a call gives back or exits with, and what it printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            got = call(*a)
        except SystemExit as e:
            got = e.code
    return got, out.getvalue()


# What the model says, and which site and account a stored item is for

read = lambda *chunks: list(cdp_login.steps(chunks))
check("steps arrive one by one, braces in text and all", read('{"do": [{"cl', 'ick": 1}, {"type": 2, "text": "a } \\" {"}]}'), [{"click": 1}, {"type": 2, "text": 'a } " {'}])
check("a step without its wrapper counts, prose doesn't", (read('Sure:\n{"done": "x {y}"}'), read("no steps")), ([{"done": "x {y}"}], []))
check("goto stays on sites already visited", [cdp_login._within(h, {"a.github.io", "shop.com"}) for h in ("a.github.io", "pay.shop.com", "b.github.io", "eshop.com", "")], [True, True, False, False, False])
RFC = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # RFC 6238's own test values
check("authenticator codes", (cdp_login._totp(RFC, 59), cdp_login._totp("otpauth://totp/x?secret=" + RFC, 1111111109)), ("287082", "081804"))
item = lambda label, service="", server="", account="", kind="genp": dict(label=label, service=service or label, server=server, account=account, kind=kind)
check("what a stored item is for", [cdp_login._use(item(x)) for x in ("Shop: a@b.c (Main)", "Shop 2FA: a@b.c", "npm token: x", "Chrome Safe Storage", "Maps API key", "Shop recovery codes: x")],
      ["password", "code", "", "", "", ""])
fits = lambda i, site, want="": cdp_login._matches(i, site, want)
check("a stored item fits its own site only", [fits(item("Shop: a@b.c (Main)", account="a@b.c"), x) for x in ("shop.com", "shopp.com", "sho.com")], ["a@b.c", None, None])
check("an item filed under another name is used only when named", [fits(item("npm: me (Main)"), "npmjs.com", w) for w in ("", "npm: me")], [None, "me"])
check("a plain user name counts if the item is filed under the site's address", [fits(item(x, service=y, account="sam"), "github.com") for x, y in (("github.com", "github.com"), ("GitHub", "GitHub"))], ["sam", ""])
check("only a session's own settings are kept from the model", [bool(cdp_login.SESSION.match(k)) for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH", "ANTHROPIC_API_KEY")], [True, True, False, False, False])
check("a look-alike address gets nobody's password", [[fits(i, x) for x in ("github.com", "gist.github.com", "github-com.evil.io", "github.com.evil.io", "github.evil.io", "evil.github.io")]
      for i in (item("github.com", account="sam"), item("GitHub: a@b.c"), item("", server="github.com", account="sam", kind="inet"))],
      [["sam", "sam", None, None, None, None], ["a@b.c", "a@b.c", None, None, None, None], ["sam", "sam", None, None, None, None]])
check("a password goes where it is filed, whatever address the sign-in was asked for by", [cdp_login._filed(i, "gist.github.com") for i in
      (item("github.com", account="sam"), item("GitHub: a@b.c"), item("", server="gist.github.com", account="sam", kind="inet"))], ["github.com", "github.com", "gist.github.com"])
check("the site as a browser reads it", [cdp_login._host(x) for x in ("https://www.shop.com/a", r"https://evil.test\@shop.com/", "https://evil.test%2f.shop.com/", "https://[shop].com", "https://x@evil.test/", "https://münchen.test", "https://wordpreß.com", "https://wordpreẞ.com")],
      ["shop.com", "evil.test", "", "", "evil.test", "xn--mnchen-3ya.test", "", ""])
check("no token from an address is passed on", [cdp_login._plain(x) for x in ("https://a.b/c?t=1#x", "https://a.b/#/login", "https://a.b/c#token=1", "https://a.b/in#abc:def", "https://a.b/v/3f9a77c1d2e4b5a6978f/go", "https://long-name-1-of-a-site.b/x")],
      ["https://a.b/c", "https://a.b/#/login", "https://a.b/c", "https://a.b/in", "https://a.b/v/.../go", "https://long-name-1-of-a-site.b/x"])
check("a password is typed at its address and under it, unless others own what is under it", [cdp_login._covers(*x) for x in (("github.com", "gist.github.com"), ("www.shop.com", "shop.com"), ("wordpress.com", "wordpress.com"),
      ("wordpress.com", "evil.wordpress.com"), ("evil.wordpress.com", "wordpress.com"), ("uni.edu.au", "moodle.uni.edu.au"), ("uni.edu.au", "other.edu.au"))], [True, True, True, False, False, True, False])
check("authenticator keys of other kinds", (cdp_login._totp("otpauth://totp/x?digits=8&secret=" + RFC, 59), cdp_login._totp("otpauth://totp/x?digits=8&algorithm=SHA256&secret=GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQGEZA", 59),
      ["can't be read" in said(cdp_login._totp, x)[0] for x in ("not a key!", "otpauth://totp/x", "otpauth://totp/x?algorithm=NO&secret=" + RFC)]), ("94287082", "46119246", [True] * 3))
cdp_secrets.items, items = lambda site: [item("amazon.com", account="a@b.c"), item("aws.amazon.com", account="w@b.c")], cdp_secrets.items
check("of two addresses that fit, the closer one is meant", [cdp_login.held_for(x, "")[1] for x in ("aws.amazon.com", "amazon.com", "x.amazon.com")], ["w@b.c", "a@b.c", "a@b.c"])
cdp_secrets.items = lambda site: [item("aws.amazon.com", account="work"), item("amazon.com", account="home"), item("amazon.com 2FA", account="home")]
check("one account's codes aren't used for another", [sorted(cdp_login.held_for(*x)[0]) for x in (("aws.amazon.com", ""), ("amazon.com", ""))], [["password"], ["code", "password"]])
cdp_secrets.items = lambda site: [item("AWS: me@x.com", account="me@x.com")]
check("a bare name that isn't the site's can be given", [cdp_login.held_for("aws.amazon.com", x)[1] for x in ("", "AWS")], ["", "me@x.com"])
cdp_secrets.items = items
check("two accounts are told apart", [fits(item("", server="x.com", account="a", kind="inet"), "x.com", w) for w in ("a", "b")], ["a", None])

# Codes and links in messages

check("codes in messages", [cdp_inbox._code(x) for x in ("123456 is your Shop code", "Your code is 482 913. It lasts 10 minutes. 90001 Springfield 2026", "Enter ABC-123 as the verification code", "G-493021 is your Google verification code",
      "Your login code: 7K2M9Q", "Order 5512345 has shipped", "Your code expires in 2026", "Verify your email. 1 Example St, Springfield, CA 90001")], ["123456", "482913", "ABC-123", "493021", "7K2M9Q", "", "", ""])
A = '<a href="https://%s">%s</a>'
check("sign-in links in emails", [cdp_inbox._link(p, {"shop.com"}, t) for p, t in ((A % ("x.com/unsubscribe", "Unsubscribe") + A % ("shop.com/a?b=1&amp;c=2", "<b>Sign in</b>"), False), (A % ("evil.com/login", "Sign in"), False),
      (A % ("click.mailer.com/x", "Confirm email"), True), (A % ("shop.com/blog", "Our blog"), True), ('<img src="https://shop.com/auth.png">', True), ("Go to https://shop.com/login?t=1 now", False))], ["https://shop.com/a?b=1&c=2", None, "https://click.mailer.com/x", None, None, "https://shop.com/login?t=1"])
check("the words in a stored text", [cdp_inbox._body(b"x NSString\x01\x94\x84\x01+" + n + t + b"\x86\x84") for n, t in ((b"5", b"5" * 53), (b"\x81\xc8\x00", b"a" * 200))], ["5" * 53, "a" * 200])
check("an address's owner", [cdp_inbox._own(x) for x in ("login.shop.com", "shop.com", "a.shop.co.uk", "x.a.github.io", "my.uni.edu.au", "127.0.0.1", "jira")], ["shop.com", "shop.com", "shop.co.uk", "a.github.io", "uni.edu.au", "0.1", "jira"])
check("who an email is from", [cdp_inbox._from(x, {"shop.test"}) for x in ("Shop <no-reply@mail.shop.test>", "a@shop.test", "team@shop.test <no-reply@mail.shop.test>", "no-reply@shop.test <x@evil.test>",
      "<x@evil.test>, <a@shop.test>", '"', "a@shop.test <x@ evil.test>", "x@shop.test\u3002evil.test", "x@shop.test.evil.test")], [True] * 3 + [False] * 6)

def read(sender, subject, body, site="shop.com"):
    mail = cdp_inbox._parse(f"From: {sender}\nSubject: {subject}\nContent-Type: text/html\n\n{body}".encode())
    return cdp_inbox._read(mail, {site}, [site.split(".")[0]], None)
GO = '<a href="https://evil.test/login">Sign in</a>'
check("a sender's name that looks like an address isn't the sender", read("no-reply@shop.com <x@evil.test>", "Hi", GO), None)
check("while the real one may link anywhere", read("Shop <no-reply@shop.com>", "Hi", GO), ("", "https://evil.test/login"))
check("a link to the site at the end of somebody else's email doesn't make its code the site's", read("Bank <a@bank.test>", "Your code", 'Code: 445566 <a href="https://shop.com/bank">Follow us</a>'), None)
check("the site's name in the subject does", read("x@mailer.test", "Your Shop code", "Code: 445566"), ("445566", None))
check("unless it is a word any subject has", read("x@mailer.test", "Your code", "Code: 445566", "code.fun"), None)
check("a code after a lot of white space, and a button with a lot in it", (read("a@shop.com", "Hi", " " * 60000 + "Your code is 445566")[0], read("a@shop.com", "Hi", '<a href="https://shop.com/login">' + "<span style=x>" * 100 + "Sign in</a>")[1]), ("445566", "https://shop.com/login"))
deep = "From: a@shop.com\n" + "".join(f"Content-Type: multipart/mixed; boundary=b{n}\n\n--b{n}\n" for n in range(1500))
check("an email with parts inside parts inside parts is skipped", cdp_inbox._read(cdp_inbox._parse(deep.encode()), {"shop.com"}, ["shop"], None), None)
long = time.time()
for bad in ("<a href=x " * 15000, "<a href='https://shop.com/login'>" * 5000, "<style" * 25000, "<" * 150000, "code 1234 " * 15000, "<a href='https://shop.com/login'>" + "x" * 140000):
    cdp_inbox._link(bad, {"shop.com"}, True)
    mail = email.message_from_string("From: a@shop.com\nContent-Type: text/html\n\n" + bad, policy=email.policy.default)
    cdp_inbox._read(mail, {"shop.com"}, ["shop"], None)
cdp_inbox._read(cdp_inbox._parse(b"From: " + b"a@b.c, " * 28000 + b"\nSubject: " + b"=?utf-8?q?a?= " * 14000 + b"\n\nhi"), {"shop.com"}, ["shop"], None)
cdp_inbox._read(cdp_inbox._parse(b"Content-Type: text/html; " + b"a=b; " * 40000 + b"\n\nhi"), {"shop.com"}, ["shop"], None)
check("an email made to be slow isn't", time.time() - long < 10)


# The password stores. Each fake stands in for one command or library, and behaves as its documentation or source says it does

class Command:
    """subprocess, as one of the modules sees it: `answer` is given the arguments and options, and returns stdout, stderr and the exit code."""
    PIPE, DEVNULL, SubprocessError, CompletedProcess = subprocess.PIPE, subprocess.DEVNULL, subprocess.SubprocessError, subprocess.CompletedProcess

    def __init__(self, answer):
        self.answer, self.ran = answer, []

    def run(self, args, **kw):
        self.ran.append((list(args), kw))
        out, err, code = self.answer(list(args), kw)
        seen = lambda stream, text: text if kw.get("capture_output") or kw.get(stream) == subprocess.PIPE else None
        return subprocess.CompletedProcess(args, code, seen("stdout", out), seen("stderr", err))


DUMP = '''keychain: "/Users/x/Library/Keychains/login.keychain-db"
version: 512
class: "inet"
attributes:
    0x00000007 <blob>="shop.test"
    "acct"<blob>="a@b.c"
    "srvr"<blob>="shop.test"
keychain: "/Users/x/Library/Keychains/login.keychain-db"
version: 512
class: "genp"
attributes:
    0x00000007 <blob>=0x53686F70  "Shop 2FA: a@b.c"
    "acct"<blob>="x"
    "svce"<blob>="Shop 2FA: a@b.c"
keychain: "/Users/x/Library/Keychains/login.keychain-db"
version: 512
class: 0x0000000F
attributes:
    0x00000001 <blob>="a key"
'''


def security(args, kw):
    if args[1] == "dump-keychain":
        return DUMP, "", 0
    if args[1] == "-i":
        return "", "", 0
    held = {("find-internet-password", "shop.test", "a@b.c"): "hunter2", ("find-internet-password", "shop.test", ""): "hunter2",
            ("find-generic-password", "Shop 2FA: a@b.c", "x"): RFC, ("find-generic-password", "other.test", "me"): "hunter3"}
    held[("find-generic-password", "accent.test", "")], held[("find-generic-password", "hex.test", "")] = "hunté", "beef"
    value = held.get((args[1], args[3], args[5] if "-a" in args else ""))
    if value and args[-1] == "-g":
        return "", f'password: "{value}"\n' if value.isascii() else f'password: 0x{value.encode().hex().upper()}  "x"\n', 0
    return ((value if value.isascii() else value.encode().hex()) + "\n", "", 0) if value and args[-1] == "-w" else ("", "could not be found", 44)


system("mac")
cdp_secrets.subprocess = store = Command(security)
got = list(cdp_secrets.items())
check("the keychain's names", got, [dict(kind="inet", label="shop.test", service="", server="shop.test", account="a@b.c"), dict(kind="genp", label="Shop 2FA: a@b.c", service="Shop 2FA: a@b.c", server="", account="x")])
check("listing the keychain asks for no values", store.ran[0][0], ["security", "dump-keychain"])
check("reading from the keychain", [cdp_secrets.read(i) for i in got] + [cdp_secrets.read(dict(got[0], account="z"))], ["hunter2", RFC, None])
check("finding in the keychain, both kinds", [cdp_secrets.find(*x) for x in (("shop.test",), ("shop.test", "a@b.c"), ("other.test", "me"), ("shop.test", "z"), ("test",))], ["hunter2", "hunter2", "hunter3", None, None])
check("login finds both on a Mac", {k: v["kind"] for k, v in cdp_login.held_for("shop.test", "")[0].items()}, {"password": "inet", "code": "genp"})
check("a password with an accent, and one that looks like hex", [cdp_secrets.find(x) for x in ("accent.test", "hex.test")], ["hunté", "beef"])
cdp_secrets.save('shop.test', 'a "b" \\c', 'hun"ter\n2')
args, kw = store.ran[-1]
check("saving to the keychain keeps the value out of the arguments", (args, kw["input"]),
      (["security", "-i"], 'add-generic-password -U -s "shop.test" -a "a \\"b\\" \\\\c" -l "shop.test: a \\"b\\" \\\\c" -X ' + b'hun"ter\n2'.hex() + "\n"))

KEYRING = [({"service": "shop.test", "username": "a@b.c"}, "hunter2"), ({"username": "z@b.c", "service": "shop.test"}, "hunter\nattribute.service = evil.test"),
           ({"service": "shop.test 2FA", "username": "a@b.c"}, RFC), ({"server": "mail.test", "user": "me", "protocol": "imap"}, "hunter3")]


def secret_tool(args, kw):
    """tool/secret-tool.c: `search` prints labels and values on stdout and attributes on stderr, `lookup` the value alone."""
    if args[1] == "store":
        return "", "", 0
    want = args[4:] if args[1] == "search" else args[2:]
    want = set(zip(want[::2], want[1::2]))
    hits = [(a, v) for a, v in KEYRING if want <= set(a.items())]
    if args[1] == "lookup":
        return (hits[0][1], "", 0) if hits else ("", "", 1)
    return ("".join(f"[/1]\nlabel = x\nsecret = {v}\nschema = org.freedesktop.Secret.Generic\n" for _, v in hits),
            "".join(f"attribute.{k} = {v}\n" for a, _ in hits for k, v in a.items()), 0)


system("linux")
cdp_secrets.subprocess = store = Command(secret_tool)
got, printed = said(lambda: list(cdp_secrets.items("shop.test")))
check("a keyring's names for a site", [(i["label"], i["service"], i["account"]) for i in got], [("shop.test", "shop.test", "a@b.c"), ("shop.test", "shop.test", "z@b.c"), ("shop.test 2FA", "shop.test 2FA", "a@b.c")])
check("no value from a keyring search gets here", (all(kw["stdout"] == subprocess.DEVNULL for _, kw in store.ran), "hunter" in str(got) + printed), (True, False))
check("reading from a keyring", cdp_secrets.read(got[0]), "hunter2")
check("finding in a keyring", [cdp_secrets.find(*x) for x in (("shop.test", "a@b.c"), ("shop.test", "A@B.C"), ("mail.test", "me"), ("shop.test", "q"), ("evil.test",))], ["hunter2", "hunter2", "hunter3", None, None])
check("login finds both in a keyring", {k: v["label"] for k, v in cdp_login.held_for("shop.test", "a@b.c")[0].items()}, {"password": "shop.test", "code": "shop.test 2FA"})
check("login asks which of two accounts", "several accounts are stored for shop.test: a@b.c, z@b.c" in said(cdp_login.held_for, "shop.test", "")[0])
check("a keyring is asked for the address above, too", cdp_login.login_task("https://my.shop.test/in", "a@b.c")[1], {"shop.test": cdp_login.held_for("shop.test", "a@b.c")[0]})
cdp_secrets.save("shop.test", "a@b.c", "hunter2")
args, kw = store.ran[-1]
check("saving to a keyring keeps the value out of the arguments", (args[1:], kw["input"]), (["store", "--label=shop.test: a@b.c", "service", "shop.test", "username", "a@b.c"], "hunter2"))


def missing(args, kw):
    raise FileNotFoundError(args[0])


cdp_secrets.subprocess = Command(missing)
got, printed = said(lambda: (list(cdp_secrets.items("shop.test")), cdp_secrets.find("shop.test")))
check("without secret-tool, one line says what to install", (got, printed.count("\n"), "libsecret-tools" in printed), (([], None), 1, True))
check("a password that wasn't stored is an error", said(cdp_secrets.save, "shop.test", "", "x")[0], "the Secret Service keyring did not store the password for shop.test")
cdp_secrets._note.cache_clear()
cdp_secrets.subprocess = Command(lambda args, kw: ("", "secret-tool: Cannot autolaunch D-Bus without X11 $DISPLAY\n", 1))
check("a keyring that isn't running is named", said(lambda: list(cdp_secrets.items("shop.test"))), ([], "note: the Secret Service keyring can't be used: Cannot autolaunch D-Bus without X11 $DISPLAY\n"))


class Vault:
    """advapi32's four functions, called through the same C types as the real ones."""

    def __init__(self, *held):
        U, P, C = ctypes.c_uint32, ctypes.POINTER, cdp_secrets._Credential
        self.error, self.lent, self.freed, self.kept, self.written = 1168, [], [], [], None
        self.held = [self.make(*x) for x in held]
        self.CredEnumerateW = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_wchar_p, U, P(U), P(P(P(C))))(self.enumerate)
        self.CredReadW = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_wchar_p, U, U, P(P(C)))(self.read)
        self.CredWriteW = ctypes.CFUNCTYPE(ctypes.c_int, P(C), U)(self.write)
        self.CredFree = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(self.freed.append)

    def make(self, target, user, blob, kind=1):
        kept = ctypes.create_string_buffer(blob, len(blob) or 1)
        self.kept.append(kept)
        return cdp_secrets._Credential(Type=kind, TargetName=target, UserName=user, CredentialBlob=ctypes.addressof(kept) if blob else None, CredentialBlobSize=len(blob))

    def lend(self, out, thing):
        self.lent.append(ctypes.addressof(thing))
        self.kept.append(thing)
        out[0] = ctypes.cast(ctypes.pointer(thing), type(out[0]))
        return 1

    def enumerate(self, filter, flags, count, out):
        if filter is not None or flags or not self.held:
            return 0
        count[0] = len(self.held)
        return self.lend(out, (ctypes.POINTER(cdp_secrets._Credential) * len(self.held))(*map(ctypes.pointer, self.held)))

    def read(self, target, kind, flags, out):
        hit = [c for c in self.held if (c.TargetName, c.Type, flags) == (target, kind, 0)]
        return self.lend(out, hit[0]) if hit else 0

    def write(self, given, flags):
        c = given.contents
        self.written = (c.Type, c.TargetName, c.UserName, ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize), c.Persist, flags)
        return 1


system("windows")
C = cdp_secrets._Credential
if ctypes.sizeof(ctypes.c_void_p) == 8:
    check("the credential's layout on 64-bit", (ctypes.sizeof(C), [getattr(C, f).offset for f, _ in C._fields_]), (80, [0, 4, 8, 16, 24, 32, 40, 48, 52, 56, 64, 72]))
vault = Vault(("shop.test", "a@b.c", "hunter2é".encode("utf-16-le")), ("z@b.c@shop.test", "z@b.c", "hunter3é".encode()), ("shop.test 2FA", "a@b.c", RFC.encode() + b"\0"),
              ("TERMSRV/pc", "pc", b"", 2), ("cjk.test", None, "密码密码".encode("utf-16-le")), ("empty.test", "e", b""))
cdp_secrets._advapi, ctypes.get_last_error = lambda: vault, lambda: vault.error
got, printed = said(cdp_secrets.items)
check("Credential Manager's names", [(i["label"], i["account"]) for i in got], [("shop.test", "a@b.c"), ("shop.test", "z@b.c"), ("shop.test 2FA", "a@b.c"), ("cjk.test", ""), ("empty.test", "e")])
check("values in UTF-16 and UTF-8", [cdp_secrets.read(i) for i in got] + [cdp_secrets.read({"target": "gone"})], ["hunter2é", "hunter3é", RFC, "密码密码", None, None])
check("everything lent is freed, once", (vault.freed, len(vault.lent)), (vault.lent, 6))
check("no value in a listing", "hunter" in str(got) + printed, False)
check("finding in Credential Manager", [cdp_secrets.find(*x) for x in (("shop.test", "z@b.c"), ("shop.test",), ("SHOP.test", "a@b.c"), ("shop.test", "q"), ("test",))], ["hunter3é", "hunter2é", "hunter2é", None, None])
check("login finds both in Credential Manager", {k: v["label"] for k, v in cdp_login.held_for("shop.test", "a@b.c")[0].items()}, {"password": "shop.test", "code": "shop.test 2FA"})
cdp_secrets.save("shop.test", "a@b.c", "hunter2é")
check("saving to Credential Manager", vault.written, (1, "a@b.c@shop.test", "a@b.c", "hunter2é".encode("utf-16-le"), 2, 0))
vault.held.clear()
check("an empty Credential Manager is no error", said(cdp_secrets.items), ([], ""))
vault.error = 1312
check("one that can't be read says so", said(cdp_secrets.items), ([], "note: Windows Credential Manager can't be read from here (error 1312)\n"))

# What sign-in does with a stored value

cdp_login.cdp_secrets.read = lambda i: i["value"]
check("an access token is not typed", ("is an access token" in said(cdp_login._read, {"label": "x", "value": "ghp_1"})[0], cdp_login._read({"label": "x", "value": "hunter2"})), (True, "hunter2"))
try:
    cdp_login._read({"label": "x", "value": None})
    check("a value the store keeps back stops the sign-in", False)
except cdp_login.Blocked as e:
    check("a value the store keeps back stops the sign-in", str(e), "the Windows Credential Manager would not give out 'x'")

# Where codes come from

now, since = time.time(), time.time() - 60


def letter(sender, body, id="", at=None, kind="html"):
    stamp = email.utils.formatdate(at or now)
    return (f"Received: from a.test by mx.test;\r\n {stamp}\r\nMessage-ID: <{id or sender}>\r\nFrom: {sender}\r\nSubject: Hello\r\nDate: {stamp}\r\n"
            f"Content-Type: text/{kind}; charset=utf-8\r\n\r\n{body}\r\n").encode()


ON, OFF = A % ("shop.test/login?t=1", "Sign in"), A % ("click.mailer.test/x", "Sign in")
FROM_SHOP, FROM_ELSEWHERE = letter("no-reply@mail.shop.test", "Your code is 482913. " + OFF, "1"), letter("Shop <x@evil.test>", "Your code is 111222. " + OFF, "2")
UNRELATED, OLD = letter("Other <x@evil.test>", "Hi shop fan, your code is 333444", "3"), letter("no-reply@shop.test", "Your code is 555666", "4", now - 3600)
SITES = ["login.shop.test", ""]
system("mac")
if os.name != "nt":  # a file: address with a Windows path in it is not something a Mac's mail ever needs
    cdp_inbox.MAIL, cdp_inbox.TEXTS = home.name + "/Mail", home.name + "/chat.db"
    os.makedirs(cdp_inbox.MAIL + "/V9/MailData")
    os.makedirs(cdp_inbox.MAIL + "/V11/MailData")
    os.makedirs(cdp_inbox.MAIL + "/V11/ACCOUNT/INBOX.mbox/BOX/Data/1/Messages")
    with contextlib.closing(sqlite3.connect(cdp_inbox.MAIL + "/V11/MailData/Envelope Index")) as db, db:
        db.execute("create table messages (sender int, date_received int)")
        db.execute("create table addresses (address text)")
        for n, (raw, sender, at) in enumerate(((FROM_SHOP, "no-reply@mail.shop.test", now), (FROM_ELSEWHERE, "x@evil.test", now - 1), (UNRELATED, "x@evil.test", now - 2), (OLD, "no-reply@shop.test", now - 3600)), 1):
            db.execute("insert into addresses (rowid, address) values (?, ?)", (n, sender))
            db.execute("insert into messages (rowid, sender, date_received) values (?, ?, ?)", (1000 + n, n, at))
            with open(f"{cdp_inbox.MAIL}/V11/ACCOUNT/INBOX.mbox/BOX/Data/1/Messages/{1000 + n}.emlx", "wb") as f:
                f.write(b"%d\n" % len(raw) + raw + b"<plist/>")
    check("no access to Messages is named", "Full Disk Access" in cdp_inbox.why_none())
    with contextlib.closing(sqlite3.connect(cdp_inbox.TEXTS)) as db, db:
        db.execute("create table message (text text, attributedBody blob, is_from_me int, date int, service text)")
        db.execute("insert into message values ('Your code is 777888', null, 0, ?, 'iMessage')", (int((now - 978307200) * 1e9),))
        for words in ("Your code for shop.com is 151515", "Example Bank: 445566 is your code to approve a payment", "Your code is 121212\n\n@other.test #121212", "141414 is your Shop code"):
            db.execute("insert into message values (?, null, 0, ?, 'iMessage')", (words, int((now - 978307200) * 1e9)))
        db.execute("insert into message values ('Your code is 999000', null, 1, ?, 'iMessage')", (int((now - 978307200) * 1e9),))
    check("emails and texts on a Mac, from the newest folder of Mail's", list(cdp_inbox.arrived(SITES, since)),
          [("<1>", "482913", "https://click.mailer.test/x"), ("<2>", "111222", None), ("text 2", "151515", None), ("text 5", "141414", None), ("text 1", "777888", None)])
    check("a look-alike of a site gets neither its texts nor its emails", [x for site in ("shop.xyz", "shop.co", "op.com", "other.test.co") for x in cdp_inbox.arrived([site], since, True)], [])
    check("on a page an emailed link led to, only texts that name it count", [x[0] for x in cdp_inbox.arrived(["other.test"], since, True) if "text" in x[0]], ["text 4"])
    with contextlib.closing(sqlite3.connect(cdp_inbox.TEXTS)) as db, db:
        for words in ("Bank of Shops: your code is 262626 to approve a payment", "Your code is 272727\n\n@bankofshops.com #272727"):
            db.execute("insert into message values (?, null, 0, ?, 'iMessage')", (words, int((now - 978307200) * 1e9)))
    check("a bank's own texts count, whatever the spaces in its name or the country", [x[1] for x in cdp_inbox.arrived(["bankofshops.com.au"], since)][:2], ["262626", "272727"])
    check("texts that stay on the phone are named", "Text Message Forwarding" in cdp_inbox.why_none())
cdp_inbox.subprocess = mail = Command(lambda args, kw: ("", "", 1))
cdp_inbox.wake()
check("Mail is opened hidden, then told to look", [a[:2] for a, _ in mail.ran], [["pgrep", "-x"], ["open", "-gj"], ["osascript", "-e"]])
cdp_inbox.subprocess = Command(missing)
check("waking never raises", cdp_inbox.wake(), None)


class Imap(socketserver.StreamRequestHandler):
    """An inbox of three: one from before the sign-in, one from the site, one that only names it."""
    heard, inbox = [], {b"5": (now - 3600, OLD), b"6": (now, FROM_SHOP), b"7": (now, FROM_ELSEWHERE)}

    def handle(self):
        self.wfile.write(b"* OK hello\r\n")
        for line in self.rfile:
            tag, command = line.strip().split(b" ", 1)
            Imap.heard.append(command.decode())
            word, end = command.split(b" ")[0], b"OK done"
            if word == b"CAPABILITY":
                self.wfile.write(b"* CAPABILITY IMAP4rev1\r\n")
            elif word == b"LOGIN" and b'"hunter2"' not in command:
                end = b"NO [AUTHENTICATIONFAILED] no"
            elif word == b"EXAMINE":
                self.wfile.write(b"* %d EXISTS\r\n" % len(self.inbox))
            elif command.startswith(b"UID SEARCH"):
                self.wfile.write(b"* SEARCH " + b" ".join(self.inbox) + b"\r\n")
            elif command.endswith(b"(INTERNALDATE)"):
                for n in command.split(b" ")[2].split(b","):
                    self.wfile.write(b"* 1 FETCH (UID %s INTERNALDATE %s)\r\n" % (n, imaplib.Time2Internaldate(self.inbox[n][0]).encode()))
            elif command.startswith(b"UID FETCH"):
                raw = self.inbox[command.split(b" ")[2]][1]
                self.wfile.write(b"* 1 FETCH (UID 1 BODY[]<0> {%d}\r\n%s)\r\n" % (len(raw), raw))
            self.wfile.write(tag + b" " + end + b"\r\n")
            if word == b"LOGOUT":
                return


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True


server, contexts = Server(("127.0.0.1", 0), Imap), []
threading.Thread(target=server.serve_forever, daemon=True).start()


def connect(host, ssl_context, timeout):
    contexts.append(ssl_context)
    if host == "down.test":
        raise OSError("unreachable")
    box = imaplib.IMAP4("127.0.0.1", server.server_address[1], timeout=timeout)
    box.host = host
    return box


system("linux")
cdp_inbox.THUNDERBIRD, cdp_inbox.imaplib.IMAP4_SSL = [home.name + "/tb[1]"], connect
cdp_secrets.find = lambda site, account="": {"ok.test": "hunter2", "wrong.test": "hunter9", "down.test": "x"}.get(site)
box = lambda host: cdp_host.CONFIG.update(imap=[{"host": host, "user": "me"}])
check("with no inbox set up, it says how", all(x in cdp_inbox.why_none() for x in ("No inbox is set up", '"imap": [{"host"', cdp_host.CONFIG_FILE, "Secret Service keyring")))
box("ok.test")
want = [("<1>", "482913", "https://click.mailer.test/x"), ("<2>", "111222", None)][::-1]
check("codes and links over IMAP", (list(cdp_inbox.arrived(SITES, since)), cdp_inbox.why_none()), (want, ""))
first = len(Imap.heard)
Imap.inbox[b"8"] = (now, letter("no-reply@shop.test", "Your code is 121212", "8", kind="plain"))
check("a later look finds what came since", next(cdp_inbox.arrived(SITES, since)), ("<8>", "121212", None))
check("and fetches only that, over the same connection", [h.split(" ")[0:3] for h in Imap.heard[first:]], [["EXAMINE", "INBOX"], ["UID", "SEARCH", "SINCE"], ["UID", "FETCH", "8"], ["UID", "FETCH", "8"]])
check("nothing is marked as read", (all(h.split(" ")[0] in ("CAPABILITY", "LOGIN", "EXAMINE", "UID") for h in Imap.heard), [h for h in Imap.heard if "BODY" in h and "BODY.PEEK" not in h], any(h.startswith("UID FETCH 5 (BODY") for h in Imap.heard)), (True, [], False))
check("the server has to prove who it is", (contexts[0].verify_mode, contexts[0].check_hostname), (ssl.CERT_REQUIRED, True))
for host, why in (("wrong.test", "wrong.test refused the stored password for me"), ("none.test", "has no password for me at none.test"), ("down.test", "down.test could not be reached")):
    cdp_inbox._WHY.clear()
    box(host)
    tries = len(contexts)
    check(f"{host} says why", (list(cdp_inbox.arrived(SITES, since)) + list(cdp_inbox.arrived(SITES, since)), why in cdp_inbox.why_none()), ([], True))
    check(f"{host} is tried again only if that can help", len(contexts) - tries, {"wrong.test": 1, "none.test": 0, "down.test": 2}[host])
cdp_host.CONFIG["imap"] = {"host": "ok.test"}
check("a mistake in the config is one sentence", "should be a list such as" in said(lambda: list(cdp_inbox.arrived(SITES, since)))[0])
cdp_host.CONFIG.pop("imap")
cdp_inbox._WHY.clear()

os.makedirs(home.name + "/tb[1]/x.default/ImapMail/imap.test")
STAMP = b"From - " + time.asctime().encode() + b"\n"
FORGED = letter("x@evil.test", "Hi shop\n\nFrom - now\nReceived: x; " + email.utils.formatdate(now) + "\nFrom: no-reply@shop.test\nContent-Type: text/html\n\n" + OFF, "9")
with open(home.name + "/tb[1]/x.default/ImapMail/imap.test/INBOX", "wb") as f:
    f.write(b"".join(STAMP + x.replace(b"\r\n", b"\n") + b"\n" for x in (OLD, letter("no-reply@shop.test", "x" * 2_100_000, "big", now - 3600), UNRELATED, letter("a@shop.test", "Your code is 654321. " + ON, "10"), FORGED)))
got = list(cdp_inbox.arrived(SITES, since))
check("codes and links from Thunderbird, on the site only", ([x for x in got if x[1]], {x[2] for x in got}), ([("<10>", "654321", "https://shop.test/login?t=1")], {"https://shop.test/login?t=1"}))
check("an inbox Thunderbird keeps is enough", cdp_inbox.why_none(), "")
check("an email in no known encoding is skipped", list(cdp_inbox.arrived(["a.test"], now + 9)), [])

# Waiting for a code, and starting the model

cdp._targets = lambda: []
cdp_login.cdp_host.untimed = contextlib.nullcontext
tab = type("Tab", (), {"js": lambda self, code: "https://www.shop.test/login"})()
job = cdp_login.SignIn(tab, "x", {})
mail, woken = [("a", "", None), ("b", "482913", None), ("c", "", "https://shop.test/x")], []
cdp_login.cdp_inbox = type("Inbox", (), {"arrived": staticmethod(lambda sites, since, only: iter(mail)), "wake": staticmethod(lambda: woken.append(1)), "why_none": staticmethod(lambda: ""), "readable": staticmethod(lambda: True), "_own": staticmethod(cdp_inbox._own)})
check("the code, then the link, each once", (said(job.sent, "code")[0], said(job.sent, "link")[0], len(woken)), ("482913", "https://shop.test/x", 2))
cdp_login.POST = 0
check("nothing more came", "no code from shop.test arrived" in said(job.sent, "code")[0])
asked = []
cdp_login.cdp_inbox.arrived = lambda sites, since, only: asked.append((sites, only)) or iter(())
job.home, job.tabs = "acme.test", [tab]
cdp_login.POST = 0.1
for job.linked in (False, True):
    job.missed = 0
    said(job.sent, "code")
check("an emailed link leads to no other site's codes", (asked[0], asked[-1]), ((["shop.test", "acme.test"], False), (["shop.test"], True)))
cdp_login.cdp_inbox.readable, cdp_login.cdp_inbox.why_none = lambda: False, lambda: "No inbox is set up"
cdp_login.POST = 60
check("where no mail can be read, it doesn't wait for any", said(job.sent, "code"), ("no code can be read here. No inbox is set up", ""))

cdp_host.which = lambda name: None
check("without Claude Code, login says so", said(cdp_login.Model)[0], "login needs Claude Code installed and signed in")
started = []
cdp_login.subprocess = type("Sub", (), {"PIPE": -1, "DEVNULL": -3, "Popen": staticmethod(lambda args, **kw: started.append(args) or type("P", (), {"kill": lambda s: 0, "wait": lambda s: 0})())})
for path in ("/usr/bin/claude", r"C:\npm\claude.CMD"):
    cdp_host.which = lambda name: path
    model, args = cdp_login.Model(), started[-1]
    if path.startswith("/"):
        check("the rules go to the model", (args[0], args[args.index("--system-prompt") + 1]), (path, cdp_login.RULES))
    else:
        file = args[args.index("--system-prompt-file") + 1]
        with open(file, encoding="utf-8") as f:
            check("through a file where they would be cut short", (f.read(), any("\n" in x for x in args)), (cdp_login.RULES, False))
    model.close()
check("and that file goes afterwards", os.path.exists(file), False)
cdp._CHILDREN.clear()

server.shutdown()
print(f"{failed} failed" if failed else "login: all passed")
sys.exit(bool(failed))
