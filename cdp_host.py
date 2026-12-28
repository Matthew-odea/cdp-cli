"""What differs between macOS, Linux and Windows: where things are kept, finding and starting the browser, locks, a run's time limit,
and the two things that show on screen, a banner and a hidden-input box."""
import base64, contextlib, glob, http.client, json, os, re, shlex, shutil, signal, socket, subprocess, sys, threading, time

MAC, WINDOWS = sys.platform == "darwin", os.name == "nt"
LINUX = not MAC and not WINDOWS
if WINDOWS:
    import msvcrt
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"  # or a program in the current folder would be run in place of the real one
else:
    import fcntl

CONFIG_FILE = os.path.expanduser(os.environ.get("CDP_CONFIG")
                                 or os.path.join((WINDOWS and os.environ.get("APPDATA")) or "~/.config", "cdp", "config.json"))


def _config(path):
    try:
        with open(path, encoding="utf-8-sig") as f:  # -sig: Notepad puts a mark in front of the text
            got = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        sys.exit(f"the settings in {path} can't be read: {e}")
    return got if isinstance(got, dict) else sys.exit(f'the settings in {path} should be one JSON object, such as {{"browser": "/path/to/chrome"}}')


CONFIG = _config(CONFIG_FILE)


def _path(value):
    return os.path.abspath(os.path.expanduser(str(value)))


STATE = _path(CONFIG.get("state") or os.path.join((WINDOWS and os.environ.get("LOCALAPPDATA")) or "~/.local/state", "cdp"))
LOG = _path(os.environ.get("CDP_LOG") or CONFIG.get("log") or os.path.join(STATE, "cdp.log"))
PROFILE = _path(CONFIG.get("profile") or "~/.chrome-debug-profile")

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # Windows would flash a console window for every helper
# For a process that outlives this one and shares nothing with it. 0x208 is DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
APART = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
         **({"creationflags": 0x208} if WINDOWS else {"start_new_session": True})}


def _out(*cmd, timeout=20, env=None):
    """What a command prints, or "" if it fails or isn't installed."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, creationflags=HIDDEN)
        return "" if r.returncode else r.stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def which(name):
    """Where a command is, or None. Never in the current folder, where anybody may have put one."""
    if not WINDOWS:
        return shutil.which(name)
    # Python 3.10 and 3.11 look there first, whatever the setting above says, unless it is in the path already. So it goes last, to be refused
    found = shutil.which(name, path=os.environ.get("PATH", "") + os.pathsep + os.curdir)
    return found if found and os.path.isabs(found) else None


def _powershell(script, timeout=20, **values):
    """Values go in through the environment, so nothing in them can be read as script."""
    return _out("powershell", "-NoProfile", "-Command", script, timeout=timeout, env={**os.environ, **values})


def fetch(port, path):
    """GET from the browser on this machine. Not urllib: a proxy set for the web would be sent these too."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        c.request("GET", path)
        r = c.getresponse()
        body = r.read()
    finally:
        c.close()
    if r.status != 200:
        raise OSError(f"{path}: {r.status} {body[:200].decode('utf-8', 'replace')}")
    return body


# Locks

def _take(f, wait):
    if not WINDOWS:
        return fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
    while True:
        try:
            return msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            if not wait:
                raise
            time.sleep(0.1)  # its own way of waiting gives up after ten seconds


@contextlib.contextmanager
def lock(path, note=""):
    """Hold path for this process alone, after waiting for whoever has it. `note` is printed if there is a wait."""
    with open(path, "a") as f:
        try:
            _take(f, wait=False)
        except OSError:
            if note:
                print(note, file=sys.stderr, flush=True)
            _take(f, wait=True)
        try:
            yield
        finally:
            if WINDOWS:
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


# A run's time limit. A thread and not signal.alarm: Windows has no alarm, and a thread also runs while the main one is
# stuck reading a socket.

_LIMIT = []  # (timer, when it goes off, what it calls)


def limit(seconds, spent):
    """Call spent() from a thread of its own once `seconds` are up. 0 is no limit."""
    if seconds:
        timer = threading.Timer(seconds, spent)
        timer.daemon = True
        timer.start()
        _LIMIT[:] = [(timer, time.monotonic() + seconds, spent)]


