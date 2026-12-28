#!/usr/bin/env python3
"""Checks for the cdp.py and cdp_host.py beside this file. `--live` adds the ones that need a browser: they start a hidden one of their
own on another port. Everything here has its own profile, settings, state folder and log, so the ones you use are never touched."""
import atexit, base64, contextlib, glob, http.server, json, os, re, shlex, shutil, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from unittest import mock
HERE = os.path.dirname(os.path.realpath(__file__))
HOME = os.path.realpath(tempfile.mkdtemp(prefix="cdp-test-"))
atexit.register(shutil.rmtree, HOME, ignore_errors=True)
SETTINGS = {"state": os.path.join(HOME, "state"), "profile": os.path.join(HOME, "profile"), "log": os.path.join(HOME, "not-this.log"), "own_cookies": [".shop.test"]}
with open(os.path.join(HOME, "config.json"), "w", encoding="utf-8-sig") as f:  # as Notepad saves it
    json.dump(SETTINGS, f)
os.environ.update(CDP_CONFIG=f.name, CDP_LOG=os.path.join(HOME, "cdp.log"), CHROME_DEBUG_PORT="1")  # nothing answers on port 1
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import cdp
import cdp_host
import cdp_secrets

ENV = dict(os.environ, HOME=HOME, USERPROFILE=HOME, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
PIPES = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")


def python(code, *args, **env):
    return subprocess.run([sys.executable, "-c", code, *args], env={**ENV, **env}, timeout=60, **PIPES)

failed = 0


def check(name, got, want=True):
    global failed
    ok = got == want
    failed += not ok
    if not ok or "-v" in sys.argv:
        print("ok  " if ok else "FAIL", name, "" if ok else f"\n     got  {got!r}\n     want {want!r}")


for op, want in {
    'click [aria-label="Next page"]': ['[aria-label="Next page"]'],
    "click '[aria-label=\"Next page\"]'": ['[aria-label="Next page"]'],
    "click '#a .b'": ["#a .b"], "click form button": ["form button"], "count a, b": ["a, b"], "click #12": ["#12"],
    "text main li:not(.x, .y)": ["main li:not(.x, .y)"], r"click .md\:flex": [r".md\:flex"],
    "wait .toast 5000": [".toast", "5000"], "wait main li": ["main li"], 'gone [title="a 5"] 300': ['[title="a 5"]', "300"],
    "type #q hello  world": ["#q", "hello  world"], 'type #q "hello world"': ["#q", "hello world"],
    "type #q it's \"fine\"": ["#q", "it's \"fine\""], 'type [name="a b"] x': ['[name="a b"]', "x"],
    'attr [title="a b"] href': ['[title="a b"]', "href"], "attr .row a href": [".row a", "href"],
    "shotel '#a img' out.png 0.4": ["#a img", "out.png", "0.4"], 'shotel [x="a b"] "my pic.png"': ['[x="a b"]', "my pic.png"],
    "upload #f 'a b.png' c.png": ["#f", "a b.png", "c.png"],
    'uploadjs document.querySelector("input[type=file]") f.png': ['document.querySelector("input[type=file]")', "f.png"],
    "uploadjs \"document.querySelector('#id')\" f.zip": ["document.querySelector('#id')", "f.zip"],
    'fill #n Sam "S" Lee': ["#n", 'Sam "S" Lee'], 'fill #n ""': ["#n", ""], "choose #c New Zealand": ["#c", "New Zealand"],
    "secret #p op://Vault/Item/field": ["#p", "op://Vault/Item/field"], "secret #p 'ask:Shop console'": ["#p", "ask:Shop console"],
    "downloadclick 'my dir' a[href=\"x y\"]": ["my dir", 'a[href="x y"]'], "until document.title == 'x'": ["document.title == 'x'"],
    "eval '5'": ["'5'"], "shot 'a b.png' full": ["a b.png", "full"], "quiet 200": ["200"], "look Save as": ["Save as"],
}.items():
    check(op, cdp.parse(op)[1], want)
for op in ("click", "type #q", "attr .x", "shotel .x", "until", "nonsense x"):
    try:
        cdp.parse(op)
        check(f"{op!r} is refused", False)
    except SystemExit as e:
        check(f"{op!r} says why", "argument" in str(e) or "unknown op" in str(e))
for a in (["-t", "x", "type #p hunter2"], ["-t", "x", "type", "#p", "hunter2"], ["fill #p hunter2"], ["insert hunter2"], ["click a", 'type [name="a b"] hunter2'],
          ['fill [name="p hunter2'], ["fill\t#p hunter2"], ["fill hunter2"], ["secret #p hunter2"], ["secret", "#p", "hunter2"], ['secret [name="p hunter2']):
    check(f"typed text stays out of the log: {a[:-1]}", "hunter2" not in " ".join(cdp._mask_argv(a)))
check("an op there isn't, and an answer, are logged by their length", [cdp._mask(x) for x in ("fil #pw hunter2", "dialog accept hunter2", "dialog accept", "tabs", "click #a b")]
      + cdp._mask_argv(["dialog", "accept", "hunter2"]), ["fil <11 characters>", "dialog accept <14 characters>", "dialog accept", "tabs", "click #a b", "dialog accept <14 characters>"])
cdp._log("page said \x1b]52;c;x\x07")
with open(cdp.LOG, encoding="utf-8") as f:
    check("nothing in the log can work a terminal", "\x1b" in f.read(), False)
check("the log says where a password came from, and how long what it can't make out is", [cdp._mask(x) for x in ("secret #p 'ask:Shop console'", "secret #p keychain:shop.test/sam", "secret #p hunter2")],
      ["secret #p 'ask:Shop console'", "secret #p keychain:shop.test/sam", "secret <10 characters>"])
check("each tab gets its own ops", cdp._groups(["-t", "a", "text h1", "-t", "b", "click x", "text p"]),
      [("a", "a", None, ["text h1"]), ("b", "b", None, ["click x", "text p"])])
check("the summary names every op", [o for o in cdp.OPS if not re.search(rf"\b{o}\b", cdp.SUMMARY)], [])
check("mod is cmd on a Mac and ctrl elsewhere", cdp._chord("mod+b"), cdp._chord("cmd+b" if cdp_host.MAC else "ctrl+b"))
with mock.patch.object(cdp_host, "WINDOWS", True):
    check("a Windows path keeps its backslashes", [cdp.parse(x)[1] for x in (r"shot C:\Users\me\a.png full", r"upload #f 'C:\my docs\a.pdf' D:\b.png")],
          [[r"C:\Users\me\a.png", "full"], ["#f", r"C:\my docs\a.pdf", r"D:\b.png"]])

# cdp_host: settings, locks, the time limit

check("settings are read", (cdp_host.CONFIG, cdp_host.STATE, cdp_host.PROFILE), (SETTINGS, SETTINGS["state"], SETTINGS["profile"]))
check("$CDP_LOG beats the setting", (cdp_host.LOG, python("import cdp_host; print(cdp_host.LOG)", CDP_LOG="").stdout.strip()), (os.environ["CDP_LOG"], SETTINGS["log"]))
check("a separate login keeps its own cookies", cdp.SEPARATE_OWN, {"shop.test"})
with mock.patch.object(cdp, "_call", lambda *a: {"cookies": [{"name": "s", "value": "v", "domain": d, "session": True} for d in ("shop.test", ".shop.test", "app.shop.test", ".app.shop.test", "notshop.test")]}):
    check("and those of their subdomains", [c["domain"] for c in cdp._shared_cookies(None)], ["notshop.test"])
r = python("import cdp, cdp_host; print(sorted(cdp.SEPARATE_OWN), cdp_host.CONFIG, cdp_host.PROFILE)", CDP_CONFIG=os.path.join(HOME, "none.json"))
check("no settings file is fine", r.stdout.strip(), f"['localhost'] {{}} {os.path.join(HOME, '.chrome-debug-profile')}")
for text in ('{"state": ', '["state"]'):
    with open(os.path.join(HOME, "bad.json"), "w") as f:
        f.write(text)
    r = python("import cdp", CDP_CONFIG=f.name)
    check(f"a broken settings file is one plain sentence: {text}", (r.returncode, r.stderr.count("\n"), f.name in r.stderr), (1, 1, True))

held = os.path.join(HOME, "held")
with cdp_host.lock(held):
    second = subprocess.Popen([sys.executable, "-c", "import cdp_host, sys, time\nwith cdp_host.lock(sys.argv[1], 'waiting'): print(time.time())", held], env=ENV, **PIPES)
    said, freed = second.stderr.readline(), time.time()
check("two processes take turns with a lock", (said, float(second.communicate()[0]) >= freed), ("waiting\n", True))

STUCK = "import cdp_host, os, signal, socket, threading, time\na, b = socket.socketpair()\n"
r = python(STUCK + "cdp_host.limit(1, lambda: os._exit(124))\nwith cdp_host.untimed(): time.sleep(1.5)\nprint('still going', flush=True)\na.recv(1)")
check("the limit ends a run stuck in a socket, and untimed time isn't counted", (r.stdout, r.returncode), ("still going\n", 124))
r = python(STUCK + "signal.signal(signal.SIGINT, lambda *a: None)\ncdp_host.hear_signals(lambda sig, frame: os._exit(40 + sig))\n"
           "threading.Timer(0.3, signal.raise_signal, (signal.SIGINT,)).start()\na.recv(1)")
check("a signal is heard while the main thread is stuck", r.returncode, 42)

r = python("""import signal, threading
t = threading.Thread(target=__import__, args=("cdp",)); t.start(); t.join()
import cdp
cdp._OPEN.append(type("Socket", (), {"shutdown": lambda self: print("socket closed")})())
try: signal.raise_signal(signal.SIGINT)
finally: print("cleaned up")""")
check("a script that imports cdp, in any thread, keeps its own ctrl-c, and its sockets are closed at the end", (r.stdout, "ValueError" in r.stderr), ("cleaned up\nsocket closed\n", False))
r = python(r"""import cdp, signal, sys
def start(force):
    print("a\x1b[31mb\tc\nd\x9b\x7fé", signal.getsignal(signal.SIGINT) is cdp._signalled)
    sys.exit("no\x1b]52;c;aGk=\x07")
cdp.start, sys.argv = start, ["cdp", "start"]
cdp.main()""")
check("the command hears ctrl-c, and nothing it prints can work the terminal", (r.stdout, r.stderr), ("a[31mb\tc\ndé True\n", "no]52;c;aGk=\n"))

# cdp_host: the browser. Every system is played on any system, so nothing real is looked for, started or stopped

MACHINES = {"mac": dict(MAC=True, WINDOWS=False, LINUX=False), "windows": dict(MAC=False, WINDOWS=True, LINUX=False), "linux": dict(MAC=False, WINDOWS=False, LINUX=True)}
FOLDERS = {"HOME": HOME, "USERPROFILE": HOME, "ProgramFiles": os.path.join(HOME, "Programs"), "ProgramFiles(x86)": os.path.join(HOME, "Programs86"), "LocalAppData": os.path.join(HOME, "Local")}
norm = os.path.normpath


def finds(machine, *there):
    """What browser() picks on that system when only these files are there."""
    there = [norm(p if p.startswith("/") else os.path.join(HOME, p)) for p in there]
    with mock.patch.multiple(cdp_host, CONFIG={}, **MACHINES[machine]), mock.patch.dict(os.environ, FOLDERS), mock.patch("os.path.exists", lambda p: norm(p) in there), \
            mock.patch("shutil.which", lambda n: next((p for p in there if os.path.basename(p) == n), None)):
        got = cdp_host.browser()
    return got and os.path.relpath(got, HOME).replace(os.sep, "/") if got and norm(got).startswith(HOME) else got and got.replace(os.sep, "/")


check("no browser", [finds(m) for m in MACHINES], [None] * 3)
check("an installed browser, by order of preference", (finds("mac", "/Applications/Brave Browser.app", "Applications/Google Chrome.app"), finds("windows", "Programs86/Microsoft/Edge/Application/msedge.exe"),
      finds("windows", "Programs86/Microsoft/Edge/Application/msedge.exe", "Local/Google/Chrome/Application/chrome.exe"), finds("linux", "bin/brave-browser", "bin/chromium")),
      ("Applications/Google Chrome.app", "Programs86/Microsoft/Edge/Application/msedge.exe", "Local/Google/Chrome/Application/chrome.exe", "bin/chromium"))
for machine, place, name in (("mac", "mac_arm-%s/chrome-mac-arm64", "Google Chrome for Testing.app"), ("windows", "win64-%s/chrome-win64", "chrome.exe"), ("linux", "linux-%s/chrome-linux64", "chrome")):
    for folder, version in ((".cache/puppeteer", "99.0.1.2"), (".chrome-for-testing", "131.0.6778.9"), (".chrome-for-testing", "131.0.6778.204")):
        os.makedirs(os.path.join(HOME, folder, "chrome", place % version, name))
    check(f"the newest Chrome for Testing comes first: {machine}", finds(machine, "/Applications/Google Chrome.app", "Local/Google/Chrome/Application/chrome.exe", "bin/google-chrome"),
          f".chrome-for-testing/chrome/{place % '131.0.6778.204'}/{name}")
for folder in (".cache", ".chrome-for-testing"):
    shutil.rmtree(os.path.join(HOME, folder))
with mock.patch.dict(cdp_host.CONFIG, browser=HOME):
    check("the browser setting beats everything", cdp_host.browser(), HOME)


def starts(machine, app, force=False, fronts=(), answers=True):
    """The commands start_browser runs on that system, as (command, options)."""
    ran, fronts = [], iter(fronts)
    note = lambda cmd, **kw: ran.append((cmd, kw))
    with mock.patch.multiple(cdp_host, browser=lambda: app, fetch=mock.Mock(side_effect=None if answers else OSError), _front=lambda: next(fronts, "editor"), _bundle=lambda app: "browser",
                             _out=lambda *cmd, **kw: note(cmd, **kw) or "", **MACHINES[machine]), \
            mock.patch.multiple("subprocess", create=True, run=note, Popen=note, STARTUPINFO=dict, STARTF_USESHOWWINDOW=1), mock.patch("time.sleep"), mock.patch("builtins.print"):
        try:
            cdp_host.start_browser(9, force)
        except SystemExit as e:
            ran.append((str(e), {}))
    return ran


def begun(error, **kw):
    with mock.patch.multiple(cdp_host, fetch=mock.Mock(side_effect=error), start_browser=mock.Mock()), mock.patch("builtins.print"):
        cdp.start(**kw)
        return cdp_host.start_browser.call_args


check("start leaves a browser alone if one is there, busy or not", [begun(x) for x in (None, TimeoutError)], [None] * 2)
check("start starts one if none is, or with --force", [begun(ConnectionRefusedError), begun(None, force=True)], [mock.call(1), mock.call(1, force=True)])
FLAGS = [f"--user-data-dir={SETTINGS['profile']}", "--remote-debugging-port=9", "--no-first-run", "--no-default-browser-check"]
check("on a Mac it opens behind, and focus goes back when it is taken", [c for c, _ in starts("mac", "/A/X.app/Contents/MacOS/X", fronts=("editor", "browser", "editor", "browser"))],
      [["open", "-gna", "/A/X.app", "--args", *FLAGS]] + [["open", "-b", "editor"]] * 2)
(cmd, how), = starts("windows", "chrome.exe")
check("on Windows it starts minimised and inactive", (cmd, how["startupinfo"]), (["chrome.exe", *FLAGS], {"dwFlags": 1, "wShowWindow": 7}))
check("on Linux it starts apart from this process", [c for c, _ in starts("linux", "/bin/chrome")], [["/bin/chrome", *FLAGS]])
stop, _ = starts("linux", "/bin/chrome", force=True)
(cmd, how), _ = starts("windows", "chrome.exe", force=True)
check("--force ends the browser with our profile first", (stop[0][:3], cmd[0], how["env"]["CDP_OURS"]), (("pkill", "-f", "--"), "powershell", stop[0][3]))
ours = os.path.join(HOME, "a+b (me)")  # this one is real, on processes of our own that stand in for browsers
stand_ins = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "--user-data-dir=" + x, *more])
             for x, *more in ((ours, "--no-first-run"), (ours, "about:blank"), (ours,), (ours + "-work", "--no-first-run"), (ours + " old", "--no-first-run"), (os.path.join(HOME, "aab (me)"),))]
with mock.patch.object(cdp_host, "PROFILE", ours):
    cdp_host._quit_browser()
check("and no other", [p.poll() is None for p in stand_ins], [False] * 3 + [True] * 3)
for p in stand_ins:
    p.kill(), p.wait()
check("a browser that never answers is said, with how to look into it", starts("linux", "/bin/chrome", answers=False)[-1][0], "chrome did not open port 9. Start it by hand to see why: " + shlex.join(["/bin/chrome", *FLAGS]))
check("no browser says how to get one", "npx @puppeteer/browsers install" in starts("linux", None)[0][0])


def shows(machine, call, *a, tools=(), prints=""):
    """What notify or ask runs there, and what it makes of the answer."""
    ran = []
    with mock.patch.multiple(cdp_host, _out=lambda *cmd, **kw: ran.append((cmd, kw)) or prints, **MACHINES[machine]), mock.patch("shutil.which", lambda n: n in tools):
        try:
            got = call(*a)
        except SystemExit as e:
            got = str(e)
    return ran[0][0][0] if ran else "", got, ran


check("a banner on each system", [shows(m, cdp_host.notify, "a", "b")[:2] for m in MACHINES], [("osascript", None), ("powershell", None), ("notify-send", None)])
check("a box on each system", [shows(m, cdp_host.ask, "Shop", tools=t, prints=p)[:2] for m, t, p in (("mac", (), "p w \n"), ("windows", (), base64.b64encode("pä".encode()).decode() + "\n"),
      ("linux", ("zenity", "kdialog"), "pw\n"), ("linux", ("kdialog",), "pw\n"))], [("osascript", "p w "), ("powershell", "pä"), ("zenity", "pw"), ("kdialog", "pw")])