@contextlib.contextmanager
def untimed():
    """Time spent in here, waiting for a person or a message, isn't counted against the limit."""
    timer, end, spent = _LIMIT.pop() if _LIMIT else (None, 0, None)
    left = end - time.monotonic()
    if timer:
        timer.cancel()
    try:
        yield
    finally:
        if timer:
            limit(max(left, 0.001), spent)


def hear_signals(handler):
    """For Windows, where Python can't act on ctrl-c while the main thread is waiting in a socket: a thread is told of the
    signal at once, and calls the handler."""
    ours, theirs = socket.socketpair()
    theirs.setblocking(False)
    signal.set_wakeup_fd(theirs.fileno(), warn_on_full_buffer=False)
    threading.Thread(target=lambda keep: handler(ours.recv(1)[0], None), args=(theirs,), daemon=True).start()


# The browser

def browser():
    """The browser to start, or None: "browser" in config.json, else the newest Chrome for Testing, else an installed one."""
    if CONFIG.get("browser"):
        path = _path(CONFIG["browser"])
        return path if os.path.exists(path) else sys.exit(f'"browser" in {CONFIG_FILE} is {path}, which is not there')
    # Chrome for Testing comes first because a second copy of your everyday browser gets the links other apps open
    name = "Google Chrome for Testing.app" if MAC else "chrome.exe" if WINDOWS else "chrome"
    found = [p for folder in ("~/.chrome-for-testing", "~/.cache/puppeteer")
             for p in glob.glob(os.path.join(glob.escape(_path(folder)), "chrome", "*", "chrome-*", name))]
    if found:  # .../chrome/mac_arm-157.0.8103.78/chrome-mac-arm64/<name>
        return max(found, key=lambda p: [int(n) for n in re.findall(r"\d+", p.split(os.sep)[-3].rpartition("-")[2])])
    if LINUX:
        return next(filter(None, map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                                                    "microsoft-edge", "microsoft-edge-stable", "brave-browser", "brave"))), None)
    if MAC:
        folders = ["/Applications", os.path.expanduser("~/Applications")]
        names = ["Google Chrome.app", "Chromium.app", "Microsoft Edge.app", "Brave Browser.app"]
    else:
        folders = [os.environ[k] for k in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData") if os.environ.get(k)]
        names = ["Google/Chrome/Application/chrome.exe", "Chromium/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                 "BraveSoftware/Brave-Browser/Application/brave.exe"]
    return next((p for n in names for f in folders if os.path.exists(p := os.path.normpath(os.path.join(f, n)))), None)


def _front():
    """The app in front on a Mac, as its bundle id."""
    m = re.search(r'"CFBundleIdentifier"="(.*)"', _out("lsappinfo", "info", "-only", "bundleid", _out("lsappinfo", "front").strip()))
    return m[1] if m else ""


def _bundle(app):
    import plistlib
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier", "")
    except (OSError, ValueError):
        return ""


def _quit_browser():
    """End the browser that has our profile open, and no other."""
    # The next flag, an address or the end has to follow: another profile's folder can have a name that only starts like ours
    ours = '--user-data-dir="?' + re.sub(r"[][(){}.*+?^$|\\]", r"\\\g<0>", PROFILE) + r'[/\\]?("| -| [a-z]+:|$)'
    if WINDOWS:
        _powershell("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match $env:CDP_OURS } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }",
                    CDP_OURS=ours)
    else:
        _out("pkill", "-f", "--", ours)
    time.sleep(2)


def start_browser(port, force=False):
    """Start the browser with its devtools port open, without taking focus. Chrome refuses the port on its default profile, so it
    gets one of its own."""
    app = browser()
    if not app:
        sys.exit("no Chrome, Chromium, Edge or Brave was found. Install one, for example with: npx @puppeteer/browsers install chrome@stable "
                 f"--path \"{_path('~/.chrome-for-testing')}\"")
    if force:
        _quit_browser()
    flags = [f"--user-data-dir={PROFILE}", f"--remote-debugging-port={port}", "--no-first-run", "--no-default-browser-check"]
    front, app = "", re.sub(r"\.app/Contents/MacOS/.*", ".app", app)
    if app.endswith(".app"):
        front = _front()  # a cold-launched Chrome activates itself despite -g, so focus is handed back to this app
        subprocess.run(["open", "-gna", app, "--args", *flags])
    elif WINDOWS:
        quiet = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=7)  # minimised, and not made active
        subprocess.Popen([app, *flags], startupinfo=quiet, **APART)
    else:  # Linux has no general way to open a window without focus: the window manager decides
        subprocess.Popen([app, *flags], **APART)
    for _ in range(30):
        try:
            fetch(port, "/json/version")
            break
        except (OSError, http.client.HTTPException):
            time.sleep(0.5)
    else:
        why = "" if MAC else ". Start it by hand to see why: " + (subprocess.list2cmdline if WINDOWS else shlex.join)([app, *flags])
        if LINUX and "chromium" in app and os.path.exists("/snap/bin/chromium"):
            why = f'. A Chromium from snap can\'t use a hidden folder: set "profile" in {CONFIG_FILE} to a folder without a dot in its path'
        sys.exit(f"{os.path.basename(app)} did not open port {port}{why}")
    if front and front != _bundle(app):
        for _ in range(15):  # the window can take focus a moment after the port opens, so keep handing it back for ~3 s
            if _front() != front:
                subprocess.run(["open", "-b", front])
            time.sleep(0.2)
    print(f"debug Chrome up on {port}")


# What shows on screen

TOAST = """$m = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$x = $m::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$t = $x.GetElementsByTagName('text')
$t.Item(0).AppendChild($x.CreateTextNode($env:CDP_TITLE)) > $null
$t.Item(1).AppendChild($x.CreateTextNode($env:CDP_TEXT)) > $null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
$m::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))"""

# The answer comes back in base64, whatever the console's encoding is
BOX = """Add-Type -AssemblyName System.Windows.Forms
$f = New-Object Windows.Forms.Form -Property @{Text='Needed to sign in'; Width=420; Height=150; TopMost=$true; StartPosition='CenterScreen'; FormBorderStyle='FixedDialog'}
$l = New-Object Windows.Forms.Label -Property @{Text=$env:CDP_LABEL; Left=12; Top=12; Width=380}
$b = New-Object Windows.Forms.TextBox -Property @{UseSystemPasswordChar=$true; Left=12; Top=38; Width=380}
$ok = New-Object Windows.Forms.Button -Property @{Text='OK'; DialogResult='OK'; Left=236; Top=72}
$no = New-Object Windows.Forms.Button -Property @{Text='Cancel'; DialogResult='Cancel'; Left=317; Top=72}
$f.AcceptButton = $ok; $f.CancelButton = $no
$b, $ok, $no, $l | ForEach-Object { $f.Controls.Add($_) }
$f.Add_Shown({ $f.Activate() })
if ($f.ShowDialog() -eq 'OK') { [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($b.Text)) } else { exit 1 }"""


def notify(title, text):
    """A banner in the corner: it takes no focus and goes away by itself."""
    if MAC:
        _out("osascript", "-e", "on run a", "-e", "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run", title, text)
    elif WINDOWS:
        _powershell(TOAST, CDP_TITLE=title, CDP_TEXT=text)
    else:
        _out("notify-send", "--", title, text)


def ask(label):
    """What a person types into a hidden-input box, or None if it was cancelled or left alone for 2 minutes."""
    title, wait = "Needed to sign in", 125
    if MAC:
        script = ('tell application "System Events"\nactivate\n'
                  'set r to display dialog item 1 of argv default answer "" with hidden answer '
                  f'with title "{title}" giving up after 120\n'  # the box outlives this process otherwise
                  'if gave up of r then error "no answer"\ntext returned of r\nend tell')
        got = _out("osascript", "-e", "on run argv", "-e", script, "-e", "end run", label, timeout=wait)
    elif WINDOWS:
        got = base64.b64decode(_powershell(BOX, timeout=120, CDP_LABEL=label)).decode()
    elif shutil.which("zenity"):
        got = _out("zenity", "--entry", "--hide-text", "--timeout=120", "--title=" + title, "--text=" + label, timeout=wait)
    elif shutil.which("kdialog"):
        got = _out("kdialog", "--title", title, "--password", label, timeout=120)
    else:
        sys.exit("asking for a password needs zenity or kdialog, and neither is installed")
    return got.removesuffix("\n") or None