check("a box nobody answers", [shows(m, cdp_host.ask, "Shop", tools=("zenity",))[1] for m in MACHINES], [None] * 3)
check("no program to show a box with", "zenity or kdialog" in shows("linux", cdp_host.ask, "Shop")[1])
check("on Windows the words go in as values, not as script", (lambda ran: ("$(rm)" in str(ran[0][0]), ran[0][1]["env"]["CDP_TEXT"]))(shows("windows", cdp_host.notify, "a", "$(rm)")[2]), (False, "$(rm)"))

done = lambda code, out="", err="": lambda cmd, **kw: subprocess.CompletedProcess(cmd, code, out, err)
got = []
for there, result in ((False, None), (True, done(0, "pw\n")), (True, done(1, err="no such item\n"))):
    with mock.patch.object(cdp_host, "which", lambda n: there), mock.patch("subprocess.run", result):
        try:
            got.append(cdp._onepassword("op://a/b/c"))
        except SystemExit as e:
            got.append(str(e))
check("1Password through its own command", ("not installed" in got[0], got[1:]), (True, ["pw", "1Password: no such item"]))

was, tool = os.getcwd(), "cdptool" + ".exe" * cdp_host.WINDOWS
for folder in ("planted", "installed"):
    os.mkdir(os.path.join(HOME, folder))
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe") if cdp_host.WINDOWS else "/bin/sh", os.path.join(HOME, folder, tool))
os.chdir(os.path.join(HOME, "planted"))
with mock.patch.object(cdp_host, "WINDOWS", True), mock.patch.dict(os.environ, PATH=os.path.join(HOME, "installed")):
    got = [os.path.dirname(cdp_host.which("cdptool"))]
    os.environ["PATH"] = os.path.join(HOME, "nothing")
    got += [cdp_host.which("cdptool"), cdp_host._out("cdptool", "-c" if not cdp_host.WINDOWS else "/upn", "echo planted")]
os.chdir(was)
check("on Windows a program in the current folder isn't taken for an installed one", got, [os.path.join(HOME, "installed"), None, ""])


class Page:
    """Stands in for a tab, as far as `secret` needs one. It moves to another address while the password is being looked up."""
    def __init__(self, then):
        self.at, self.then, self.typed = "https://shop.test/login", then, []

    def js(self, expr):
        return self.at

    def once(self, method, params):
        self.typed.append(params["text"])

    def find(self, site, account=""):
        self.at = self.then
        return "pw"


def secret(ref, then="https://shop.test/login"):
    page = Page(then)
    with mock.patch.object(cdp_secrets, "find", page.find), mock.patch.object(cdp, "_onepassword", page.find):
        try:
            return cdp.op_secret(page, ["#p", ref]), page.typed
        except SystemExit as e:
            return str(e), page.typed


check("a stored password is typed on its own site", secret("keychain:shop.test"), ("typed keychain:shop.test into #p", ["pw"]))
check("but not if the page moved on while the store was waiting", secret("keychain:shop.test", "https://evil.test/login"), ("this page is https://evil.test, not https://shop.test, so the password was not typed", []))
for ref in ("hunter2", "keychain:", "keychain:/sam"):
    said, typed = secret(ref)
    check(f"secret says what it takes, and doesn't repeat what it was given: {ref}", ([x in said for x in ("keychain:<site>", "op://<vault>", "ask:<label>", "hunter2")], typed), ([True] * 3 + [False], []))


def again(error=None):
    """Which tab a run is in after its connection dropped, when opening it again gives this error and another tab would match now."""
    with mock.patch.multiple(cdp, _pick=mock.Mock(side_effect=["ws://x/page/A", "ws://x/page/B"]), _separate=lambda tid: "", create_connection=mock.Mock(side_effect=[mock.Mock(), error or mock.Mock(), mock.Mock()])):
        tab = cdp.Tab("shop")
        tab._drop()
        try:
            tab.connect()
        except SystemExit as e:
            return str(e)
        return cdp.create_connection.call_args.args[0]


check("a run opens its own tab again, and no other if that is gone", (again(), again(cdp.WebSocketBadStatusException("no such tab", 500))), ("ws://x/page/A", "the tab this run was working in is not open any more, so it stopped there"))


def news(folder):
    """What the browser says about two downloads at once, when the first ends while the second is still going."""
    for what, guid, more in (("WillBegin", "g1", {"suggestedFilename": "one.txt"}), ("WillBegin", "g2", {"suggestedFilename": "two.txt"}), ("Progress", "g1", {"state": "completed"}),
                             ("Progress", "g2", {"state": "inProgress"}), ("Progress", "g2", {"state": "completed"})):
        if more.get("state") == "completed":
            with open(os.path.join(folder, guid), "w") as f:
                f.write(guid)
        yield json.dumps({"method": "Browser.download" + what, "params": {"guid": guid, **more}})


saved = os.path.join(HOME, "saved")
with mock.patch.multiple(cdp, _json=lambda path: {"webSocketDebuggerUrl": ""}, create_connection=lambda *a, **kw: mock.Mock(recv=news(saved).__next__)):
    said = cdp._download(saved, lambda: None)
check("two downloads at once are both saved under their own names", (said.count("completed"), {n: open(os.path.join(saved, n)).read() for n in sorted(os.listdir(saved))}), (2, {"one.txt": "g1", "two.txt": "g2"}))

cdp._remove(cdp.REAPED)
with mock.patch("subprocess.Popen") as spawned:
    cdp._reap_if_due(), cdp._reap_if_due()
    os.utime(cdp.REAPED, (time.time() - 301,) * 2)
    cdp._reap_if_due()
check("idle tabs are looked at once in 5 minutes", [c.args[0][1:] for c in spawned.call_args_list], [[cdp.SELF, "reap"]] * 2)
os.remove(cdp.REAPED)

check("questions about losing or paying aren't agreed to", [bool(cdp.LOSES.search(q)) for q in ("Delete all?", "Close your account?", "Subscribe for 9 a month?", "Continue for €9?", "Deactivate your account?", "Destroy this server?", "Transfer $500 to Sam?", "Leave without saving?", "Empty the bin?",
      "Continue?", "Use this address?", "Send again?")], [True] * 9 + [False] * 3)
check("only a window hidden behind fullscreen ones is made fullscreen", [cdp._stranded(1, w) for w in ({1: "normal"}, {1: "normal", 2: "fullscreen"}, {1: "normal", 2: "normal", 3: "fullscreen"},
      {1: "normal", 2: "minimized"}, {1: "fullscreen", 2: "fullscreen"}, {2: "fullscreen"})], [False, True, False, False, False, False])

PAGES = {"/": """<!doctype html><title>Shop</title><h1>Basket</h1><style>#hid{opacity:0;position:absolute}</style>
<button id=add onclick="setTimeout(()=>{note.textContent='Added to basket';this.textContent='Remove'},150)">Add</button><p id=note></p>
<button id=dead onclick="1">Does nothing</button><button id=off disabled>Pay</button>
<div style="position:relative;width:200px"><button id=under onclick="note.textContent='under hit'">Under</button><div id=lid style="position:absolute;inset:0">Lid</div></div>
<button id=late onclick="setTimeout(()=>document.body.insertAdjacentHTML('beforeend','<button id=came onclick=note.textContent=&quot;came&quot;>Came late</button>'),700)">Later</button>
<button id=ask onclick="note.textContent=confirm('Delete all?')?'deleted':'kept'">Delete</button><button id=go onclick="note.textContent=confirm('Continue?')?'went on':'stayed'">Go on</button><button id=al onclick="alert('hi');note.textContent='told'">Tell</button>
<input id=pw type=password aria-label=Password><input id=q aria-label=Search placeholder=Find><label><input id=hid type=checkbox>Agree to terms</label>
<a href=/two>Second page</a><div id=card style="cursor:pointer" onclick="note.textContent='card'">Card</div>
<button aria-label="Next page" onclick="note.textContent='next'">&gt;</button><button id=slow onclick="fetch('/slow').then(r=>r.text()).then(t=>note.textContent=t)">Load</button>
<div id=host></div><iframe srcdoc="<button onclick=&quot;parent.note.textContent='from frame'&quot;>In frame</button>" style="margin:30px"></iframe>
<div style="height:3000px"></div><button id=low onclick="note.textContent='low'">Low down</button>
<script>host.attachShadow({mode:'open'}).innerHTML='<button>In shadow</button>';host.shadowRoot.querySelector('button').onclick=()=>note.textContent='from shadow'</script>""",
         "/form": """<!doctype html><title>Form</title><h1>Form</h1><p id=note>none</p><label>Name <input id=nm value="Old Name"></label>
<label>Country <select id=ct onchange="note.textContent=this.value"><option>Austria<option>Australia<option disabled>Atlantis</select></label>
<button onclick="note.textContent='picked'">Pick one</button><button onclick="note.textContent='reset'">Reset password</button><button onclick="note.textContent='allowed'">Allow all cookies</button><button onclick="note.textContent='one'">Open</button><button onclick="note.textContent='two'">Open</button>
<a href=/two target=_blank>New window</a><input type=password id=pw aria-label=Password><p>Price: 12 dollars</p>""",
         "/robot": """<!doctype html><title>Robot</title><h1>Check</h1><p id=note>none</p><input type=password id=pw aria-label=Password>
<div style="width:300px;height:65px"><input type=hidden name=cf-turnstile-response id=tok></div>
<button onclick="note.textContent=tok.value?'in':'refused'">Go</button>""",
         "/wrap": """<!doctype html><title>Wrap</title><p id=note>none</p><p style="width:300px;font:20px/40px monospace" onclick="note.textContent='missed'">aaaaaaaaaaaaaaaaaa <a
id=w href="#" onclick="event.stopPropagation();note.textContent='hit'">link<br>here</a></p>""",
         "/split": "<!doctype html><title>Split</title><p id=note>none</p><p>Enter the code we emailed you</p>" + "<input maxlength=1 aria-label=Digit>" * 6
         + "<script>const all=[...document.querySelectorAll('input')];all.forEach((e,i)=>e.oninput=()=>{all[i+1]?.focus();note.textContent=all.map(x=>x.value).join('')==='482913'?'in':'typing'})</script>",
         "/popup": "<!doctype html><title>Opener</title><p id=note>none</p><button onclick=\"open('/asks', 'a', 'width=300,height=300')\">Pop up</button>",
         "/asks": "<!doctype html><title>Asks</title><button onclick=\"opener.document.querySelector('#note').textContent = 'in'; window.close()\">Agree</button>",
         "/two": "<!doctype html><title>Two</title><h1>Second</h1><a href=/>Back</a>",
         "/held": "<!doctype html><title>Held</title><h1>Stream</h1><script>fetch('/hang')</script>",
         "/busy": "<!doctype html><title>Busy</title><p id=t></p><script>new EventSource('/ticks').onmessage=()=>t.textContent=Math.random()</script>"}


class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path == "/ticks":  # 20 a second for 15 s. From here, because a hidden tab's own timers are slowed down
            self.close_connection = True
            with contextlib.suppress(OSError):
                self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n")
                for _ in range(300):
                    self.wfile.write(b"data: x\n\n")
                    time.sleep(0.05)
            return
        if self.path == "/hang":
            time.sleep(25)
        if self.path == "/late":  # a site that takes a while to answer
            time.sleep(1.5)
        if self.path == "/slow":
            time.sleep(0.8)
        body = ("loaded slowly" if self.path == "/slow" else PAGES.get(self.path.split("?")[0], "")).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass

    def log_message(self, *a):
        pass


class Web(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *a):  # a tab closed mid-request
        pass


SPAN = ("eval 'from ' + Date.now()", "sleep 900", "eval 'to ' + Date.now()")


def spans(out):
    return list(zip(map(int, re.findall(r'"from (\d+)"', out)), map(int, re.findall(r'"to (\d+)"', out))))


def overlap(a, b):
    return max(a[0], b[0]) < min(a[1], b[1])


for a in (["tabs"], ["newtab", "x.test"], ["close", "1"], ["front", "1"], ["targets"], ["follow"], ["windows"], ["reap"], ["each", "x.test", "text h1"], ["isolated", "x.test"], ["share-logins"],
          ["loadext", "x"], ["login", "x.test"], ["hold"], ["-t", "x", "look"], ["-t", "x", "text h1", "-t", "y", "text h1"], ["text h1"]):
    with mock.patch.object(sys, "argv", ["cdp", *a]), mock.patch("signal.set_wakeup_fd"):
        try:
            got = cdp.main()
        except SystemExit as e:
            got = e.code
    check(f"without a browser, one plain sentence: {a}", got, "port 1 is not open. Run `cdp start`.")
web = Web(("127.0.0.1", 0), Site)  # answers anything, which is enough to pass for a browser until it is really needed
threading.Thread(target=web.serve_forever, daemon=True).start()
with mock.patch.dict(os.environ, http_proxy="http://127.0.0.1:1", no_proxy=".corp.test"):
    try:
        got = cdp.create_connection(f"ws://127.0.0.1:{web.server_port}/", timeout=20)
    except Exception as e:
        got = type(e).__name__
check("the browser is reached directly when there is a proxy for the web", got, "WebSocketBadStatusException")  # which is that server's own answer
os.mkdir(os.path.join(HOME, "look"))  # a folder of its own, never emptied: the reap that a run leaves behind reads it too, and Windows won't delete a file in use
for how, command in (("as a file", [os.path.join(HERE, "cdp.py")]), ("as an installed command", ["-c", "import sys; from cdp import main; sys.exit(main())"])):
    with open(os.path.join(HOME, "look", "sitecustomize.py"), "w") as f:  # Python runs this first in every process, so it can look at the end
        f.write("""import atexit, sys
@atexit.register
def look():
    copies = {id(m): m for m in map(sys.modules.get, ("cdp", "__main__")) if hasattr(m, "_OPEN")}
    print(len(copies), all(sys.modules["cdp_login"].cdp is m for m in copies.values()))""")
    r = subprocess.run([sys.executable, *command, "login"], env=dict(ENV, PYTHONPATH=os.path.join(HOME, "look") + os.pathsep + ENV["PYTHONPATH"], CHROME_DEBUG_PORT=str(web.server_port)), timeout=60, **PIPES)
    check(f"started {how}, there is one copy of cdp, and cdp_login has it too", (r.stdout, r.returncode, "login needs a site" in r.stderr), ("1 True\n", 1, True))


def headless():
    """A browser that shows nothing: $CDP_TEST_BROWSER, else the headless shell Playwright downloads, else an installed one."""
    app, cache = os.environ.get("CDP_TEST_BROWSER"), "~/Library/Caches" if cdp_host.MAC else os.environ.get("LOCALAPPDATA") if cdp_host.WINDOWS else "~/.cache"
    if not app:
        folder = os.path.expanduser(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or os.path.join(cache, "ms-playwright"))
        app = max((p for n in ("chrome-headless-shell", "headless_shell") for p in glob.glob(os.path.join(folder, "chromium_headless_shell-*", "*", n + ".exe" * cdp_host.WINDOWS))),
                  default=None, key=lambda p: int(re.search(r"shell-(\d+)", p)[1])) or cdp_host.browser()
    if not app:
        sys.exit("--live needs a Chromium browser: npx playwright install chromium-headless-shell, or put the path of one in CDP_TEST_BROWSER")
    if app.endswith(".app"):
        app = os.path.join(app, "Contents", "MacOS", os.path.basename(app)[:-4])
    # A full Chrome gives background tabs little processor time, which on a busy machine is none for seconds on end. The shell doesn't do
    # that. No sandbox on Linux: the pages here are our own, and some systems let only an installed browser have one
    full = ["--headless=new", "--disable-gpu", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows", "--disable-background-timer-throttling"]
    return [app] + full * ("shell" not in os.path.basename(app)) + ["--no-sandbox"] * cdp_host.LINUX


def live():
    base, profile = f"http://127.0.0.1:{web.server_port}", SETTINGS["profile"]
    chrome = subprocess.Popen([*headless(), "--remote-debugging-port=0", "--user-data-dir=" + profile, "--no-first-run", "--no-default-browser-check", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port_file, port, end = os.path.join(profile, "DevToolsActivePort"), [], time.time() + 60
        while not port:
            if chrome.poll() is not None or time.time() > end:
                sys.exit(f"the test browser did not start: {chrome.args[0]}")
            time.sleep(0.05)
            with contextlib.suppress(OSError):  # not there yet, or being written
                with open(port_file) as f:
                    port = f.read().split()
        env = dict(ENV, CHROME_DEBUG_PORT=port[0])
        while time.time() < end:  # the port opens before the browser can answer on it
            try:
                if any(t["type"] == "page" for t in json.loads(cdp_host.fetch(int(port[0]), "/json"))):
                    break
            except OSError:
                time.sleep(0.2)

        def begin(*a):
            return subprocess.Popen([sys.executable, os.path.join(HERE, "cdp.py"), *a], env=env, **PIPES)

        def run(*a, wait=120):
            p = begin(*a)
            try:
                out, err = p.communicate(timeout=wait)
            finally:
                p.kill()
            return out.strip(), err.strip(), p.returncode, p.pid

        def took(pid, start, end):
            """Seconds between two things in one run, going by its log: how long Python takes to start says nothing about cdp."""
            with open(env["CDP_LOG"], encoding="utf-8") as f:
                at = [(datetime.fromisoformat(m[1]).timestamp(), m[2]) for m in re.finditer(rf"^(.{{23}}) {pid} (.*)", f.read(), re.M)]
            return next(t for t, line in reversed(at) if line.startswith(end)) - next(t for t, line in at if line.startswith(start))

        def tab(path="/"):
            for _ in range(5):  # a tab to work in is not what is being checked, and on a very busy machine one can fail to open in time
                out, err, code, _ = run("newtab", base + path)
                if not code:
                    return out.split("\n")[0].split()[-1]
            sys.exit(f"no tab could be opened: {err}")

        def clicking():
            one = tab()
            do = lambda *ops: run("-t", "id:" + one, *ops)
            out, err, code, _ = do("nav " + base, "text h1")
            check("nav waits for the page, and a run ending in a read gets no report", (out.split("\n")[-1], code), ("Basket", 0))

            seen = do("look")[0]
            n = lambda label: re.search(rf'(#\d+) \w+ "{label}"', seen)[1]
            for want in ('button "Add"', 'button "Pay" (disabled)', 'heading "Basket"', 'clickable "Card"', 'button "In frame"',
                         'button "In shadow"', 'button "Next page"', 'link "Second page"', "-- off screen --"):
                check(f"look lists {want}", want in seen)
            check("look [text] narrows the list", len(do("look add")[0].split("\n")), 2)

            out = do("click " + n("Add"))[0]
            check("a click reports the text that appeared", "text: Added to basket" in out)
            check("a click reports the control that changed", re.search(r'~ #\d+ button "Remove"', out) is not None)
            check("a number whose new label was reported can be clicked again", do("click " + n("Add"))[2], 0)
            do("eval document.querySelector('#dead').textContent = 'Wipe everything'")
            out, err, code, _ = do("click " + n("Does nothing"))
            check("a number is refused if its label changed unseen", (code, "now reads 'Wipe everything'" in err), (1, True))
            check("a click that does nothing says so", "no text or control on the page changed" in do("click #dead")[0])
            check("a request the click started is waited for", "text: loaded slowly" in do("click #slow")[0])
            for label, said in (("In frame", "from frame"), ("In shadow", "from shadow"), ("Low down", "low"), ("Card", "card")):
                check(f"click by number: {label}", do("click " + n(label), "text #note")[0].split("\n")[-1], said)
            check("quotes in a selector survive", do('click [aria-label="Next page"]', "text #note")[0].split("\n")[-1], "next")
            check("a link over two lines is clicked on a line", [do("nav " + base + "/wrap", c, "text #note")[0].split("\n")[-1] for c in ("click #w", "clicktext link")], ["hit", "hit"])
            do("nav " + base)
            check("clicktext scrolls to what is off screen", do("eval scrollTo(0,0)", "clicktext Low down", "text #note")[0].split("\n")[-1], "low")

            out, err, code, _ = do("click " + n("Under"), "text h1")
            check("a covered number is refused, and says by what", (code, "covered by div#lid" in err, "stopped at step 1 of 2" in err), (1, True, True))
            check("a covered css selector is clicked, with a note", "(it is covered by div#lid" in do("click #under")[0])
            check("a disabled number is refused", "is disabled" in do("click " + n("Pay"))[1])
            check("an element that turns up late is waited for", do("click #late", "click #came", "text #note")[0].split("\n")[-1], "came")
            out, err, code, _ = do("click #late-button")
            check("a miss lists what is close, cause last", ("closest on the page" in err, "no element matches" in err.split("\n")[-1]), (True, True))
            check("a bad selector is explained", "clicktext" in do("click button:contains(Add)")[1])

        def asking():
            one = tab()
            do = lambda *ops: run("-t", "id:" + one, *ops)
            do("nav " + base)
            out, err, code, _ = do("click #ask", "text h1")
            check("an unanswered question is cancelled and stops the run", (code, "Delete all?" in out, "Basket" in out), (1, True, False))
            check("cancelled means cancelled", do("text #note")[0], "kept")
            check("a harmless question is accepted", do("click #go", "text #note")[0].split("\n")[-1], "went on")
            check("dialog accept agrees", do("dialog accept", "click #ask", "text #note")[0].split("\n")[-1], "deleted")
            out, _, code, _ = do("click #al", "text #note")
            check("an alert is closed and the run goes on", (code, out.split("\n")[-1]), (0, "told"))

            out = do("type #pw hunter2")[0]
            check("a password never shows in the report", ("hunter2" not in out, "(hidden)" in out), (True, True))
            check("typed text shows", '= "cats"' in do("type #q cats")[0])
            with open(env["CDP_LOG"], encoding="utf-8") as f:
                check("typed text is not in the log", "hunter2" not in f.read())
            if not cdp_host.WINDOWS:  # its files have no such mode: the folder keeps other users out
                check("the log is private", oct(os.stat(env["CDP_LOG"]).st_mode)[-3:], "600")
            check("a keychain password is refused on the wrong site", "was not typed" in do("secret #pw keychain:example.com")[1])

            out = do("clicktext Second page")[0]
            check("a click to another page lists that page", ("now on: Two" in out, 'link "Back"' in out), (True, True))
            check("an old number on a new page is refused", "is not on the page any more" in do("click #3")[1])
            check("until passes", do("until document.title === 'Two'")[2], 0)
            check("until gives up in the time given", ("still not true" in (r := do("until 300 window.nope.x"))[1], took(r[3], "op until", "op until raised") < 9), (True, True))  # it would be 10 if not given
            check("let can be declared twice, and promises still resolve", (do("eval const x = 1; x")[0], do("eval const x = 2; Promise.resolve([x])")[0]), ("1", "[2]"))
            check("peek refuses side effects and says what to use", "`eval`" in do("peek document.title = 'x'")[1])

        def timing():
            one = tab()
            do = lambda *ops: run("-t", "id:" + one, *ops)
            do("nav " + base)
            do("nav " + base)
            r = run("--budget", "2", "-t", "id:" + one, "eval new Promise(() => {})")
            check("a run stops at --budget, though it is stuck", (r[2], r[1], took(r[3], "op eval", "budget 2s spent") < 4), (124, "budget of 2s spent, socket closed", True))
            check("the tab still works afterwards", do("text h1")[0], "Basket")
            if not cdp_host.WINDOWS:
                r = run("--budget", "2", "-t", "id:" + one, "pipe sleep 60")
                check("and ends what pipe had started", (r[2], r[1]), (124, "budget of 2s spent, socket closed"))
            dead = run("-t", "id:" + one, "nav http://127.0.0.1:1/")
            check("a page that can't be reached is an error", (dead[2], "ERR_" in dead[1]), (1, True))

            check("newtab returns once the address is open", run("-t", "id:" + tab("/late"), "eval location.pathname")[0], '"/late"')
            two = tab("/two")
            do("nav " + base)
            meet = lambda mine, other: (f"eval localStorage.{mine} = 1", f"until 30000 localStorage.{other}", "text h1")  # each waits for the other
            out, _, code, _ = run("-t", "id:" + one, *meet("a", "b"), "-t", "id:" + two, *meet("b", "a"))
            check("two tabs run at once", ("Basket" in out, "Second" in out, code), (True, True, 0))
            out, err, code, _ = run("each", *(base + x + "?each" for x in ("/", "/two", "/nope", "/")), "text h1")
            check("each runs on every page, and one failing doesn't stop the rest",
                  (out.count("== "), out.count("Basket"), out.count("Second"), code, "1 of 4 tabs failed" in err), (4, 2, 1, 1, True))
            check("each closes its tabs", "?each" in run("tabs")[0], False)
            check("closing a tab that isn't there is one plain sentence", run("close", "nope")[1:3], ("no tab has id nope. Run `cdp tabs`.", 1))
            with ThreadPoolExecutor(2) as pool:
                outs = [f.result()[0] for f in [pool.submit(do, "hover #add", *SPAN, "hover #add", "text h1") for _ in range(2)]]
            check("two runs acting on one tab take turns", overlap(*spans("\n".join(outs))), False)
            for says, after, mine in (("a run that only reads doesn't wait its turn", ("hover #add",), ()), ("a run that has finished acting lets the next one in", (), ("hover #add",))):
                do("eval delete window.finish")
                slow = begin("-t", "id:" + one, "hover #add", "until 90000 window.finish", *after, "text h1")
                slow.stdout.readline()  # "hovered #add": it has its turn now
                check(says, (do(*mine, "text h1")[0].split("\n")[-1], slow.poll()), ("Basket", None))
                do("eval window.finish = 1")
                slow.communicate()

        def loading():
            one = tab()
            do = lambda *ops: run("-t", "id:" + one, *ops)
            do("nav " + base)
            do("nav " + base + "/two", "eval document.querySelector('a').onclick = () => { document.title = 'Newer'; return false }")
            check("a new title is reported", do("click a")[0].split("\n")[-1], "title: Newer")
            out = do("nav " + base + "/two", "reload", "eval document.readyState + (performance.now() < 2000)")[0]
            check("reload waits for its own load, not the one before", '"completetrue"' in out)
            out, _, _, pid = do("loaded " + base + "/held", "text h1")
            check("a request held open doesn't hold up loaded", (out.split("\n")[-1], took(pid, "op loaded", "op text") < 9), ("Stream", True))
            out, _, _, pid = do("nav " + base + "/busy", "press Tab")
            check("a page that never settles is capped", ("still changing" in out, took(pid, "op press", "exit") < 9), (True, True))
            subprocess.run([sys.executable, "-c", f"import cdp\nwith cdp.Tab('id:{one}') as t:\n cdp.op_nav(t, ['{base}/two']); cdp.op_click(t, ['a']); print(t.js('1+1'))"],
                           env=env, check=True, capture_output=True, timeout=60)

        def typing():
            one = tab("/form")
            do = lambda *ops: run("-t", "id:" + one, *ops)
            for op in ("type", "fill"):
                out, err, code, _ = do("fill #nm Sam", "eval document.querySelector('#pw').disabled = true", op + " #pw hunter2")
                check(f"{op} into a disabled field stops the run", (code, "can't be typed into" in err, "hunter2" in out + err), (1, True, False))
                check("and nothing went into the field before it", do("value #nm")[0], "Sam")
            check("a field that is enabled a moment later is waited for", do("eval setTimeout(() => document.querySelector('#pw').disabled = false, 500)", "fill #pw hunter2", "value #pw")[0].split("\n")[-1], "hunter2")
            do("""eval document.body.insertAdjacentHTML('beforeend', '<label id=lb>City<input id=ci></label><div id=bx><i></i><input id=bi></div><div id=two2><input id=t1><input id=t2></div><p id=sw><input type=password id=s1 name=s></p>');
                document.querySelector('#s1').onfocus = e => { const n = document.createElement('input'); n.type = 'password'; n.name = 's'; n.id = 's2'; e.target.replaceWith(n); n.focus() }""")
            check("a label or a box stands for the one field in it", do("type #lb Rome", "type #bx x", "value #ci", "value #bi")[0].split("\n")[-2:], ["Rome", "x"])
            check("but not for one of two", do("click #t1", "type #two2 hunter2")[2], 1)
            do("click #nm", "eval (d => { d.tabIndex = 0; d.onfocus = () => document.querySelector('#t2').focus() })(document.querySelector('#two2'))")
            check("unless it passes the focus to one", do("type #two2 ok", "value #t2")[0].split("\n")[-1], "ok")
            check("nor for a box with only a box to tick in it", do("eval document.body.insertAdjacentHTML('beforeend', '<div id=tk><input type=checkbox></div>')", "type #tk x")[2], 1)
            check("a field the page swaps when it gets the focus is typed into", do("type #s1 abc", "value #s2")[0].split("\n")[-1], "abc")
            do("""eval document.body.insertAdjacentHTML('beforeend', '<div id=ed contenteditable><div id=b1 contenteditable=true>one</div><div id=b2>two</div></div><iframe id=fr srcdoc="<div contenteditable aria-label=Note>old</div>"></iframe>')""")
            check("a block of an editor can be typed into once it is clicked", do("click #b1", "press End", "type #b1 !", "text #b1")[0].split("\n")[-1], "one!")
            check("and not while the caret is in another", do("type #b2 !")[2], 1)
            note = re.search(r'(#\d+) textbox "Note"', do("look note")[0])[1]
            check("fill replaces what an editor in a frame holds", do(f"fill {note} new", "eval document.querySelector('#fr').contentDocument.body.innerText.trim()")[0].split("\n")[-1], '"new"')

            mine, other = tab("/form?mine"), tab(f"/form?like={base}/form?mine")
            slow = begin("-t", base + "/form?mine", "hover #nm", "until 90000 window.finish", "fill #nm stray")
            slow.stdout.readline()  # "hovered #nm"
            run("close", mine)
            out, err = slow.communicate()
            check("a run whose tab is closed stops, and doesn't carry on in one like it", (slow.returncode, "not open any more" in err, run("-t", "id:" + other, "value #nm")[0]), (1, True, "Old Name"))
            watch = begin("-t", "id:" + other, "netwatch / ~/watched.jsonl never")
            while not os.path.exists(os.path.join(HOME, "watched.jsonl")):
                time.sleep(0.1)
            run("close", other)
            check("so does one that only watches", ("not open any more" in watch.communicate()[1], watch.returncode), (True, 1))
            do("capture /form ~/captured.json")
            check("capture takes a ~ path", os.path.exists(os.path.join(HOME, "captured.json")))

        def signing_in():
            """cdp login, with the model's replies written out here, so nothing is sent anywhere."""
            script = """
import json, os, sys, threading, time, cdp, cdp_host, cdp_inbox, cdp_login, cdp_secrets
sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
base, one = sys.argv[1:]
class Says:
    def __init__(self, *replies): self.replies, self.heard = list(replies), []
    def ask(self, text): self.heard.append(text); yield json.dumps({"do": self.replies.pop(0)}) if self.replies else '{"stop": "ran out"}'
def job(*replies, held={}, page="/form"):
    with cdp.Tab("id:" + one) as tab:
        cdp.op_nav(tab, [base + page])
        j, m = cdp_login.SignIn(tab, "Sign in", held), Says(*replies)
        try: end = j.run(m)
        except cdp_login.Blocked as e: end = {"blocked": str(e)}
        note = tab.js("document.querySelector('#note')?.textContent")
        for t in j.tabs[1:]: cdp._close_target(t.url.rsplit("/", 1)[-1])
        return end, note, m.heard, j
done = [{"done": "ok"}]
end, note, heard, j = job([{"type": "Name", "text": "Sam"}, {"click": "Pick one"}], done)
print("form", note, 'textbox "Name" = "Sam"' in heard[1], "12 dollars" in heard[0], end)
end, note, heard, j = job([{"click": "Reset password"}], [{"click": "Allow all"}], done); print("risky", note, "shouldn't need" in heard[1], end)
end, note, heard, j = job([{"click": "Open"}, {"click": "Pick one"}], done); print("ambiguous", note, "2 controls are called 'Open'" in heard[1])
print("early", "can't share a reply" in job([{"click": "Pick one"}, {"done": "yes"}], done)[2][1])
end, note, heard, j = job([{"goto": "https://example.com/?q=stolen"}]); print("elsewhere", "has not been on" in heard[1])
end, note, heard, j = job([{"click": "New window"}], done); print("newtab", "you are now on it" in heard[1], "Page: Two" in heard[1])
end, note, heard, j = job([{"click": "Pop up"}], [{"click": "Agree"}, {"click": "Agree"}], done, page="/popup"); print("popup", note, "Page: Asks" in heard[1], "back on the one before" in heard[2], "Page: Opener" in heard[2], end)
end, note, heard, j = job([{"password": "Password"}], held={"example.com": {"password": {}}}); print("wrongsite", "no password is stored for" in heard[1])
real = cdp_login.urllib.parse.urlparse  # stands in for an https page on the right site
cdp_login.urllib.parse.urlparse = lambda u: real(u.replace(base, "https://shop.test"))
cdp_secrets.read = lambda i: "hunter2-stored"
end, note, heard, j = job([{"password": "Name"}, {"click": "Pick one"}], [{"password": "Password"}], [{"password": "Password"}], held={"shop.test": {"password": {}}})
print("rightsite", "is not a password field" in heard[1], '"Password" = (hidden)' in heard[2], "already tried once" in end["blocked"], "hunter2" in str(heard) + str(j.log))
told, cdp_host.notify = [], lambda *a: told.append(a)
def passes(js):
    while not told: time.sleep(0.1)  # until a person is asked for
    with cdp.Tab("id:" + one) as t: told.append(t.js("document.title")); t.js(js)
cdp_host.limit(280, lambda: os._exit(9))
threading.Thread(target=passes, args=("tok.value = 'x'",)).start()
end, note, heard, j = job([{"password": "Password"}], [{"person": "tick it"}, {"password": "Password"}, {"click": "Go"}], done, page="/robot", held={"shop.test": {"password": {}}})
print("robot", note, "(robot check: waiting for a person)" in heard[0], "(robot check: passed)" in heard[2], len(told), told[1][0] == "\N{WHITE RIGHT POINTING BACKHAND INDEX}", "| Robot |" in heard[2] or "Page: Robot |" in heard[2], len(cdp_host._LIMIT) == 1, end)
cdp_login.WAIT = 2
end, note, heard, j = job([{"person": "tick it"}], page="/robot"); print("nobody", note, "nobody passed" in end["blocked"])
cdp_login.urllib.parse.urlparse, cdp_login.POST, mail = real, 3, []
cdp_inbox.arrived = lambda sites, since, only: (m for m in mail if time.time() > late)
cdp_inbox.wake, cdp_inbox.why_none, cdp_inbox.readable = lambda: None, lambda: "", lambda: True
late, mail[:] = time.time() + 2, [("a", "", None), ("b", "482913", None)]
end, note, heard, j = job([{"sent": "#1"}], done, page="/split"); print("emailed", note, "482913" in str(heard) + str(j.log), end)
mail[:] = [("c", "", base + "/two")]
end, note, heard, j = job([{"sentlink": True}], done); print("emailedlink", "Page: Two" in heard[1])
mail.clear(); end, note, heard, j = job([{"sent": "Name"}], [{"sent": "Name"}]); print("notsent", "failed" in heard[1], "arrived by email" in end["blocked"])
def person(delay):  # raw events, so they aren't marked as ours
    time.sleep(delay)
    with cdp.Tab("id:" + one) as t: t.cmd("Input.dispatchKeyEvent", {"type": "keyDown", "key": "a"})
class Waits(Says):
    def ask(self, text):
        if len(self.replies) == 2: person(0)
        yield from super().ask(text)
with cdp.Tab("id:" + one) as tab:
    cdp.op_nav(tab, [base + "/form"]); t, m = time.time(), Waits([{"click": "Pick one"}], done)
    cdp_login.SignIn(tab, "x", {}).run(m); print("person", tab.js("document.querySelector('#note').textContent"), "a person used the page" in m.heard[1], 9 < time.time() - t < 20)
"""
            r = subprocess.run([sys.executable, "-c", script, base, tab("/form")], env=env, timeout=300, **PIPES)
            for got, want in zip((r.stdout.strip() or r.stderr[-1500:]).split("\n"), ("form picked True True {'done': 'ok'}", "risky allowed True {'done': 'ok'}", "ambiguous none True", "early True", "elsewhere True",
                                 "newtab True True", "popup in True True True {'done': 'ok'}", "wrongsite True", "rightsite True True True False", "robot in True True 2 True True True {'done': 'ok'}", "nobody none True", "emailed in False {'done': 'ok'}", "emailedlink True", "notsent True True", "person none True True")):
                check("login: " + want.split()[0], got, want)
            check("login: all of it ran", (r.stdout.count("\n"), re.sub(r"ROBOT CHECK on .*\n|someone is using this tab, so .*\n|waiting for the .*\n", "", r.stderr)[-600:], r.stderr.count("ROBOT CHECK on")), (15, "", 2))

            two = tab("/form")
            do = lambda *ops: run("-t", "id:" + two, *ops)
            check("fill replaces and type adds", (do("fill #nm New", "value #nm")[0].split("\n")[-1], do('fill #nm ""', "type #nm ab", "value #nm")[0].split("\n")[-1]), ("New", "ab"))
            check("choose picks, by text", do("choose #ct Australia", "text #note")[0].split("\n")[-1], "Australia")
            check("choose lists the options it does have", "Austria, Australia, Atlantis (disabled)" in do("choose #ct Atlantis")[1])
            check("our own clicks and keys don't count as a person's", do("click #nm", "press a", "click #nm", "press b", "value #nm")[2], 0)
            busy = begin("-t", "id:" + two, "hover #nm", "until 90000 window.touched", "choose #ct Austria", "text #note")
            busy.stdout.readline()  # "hovered #nm". Then a key that cdp didn't send, more than a second after what it did
            subprocess.run([sys.executable, "-c", f"import cdp, time\ntime.sleep(1.2)\nwith cdp.Tab('id:{two}') as t:\n t.cmd('Input.dispatchKeyEvent', {{'type': 'keyDown', 'key': 'a'}}); t.js('window.touched = 1')"], env=env, check=True)
            out, err = busy.communicate()
            check("a run stops when a person uses the tab", (busy.returncode, "The tab is theirs" in err, "chose" in out), (1, True, False))

        with ThreadPoolExecutor(4) as pool:  # each group has its own tab
            for part in [pool.submit(f) for f in (signing_in, clicking, asking, timing, loading, typing)]:
                part.result()
        with open(env["CDP_LOG"], encoding="utf-8") as f:
            check("idle tabs were looked at along the way", " argv reap" in f.read())
    finally:
        chrome.terminate()
        chrome.wait(30)


if "--live" in sys.argv:
    live()
print(f"{failed} failed" if failed else "cdp: all passed")
sys.exit(bool(failed))
