#!/usr/bin/env python3
"""Drive the real browser over the devtools protocol, without stealing focus.

Attaches to the logged-in Chrome debug profile on port 9222, so automation sees real
sessions. Nothing is focused, moved or reloaded unless you ask for it. Works the same on macOS, Linux and Windows.

Run several ops on ONE socket, in order, left to right. This is the fast path:
one connection, one thaw, no reload, no copy-pasted boilerplate.

  cdp -t <url-substring> 'click #save' 'wait .toast' 'shot out.png'

In Windows' cmd.exe put double quotes round each op, since single ones mean nothing there.

-t picks the tab by url substring. When two tabs share a url, -t id:<id> (from
`cdp tabs`) picks one exactly. A run stays with the tab it picked, wherever that goes,
and stops if it is closed.
-t frame:<url-substring> attaches to an out-of-process iframe, e.g. a sandboxed embed.
Without -t the tab Chrome lists first is used, which is normally the one you last
looked at.

When several tabs match -t, the most specific match wins (an exact url beats a
longer url that merely contains it). If that still leaves more than one, the tab
actually on screen wins, and the choice is printed. If nothing distinguishes them
the run stops and lists the candidates rather than guessing which of your sessions
to type into: narrow -t, or pass --first to take the top of the list.

Ops
---
  look [text]               the page's headings, dialogs and controls as a list, on-screen ones
                            first: `#12 button "Save" (disabled)`. With [text], only matching
                            lines. Every op that takes <sel> also takes #12. An element keeps its
                            number for as long as it exists, so an old number is the same thing
                            or an error, never something else. Reads same-origin iframes and open
                            shadow roots too. Password values are never shown

  nav <url>                 navigate, return once loaded, or after 10s if it never finishes
  loaded <url> [quiet]      navigate, return once loaded and the network has been quiet [quiet]
                            ms (default 1000). Use before a screenshot of a data page. A request
                            open for over 5s is taken for a stream and not waited for
  reload                    reload the tab, returning once the new page has loaded
  eval <js>                 run js, print the json value (rest of the op is the js)
  peek <js>                 read-only eval: Chrome rejects any side effect
  cookies <url>             print the Cookie header the browser would send to <url>, for a
                            local dev proxy. It signs in as you, so keep it out of logs and messages

  click <sel>               click, real mouse events at the element centre. A #number is refused if
                            it is covered, disabled or no longer says what was listed. A css
                            selector is clicked anyway, with a note
  dialog accept|dismiss [text]
                            answer the next confirm or prompt the page opens. Without it a confirm is
                            accepted, unless it is about deleting, losing or paying for something: that
                            is cancelled and the run stops, and so does a prompt
  dblclick <sel>            two clicks, for enter-edit-mode handlers
  hover <sel>               move the mouse there and stop, for hover menus
  clickxy <x> <y>           click viewport coordinates, when nothing selects cleanly
  dragxy <x1> <y1> <x2> <y2>  press at the first point, move to the second in steps with the
                            button held, and let go there
  clicktext <text>          click the visible element whose text is <text>. The rest of
                            the op is the label, so spaces need no quoting. Narrow it
                            with ` :: <sel>`. Menus and toolbars rarely have stable
                            selectors; their labels do
  jsclick <sel>             el.click(), for handlers that ignore synthetic mice

  type <sel> <text>         focus that element, then insert the text. What the field already held stays
  fill <sel> <text>         the same, but replacing what the field held. fill #q "" empties it
  choose <sel> <option>     pick from a <select>, by the option's text or value
  secret <sel> keychain:<site>[/account]
                            type the password your system has stored for <site>, never printed or
                            logged: from the login keychain on a Mac, the Secret Service keyring on
                            Linux, or Windows Credential Manager. Refused unless the page is https on
                            <site> or a subdomain
  secret <sel> <op://ref>   type a 1Password field there, value never printed. Needs 1Password's `op`
  secret <sel> ask:<label>  the last resort, since it takes focus: pop up a hidden-input box on your screen
                            and type the answer there, value never printed. For a password stored nowhere
  insert <text>             insert at the caret, wherever focus already is (rest of the
                            op is the text). Canvas apps keep focus in a hidden element,
                            so there is no selector to aim at
  press <chord> [n]         press mod+b, ctrl+shift+k, Enter, Delete, Tab 3. Modifiers: mod (cmd on a
                            Mac, ctrl elsewhere), cmd/meta/command, ctrl, alt/option, shift

  text <sel>                innerText
  html <sel>                outerHTML
  attr <sel> <name>         one attribute
  value <sel>               form value
  count <sel>               how many match
  exists <sel>              true or false
  box <sel>                 page and viewport rect as json, for cropping and maths

  wait <sel> [ms]           until it appears, default 10000
  gone <sel> [ms]           until it disappears
  until [ms] <js>           until the js is true, default 10000
  quiet [ms] [max]          until nothing has loaded or changed for [ms] (default 300), or [max]
                            (default 10000) is up. Iframes and shadow roots are not watched
  settle                    until every finite css transition and animation has finished,
                            so a dialog or menu is shot fully faded in rather than half way
  css <rules>               add a stylesheet (rest of the op is the css) for this run only;
                            it is removed when the run ends, so hiding things for a shot
                            never leaks into the page you are looking at
  scroll <sel>              scroll it into view
  sleep <ms>                wait

  shot <file> [full]        png, no focus, no reload. `full` captures past the viewport
  download <dir> <url>      navigate to a file url, save the file into <dir>, return when done
  downloadclick <dir> <sel> click <sel> and save the file it downloads into <dir>, return when done
  shotel <sel> <file> [scale]
                            png of one element, cropped by the browser. No device-pixel
                            arithmetic to get wrong. scale zooms the crop, so `shotel
                            .row row.png 6` reads a 1px seam or a border radius
  upload <sel> <file...>    click <sel>, then hand the file chooser real paths. Works on
                            a bare <input type=file> and on app buttons that open a
                            picker. No OS dialog appears, so nothing steals focus
  uploadjs <js> <file...>   fill the <input type=file> that the js expression returns,
                            e.g. one inside a same-origin iframe a selector can't reach
  logs [ms]                 collect console output, default 3000
  capture <substr> <file>   reload, then save the first request whose url contains
                            <substr>, its body and its response, to <file> as json.
                            Written to disk, not printed: it can hold personal data
  netwatch <substr> <file> <until>
                            append a json line per request whose url contains <substr>
                            (cookies by name only, body only on failure) until the tab url
                            contains <until>. For catching what ends a session
  paste <file>              dispatch a paste of <file> as text/html to the focused
                            element. No system clipboard, no focus change. Figma
                            takes capture payloads this way
  pipe <command...>         run <command> with this tab's socket lent to it over two
                            pipes (fds in CDP_PIPE_IN / CDP_PIPE_OUT, one devtools json
                            message per line). For tools that need many round trips,
                            so they never open 9222 themselves. Give it a --budget. Not on Windows

What comes back
---------------
Ops that need an element look for it for 5s, so a `wait` before a click is rarely needed.
When nothing matches, the closest controls on the page are listed with their numbers.
A run whose last op acts (or waits after acting) ends with a report of what changed. End
with a read, such as `text`, and you get only that. Two runs that act on the same tab take
turns; runs that only read don't wait.

Canvas apps: Google Slides, Docs, Sheets, Figma
-----------------------------------------------
They ignore input until their editor owns focus, and menu clicks look like they do
nothing. Click something inside the editor first, then keys land:

  cdp -t docs.google.com/presentation 'click .punch-filmstrip-thumbnail' \
      'press ctrl+m' 'press Escape' 'press Tab' 'press Enter' 'insert My title'

After that first click, menus respond to `clicktext`, and `press ctrl+m` adds a slide.
Two traps worth knowing. A synthetic mod+v does NOT paste the system clipboard, so use
`upload` for local files. And measuring an element's rect in the same breath as
scrolling it into view gives you a stale rect while the list animates: `scroll`, then
`sleep 400`, then `box` or `click`.

Google Sheets
-------------
The grid takes no text from `type` or `insert`, and there is no cell element to aim at.
What works is handing Sheets' own paste handler a block: focus `textarea.trix-offscreen`
and dispatch a ClipboardEvent("paste") carrying text/html (an HTML table) plus a
text/plain tsv fallback. One dispatch fills a whole range from the selected cell, and a
td beginning with = lands as a formula, so a column of formulas goes in the same way.
Escape &, < and > in the html or a formula containing them arrives mangled.

Select with the name box, never by clicking the grid: `#t-name-box` keeps the previous
selection in its value, so focus it and blank it before `type`, or the new ref is
concatenated onto the old one. A bad ref, and "5:9" for whole rows counts as bad,
raises a "There was a problem" modal that then eats every later click and keypress, so
a step that does nothing means a screenshot is due before anything else. The modal's OK
button answers to `clickxy` rather than `clicktext`.

Read values back through the sheet's own export rather than off the grid, from a fetch
inside the tab so the session is used:

  /spreadsheets/d/<id>/gviz/tq?tqx=out:csv&gid=<gid>&headers=0&range=A1:Z50

It drops blank rows, so the nth line back is not sheet row n: range one cell at a time
when a row number has to be right, and check a landmark cell before writing anywhere.

Whole-row work goes through the menus, since cmd+alt+= does not land: select a cell,
`press shift+Space` for its row, `press shift+ArrowDown 9` to reach 10 of them, then
Insert > Rows > Insert 10 rows above. Inserting is worth it over writing into occupied
rows, because $B$10 in every formula follows the row it points at. A submenu only opens
once the socket has been closed and reopened, so a menu walk is one cdp run per level.
Copy and Paste special > Format only, run the same way, style new rows like their
neighbours. Paste special carries data validation with it, which silently empties or
rewrites cells that the validation rejects: diff the block afterwards.

Other commands
--------------
  cdp -t <one> 'op' -t <two> 'op' 'op'
                            work in several tabs at the same time, up to four at once, each with
                            its own ops. One tab failing doesn't stop the others
  cdp each <url> <url> 'op' 'op'
                            run the same ops on every url, each in its own background tab, up to
                            four at once. The tabs are closed afterwards
  cdp login <site> [account]
                            sign in, in a background tab: with the password and authenticator secret your system
                            has stored for that site, or else with Google. Give the stored item's name as
                            [account] when the site goes by another name there. Each is tried once, typed only on
                            the site it is stored for, and never printed. At a robot check it shows a banner, marks
                            the tab's name, and waits up to 10 minutes for a person to pass it, so run it in the
                            background. A code or link the site sends is picked up by itself, for up to 3 minutes: from
                            Mail and Messages on a Mac, from Thunderbird elsewhere, and on any system from the
                            mailboxes under "imap" in config.json. Stops at a request for new permissions
  cdp tabs                  list tabs
  cdp close <id>            close the tab with that id (from `cdp tabs`), or the one
                            `-t <url-substring>` picks
  cdp loadext <dir>         load an unpacked extension folder until Chrome quits
  cdp front <id>            bring that tab to the front, taking focus. Only on request
  cdp targets               list every target in every browser context, with its type
                            and context id, including profiles /json does not show
  cdp follow                print page targets as they are created, change url, crash
                            and are destroyed, with time and context, until ctrl-c.
                            Read-only: nothing is attached to
  cdp windows               list every window, its state, bounds and tab titles
  cdp newtab <url>          open <url> as a background tab in the window Chrome last
                            used. Never opens a window. The only allowed way to
                            create a tab: never PUT /json/new, and never
                            Target.createTarget without background=true or with
                            newWindow, which foreground it and steal focus
  cdp isolated <url>        open <url> in a second window with cookies of its own, so two
                            logins to one site stay signed in side by side. It starts with a copy of
                            your logins, except on the sites under "own_cookies" in config.json: list
                            a site there to use another account on it. Every call reuses the one
                            window, titled "Separate login · ". Drive it with -t id:<id>
  cdp isolated --as <name> <url>
                            the same under a named separate login, for a third account; tabs
                            are titled "Separate login (<name>) · "
  cdp share-logins          copy the main profile's cookies (GitHub, SSO...) into every
                            separate login, keeping each one's own session on the sites under
                            "own_cookies" in config.json (localhost if not set); isolated runs it too
  cdp reap [min]            close tabs newtab opened that no run has used for 30 min
                            (or [min]), unless on top of their window. Any run does this on
                            its way out, if it was last done over 5 min ago
  cdp start [--force]       launch the browser with the port open, --force restarts it. It has a profile of
                            its own, so sign in to your sites there once. Takes the newest Chrome for
                            Testing it finds, else Chrome, Chromium, Edge or Brave
  --budget <secs>           give the run an end of its own, default 180
  --first                   with an ambiguous -t, take the top match instead of stopping
  --size <w>x<h>            render the tab at this viewport for the run, so screenshots stay
                            comparable whatever the window or monitor. Cleared afterwards
  cdp hold [-t url] [s]     keep one tab awake across a long editing session

Settings
--------
All optional, in ~/.config/cdp/config.json (%APPDATA%\\cdp\\config.json on Windows, or wherever $CDP_CONFIG says):

  browser                   path of the browser to start
  profile                   its profile folder, ~/.chrome-debug-profile if not set
  state, log                the folder and the file cdp keeps its own notes in
  own_cookies               list of domains, each with its subdomains, that a separate login keeps its own cookies for, ["localhost"]
                            if not set
  imap                      list of {"host": ..., "user": ...}: mailboxes `login` may read codes and links from. The
                            password is the one your system has stored for that host
  model                     the model `login` uses

Why tabs freeze
---------------
A background tab's renderer is frozen by default, so Runtime.evaluate and
Page.captureScreenshot hang and the page looks wedged when it is fine. A timeout
here is a frozen or busy tab, never evidence of a broken page. `_thaw` sets the
lifecycle state back to active and emulates focus, then the retry ladder holds ONE
socket open for a couple of minutes, which covers a heavy SPA. So never reload to
"fix" a timeout: a reload destroys page state and is not the cure.

Input is the exception to the ladder. A click, a keypress and an insert are sent
EXACTLY once: a late reply usually means the command already landed, so re-sending
it would click twice or type the text twice into a real session. The tab is woken
and proven responsive first with a throwaway evaluate, which is free to repeat.

Use it as a library
-------------------
When the ops above are not enough (event subscriptions, network capture, many round
trips with state in between), import this file instead of writing a websocket client.

  import cdp
  with cdp.Tab("localhost:3000") as tab:      # same -t matching, thawed, retried
      tab.js("document.title")                # evaluate with the retry ladder
      tab.cmd("Network.enable")               # raw devtools command
      tab.event("Network.responseReceived")   # block for one event, 15s default
      tab.retry("Page.captureScreenshot")     # raw command with the frozen-tab ladder
      cdp.op_click(tab, ["#save"])            # every CLI op is op_<name>(tab, args)

`with` closes the socket on exit, which matters, see below. `cdp.tabs_json()` returns
the /json target list.

Never kill this script mid-command
-----------------------------------
A client that dies without closing its socket leaves V8's inspector waiting on it,
and every session opened afterwards is accepted and never serviced: browser-side
commands (getTargetInfo, captureScreenshot) still answer, while Runtime.evaluate,
Page.navigate and Page.reload hang on every tab until the browser restarts. So the
socket is closed on ctrl-c, SIGTERM, SIGHUP and on exit, and `--budget` gives every
run an end of its own instead of one you have to kill. A script that imports this file
keeps its own signal handling: its sockets are closed as it exits, which ctrl-c leads to
and a plain SIGTERM does not.
"""
SUMMARY = """Drive the logged-in debug Chrome (port 9222) without taking focus. Ops run in order on one tab:

  cdp -t <url part> 'click #save' 'wait .toast' 'text h1'

-t <url part>, -t id:<id> or -t frame:<url part> picks the tab. `cdp help all` has every detail, plus notes on
Google Slides, Docs, Sheets and Figma, frozen tabs, and `import cdp`.

See a page      look [text]     its headings and controls, numbered: #12 button "Save". Only those matching [text]
                Any <sel> below can be a number: click #12. A number stays with its element until the page reloads.
Go somewhere    nav <url>   loaded <url> [quiet ms] (network quiet too)   reload
Wait            wait <sel> [ms]   gone <sel> [ms]   until [ms] <js>
                quiet [ms] [max ms] (nothing loading or changing)   settle (animations)   sleep <ms>
Click           click, dblclick, hover, jsclick <sel>   clicktext <text> [:: <sel>]
                clickxy, hoverxy <x> <y>   dragxy <x1> <y1> <x2> <y2>   scroll <sel>
                dialog accept|dismiss [text]    answer the next confirm or prompt. Only needed if it deletes, pays or wants text
Type            fill <sel> <text> (replaces what is there)   type <sel> <text> (adds to it)   insert <text>
                choose <sel> <option> (a select)   press <chord> [n]
                secret <sel> keychain:<site>[/account]    a stored password. Never use type or fill for a real one
                secret <sel> ask:<label>    puts a box on the user's screen and takes their focus: only if nothing is stored
Read            text, html, value, count, exists, box <sel>   attr <sel> <name>
                eval <js>   peek <js> (read-only)   logs [ms]   cookies <url>
Pictures        shot <file> [full]   shotel <sel> <file> [scale]   css <rules> (this run only)
Files           upload <sel> <file...>   uploadjs <js> <file...>   paste <file>
                download <dir> <url>   downloadclick <dir> <sel>
Network         capture <url part> <file>   netwatch <url part> <file> <until>
Other tools     pipe <command...>

A run that ends with an action waits for the page and prints what changed: + new, ~ changed, - gone, text.
So act first and read the report, rather than sleeping and looking again.
Put many steps in one run. It stops at the first that fails: a missing element (after 5s), a wait that times out, a
question from the page, a #number that is covered, disabled or now says something else, or a person using the tab.
Selectors are plain css, quotes and spaces as they are: click [aria-label="Next page"]

Several tabs    cdp -t one 'text h1' -t two 'click #go' 'text h1'    at the same time, up to four
                cdp each <url> <url> <url> 'text main'    each in its own background tab, closed afterwards
Sign in         cdp login <site> [account]    with the password your system has stored, or Google. Shows no password
Commands        tabs   newtab <url>   close <id>   windows   targets   follow   front <id>
                isolated [--as <name>] <url>   share-logins   loadext <dir>   reap [min]
                start [--force]   hold [-t url] [s]
Options         --budget <s> (default 180)   --size <w>x<h>   --first"""

import atexit, base64, contextlib, http.client, json, os, re, shlex, shutil, signal, subprocess, sys, threading, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from websocket import create_connection as _cc, WebSocketBadStatusException, WebSocketTimeoutException
import cdp_host

_OPEN = []
_CHILDREN = []
_ENDING = threading.Event()  # set while another thread is closing things to end this process


def _hangup(ws):
    """Close a socket without waiting for a reply. A signal usually lands in the middle of a read, which holds the
    library's lock, and its own close() then waits on that lock for ever: runs outlived --budget that way."""
    try:
        ws.sock.settimeout(1)
        ws.sock.sendall(b"\x88\x82\x00\x00\x00\x00\x03\xe8")  # a close frame, status 1000
    except Exception:
        pass
    try:
        ws.shutdown()
    except Exception:
        pass


def _stay():
    """While another thread is ending the process, this one waits for that: a socket that closes under it is not an error to
    report, nor a reason to connect again."""
    if _ENDING.is_set():
        time.sleep(10)


def _shut():
    while _CHILDREN:
        try:
            _CHILDREN.pop().terminate()
        except Exception:
            pass
    while _OPEN:
        _hangup(_OPEN.pop())


def _close(ws):
    """Close one socket and forget it. _OPEN is the list _shut walks on the way
    out, so a socket left in it after close is a slow leak in a long library run."""
    try:
        ws.close()
    except Exception:
        pass
    try:
        _OPEN.remove(ws)
    except ValueError:
        pass


def _signalled(sig, frame):
    _ENDING.set()
    _log(f"signal {sig}")
    _shut()
    os._exit(128 + sig)


atexit.register(_shut)

SELF = os.path.realpath(__file__)  # noted now: Python has dropped __file__ by the time a script is on its way out
LOG = cdp_host.LOG
LOG_MAX = 2_000_000
OWNED = os.path.join(cdp_host.STATE, "cdp-tabs")
LOCKS = os.path.join(cdp_host.STATE, "cdp-locks")
REAPED = os.path.join(cdp_host.STATE, "cdp-reaped")  # its mtime is when idle tabs were last closed
IDLE_MIN = 30


def _touch(tab, new=False):
    """One empty file per tab newtab opened; its mtime is when a run last used it."""
    p = os.path.join(OWNED, os.path.basename(tab or ""))
    try:
        if new:
            os.makedirs(OWNED, exist_ok=True)
            open(p, "a").close()
        os.utime(p)
    except OSError:
        pass


def _log(line):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            os.replace(LOG, LOG + ".1")
        t = time.strftime("%Y-%m-%d %H:%M:%S") + f".{int(time.time() % 1 * 1000):03d}"
        with open(LOG, "a", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
            f.write(f"{t} {os.getpid()} {CONTROL.sub('', line)}\n")
    except Exception:
        pass


PORT = int(os.environ.get("CHROME_DEBUG_PORT", 9222))
FIRST = False
KEYS = {"Enter": (13, "Enter"), "Tab": (9, "Tab"), "Escape": (27, "Escape"),
        "Backspace": (8, "Backspace"), "ArrowDown": (40, "ArrowDown"),
        "ArrowUp": (38, "ArrowUp"), "ArrowLeft": (37, "ArrowLeft"),
        "ArrowRight": (39, "ArrowRight"), "Delete": (46, "Delete"),
        "Home": (36, "Home"), "End": (35, "End"), "PageUp": (33, "PageUp"),
        "PageDown": (34, "PageDown"), "Space": (32, "Space")}
MODS = {"ctrl": 2, "control": 2, "cmd": 4, "meta": 4, "command": 4,
        "alt": 1, "option": 1, "shift": 8, "mod": 4 if cdp_host.MAC else 2}
# What the key actually types with shift held. Without this, shift+1 sent the
# character "1" and the page saw a plain 1 rather than a !.
SHIFTED = {"1": "!", "2": "@", "3": "#", "4": "$", "5": "%", "6": "^", "7": "&",
           "8": "*", "9": "(", "0": ")", "-": "_", "=": "+", "[": "{", "]": "}",
           "\\": "|", ";": ":", "'": '"', ",": "<", ".": ">", "/": "?", "`": "~"}
# The character a named key inserts, for the inputs that act on the text rather
# than on the keydown.
TYPES = {"Enter": "\r", "Tab": "\t", "Space": " "}


class Undelivered(Exception):
    """The command never reached the browser, so re-sending it cannot duplicate."""


def create_connection(url, **kw):
    _stay()
    # The library sends even this computer's own address to a proxy set for the web. It reads the second of these only if there is a first
    direct = {"http_proxy_host": "none", "http_no_proxy": ["*"]}
    ws = _cc(url, **{"suppress_origin": True, **direct, **kw})
    _OPEN.append(ws)
    return ws


def _json(path="/json"):
    return json.loads(cdp_host.fetch(PORT, path))


def _need_browser():
    try:
        cdp_host.fetch(PORT, "/json/version")
    except TimeoutError:
        sys.exit(f"the browser on port {PORT} is open but too busy to answer. Try again, or restart it with `cdp start --force`.")
    except (OSError, http.client.HTTPException):
        sys.exit(f"port {PORT} is not open. Run `cdp start`.")


def _tabs():
    """Every page tab. /json leaves out profiles other than the one Chrome started with,
    so their pages are added from Target.getTargets, after the /json ones so the tab
    Chrome lists first stays the default."""
    listed = [t for t in _json() if t.get("type") == "page"]
    seen = {t["id"] for t in listed}
    for t in _targets():
        if t.get("type") == "page" and t["targetId"] not in seen:
            listed.append({"id": t["targetId"], "type": "page", "title": t.get("title", ""),
                           "url": t.get("url", ""),
                           "webSocketDebuggerUrl":
                               f"ws://127.0.0.1:{PORT}/devtools/page/{t['targetId']}"})
    return listed


def _targets():
    v = _json("/json/version")
    ws = create_connection(v["webSocketDebuggerUrl"])
    try:
        ws.send(json.dumps({"id": 1, "method": "Target.getTargets"}))
        return json.loads(ws.recv()).get("result", {}).get("targetInfos", [])
    finally:
        _close(ws)


def _rank(match, t):
    """How specifically this tab answers to -t. Only the best band is considered,
    so an exact url is never beaten by a longer one that merely contains it."""
    url = t.get("url", "")
    if url == match:
        return 3
    if url.rstrip("/") == match.rstrip("/") or url.startswith(match):
        return 2
    return 1 if match in url else 0


def _active(t):
    """visible = the tab on top in its own window, focused = its window is frontmost.

    Chrome exposes no most-recently-used flag, so ambiguity is broken by asking the
    candidates themselves. A frozen tab cannot answer in time and simply ranks last,
    which is the right answer anyway: it is not the one being looked at.
    """
    try:
        ws = create_connection(t["webSocketDebuggerUrl"], timeout=1)
    except Exception:
        return 0
    try:
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                            "params": {"expression":
                                       "[document.visibilityState==='visible',"
                                       "document.hasFocus()]",
                                       "returnByValue": True}}))
        v = json.loads(ws.recv()).get("result", {}).get("result", {}).get("value")
        if not isinstance(v, list):
            return 0
        return (2 if v[0] else 0) + (1 if v[1] else 0)
    except Exception:
        return 0
    finally:
        _close(ws)


_PICKED = {}


def _pick(match=None, quiet=False):
    """Resolve -t to ONE tab, and say which, or refuse.

    `-t localhost:3000` can match several tabs at once. Picking the first and
    printing "using the most recent" was a coin toss wearing a reassuring label: the
    ops then ran in whichever session Chrome happened to list first. So the match is
    narrowed to the most specific band, ties are broken by which tab is actually on
    screen, and a tie that survives both is an error naming the candidates rather
    than a guess. `--first` opts back into taking the top of the list.
    """
    if match in _PICKED:
        return _PICKED[match]
    try:
        tabs = _tabs()
    except Exception:
        _need_browser()
        raise
    if not tabs:
        sys.exit("no page tab open")
    if not match:
        # Chrome lists the most recently used target first, which is why this is not
        # probed: with no -t there is nothing to disambiguate against.
        return _PICKED.setdefault(match, tabs[0]["webSocketDebuggerUrl"])

    if match.startswith("frame:"):
        hit = [t for t in _json() if t.get("type") == "iframe" and match[6:] in t.get("url", "")]
        if not hit:
            sys.exit(f"no out-of-process iframe url contains {match[6:]}")
        return _PICKED.setdefault(match, hit[0]["webSocketDebuggerUrl"])

    if match.startswith("id:"):
        hit = [t for t in tabs if t.get("id") == match[3:]]
        if not hit:
            sys.exit(f"no tab has id {match[3:]}. Run `cdp tabs`.")
        return _PICKED.setdefault(match, hit[0]["webSocketDebuggerUrl"])

    scored = [(_rank(match, t), t) for t in tabs]
    best = max(r for r, _ in scored)
    if best == 0:
        sys.exit(f"no tab url contains {match!r}. Run `cdp tabs`.")
    hits = [t for r, t in scored if r == best]

    if len(hits) > 1 and not FIRST:
        with ThreadPoolExecutor(8) as ex:
            ranked = sorted(zip(ex.map(_active, hits), range(len(hits)), hits), key=lambda x: (-x[0], x[1]))
        if ranked[0][0] > 0 and ranked[0][0] != ranked[1][0]:
            hits = [ranked[0][2]]
            if not quiet:
                print(f"note: {len(ranked)} tabs match {match!r}, using the one on "
                      f"screen: {hits[0].get('url', '')}", file=sys.stderr)
        else:
            lines = "\n  ".join(t.get("url", "") for t in hits)
            sys.exit(f"{len(hits)} tabs match {match!r} and none is clearly the one "
                     f"in front. Narrow -t, or pass --first to take the top one:\n  "
                     + lines)
    elif len(hits) > 1 and not quiet:
        print(f"note: {len(hits)} tabs match {match!r}, --first took the top of the "
              f"list: {hits[0].get('url', '')}", file=sys.stderr)
    return _PICKED.setdefault(match, hits[0]["webSocketDebuggerUrl"])


# Per-connection state the browser forgets when a socket drops. A reconnect that
# does not replay these leaves the caller mid-sequence with a tab that no longer
# has the domain enabled it asked for -- upload's intercepted file chooser being
# the one that fails silently and pops a real OS dialog.
NETWORK_BOUND = ("Page.navigate",)
STICKY = ("Page.enable", "DOM.enable", "Runtime.enable", "Log.enable",
          "Network.enable", "Page.setInterceptFileChooserDialog")


def _thaw(ws):
    """Returns False if the socket is gone, so callers can reconnect rather than
    carry on believing they are keeping a tab awake."""
    for method, params in (("Page.enable", {}),
                           ("Page.setWebLifecycleState", {"state": "active"}),
                           ("Emulation.setFocusEmulationEnabled", {"enabled": True})):
        try:
            ws.send(json.dumps({"id": 9000, "method": method, "params": params}))
        except Exception:
            return False
    return True


class Tab:
    def __init__(self, match=None, timeout=20):
        self.match, self.timeout, self.ws, self.n = match, timeout, None, 0
        self.events, self.url, self.sticky = [], None, {}
        self.inflight, self.net_at = {}, 0  # open requests, and when one last started or ended
        self.answer, self.asked = None, []  # what `dialog` said to reply next, and the dialogs seen
        self.connect()

    # A reconnect re-resolving the match would be free to land on a DIFFERENT tab:
    # any page can have the same words in its address, so the rest of the ops, a
    # password included, would run somewhere the caller never named. The tab chosen
    # at the start is the tab for the whole run, and the run ends if it is gone.
    def connect(self):
        url = self.url or _pick(self.match)
        _touch(url)
        try:
            self.ws = create_connection(url, timeout=self.timeout)
        except Exception as e:
            if self.url:
                if isinstance(e, WebSocketBadStatusException):  # the browser answered, and has no such tab
                    sys.exit("the tab this run was working in is not open any more, so it stopped there")
                raise
            _PICKED.pop(self.match, None)  # picked earlier in this process, and closed since
            url = _pick(self.match)
            self.ws = create_connection(url, timeout=self.timeout)
        self.url = url
        _thaw(self.ws)
        for method, params in list(self.sticky.items()):
            try:
                self.n += 1
                self.ws.send(json.dumps({"id": self.n, "method": method,
                                         "params": params}))
            except Exception:
                break
        mark = _separate(url.rsplit("/", 1)[-1])
        if mark:
            self.cmd("Runtime.evaluate", {"expression": mark})

    def cmd(self, method, params=None):
        self.n += 1
        payload = json.dumps({"id": self.n, "method": method, "params": params or {}})
        try:
            self.ws.send(payload)
        except Exception as e:
            raise Undelivered(f"{method}: {e}")
        if method in STICKY:
            self.sticky[method] = params or {}
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                return msg
            if msg.get("method"):
                # An event, not our reply. Keep it: ops that wait on events
                # (upload) would otherwise lose the one they need to a command
                # reply loop that happened to be running at the time.
                self._note(msg)

    def _note(self, msg):
        m, p = msg["method"], msg.get("params", {})
        if m == "Network.requestWillBeSent" and p.get("type") not in ("EventSource", "Ping", "Media"):
            self.inflight[p["requestId"]], self.net_at = (time.time(), p.get("loaderId")), time.time()
        elif m in ("Network.loadingFinished", "Network.loadingFailed"):
            if self.inflight.pop(p.get("requestId"), None):
                self.net_at = time.time()
        elif m == "Page.frameNavigated" and not p["frame"].get("parentId"):
            self.inflight = {k: v for k, v in self.inflight.items() if v[1] == p["frame"].get("loaderId")}
        elif m == "Page.javascriptDialogOpening":
            self._dialog(p)
        self.events.append(msg)
        del self.events[:-200]

    def _dialog(self, p):
        """Answer at once: an open dialog blocks every call to the page, the click that raised it included. The answer is yes,
        unless that would lose something or spend money, or the page wants words: those need `dialog accept` first."""
        told, self.answer = self.answer, None
        yes = told[0] if told else p.get("type") == "alert" or p.get("type") == "confirm" and not LOSES.search(p.get("message", ""))
        reply = {"accept": yes, **({"promptText": told[1]} if told and told[1] else {})}
        self.ws.send(json.dumps({"id": 9002, "method": "Page.handleJavaScriptDialog", "params": reply}))
        self.asked.append((p.get("type"), p.get("message", "")[:200], yes, bool(told)))

    def event(self, method, ms=15000):
        """Wait for one CDP event, buffered ones first."""
        for i, msg in enumerate(self.events):
            if msg.get("method") == method:
                return self.events.pop(i)
        deadline, prev = time.time() + ms / 1000, self.ws.gettimeout()
        self.ws.settimeout(1.0)
        try:
            while time.time() < deadline:
                try:
                    msg = json.loads(self.ws.recv())
                except WebSocketTimeoutException:
                    continue
                except Exception:
                    break  # the socket is gone, so nothing more will arrive
                if msg.get("method") == method:
                    return msg
                if msg.get("method"):
                    self._note(msg)
        finally:
            self.ws.settimeout(prev)
        return None

    def next(self):
        """The next message, however long it takes, buffered events first."""
        while not self.events:
            try:
                return json.loads(self.ws.recv())
            except WebSocketTimeoutException:
                pass
            except Exception:  # the connection is gone. This opens it again, or ends the run
                self._drop()
                self.retry("Page.enable")
        return self.events.pop(0)

    LADDER = (0, 0.5, 2, 5, 10, 15)

    def _drop(self):
        if self.ws is not None:
            _close(self.ws)
        self.ws = None

    def retry(self, method, params=None):
        """For commands that cost nothing to repeat: reads, waits, screenshots."""
        for wait in self.LADDER:
            try:
                if self.ws is None:
                    self.connect()
                _thaw(self.ws)
                if wait:
                    time.sleep(wait)
                return self.cmd(method, params)
            except Exception:
                self._drop()
        sys.exit(self._stuck(method))

    def once(self, method, params=None):
        """For input: dispatched EXACTLY once, however slow the tab is.

        A timeout is not proof the command was missed. Input.dispatchMouseEvent and
        Input.insertText usually HAVE landed by the time the reply is late, so the
        retry ladder used to turn one slow click into two clicks, and one insert into
        the same text typed twice, silently, in a real logged-in session. The frozen
        renderer that the ladder exists for is still handled: the tab is woken and
        proven responsive with a throwaway evaluate first, which costs nothing to
        repeat, and only then is the input sent, one time. A send that never left the
        machine cannot have been acted on, so that alone is safe to send again.
        """
        self.retry("Runtime.evaluate", {"expression": "window.__cdpMine = performance.now(); 1", "returnByValue": True})
        if method in NETWORK_BOUND:
            self.ws.settimeout(None)
        try:
            return self._once(method, params)
        finally:
            if self.ws:
                self.ws.settimeout(self.timeout)

    def _once(self, method, params):
        try:
            return self.cmd(method, params)
        except Undelivered:
            self._drop()
            self.connect()
            if method in NETWORK_BOUND:
                self.ws.settimeout(None)
            return self.cmd(method, params)
        except Exception:
            self._drop()
            sys.exit(f"{method} was sent and never answered. It may well have taken "
                     "effect, so it is NOT being sent again: a repeat would double the "
                     "click or the text. Check the page, then redo just this step.")

    def _stuck(self, method):
        worst = int(sum(self.LADDER) + len(self.LADDER) * self.timeout)
        return (f"{method} got no answer in ~{worst}s on a held connection. Usually a "
                "busy, still-loading or crashed renderer: check the page loads, or "
                "`cdp tabs`. If EVERY tab times out on evaluate, navigate and "
                "reload while `cdp tabs` still answers, the inspector itself is "
                "wedged and only a restart clears it: `cdp start --force`.")

    def js(self, expr, pure=False):
        """A timeout is not retried. Re-running the expression would repeat its side
        effects, and a promise that never settled will not settle the second time: the
        usual cause is the page navigating away mid-eval. Six retries of that used to
        hang a run for minutes before failing."""
        params = {"expression": expr, "returnByValue": True, "awaitPromise": True, "throwOnSideEffect": pure}
        try:
            if self.ws is None:
                self.connect()
            _thaw(self.ws)
            r = self.cmd("Runtime.evaluate", params)
        except WebSocketTimeoutException:
            self._drop()
            sys.exit(f"eval did not settle within {self.timeout}s: the page navigated "
                     "away, or the promise never resolved")
        except Exception:
            self._drop()
            r = self.retry("Runtime.evaluate", params)
        res = r.get("result", {})
        if "exceptionDetails" in res:
            desc = res["exceptionDetails"].get("exception", {}).get("description")
            desc = (desc or json.dumps(res["exceptionDetails"])[:300]).split("\n")[0]
            if "is not a valid selector" in desc:
                desc += " To find something by its text, use `clicktext <text>` or `look <text>`."
            elif "side-effect" in desc:
                desc += ". `peek` only reads: use `eval` for this."
            sys.exit("js error: " + desc)
        return res.get("result", {}).get("value")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        _touch(self.url)
        self._drop()


def _sel(sel):
    return json.dumps(sel)


def _q(sel):
    """The js for one element: a css selector, or #12 for number 12 in the list `look` printed. No css id can start
    with a digit, so the two never clash."""
    m = re.fullmatch(r"#(\d+)", sel)
    return (f"(e => e?.isConnected ? e : null)(window.__cdpLook?.el[{m[1]}]?.deref())" if m
            else f"document.querySelector({_sel(sel)})")


# Shared by every script below that lists or aims at things. An element keeps its number for as long as it lives, so
# an old number can only mean the same element or nothing. `told` is the name each number was last printed with.
LIB = r"""
const W = window.__cdpLook ||= {n: 0, of: new WeakMap(), el: [], told: {}};
const num = e => { let n = W.of.get(e); if (!n) { W.of.set(e, n = ++W.n); W.el[n] = new WeakRef(e) } return n };
const cut = (s, n = 80) => (s || '').replace(/\s+/g, ' ').trim().slice(0, n);
const name = e => {
  const by = (e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean)
    .map(i => e.ownerDocument.getElementById(i)?.innerText || '').join(' ');
  const pic = e.querySelector('img[alt],[aria-label],title');
  return cut(e.getAttribute('aria-label')) || cut(by) || cut(e.labels?.[0]?.innerText)
    || (/^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName)
        ? cut(/^(submit|button|reset)$/.test(e.type) ? e.value : e.placeholder) : cut(e.innerText))
    || cut(e.getAttribute('title')) || cut(pic?.getAttribute('alt') || pic?.getAttribute('aria-label') || pic?.textContent)
    || cut(e.getAttribute('name')) || cut(e.getAttribute('data-testid')) || cut(e.id);
};
const kind = e => e.getAttribute('role')
  || {A: 'link', BUTTON: 'button', SELECT: 'select', TEXTAREA: 'textbox', SUMMARY: 'summary'}[e.tagName]
  || (e.tagName === 'LABEL' ? e.control?.type : '')
  || (e.tagName === 'INPUT' ? {submit: 'button', reset: 'button', button: 'button', image: 'button', checkbox: 'checkbox',
      radio: 'radio', file: 'file', range: 'slider'}[e.type] || 'textbox' : e.isContentEditable ? 'textbox' : 'clickable');
const state = e => {
  const c = e.tagName === 'LABEL' && e.control || e, a = n => c.getAttribute('aria-' + n), out = [];
  if (/^(checkbox|radio)$/.test(c.type) ? c.checked : a('checked') === 'true') out.push('checked');
  if (c.disabled || a('disabled') === 'true') out.push('disabled');
  if (a('expanded')) out.push(a('expanded') === 'true' ? 'open' : 'closed');
  if (a('selected') === 'true' || (a('current') || 'false') !== 'false') out.push('selected');
  let v = c.tagName === 'SELECT' ? c.selectedOptions[0]?.text
    : c.tagName === 'TEXTAREA' || c.tagName === 'INPUT' && !/^(submit|button|reset|checkbox|radio|image|file)$/.test(c.type) ? c.value : '';
  if (v) v = c.type === 'password' || c.__cdpSecret || /password|one-time|cc-/.test(c.autocomplete || '') ? '(hidden)' : JSON.stringify(v.slice(0, 40));
  return (v ? ' = ' + v : '') + (out.length ? ' (' + out.join(', ') + ')' : '');
};
// A link that wraps has a box per line, and the middle of them all can be empty space or something else: take the widest.
const box = e => [...e.getClientRects()].sort((a, b) => b.width - a.width)[0] || e.getBoundingClientRect();
const at = e => {
  const r = box(e); let x = r.left, y = r.top;
  for (let w = e.ownerDocument.defaultView; w && w !== window && w.frameElement; w = w.parent) {
    const f = w.frameElement, q = f.getBoundingClientRect(); x += q.left + f.clientLeft; y += q.top + f.clientTop;
  }
  return {x, y, w: r.width, h: r.height};
};
const shown = e => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && e.checkVisibility({visibilityProperty: true}) };
const far = [];
function* walk(root) {
  for (const e of root.querySelectorAll('*')) {
    yield e;
    if (e.shadowRoot) yield* walk(e.shadowRoot);
    if (e.localName === 'iframe') {
      let d = null; try { d = e.contentDocument } catch {}
      if (d) yield* walk(d); else if (shown(e) && /^http/.test(e.src)) far.push(e.src);
    }
  }
}
const PICK = 'a[href],button,input:not([type=hidden]),select,textarea,summary,label,[contenteditable=""],[contenteditable=true],[onclick],[tabindex]:not([tabindex="-1"]),'
  + 'button link menuitem menuitemcheckbox menuitemradio tab option checkbox radio switch combobox textbox searchbox slider spinbutton treeitem'.split(' ').map(r => `[role=${r}]`).join(',');
const hand = e => getComputedStyle(e).cursor === 'pointer' && e.parentElement && getComputedStyle(e.parentElement).cursor !== 'pointer';
const list = () => {
  const out = [], few = document.getElementsByTagName('*').length < 20000;
  for (const e of walk(document)) {
    const mark = /^H[1-3]$/.test(e.tagName) || e.getAttribute('role') === 'heading' ? 'heading'
      : e.matches('dialog[open],[role=dialog],[role=alertdialog]') ? 'dialog' : e.matches('[role=alert],[role=status]') ? 'message' : '';
    if (!mark && !e.matches(PICK) && !(few && hand(e)) || !shown(e)) continue;
    const r = at(e), v = r.x < innerWidth && r.y < innerHeight && r.x + r.w > 0 && r.y + r.h > 0, called = name(e);
    if (mark) { if (called) out.push({t: mark + ' ' + JSON.stringify(called), v}); continue }
    if (e.parentElement?.closest('a[href],button') && !/^(INPUT|SELECT|TEXTAREA|BUTTON|A)$/.test(e.tagName)) continue;
    if (e.tagName === 'LABEL' && (!e.control || shown(e.control))) continue;
    if (!called && kind(e) === 'clickable') continue;
    out.push({n: num(e), t: kind(e) + ' ' + JSON.stringify(called) + state(e), v,
              k: [e.id, e.getAttribute('class'), e.getAttribute('data-testid'), e.getAttribute('name')].join(' ')});
  }
  return out;
};
const over = (e, x, y) => {
  let h = document.elementFromPoint(x, y);
  for (;;) {
    const in_ = h?.shadowRoot?.elementFromPoint(x, y);
    if (in_ && in_ !== h) { h = in_; continue }
    let d = null; try { d = h?.localName === 'iframe' && h.contentDocument } catch {}
    if (!d) break;
    const r = h.getBoundingClientRect(); x -= r.left + h.clientLeft; y -= r.top + h.clientTop; h = d.elementFromPoint(x, y);
  }
  if (!h || h.contains(e)) return '';
  for (let p = h; p; p = p.parentNode || p.host) if (p === e) return '';
  if ([...(e.labels || [])].some(l => l.contains(h)) || e.tagName === 'LABEL' && e.control === h) return '';
  return h.localName + (h.id ? '#' + h.id : h.classList.length ? '.' + h.classList[0] : '') + (cut(h.innerText, 40) ? ` ${JSON.stringify(cut(h.innerText, 40))}` : '');
};
"""
FIND = 5  # seconds to wait for something that is not there yet
PLAIN = set("aria label role div span button class type data input nth child first last has not name text testid href the and".split())


def _page(tab):
    return tab.js("(() => {" + LIB + """const items = list();
      return {url: location.href, title: document.title, doc: performance.timeOrigin, items, far,
              text: (document.body?.innerText || '').slice(0, 200000).split('\\n').map(l => cut(l, 160)).filter(Boolean)};
    })()""")


def _tell(tab, items):
    """Format list entries for printing, and note in the page the name each number is being printed with."""
    if any("n" in i for i in items):
        tab.js("(() => {" + LIB + "for (const n of " + json.dumps([i["n"] for i in items if "n" in i])
               + ") { const e = W.el[n]?.deref(); if (e) W.told[n] = name(e) }})()")
    return [(f"#{i['n']} " if "n" in i else "") + i["t"] for i in items]


def _listing(tab, items, cap):
    near = [i for i in items if i["v"]][:cap]
    rest = [i for i in items if not i["v"]][:cap - len(near)]
    out = _tell(tab, near)
    if rest:
        out += ["-- off screen --"] + _tell(tab, rest)
    left = len(items) - len(near) - len(rest)
    return out + ([f"{left} more: `look <text>` narrows the list"] if left else [])


def _near(tab, want):
    """What on the page comes closest to something that was not found, so a miss does not cost another look."""
    try:
        page = _page(tab)
        words = set(re.findall(r"[a-z]{3,}", want.lower())) - PLAIN
        scored = [(sum(w in (i["t"] + " " + i["k"]).lower() for w in words), i) for i in page["items"] if "n" in i]
        best = [i for n, i in sorted(scored, key=lambda x: -x[0]) if n][:5]
        out = "closest on the page: " + "; ".join(_tell(tab, best)) + "\n" if best else ""
        hosts = sorted({urllib.parse.urlparse(u).netloc for u in page["far"]})
        return out + (f"not searched, frames from other sites: {', '.join(hosts)} (use -t frame:<site>)\n" if hosts else "")
    except (Exception, SystemExit):
        return ""


def _need(tab, sel):
    """Where to click on an element, waiting up to FIND seconds for it to turn up."""
    number = re.fullmatch(r"#(\d+)", sel)
    expr = "(() => {" + LIB + f"""const e = {_q(sel)};
      if (!e) return null;
      e.scrollIntoView({{block: 'center', inline: 'center', behavior: 'instant'}});
      const r = at(e), x = r.x + r.w / 2, y = r.y + r.h / 2, told = W.told[{number[1] if number else 0}];
      return {{x, y, over: over(e, x, y), off: !!e.disabled || e.getAttribute('aria-disabled') === 'true',
               was: told !== undefined && told !== name(e) ? [told, name(e)] : null}};
    }})()"""
    deadline = time.time() + FIND
    while True:
        box = tab.js(expr)
        if box:
            return box
        if number:
            was = tab.js(f"window.__cdpLook?.told[{number[1]}] || ''") or ""
            sys.exit(_near(tab, was) + f"{sel} {json.dumps(was) + ' ' if was else ''}is not on the page any more")
        if time.time() > deadline:
            sys.exit(_near(tab, sel) + f"no element matches {sel!r}")
        time.sleep(0.05)


def _aim(tab, sel):
    """_need for a click. A number from `look` must still be the thing that was listed, enabled and uncovered, or the
    run stops. A css selector is the caller's own choice, so it is clicked either way and any doubt is printed."""
    listed, deadline = re.fullmatch(r"#(\d+)", sel), time.time() + 2
    while True:
        b = _need(tab, sel)
        doubt = f"covered by {b['over']}" if b["over"] else "disabled" if b["off"] else ""
        if not listed:
            return b, f" (it is {doubt})" if doubt else ""
        if b["was"]:
            tab.js(f"window.__cdpLook.told[{listed[1]}] = {json.dumps(b['was'][1])}")
            sys.exit(f"{sel} was {b['was'][0]!r} and now reads {b['was'][1]!r}, so it was not clicked. Run it again if that is right")
        if not doubt:
            return b, ""
        if time.time() > deadline:
            sys.exit(f"{sel} is {doubt}, so it was not clicked")
        time.sleep(0.05)


def _focus(tab, sel, secret=False, select=False):
    """Put the caret in a field, or stop: text goes wherever the caret is, and a field that is disabled or hidden doesn't take it.
    Returns the page's address as it was at that moment. `secret` keeps what the field holds out of `look`."""
    # Three kinds never have the focus themselves: a block inside a bigger editor, where the caret has to be in it already, from a click;
    # a label or a box round a field, which stands for the one it passes the focus to, or the only one; and a field that the page swaps for
    # another like it
    expr = f"""(e => {{
      if (!e) return '';
      const doc = e.ownerDocument, root = e.getRootNode(), fields = 'input:not([type=hidden], [type=checkbox], [type=radio], [type=button], [type=submit], [type=reset], [type=image], [type=file]), '
        + 'textarea, [contenteditable]:not([contenteditable=false])';
      const takes = x => {{
        const was = root.activeElement;
        x.focus();
        const on = root.activeElement;
        if (on !== was && on !== x && x.contains(on) && on.matches(fields)) return on;
        if (on === x || on?.isContentEditable && on.contains(x) && x.contains(doc.getSelection().anchorNode)) return x;
        return !x.isConnected && on?.matches(fields) && on.type === x.type && on.name === x.name ? on : null;
      }};
      const inner = e.control ? [e.control] : [...e.querySelectorAll(fields)];
      const at = takes(e) || (inner.length === 1 ? takes(inner[0]) : null);
      if (!at) return '';
      if ({json.dumps(secret)}) at.__cdpSecret = 1;
      if ({json.dumps(select)}) at.select ? at.select() : doc.execCommand('selectAll');
      return location.href;
    }})({_q(sel)})"""
    deadline = time.time() + FIND
    while True:
        _need(tab, sel)
        if at := tab.js(expr):
            return at
        if time.time() > deadline:
            sys.exit(f"{sel} can't be typed into, because it is disabled, hidden or not a field, so nothing was typed")
        time.sleep(0.05)


def _chord(spec):
    """"cmd+shift+k" -> (modifier mask, key, code, virtual key code)."""
    parts = spec.split("+")
    mods = 0
    for m in parts[:-1]:
        if m.lower() not in MODS:
            sys.exit(f"unknown modifier {m!r}, known: {', '.join(sorted(set(MODS)))}")
        mods |= MODS[m.lower()]
    name = parts[-1]
    if name in KEYS:
        vk, key = KEYS[name]
        return mods, key, key, vk
    for known in KEYS:
        if known.lower() == name.lower():
            vk, key = KEYS[known]
            return mods, key, key, vk
    if len(name) == 1:
        ch = name.lower() if not mods & 8 else SHIFTED.get(name, name.upper())
        vk = ord(name.upper())
        code = ("Key" if name.isalpha() else "Digit") + name.upper()
        return mods, ch, code, vk
    sys.exit(f"unknown key {name!r}. Single characters, or: {', '.join(KEYS)}")


def _sendkey(tab, mods, key, code, vk, text=None):
    base = {"modifiers": mods, "key": key, "code": code,
            "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
    if text is not None:
        base["text"] = text
    for kind in ("keyDown", "keyUp"):
        tab.once("Input.dispatchKeyEvent", dict(base, type=kind))


def _mouse(tab, x, y, clicks=1):
    tab.once("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "buttons": 0})
    for i in range(clicks):
        for kind, buttons in (("mousePressed", 1), ("mouseReleased", 0)):
            tab.once("Input.dispatchMouseEvent",
                     {"type": kind, "x": x, "y": y, "button": "left",
                      "buttons": buttons, "clickCount": i + 1})
        time.sleep(0.06)


LEAVE_PROBE = """(() => {
  const e = new Event("beforeunload", {cancelable: true});
  const said = typeof onbeforeunload === "function" ? onbeforeunload.call(window, e) : undefined;
  dispatchEvent(e);
  return e.defaultPrevented || (typeof said === "string" && said !== "");
})()"""


def _keep_unsaved(tab):
    if tab.js(LEAVE_PROBE) is True:
        sys.exit("the tab holds unsaved changes (it answers beforeunload), so it was not "
                 "reloaded or navigated: leaving would pop a Leave site? dialog that takes "
                 "focus and could drop the work. Save it or carry the state over first.")


def op_nav(tab, a):
    _keep_unsaved(tab)
    error = tab.once("Page.navigate", {"url": a[0]}).get("result", {}).get("errorText")
    if error == "net::ERR_ABORTED":
        return f"navigated {a[0]} (the page did not change: the address is a download or sent nothing back)"
    if error:
        sys.exit(f"could not open {a[0]}: {error}")
    deadline = time.time() + 10
    while tab.js("document.readyState") != "complete":
        if time.time() > deadline:
            return f"navigated {a[0]} (still loading after 10s)"
        time.sleep(0.05)
    return "navigated " + a[0]


def op_download(tab, a):
    def start():
        error = tab.once("Page.navigate", {"url": a[1]}).get("result", {}).get("errorText")
        if error != "net::ERR_ABORTED":
            return f"download not started: {error or 'the URL opened a page instead of a file'}"
    return _download(a[0], start)


def op_downloadclick(tab, a):
    return _download(a[0], lambda: op_click(tab, a[1:]) and None)


def _download(target, start):
    """Save every file that start() sets off, each under its own name."""
    folder = os.path.abspath(os.path.expanduser(target))
    os.makedirs(folder, exist_ok=True)
    os.makedirs(cdp_host.STATE, exist_ok=True)
    # The folder is a setting of the whole browser, and so is the news of what was saved: two runs at once would take each other's files
    with cdp_host.lock(os.path.join(cdp_host.STATE, "cdp-downloads"), "note: another run is downloading, waiting for it to finish"):
        names, ended = _downloads(folder, start)
        said, lost = [], []
        for guid, name in names.items():
            if ended[guid] != "completed":
                lost.append(name)
                continue
            stem, ext = os.path.splitext(name)
            dest, n = os.path.join(folder, name), 1
            while os.path.exists(dest):
                n += 1
                dest = os.path.join(folder, f"{stem} ({n}){ext}")
            os.rename(os.path.join(folder, guid), dest)
            said.append(f"download completed: {dest}")
    if lost:
        sys.exit("\n".join(said + [f"download canceled: {', '.join(lost)}"]))
    return "\n".join(said)


def _downloads(folder, start):
    """Run start() and wait until every download it began has ended. The browser saves them under their ids: returns the name each
    should have, and how each ended."""
    v = _json("/json/version")
    ws = create_connection(v["webSocketDebuggerUrl"], timeout=180)
    try:
        ws.send(json.dumps({"id": 1, "method": "Browser.setDownloadBehavior",
                            "params": {"behavior": "allowAndName", "downloadPath": folder, "eventsEnabled": True}}))
        error = start()
        if error:
            ws.send(json.dumps({"id": 2, "method": "Browser.setDownloadBehavior", "params": {"behavior": "default"}}))
            sys.exit(error)
        names, ended = {}, {}
        while not names or names.keys() - ended.keys():
            ev = json.loads(ws.recv())
            p = ev.get("params", {})
            if ev.get("method") == "Browser.downloadWillBegin":
                names[p["guid"]] = p.get("suggestedFilename") or p["guid"]
            elif ev.get("method") == "Browser.downloadProgress" and p.get("state") in ("completed", "canceled"):
                ended[p["guid"]] = p["state"]
        ws.send(json.dumps({"id": 2, "method": "Browser.setDownloadBehavior", "params": {"behavior": "default"}}))
        return names, ended
    finally:
        _close(ws)


def op_reload(tab, a):
    """Reload the tab and come back only when the new document has loaded.

    Page.reload is the command that hangs when a previous client died mid-session,
    so the reload is asked for from inside the page and the return is timed off
    Page.loadEventFired, not off a guess at how long the server takes."""
    tab.retry("Page.enable")
    _keep_unsaved(tab)
    tab.events[:] = [e for e in tab.events if e["method"] != "Page.loadEventFired"]  # an earlier page's
    tab.js("setTimeout(() => location.reload(), 0); 1")
    if tab.event("Page.loadEventFired", 30000) is None:
        sys.exit("the tab was reloaded but never fired load within 30s")
    return "reloaded " + tab.js("location.href")


def op_eval(tab, a):
    try:
        return json.dumps(tab.js(a[0]))
    except SystemExit as e:
        if "has already been declared" not in str(e):
            raise
        return json.dumps(tab.js("{" + a[0] + "\n}"))  # an earlier run's let or const. Nothing has run yet, so a block is safe


def op_peek(tab, a):
    return json.dumps(tab.js(a[0], pure=True))


def op_cookies(tab, a):
    r = tab.retry("Network.getCookies", {"urls": [a[0]]})
    return "; ".join(f"{c['name']}={c['value']}" for c in r.get("result", {}).get("cookies", []))


def op_css(tab, a):
    tab.js("(()=>{const s=document.createElement('style');s.dataset.cdpRun='';s.textContent=" + json.dumps(a[0]) + ";document.head.appendChild(s);return true})()")


def op_click(tab, a):
    b, doubt = _aim(tab, a[0])
    _mouse(tab, b["x"], b["y"])
    return f"clicked {a[0]}{doubt}"


def op_dblclick(tab, a):
    b, doubt = _aim(tab, a[0])
    _mouse(tab, b["x"], b["y"], clicks=2)
    return f"double-clicked {a[0]}{doubt}"


def op_hover(tab, a):
    b = _need(tab, a[0])
    tab.once("Input.dispatchMouseEvent",
             {"type": "mouseMoved", "x": b["x"], "y": b["y"], "buttons": 0})
    return f"hovered {a[0]}"


def op_hoverxy(tab, a):
    x, y = float(a[0]), float(a[1])
    tab.once("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "buttons": 0})
    return f"hovered {x},{y}"


def op_clickxy(tab, a):
    x, y = float(a[0]), float(a[1])
    _mouse(tab, x, y)
    return f"clicked {x},{y}"


def op_dragxy(tab, a):
    x1, y1, x2, y2 = (float(v) for v in a[:4])
    tab.once("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x1, "y": y1, "buttons": 0})
    tab.once("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x1, "y": y1, "button": "left",
                                          "buttons": 1, "clickCount": 1})
    steps = 12
    for i in range(1, steps + 1):
        tab.once("Input.dispatchMouseEvent", {"type": "mouseMoved", "button": "left", "buttons": 1,
                                              "x": x1 + (x2 - x1) * i / steps, "y": y1 + (y2 - y1) * i / steps})
    tab.once("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x2, "y": y2, "button": "left",
                                          "buttons": 0, "clickCount": 1})
    return f"dragged {x1},{y1} to {x2},{y2}"


def op_clicktext(tab, a):
    """clicktext Save all      clicktext Image :: .goog-menu .goog-menuitem

    The whole op is the label, so spaces need no quoting. Narrow the hunt with
    ` :: <selector>` when a short label matches something else first."""
    label, _, scope = a[0].partition(" :: ")
    label, scope = label.strip(), (scope.strip() or
                                   "button,a,[role=menuitem],[role=button],[role=tab],"
                                   "[role=option],[role=menuitemcheckbox],li,span,div")
    find = f"""(() => {{
      var box = e => [...e.getClientRects()].sort((a, b) => b.width - a.width)[0] || e.getBoundingClientRect();
      var want = {_sel(label)}.trim().toLowerCase();
      var els = [...document.querySelectorAll({_sel(scope)})];
      var hit = els.find(e => (e.innerText || "").trim().toLowerCase() === want && e.offsetParent);
      if (!hit) hit = els.find(e => (e.innerText || "").trim().toLowerCase().startsWith(want) && e.offsetParent);
      if (!hit) return null;
      var r = box(hit);  // scrolled only if it can't be clicked where it is: scrolling closes some menus
      if (!hit.contains(document.elementFromPoint(r.left + r.width/2, r.top + r.height/2))) {{
        hit.scrollIntoView({{block: 'center', inline: 'center', behavior: 'instant'}});
        r = box(hit);
      }}
      return {{x: r.left + r.width/2, y: r.top + r.height/2}};
    }})()"""
    deadline = time.time() + FIND
    while not (box := tab.js(find)):
        if time.time() > deadline:
            sys.exit(_near(tab, label) + f"no visible element whose text is {label!r} (scope {scope!r})")
        time.sleep(0.05)
    _mouse(tab, box["x"], box["y"])
    return f"clicked text {label!r}"


def op_jsclick(tab, a):
    _need(tab, a[0])
    tab.js(f"{_q(a[0])}.click()")
    return f"clicked {a[0]}"


def op_type(tab, a):
    _focus(tab, a[0])
    tab.once("Input.insertText", {"text": " ".join(a[1:])})
    return f"typed into {a[0]}"


def op_fill(tab, a):
    """fill #name Sam Lee: like type, but replaces what the field already holds. `fill #name ""` empties it"""
    _focus(tab, a[0], select=True)
    if a[1]:
        tab.once("Input.insertText", {"text": a[1]})
    else:
        op_press(tab, ["Backspace"])
    return f"filled {a[0]}"


def op_choose(tab, a):
    """choose #country New Zealand: pick from a <select>, by the option's text or value"""
    _need(tab, a[0])
    got = tab.js(f"""((e, want) => {{
      const all = [...e.options || []], says = o => o.text.replace(/\\s+/g, ' ').trim().toLowerCase(), w = want.trim().toLowerCase();
      const o = all.find(o => says(o) === w) || all.find(o => o.value.toLowerCase() === w) || all.find(o => says(o).startsWith(w));
      if (!o || o.disabled) return {{no: all.map(o => o.text.trim() + (o.disabled ? ' (disabled)' : '')).slice(0, 40)}};
      o.selected = true;
      for (const k of ['input', 'change']) e.dispatchEvent(new Event(k, {{bubbles: true}}));
      return {{yes: o.text.trim()}};
    }})({_q(a[0])}, {json.dumps(a[1])})""")
    if "no" in got:
        sys.exit(f"{a[0]} can't be set to {a[1]!r}. " + (f"Its options: {', '.join(got['no'])}" if got["no"] else "It is not a select: click it, then click the option"))
    return f"chose {got['yes']!r} in {a[0]}"


def _belongs(address, site):
    """Stop unless the address is https on <site> or a subdomain of it, the only places its stored password may go."""
    import cdp_inbox
    here = urllib.parse.urlparse(address)
    if here.scheme != "https" or not cdp_inbox._covers(site, cdp_inbox._host(address)):
        sys.exit(f"this page is {here.scheme}://{here.hostname}, not https://{site}, so the password was not typed")


def _keychain(ref):
    import cdp_secrets
    site, _, account = ref.partition("/")
    return cdp_secrets.find(site, account) or sys.exit(f"the {cdp_secrets.store()} has no password for {ref}")


def _onepassword(ref):
    op = cdp_host.which("op")
    if not op:
        sys.exit("reading op:// needs 1Password's command line tool, op, which is not installed. Or use keychain:<site>")
    r = subprocess.run([op, "read", ref], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.rstrip("\r\n") if not r.returncode else sys.exit(f"1Password: {r.stderr.strip()}")


SOURCE = re.compile(r"keychain:[^/]|ask:|op://")  # what `secret` can be given


def op_secret(tab, a):
    """Type a stored password into <sel>: from the system's own store, from 1Password (op://vault/item/field), or from a person.
    The value goes straight to the page, so it never reaches stdout or the caller."""
    if not SOURCE.match(a[1]):
        sys.exit("secret takes keychain:<site>[/account], op://<vault>/<item>/<field> or ask:<label>, and what it was given is none of them")
    _need(tab, a[0])
    site = a[1][9:].partition("/")[0] if a[1].startswith("keychain:") else ""
    was = tab.js("location.href")
    if site:
        _belongs(was, site)  # before the store is opened, since that can ask you to approve it
    if a[1].startswith("ask:"):
        value = cdp_host.ask(a[1][4:]) or sys.exit("the box was cancelled, or nobody answered it within 2 minutes")
    else:
        value = _keychain(a[1][9:]) if site else _onepassword(a[1])
    here = _focus(tab, a[0], secret=True)
    if site:
        _belongs(here, site)  # again, since the page can have moved on while the store was waiting for you
    elif urllib.parse.urlparse(here)[:2] != urllib.parse.urlparse(was)[:2]:
        sys.exit("the page went to another site in the meantime, so the password was not typed")
    tab.once("Input.insertText", {"text": value})
    return f"typed {a[1]} into {a[0]}"


def op_insert(tab, a):
    """Type into whatever already has focus. Canvas apps (Docs, Slides, Figma)
    keep focus in a hidden element, so there is no selector to aim at."""
    tab.once("Input.insertText", {"text": a[0]})
    return f"inserted {len(a[0])} chars at the caret"


def op_press(tab, a):
    """press mod+b, press ctrl+shift+k, press Enter, press Tab 3"""
    mods, key, code, vk = _chord(a[0])
    times = int(a[1]) if len(a) > 1 else 1
    typed = TYPES.get(key, key if len(key) == 1 else None)
    for _ in range(times):
        _sendkey(tab, mods, key, code, vk,
                 text=(typed if mods in (0, 8) else None))
        time.sleep(0.12)
    return f"pressed {a[0]}" + (f" x{times}" if times > 1 else "")


def op_text(tab, a):
    _need(tab, a[0])
    return tab.js(f"{_q(a[0])}.innerText")


def op_html(tab, a):
    _need(tab, a[0])
    return tab.js(f"{_q(a[0])}.outerHTML")


def op_attr(tab, a):
    _need(tab, a[0])
    return tab.js(f"{_q(a[0])}.getAttribute({_sel(a[1])})")


def op_value(tab, a):
    _need(tab, a[0])
    return tab.js(f"{_q(a[0])}.value")


def op_count(tab, a):
    return tab.js(f"document.querySelectorAll({_sel(a[0])}).length")


def op_exists(tab, a):
    return json.dumps(bool(tab.js(f"!!{_q(a[0])}")))


def _poll(tab, expr, ms, label):
    deadline = time.time() + ms / 1000
    while time.time() < deadline:
        if tab.js(expr):
            return label
        time.sleep(0.05)
    sys.exit(f"timed out after {ms}ms: {label}")


def _sel_ms(a):
    """A selector with spaces in it, then an optional timeout: `wait main li 30000`."""
    if len(a) > 1 and a[-1].isdigit():
        return " ".join(a[:-1]), int(a[-1])
    return " ".join(a), 10000


def op_wait(tab, a):
    sel, ms = _sel_ms(a)
    return _poll(tab, f"!!{_q(sel)}", ms, f"{sel} appeared")


def op_gone(tab, a):
    sel, ms = _sel_ms(a)
    return _poll(tab, f"!{_q(sel)}", ms, f"{sel} gone")


def op_until(tab, a):
    m = re.match(r"(\d+)\s+(.+)", a[0], re.S)
    ms, js = (int(m[1]), m[2]) if m else (10000, a[0])
    expr = "(async () => { try { return (await (" + js + ")) ? 1 : 0 } catch (e) { return String(e) } })()"
    deadline = time.time() + ms / 1000
    while (v := tab.js(expr)) != 1:
        if time.time() > deadline:
            sys.exit(f"still not true after {ms}ms: {js}" + (f" ({v})" if isinstance(v, str) else ""))
        time.sleep(0.05)
    return f"true: {js}"


# How long since the page last changed, in ms. Timed from out here because a hidden tab's own timers run late.
# `style` is left out: scripted animations rewrite it on every frame and would never count as quiet.
STILL = """(() => {
  if (!window.__cdpStill) {
    const s = window.__cdpStill = {at: performance.now()};
    s.o = new MutationObserver(l => { if (l.some(m => m.attributeName !== 'style')) s.at = performance.now() });
    s.o.observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  }
  return document.readyState === 'loading' ? 0 : performance.now() - window.__cdpStill.at;
})()"""
HELD = 5  # a request open for longer than this is a stream or a long poll, not something to wait for


def _quiet(tab, calm, cap, dom=True, noise=None):
    """Wait until nothing has loaded, and with `dom` nothing on the page has changed, for `calm` seconds. False at `cap`,
    or after `noise` seconds if only the page itself keeps changing: a clock or a canvas app may never stop."""
    start = time.time()
    try:
        while (now := time.time()) - start < cap:
            still = (tab.js(STILL if dom else "1e9") or 0) >= calm * 1000  # the reply also brings in the network events
            loading = now - tab.net_at < calm or any(now - t < HELD for t, _ in tab.inflight.values())
            if not loading and (still or noise and now - start > noise):
                return still
            time.sleep(0.05)
        return False
    finally:
        if dom:
            tab.js("window.__cdpStill?.o.disconnect(); delete window.__cdpStill")


def op_quiet(tab, a):
    ms, cap = int(a[0]) if a else 300, int(a[1]) if len(a) > 1 else 10000
    tab.retry("Network.enable", {})
    return "quiet" if _quiet(tab, ms / 1000, cap / 1000) else f"still changing after {cap}ms"


def op_dialog(tab, a):
    if a[0] not in ("accept", "dismiss"):
        sys.exit("dialog takes accept or dismiss")
    tab.answer = (a[0] == "accept", " ".join(a[1:]))
    return f"the next dialog will be {a[0]}ed"


def op_look(tab, a):
    page, want = _page(tab), (a[0] if a else "").strip().lower()
    items = [i for i in page["items"] if want in i["t"].lower()]
    hosts = sorted({urllib.parse.urlparse(u).netloc for u in page["far"]})
    return "\n".join([f"{page['title']} | {page['url']}"] + (_listing(tab, items, 150) or [f"nothing listed{' matches ' + repr(want) if want else ''}"])
                     + ([f"frames from other sites, not listed: {', '.join(hosts)} (use -t frame:<site>)"] if hosts else []))


def op_settle(tab, a):
    tab.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
           ".then(() => Promise.all(document.getAnimations().filter(x => x.effect?.getComputedTiming().iterations !== Infinity).map(x => x.finished.catch(() => 0))))"
           ".then(() => true)")
    return "settled"


def op_scroll(tab, a):
    _need(tab, a[0])
    return f"scrolled to {a[0]}"


def _outpng(arg, verb):
    """Fail loudly when the file argument is really a selector. An unquoted selector
    with a space in it splits, and the leftover half lands here and gets written."""
    if not arg.lower().endswith((".png", ".jpg", ".jpeg")):
        sys.exit(f"{verb} wants a .png path, got {arg!r}. A selector with a space in "
                 f"it needs quoting inside the op: {verb} \'div .cls\' out.png")
    return os.path.abspath(os.path.expanduser(arg))


def _capture(tab, params):
    return tab.retry("Page.captureScreenshot", params)


def op_shot(tab, a):
    params = {"format": "png"}
    if len(a) > 1 and a[1] == "full":
        params["captureBeyondViewport"] = True
    path = _outpng(a[0], "shot")
    r = _capture(tab, params)
    data = r.get("result", {}).get("data")
    if not data:
        sys.exit("no image came back: " + json.dumps(r)[:300])
    with open(path, "wb") as f:
        f.write(base64.b64decode(data))
    return "wrote " + path


def op_box(tab, a):
    _need(tab, a[0])
    return tab.js(f"""(() => {{
      var r = {_q(a[0])}.getBoundingClientRect();
      return JSON.stringify({{x: Math.round(r.left + scrollX), y: Math.round(r.top + scrollY),
        w: Math.round(r.width), h: Math.round(r.height),
        viewportX: Math.round(r.left), viewportY: Math.round(r.top)}});
    }})()""")


def op_shotel(tab, a):
    """Screenshot one element, cropped by the browser. Beats cropping a full page
    shot by hand: no device-pixel-ratio arithmetic to get wrong. An optional scale
    zooms the crop, for reading a 1px seam or a border radius."""
    path = _outpng(a[1], "shotel")
    try:
        scale = float(a[2]) if len(a) > 2 else 1.0
    except ValueError:
        sys.exit(f"shotel scale must be a number, got {a[2]!r}")
    if not 0.1 <= scale <= 12:
        sys.exit(f"shotel scale must be between 0.1 and 12, got {scale}")
    _need(tab, a[0])
    tab.js(f"{_q(a[0])}.scrollIntoView({{block: 'center'}})")
    time.sleep(0.4)
    r = json.loads(tab.js(f"""(() => {{
      var b = {_q(a[0])}.getBoundingClientRect();
      return JSON.stringify({{x: b.left + scrollX, y: b.top + scrollY,
                             w: b.width, h: b.height}});
    }})()"""))
    if r["w"] < 1 or r["h"] < 1:
        sys.exit(f"{a[0]} has no size on screen")
    shot = _capture(tab,
                     {"format": "png", "captureBeyondViewport": True,
                      "clip": {"x": r["x"], "y": r["y"], "width": r["w"],
                               "height": r["h"], "scale": scale}})
    data = shot.get("result", {}).get("data")
    if not data:
        sys.exit("no image came back: " + json.dumps(shot)[:300])
    with open(path, "wb") as f:
        f.write(base64.b64decode(data))
    return f"wrote {path} ({int(r['w'] * scale)}x{int(r['h'] * scale)})"


def op_upload(tab, a):
    """upload <sel> <file...> - hand a file input, or a picker button, real paths.

    A bare <input type=file> is filled straight through DOM.setFileInputFiles, with
    no click and no dialog. Anything else (app buttons and menu items, such as
    Slides' Insert > Image > Upload from computer) is clicked with the file chooser
    intercepted, so the OS dialog never opens and nothing steals focus. Synthetic
    cmd+v cannot paste the system clipboard, so this is the way in for local files."""
    files = [os.path.abspath(os.path.expanduser(f)) for f in a[1:]]
    for f in files:
        if not os.path.exists(f):
            sys.exit(f"no such file: {f}")
    _need(tab, a[0])
    tab.retry("DOM.enable")
    tab.retry("Page.enable")
    is_input = tab.js(f"""(() => {{
      var e = {_q(a[0])};
      return e.tagName === "INPUT" && e.type === "file";
    }})()""")
    names = ", ".join(os.path.basename(f) for f in files)
    if is_input:
        node = tab.retry("Runtime.evaluate", {"expression": _q(a[0])})["result"]["result"]["objectId"]
        tab.retry("DOM.setFileInputFiles", {"files": files, "objectId": node})
        return f"set {names} on {a[0]}"
    tab.retry("Page.setInterceptFileChooserDialog", {"enabled": True})
    try:
        b = _need(tab, a[0])
        _mouse(tab, b["x"], b["y"])
        msg = tab.event("Page.fileChooserOpened")
        if msg is None:
            sys.exit(f"clicking {a[0]} opened no file chooser within 15s")
        tab.retry("DOM.setFileInputFiles",
                  {"files": files, "backendNodeId": msg["params"]["backendNodeId"]})
    finally:
        tab.retry("Page.setInterceptFileChooserDialog", {"enabled": False})
    return f"uploaded {names} via {a[0]}"


def op_uploadjs(tab, a):
    files = [os.path.abspath(os.path.expanduser(f)) for f in a[1:]]
    for f in files:
        if not os.path.exists(f):
            sys.exit(f"no such file: {f}")
    tab.retry("DOM.enable")
    res = tab.retry("Runtime.evaluate", {"expression": a[0]}).get("result", {}).get("result", {})
    if res.get("subtype") != "node":
        sys.exit(f"{a[0]} did not return an element")
    tab.retry("DOM.setFileInputFiles", {"files": files, "objectId": res["objectId"]})
    return f"set {', '.join(os.path.basename(f) for f in files)} on {a[0]}"


def op_logs(tab, a):
    ms = int(a[0]) if a else 3000
    tab.cmd("Runtime.enable")
    tab.cmd("Log.enable")
    out, deadline = [], time.time() + ms / 1000
    tab.ws.settimeout(0.5)
    while time.time() < deadline:
        try:
            msg = json.loads(tab.ws.recv())
        except Exception:
            continue
        m = msg.get("method")
        if m == "Runtime.consoleAPICalled":
            p = msg["params"]
            vals = " ".join(str(x.get("value", x.get("description", "")))
                            for x in p.get("args", []))
            out.append(f"{p.get('type')}: {vals}")
        elif m == "Log.entryAdded":
            e = msg["params"]["entry"]
            out.append(f"{e.get('level')}: {e.get('text')}")
        elif m == "Runtime.exceptionThrown":
            d = msg["params"]["exceptionDetails"]
            out.append("exception: " + str(d.get("exception", {}).get("description", d.get("text"))))
    tab.ws.settimeout(tab.timeout)
    return "\n".join(out) or "no console output"


def op_capture(tab, a):
    substr, path = a[0], os.path.expanduser(a[1])
    tab.retry("Network.enable", {"maxPostDataSize": 10_000_000})
    _keep_unsaved(tab)
    tab.js("setTimeout(() => location.reload(), 0); 1")
    seen = {}
    while True:
        msg = tab.next()
        m, p = msg.get("method"), msg.get("params", {})
        if m == "Network.requestWillBeSent" and substr in p["request"]["url"]:
            seen[p["requestId"]] = p["request"]
        elif m == "Network.loadingFinished" and p["requestId"] in seen:
            rid, req = p["requestId"], seen[p["requestId"]]
            if req.get("hasPostData") and "postData" not in req:
                req["postData"] = tab.cmd("Network.getRequestPostData", {"requestId": rid}).get("result", {}).get("postData")
            body = tab.cmd("Network.getResponseBody", {"requestId": rid}).get("result", {})
            with open(path, "w") as f:
                json.dump({"url": req["url"], "method": req["method"], "request": req.get("postData"),
                           "response": body.get("body")}, f)
            return f"wrote {path} for {req['method']} {req['url']}"


def _cookie_names(header):
    return sorted({part.split("=", 1)[0].strip() for part in (header or "").split(";") if "=" in part})


def op_loaded(tab, a):
    """Navigate to <url> and return once the page has loaded and its network has gone quiet
    for [quiet] ms (default 1000): the moment a screenshot shows data rather than spinners."""
    tab.retry("Network.enable", {})
    said = op_nav(tab, a)
    _quiet(tab, int(a[1]) / 1000 if len(a) > 1 else 1.0, 20, dom=False)
    return said.replace("navigated", "loaded", 1) + (f" (requests still open: {len(tab.inflight)})" if tab.inflight else "")


def op_netwatch(tab, a):
    """Append one json line per request whose url contains <substr> to <file>, until the
    tab's url contains <until>. Made to catch what ends a session: cookies and tokens
    are recorded by name only, and a response body only when it failed, since that is
    where the error code lives and a success body carries fresh tokens."""
    substr, path, until = a[0], os.path.expanduser(a[1]), a[2]
    tab.retry("Network.enable", {})
    tab.retry("Page.enable", {})
    reqs, extra = {}, {}

    def write(entry):
        with open(path, "a") as f:
            f.write(json.dumps({"at": time.strftime("%H:%M:%S"), **entry}) + "\n")

    start = tab.js("location.href")
    left = until not in start
    write({"event": "watching", "url": start})
    while True:
        msg = tab.next()
        m, p = msg.get("method"), msg.get("params", {})
        rid = p.get("requestId")
        url = (p["frame"]["url"] if m == "Page.frameNavigated" and not p["frame"].get("parentId")
               else p.get("url") if m == "Page.navigatedWithinDocument" else None)
        if url:
            write({"event": "navigated", "url": url})
            if until not in url:
                left = True
            elif left:
                return f"tab reached {url}, log in {path}"
        elif m == "Network.requestWillBeSent" and substr in p["request"]["url"]:
            reqs[rid] = {"method": p["request"]["method"], "url": p["request"]["url"].split("?")[0],
                         "initiator": (p.get("initiator") or {}).get("type")}
        elif m == "Network.requestWillBeSentExtraInfo":
            extra.setdefault(rid, {})["sent"] = _cookie_names(p.get("headers", {}).get("cookie") or p.get("headers", {}).get("Cookie"))
        elif m == "Network.responseReceivedExtraInfo":
            raw = p.get("headers", {}).get("set-cookie") or p.get("headers", {}).get("Set-Cookie") or ""
            extra.setdefault(rid, {})["set"] = [line.split("=", 1)[0].strip() + (" (cleared)" if "max-age=0" in line.lower() or "expires=thu, 01 jan 1970" in line.lower() else "")
                                               for line in raw.split("\n") if "=" in line]
        elif m == "Network.responseReceived" and rid in reqs:
            reqs[rid]["status"] = p["response"]["status"]
        elif m in ("Network.loadingFinished", "Network.loadingFailed") and rid in reqs:
            entry = {**reqs.pop(rid), **extra.pop(rid, {})}
            if m == "Network.loadingFailed":
                entry["failed"] = p.get("errorText")
            elif entry.get("status", 0) >= 400:
                entry["body"] = (tab.cmd("Network.getResponseBody", {"requestId": rid}).get("result", {}).get("body") or "")[:500]
            write(entry)


def op_paste(tab, a):
    """Hand the page a paste of <file> as text/html, the way Sheets and Figma read the
    clipboard, without touching the system clipboard or bringing the window forward.
    It goes to whatever holds focus in the page, which in a canvas app is its hidden
    input, so the app must have been clicked into at least once. The page parses the
    paste in its own time: wait on what it produces (a new layer, a filled cell)."""
    with open(os.path.expanduser(a[0]), encoding="utf-8") as f:
        html = f.read()
    tab.js(f"""(() => {{
      const data = new DataTransfer();
      data.setData('text/html', {json.dumps(html)});
      const target = document.activeElement && document.activeElement !== document.body
        ? document.activeElement : document;
      target.dispatchEvent(new ClipboardEvent('paste', {{clipboardData: data, bubbles: true, cancelable: true}}));
      return 1;
    }})()""")
    return f"pasted {a[0]} ({len(html) // 1024} KB)"


PIPE_IDS = 1_000_000


def op_pipe(tab, a):
    """Lend this tab's socket to a child process, for tools that need hundreds of
    round trips with state in between.

    The child gets two file descriptors, named in CDP_PIPE_IN and CDP_PIPE_OUT, and
    speaks raw devtools JSON over them, one message per line. Its ids are shifted
    past this script's own, so its replies are told apart from the thaws; every event
    is forwarded. The child never opens port 9222 itself: this process stays the only
    thing talking to the browser. Whatever the child
    leaves emulated (a grown viewport, a disabled cache, CSP bypass) is undone here
    when it exits, however it exits.
    """
    if cdp_host.WINDOWS:
        sys.exit("pipe doesn't work on Windows, which can't hand open file descriptors to the command it runs")
    p2c_r, p2c_w = os.pipe()
    c2p_r, c2p_w = os.pipe()
    env = dict(os.environ, CDP_PIPE_IN=str(p2c_r), CDP_PIPE_OUT=str(c2p_w), CDP_TAB=tab.match or "")
    child = subprocess.Popen(a, pass_fds=(p2c_r, c2p_w), env=env)
    _CHILDREN.append(child)
    os.close(p2c_r)
    os.close(c2p_w)
    to_child = os.fdopen(p2c_w, "w", buffering=1)
    from_child = os.fdopen(c2p_r, "r")
    send_lock, thawed = threading.Lock(), [time.time()]
    tab.ws.settimeout(None)

    def relay():
        while True:
            try:
                msg = json.loads(tab.ws.recv())
            except Exception:
                return
            if "id" in msg:
                if msg["id"] < PIPE_IDS:
                    continue
                msg["id"] -= PIPE_IDS
            try:
                to_child.write(json.dumps(msg) + "\n")
            except Exception:
                return

    threading.Thread(target=relay, daemon=True).start()
    for line in from_child:
        msg = json.loads(line)
        msg["id"] += PIPE_IDS
        with send_lock:
            if time.time() - thawed[0] > 10:
                _thaw(tab.ws)
                thawed[0] = time.time()
            tab.ws.send(json.dumps(msg))
    code = child.wait()
    _CHILDREN.remove(child)
    try:
        to_child.close()
    except OSError:
        pass
    with send_lock:
        for method, params in (("Emulation.clearDeviceMetricsOverride", {}),
                               ("Network.setCacheDisabled", {"cacheDisabled": False}),
                               ("Page.setBypassCSP", {"enabled": False})):
            try:
                tab.ws.send(json.dumps({"id": 9001, "method": method, "params": params}))
            except Exception:
                pass
    if code:
        sys.exit(code)
    return None


def op_sleep(tab, a):
    if int(a[0]) >= 1000:
        print("note: `quiet` waits for the page to stop changing and `until <js>` for a condition, and both return as "
              "soon as it happens", file=sys.stderr)
    time.sleep(int(a[0]) / 1000)
    return f"slept {a[0]}ms"


OPS = {"nav": (op_nav, 1), "download": (op_download, 2), "downloadclick": (op_downloadclick, 2), "reload": (op_reload, 0), "eval": (op_eval, 1), "peek": (op_peek, 1), "cookies": (op_cookies, 1), "click": (op_click, 1),
       "dblclick": (op_dblclick, 1), "hover": (op_hover, 1), "hoverxy": (op_hoverxy, 2), "clickxy": (op_clickxy, 2), "dragxy": (op_dragxy, 4),
       "clicktext": (op_clicktext, 1), "jsclick": (op_jsclick, 1),
       "type": (op_type, 2), "fill": (op_fill, 2), "choose": (op_choose, 2), "secret": (op_secret, 2), "insert": (op_insert, 1), "press": (op_press, 1),
       "text": (op_text, 1), "html": (op_html, 1),
       "attr": (op_attr, 2), "value": (op_value, 1), "count": (op_count, 1),
       "exists": (op_exists, 1), "box": (op_box, 1), "wait": (op_wait, 1),
       "gone": (op_gone, 1), "scroll": (op_scroll, 1), "shot": (op_shot, 1),
       "shotel": (op_shotel, 2), "upload": (op_upload, 2), "uploadjs": (op_uploadjs, 2),
       "logs": (op_logs, 0), "capture": (op_capture, 2), "netwatch": (op_netwatch, 3), "pipe": (op_pipe, 1), "paste": (op_paste, 1),
       "settle": (op_settle, 0), "css": (op_css, 1), "sleep": (op_sleep, 1), "loaded": (op_loaded, 1),
       "look": (op_look, 0), "until": (op_until, 1), "quiet": (op_quiet, 0), "dialog": (op_dialog, 1)}
RAW = {"eval", "peek", "insert", "clicktext", "css", "look", "until"}
ONE_SELECTOR = {"click", "dblclick", "hover", "jsclick", "text", "html", "value", "count", "exists", "box", "scroll"}


def _split(rest):
    """shlex.split, except that on Windows a backslash is part of a path."""
    words = shlex.shlex(rest, posix=True)
    words.whitespace_split, words.commenters = True, ""
    if cdp_host.WINDOWS:
        words.escape = ""
    return list(words)


def _first(rest):
    """Split off the first argument. Spaces inside [], () or quotes don't end it, and those quotes stay: they belong to
    the selector or the js. Quotes round the whole argument are dropped, as a shell would."""
    rest = rest.strip()
    m = re.match(r"""(['"])((?:\\.|(?!\1).)*)\1(?=\s|$)""", rest, re.S)
    if m:
        return m[2].replace("\\" + m[1], m[1]), rest[m.end():].strip()
    depth, quote, skip = 0, "", False
    for i, c in enumerate(rest):
        if skip:
            skip = False
        elif c == "\\":
            skip = True
        elif quote:
            quote = "" if c == quote else quote
        elif c in "\"'`":
            quote = c
        elif c in "[(":
            depth += 1
        elif c in "])":
            depth -= 1
        elif c.isspace() and depth <= 0:
            return rest[:i], rest[i:].strip()
    return rest, ""


def _bare(rest):
    """The whole of rest as one argument, minus quotes that wrap all of it."""
    one, more = _first(rest)
    return rest.strip() if more else one


def _args(verb, rest):
    if verb in RAW:
        return [rest]
    if verb in ONE_SELECTOR:
        return [_bare(rest)]
    if verb in ("wait", "gone"):
        m = re.fullmatch(r"(.*\S)\s+(\d+)", rest, re.S)
        return [_bare(m[1]), m[2]] if m else [_bare(rest)]
    if verb == "attr":
        sel, _, attr = rest.strip().rpartition(" ")
        return [_bare(sel), attr] if sel else [attr]
    one, more = _first(rest)
    if verb in ("type", "fill", "choose", "secret", "downloadclick"):
        return [one, _bare(more)] if more else [one]
    if verb in ("shotel", "upload", "uploadjs"):
        return [one] + _split(more)
    return _split(rest)


TYPED = ("type", "fill", "insert", "secret")


def _mask(op):
    """An op as it may be logged or repeated in an error: what these are given can be a password. If it isn't clear which part of the op
    that is, none of it is shown."""
    verb, rest = (op.strip().split(None, 1) + ["", ""])[:2]
    if verb not in TYPED:
        # an op there isn't can be one of these misspelt, and what `dialog accept` is given answers a question
        shown = verb if verb not in OPS else "dialog accept" if verb == "dialog" and rest.split()[1:] else ""
        return f"{shown} <{len(rest)} characters>" if shown and rest else op
    sel, text = _first(rest)
    if verb == "secret" and SOURCE.match(_bare(text)):
        return op
    return f"{verb} {sel} <{len(text)} characters>" if text and verb in ("type", "fill") else f"{verb} <{len(rest)} characters>"


def _mask_argv(a):
    for i, x in enumerate(a):
        if x in TYPED or x == "dialog":  # an op given as separate words
            return a[:i] + [_mask(" ".join(a[i:]))]
    return [_mask(x) for x in a]


def parse(text):
    text = text.strip()
    verb, _, rest = text.partition(" ")
    if verb not in OPS:
        sys.exit(f"unknown op {verb!r}. Run `cdp` for the list.")
    try:
        args = _args(verb, rest)
    except ValueError as e:
        sys.exit(f"could not parse {_mask(text)!r}: {e}")
    if len(args) < OPS[verb][1] or (OPS[verb][1] and not args[0]):
        sys.exit(f"{verb} needs {OPS[verb][1]} argument(s)")
    return verb, args


# What a page asks before something that can't be got back, or costs money
LOSES = re.compile(r"\b(delet|remov|discard|eras|wip(e|ing)|clear|empty|destroy|deactivat|terminat|without saving|permanent|undone|undo|los(e|t|ing)\b|unsaved|overwrit|replac|cancel|close (your|this|the|my) account|pay|buy|purchas|subscri|charg|order|transfer|withdraw|donat)|[$€£¥] ?\d", re.I)

CLICK_OPS = {"click", "dblclick", "clickxy", "clicktext", "jsclick", "press"}

# A page's window.open with size features makes a new Chrome window that takes focus. Dropping
# the features turns it into a tab in the page's own window. Installed before each click
# because a navigation earlier in the run replaces the document. It stays until the page
# reloads: a click often opens its popup only after a fetch, after this run has ended.
POPUPS_AS_TABS = ("(()=>{if(window.__cdpOpen)return;const o=window.open;window.__cdpOpen=o;"
                  "window.open=function(u,n){const w=o.call(window,u,n);"
                  "try{if(w)w.focus=()=>{}}catch(e){}return w}})()")


# When a person last clicked or typed in this page, in ms. Chrome marks our own events as real too, but `once` stamps the
# page just before it sends one. shortcut: doesn't see inside frames, add a listener per frame if that ever matters.
HANDS = """(() => {
  if (window.__cdpHands === undefined) {
    window.__cdpHands = 0;
    for (const k of ['mousedown', 'keydown']) addEventListener(k, e => {
      if (e.isTrusted && !(Math.abs(e.timeStamp - window.__cdpMine) < 1000)) window.__cdpHands = Date.now();
    }, true);
  }
  return window.__cdpHands;
})()"""


def _hands(tab):
    return (_safely(tab.js, HANDS) or 0) / 1000


ACTS = {"nav", "loaded", "reload", "click", "dblclick", "clickxy", "clicktext", "jsclick", "dragxy", "hover", "hoverxy",
        "type", "fill", "choose", "secret", "insert", "press", "upload", "uploadjs", "paste"}
WAITS = {"wait", "gone", "until", "quiet", "settle", "sleep", "scroll", "css", "dialog"}


@contextlib.contextmanager
def _turn(target):
    """One acting run per tab at a time, so two sessions can't type into each other. Runs that only read or watch don't
    take a turn."""
    os.makedirs(LOCKS, exist_ok=True)
    with cdp_host.lock(os.path.join(LOCKS, target), "note: another run is using this tab, waiting for it to finish"):
        yield


def _changes(tab, was):
    """What the run did to the page, short enough to read every time."""
    settled = _quiet(tab, 0.25, 5, noise=1.5)
    now = _page(tab)
    out = [] if settled else ["(the page was still changing when this was read)"]
    if now["doc"] != was["doc"] or now["url"] != was["url"]:
        out.append(f"now on: {now['title']} | {now['url']}")
    if now["doc"] != was["doc"]:
        return "\n".join(out + _listing(tab, now["items"], 40))
    if now["title"] != was["title"] and not out:
        out.append(f"title: {now['title']}")
    before = {i["n"]: i["t"] for i in was["items"] if "n" in i}
    marks = {i["t"] for i in was["items"] if "n" not in i}
    new = [i for i in now["items"] if (i["n"] not in before if "n" in i else i["t"] not in marks)]
    differ = [i for i in now["items"] if "n" in i and before.get(i["n"], i["t"]) != i["t"]]
    here = {i["n"] for i in now["items"] if "n" in i}
    gone = [f"#{n} {t}" for n, t in before.items() if n not in here]
    listed = " ".join(i["t"] for i in new + differ)
    old = set(was["text"])
    text = [l for l in dict.fromkeys(now["text"]) if l not in old and l not in listed]
    for sign, lines, cap in (("+ ", _tell(tab, new[:25]), len(new)), ("~ ", _tell(tab, differ[:15]), len(differ)),
                             ("- ", gone[:5], len(gone)), ("text: ", text[:12], len(text))):
        out += [sign + l for l in lines]
        if cap > len(lines):
            out.append(f"{sign}{cap - len(lines)} more")
    return "\n".join(out) or "no text or control on the page changed"


def run(ops, match, size=None, say=None):
    say = say or (lambda line: print(line, flush=True))
    parsed = [parse(o) for o in ops]
    acts = [i for i, (verb, _) in enumerate(parsed) if verb in ACTS]
    # A run that ends by reading something has asked its own question, so it gets no report.
    report = bool(acts) and all(verb in ACTS | WAITS for verb, _ in parsed[acts[-1]:])
    tab, start = Tab(match), time.time()
    _log(f"tab {tab.url}")
    try:
        with contextlib.ExitStack() as turn:
            if acts:
                turn.enter_context(_turn(tab.url.rsplit("/", 1)[-1]))
            if size:
                tab.retry("Emulation.setDeviceMetricsOverride",
                          {"width": size[0], "height": size[1], "deviceScaleFactor": 0, "mobile": False})
            if acts:
                tab.retry("Network.enable", {})
            was = None
            for i, (verb, args) in enumerate(parsed):
                _log(f"op {_mask(ops[i])}")
                if report and i == acts[0]:
                    was = {"doc": None, "url": None} if verb in ("nav", "loaded", "reload") else _safely(_page, tab)
                if acts and i <= acts[-1] and _hands(tab) > start and verb in ACTS:
                    sys.exit(f"someone clicked or typed in this tab during the run, so it stopped before step {i + 1} of {len(ops)}, "
                             f"{_mask(ops[i])}. The tab is theirs until they are done: look at it again before carrying on")
                if verb in CLICK_OPS:
                    tab.js(POPUPS_AS_TABS)
                try:
                    out = OPS[verb][0](tab, args)
                    if out is not None:
                        say(out)
                    _surprise(tab, say)
                    if acts and i == acts[-1] and not report:
                        turn.close()  # only reading or watching from here on, which others needn't wait for
                except BaseException as e:
                    _stay()
                    _log(f"op {verb} raised {type(e).__name__}: {e}")
                    if isinstance(e, SystemExit) and isinstance(e.code, str) and len(ops) > 1:
                        *hints, cause = e.code.split("\n")
                        raise SystemExit("\n".join(hints + [f"stopped at step {i + 1} of {len(ops)}, {_mask(ops[i])}: {cause}"]))
                    raise
            if was:
                said = _safely(_changes, tab, was)
                if said:
                    say(said)
    finally:
        if any(verb == "css" for verb, _ in parsed):
            tab.js("document.querySelectorAll('style[data-cdp-run]').forEach(s=>s.remove())")
        if size:
            tab.retry("Emulation.clearDeviceMetricsOverride", {})
        tab.close()


def _safely(look, *a):
    """The report is a courtesy: a page it can't read must not fail a run whose ops all worked."""
    try:
        return look(*a)
    except (Exception, SystemExit) as e:
        _log(f"no report: {e}")


def _surprise(tab, say):
    """Tell the caller about dialogs, and stop at a question nobody answered in advance."""
    asked, tab.asked = tab.asked, []
    for kind, message, yes, told in asked:
        say(f'the page showed {"an alert" if kind == "alert" else "a " + kind}: "{message}" ({"accepted" if yes else "cancelled"})')
    if any(not yes and not told for _, _, yes, told in asked):
        sys.exit("the page asked a question and it was cancelled. To agree, put `dialog accept` just before that step")


def several(jobs, size=None):
    """Run each (name, match, url, ops) at once, up to four tabs at a time over one process. A job with a url gets a tab of its
    own, closed at the end."""
    failed = []

    def one(job):
        name, match, url, ops = job
        lines, tid = [], None
        try:
            if url:
                tid = _create("about:blank")
                if not tid:
                    sys.exit("could not open a tab")
                _touch(tid, new=True)
                match, ops = "id:" + tid, ["loaded " + shlex.quote(url)] + ops
            run(ops, match, size, lines.append)
        except (Exception, SystemExit) as e:
            failed.append(name)
            lines.append(f"FAILED {e}")
        finally:
            if tid:
                _safely(_close_target, tid)
        print("\n".join([f"== {name}"] + [str(l) for l in lines]), flush=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, jobs))
    if failed:
        sys.exit(f"{len(failed)} of {len(jobs)} tabs failed: {', '.join(failed)}")


def _groups(a):
    """-t one 'op' -t two 'op' 'op' -> a job for each tab"""
    jobs, words = [], iter(a)
    for x in words:
        if x in ("-t", "--tab"):
            match = next(words, "")
            jobs.append((match, match, None, []))
        elif jobs:
            jobs[-1][3].append(x)
        else:
            sys.exit("with several -t, each tab's ops come after its -t")
    return jobs


def start(force=False):
    if not force:
        try:
            cdp_host.fetch(PORT, "/json/version")
        except TimeoutError:
            pass  # busy, but there: starting it again would open a window in it
        except (OSError, http.client.HTTPException):
            return cdp_host.start_browser(PORT)
        return print(f"port {PORT} already live")
    cdp_host.start_browser(PORT, force=True)


def tabs_json():
    return _tabs()


def _stranded(mine, states):
    """Whether window `mine` can't be seen: it is a normal one, there are others, and every one of those is fullscreen. With a normal
    window elsewhere it is merely buried, and raising it is the user's call. On its own it is just a window."""
    others = [state for w, state in states.items() if w != mine]
    return states.get(mine) == "normal" and "fullscreen" in others and "normal" not in others


def _unstrand(target=None):
    """Promote the window holding TARGET if macOS has stranded it in the desktop Space.

    A normal Chrome window cannot draw over a fullscreen Space, so when every other
    window is fullscreen a normal one is invisible rather than merely buried. Chrome
    picks the parent window for a new tab itself, so a tab can land in that window and
    never be seen. Returns the window ids it promoted.

    ONLY AN EXPLICITLY NAMED TARGET WINDOW IS EVER TOUCHED. Promoting every normal window
    used to drag windows you were working in -- a window you were typing into --
    into fullscreen seconds after any unrelated cdp command ran, with no input and no
    way to tell what had done it. An implicit pick has the same effect: with no -t the
    target is Chrome's most recently used tab, which is the window you were just typing
    in. A window you did not name is not stranded, it is just a window.
    """
    if target is None or not cdp_host.MAC:
        return []
    try:
        v = _json("/json/version")
        ws = create_connection(v["webSocketDebuggerUrl"])
    except Exception:
        return []
    try:
        seen, mine, n = {}, None, 0
        for t in _tabs():
            n += 1
            ws.send(json.dumps({"id": n, "method": "Browser.getWindowForTarget",
                                "params": {"targetId": t["id"]}}))
            r = json.loads(ws.recv()).get("result", {})
            if r.get("windowId") is None:
                continue
            seen[r["windowId"]] = r.get("bounds", {}).get("windowState")
            if t.get("id") == target or t.get("webSocketDebuggerUrl") == target:
                mine = r["windowId"]
        if not _stranded(mine, seen):
            return []
        n += 1
        ws.send(json.dumps({"id": n, "method": "Browser.setWindowBounds",
                            "params": {"windowId": mine,
                                       "bounds": {"windowState": "fullscreen"}}}))
        ws.recv()
        return [mine]
    except Exception:
        return []
    finally:
        _close(ws)


def windows():
    ws = _browser_ws()
    rows, n = {}, 0
    for t in _tabs():
        n += 1
        ws.send(json.dumps({"id": n, "method": "Browser.getWindowForTarget",
                            "params": {"targetId": t["id"]}}))
        r = json.loads(ws.recv()).get("result", {})
        w = r.get("windowId")
        if w is None:
            continue
        rows.setdefault(w, [r.get("bounds", {}), []])[1].append(t.get("title", "")[:40])
    _close(ws)
    for w, (b, titles) in rows.items():
        print(f"{w} {b.get('windowState')} {b.get('left')},{b.get('top')} "
              f"{b.get('width')}x{b.get('height')}")
        for t in titles:
            print("   ", t)


def _do_to_tab(what, target):
    try:
        cdp_host.fetch(PORT, f"/json/{what}/{target}")
    except OSError:
        _need_browser()
        sys.exit(f"no tab has id {target}. Run `cdp tabs`.")


def _close_target(target):
    _do_to_tab("close", target)


def close(target, match=None):
    if not target and not match:
        sys.exit("close needs a tab id, or -t <url-substring>")
    tid = target or _pick(match, quiet=True).rsplit("/", 1)[-1]
    _close_target(tid)
    print("closed", tid)


def front(target):
    """Bring one tab to the front of its window. Only when you ask to see it: it takes focus."""
    _do_to_tab("activate", target)
    print("brought to the front", target)


def _create(url, **params):
    v = _json("/json/version")
    ws = create_connection(v["webSocketDebuggerUrl"])
    try:
        ws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                            "params": dict({"url": url, "background": True}, **params)}))
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == 1:
                break
    except Exception:
        return ""
    finally:
        _close(ws)
    return r.get("result", {}).get("targetId", "")


def newtab(url):
    """Open URL as a background tab in the window Chrome last used. Never a new window."""
    tid = _create(url)
    if not tid:
        sys.exit(f"could not open a tab for {url}")
    _touch(tid, new=True)
    if url != "about:blank":  # wait for the address to open, or the next run could act on the blank page before it. The
        with Tab("id:" + tid) as tab:  # page is asked, since Chrome's own list shows the address before it has opened
            deadline = time.time() + 10
            while tab.js("location.href") in (None, "about:blank") and time.time() < deadline:
                time.sleep(0.05)
    print("opened in a new background tab", url, tid, flush=True)
    print(f"drive it with -t id:{tid}", file=sys.stderr)  # stderr, since scripts pull the id out of stdout
    for w in _unstrand(tid):
        print(f"promoted stranded window {w} to fullscreen")


def _call(ws, n, method, params=None):
    ws.send(json.dumps({"id": n, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == n:
            return msg.get("result", {})


def _browser_ws():
    v = _json("/json/version")
    return create_connection(v["webSocketDebuggerUrl"], timeout=10)


SEPARATE_PREFIX = "cdp-separate-context"
SEPARATE_OWN = {d.lstrip(".") for d in cdp_host.CONFIG.get("own_cookies", ["localhost"])}
_SEPARATE = {}


def _separate_title(name):
    return f"Separate login ({name}) · " if name else "Separate login · "


def _separate_mark(name):
    title = json.dumps(_separate_title(name))
    return """(() => {
  const keep = () => { if (!document.title.startsWith(%s)) document.title = %s + document.title; };
  keep();
  if (!window.__separateLogin) {
    window.__separateLogin = new MutationObserver(keep);
    window.__separateLogin.observe(document.documentElement, {childList: true, subtree: true, characterData: true});
  }
})()""" % (title, title)


def _separate_file(name):
    return os.path.join(cdp_host.STATE, f"{SEPARATE_PREFIX}-{name}" if name else SEPARATE_PREFIX)


def _separate_contexts():
    stored = {}
    for entry in os.listdir(cdp_host.STATE) if os.path.isdir(cdp_host.STATE) else []:
        if entry == SEPARATE_PREFIX or entry.startswith(SEPARATE_PREFIX + "-"):
            name = entry[len(SEPARATE_PREFIX) + 1:]
            try:
                stored[open(os.path.join(cdp_host.STATE, entry)).read().strip()] = name
            except OSError:
                pass
    if not stored:
        return {}
    ws = _browser_ws()
    try:
        alive = set(_call(ws, 1, "Target.getBrowserContexts").get("browserContextIds", []))
    finally:
        _close(ws)
    return {ctx: name for ctx, name in stored.items() if ctx in alive}


def _separate_context(name=""):
    return next((ctx for ctx, n in _separate_contexts().items() if n == name), None)


def _separate(tid):
    if tid not in _SEPARATE:
        contexts = _separate_contexts()
        ctx = next((t.get("browserContextId") for t in _targets() if t["targetId"] == tid), None) if contexts else None
        _SEPARATE[tid] = _separate_mark(contexts[ctx]) if ctx in contexts else ""
    return _SEPARATE[tid]


def _shared_cookies(ws):
    keep = ("name", "value", "domain", "path", "secure", "httpOnly", "sameSite", "priority",
            "sourceScheme", "sourcePort", "partitionKey")
    out = []
    for c in _call(ws, 1, "Storage.getCookies").get("cookies", []):
        if any(("." + c["domain"].lstrip(".")).endswith("." + d) for d in SEPARATE_OWN):
            continue
        p = {k: c[k] for k in keep if k in c}
        if not c.get("session"):
            p["expires"] = c["expires"]
        out.append(p)
    return out


def share_logins(ctxs=None):
    ws = _browser_ws()
    try:
        cookies = _shared_cookies(ws)
        for n, ctx in enumerate(ctxs or _separate_contexts(), 2):
            _call(ws, n, "Storage.setCookies", {"cookies": cookies, "browserContextId": ctx})
    finally:
        _close(ws)
    return len(cookies)


def isolated(url, name=""):
    ctx = _separate_context(name)
    ws = _browser_ws()
    try:
        if not ctx:
            ctx = _call(ws, 1, "Target.createBrowserContext", {"disposeOnDetach": False})["browserContextId"]
            os.makedirs(cdp_host.STATE, exist_ok=True)
            with open(_separate_file(name), "w") as f:
                f.write(ctx)
        share_logins([ctx])
        tid = _call(ws, 2, "Target.createTarget", {"url": url, "background": True, "browserContextId": ctx}).get("targetId", "")
    finally:
        _close(ws)
    if not tid:
        sys.exit(f"could not open {url} under the separate login")
    _touch(tid, new=True)
    with Tab("id:" + tid) as tab:
        for _ in range(100):
            if tab.js("document.readyState") == "complete":
                break
            time.sleep(0.2)
        tab.js(_separate_mark(name))
    label = f"the separate login ({name})" if name else "the separate login"
    print(f"opened under {label}", url, tid)
    for w in _unstrand(tid):
        print(f"promoted stranded window {w} to fullscreen")


def loadext(path):
    ws = _browser_ws()
    try:
        ws.send(json.dumps({"id": 1, "method": "Extensions.loadUnpacked",
                            "params": {"path": os.path.abspath(os.path.expanduser(path)), "enableInIncognito": True}}))
        while True:
            r = json.loads(ws.recv())
            if r.get("id") == 1:
                break
    finally:
        _close(ws)
    if "error" in r:
        sys.exit(r["error"].get("message"))
    print(r["result"]["id"])


def _remove(path):
    with contextlib.suppress(OSError):  # another run got there first, or has it open
        os.remove(path)


def _reap_if_due():
    """Have idle tabs closed if that was last done over 5 minutes ago. By a process of its own, so this run doesn't wait for it."""
    with contextlib.suppress(OSError):
        if time.time() - os.path.getmtime(REAPED) < 300:
            return
    with contextlib.suppress(OSError):
        os.makedirs(cdp_host.STATE, exist_ok=True)
        open(REAPED, "a").close()
        os.utime(REAPED)
        subprocess.Popen([sys.executable, SELF, "reap"], **cdp_host.APART)


def reap(minutes=IDLE_MIN):
    """Close tabs newtab opened that no run has used for `minutes`. A tab on top of its
    window counts as in use, so one you are looking at is never closed under you."""
    try:
        live = {t["id"]: t for t in _tabs()}
        owned = os.listdir(OWNED)
    except Exception:
        return
    for tid in os.listdir(LOCKS) if os.path.isdir(LOCKS) else []:
        if tid not in live:
            _remove(os.path.join(LOCKS, tid))
    for tid in owned:
        p = os.path.join(OWNED, tid)
        t = live.get(tid)
        if t is None:
            _remove(p)
        elif _active(t) >= 2:
            _touch(tid)
        elif time.time() - os.path.getmtime(p) > minutes * 60:
            _close_target(tid)
            _remove(p)
            _log(f"reaped {tid} {t.get('url', '')[:200]}")
            print("closed", t.get("url", "")[:90])


def tabs():
    for t in _tabs():
        print(t.get("id", ""), "|", t.get("title", "")[:60], "|", t.get("url", "")[:90])


def targets():
    for t in _targets():
        print(t.get("browserContextId", "-"), t.get("type"), t.get("targetId"),
              "|", t.get("title", "")[:50], "|", t.get("url", "")[:90])


def follow():
    v = _json("/json/version")
    ws = create_connection(v["webSocketDebuggerUrl"])
    _OPEN.append(ws)
    ws.send(json.dumps({"id": 1, "method": "Target.setDiscoverTargets",
                        "params": {"discover": True}}))
    known = {}
    while True:
        msg = json.loads(ws.recv())
        method = msg.get("method", "")
        info = msg.get("params", {}).get("targetInfo", {})
        tid = info.get("targetId") or msg.get("params", {}).get("targetId")
        if method == "Target.targetInfoChanged":
            if info.get("type") != "page" or known.get(tid) == info.get("url"):
                continue
        elif method == "Target.targetCreated":
            if info.get("type") != "page":
                continue
        elif method in ("Target.targetDestroyed", "Target.targetCrashed"):
            if tid not in known:
                continue
        else:
            continue
        if info:
            known[tid] = info.get("url")
        print(time.strftime("%H:%M:%S"), method.split(".")[1], tid,
              info.get("browserContextId", ""), known.get(tid, "")[:100], flush=True)
        if method == "Target.targetDestroyed":
            known.pop(tid, None)


def hold(match=None, seconds=1800):
    tab = Tab(match)
    print(f"holding {match or 'active tab'} awake for {seconds}s", flush=True)
    deadline = time.time() + seconds
    while time.time() < deadline:
        _touch(tab.url)  # or it would be closed as idle
        if not _thaw(tab.ws):
            try:
                tab.close()
                tab.connect()
                print("reconnected", file=sys.stderr)
            except SystemExit:
                raise
            except Exception as e:
                print(f"cannot reconnect: {e}", file=sys.stderr)
                return
        time.sleep(20)
    tab.close()


def _spent(budget):
    """The run's time is up. This runs in a thread of its own while the main one may be stuck, so it ends the whole process."""
    threading.Timer(5, os._exit, (124,)).start()  # ends it even if something below hangs, and Python waits for this thread, not for ours
    _ENDING.set()
    _log(f"budget {budget}s spent")
    _shut()
    sys.stderr.write(f"budget of {budget}s spent, socket closed\n")
    sys.stderr.flush()
    os._exit(124)


CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")  # characters that a terminal acts on


def main():
    """The `cdp` command, whether it was started as this file or as the installed cdp:main."""
    global FIRST
    sys.modules["cdp"] = sys.modules[__name__]  # one copy of this file, so a signal also closes what cdp_login opened
    for name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):  # Windows has no SIGHUP, and nothing else has SIGBREAK
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _signalled)
    for out in (sys.stdout, sys.stderr):  # a page can hold characters that the console has no code for, or that would work the console
        out.reconfigure(errors="replace", encoding="utf-8" if cdp_host.WINDOWS else None)
        out.write = lambda text, write=out.write: write(CONTROL.sub("", text))
    if cdp_host.WINDOWS:
        cdp_host.hear_signals(_signalled)
    a = sys.argv[1:]
    _log("argv " + shlex.join(_mask_argv(a)) + f" cwd={os.getcwd()} ppid={os.getppid()}")
    atexit.register(lambda: _log("exit"))
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__ if a[1:] == ["all"] else SUMMARY)
        sys.exit(0 if a else 1)
    match, many = None, sum(x in ("-t", "--tab") for x in a) > 1
    for flag in ("-t", "--tab"):
        if flag in a and not many:
            i = a.index(flag)
            if i + 1 >= len(a):
                sys.exit(f"{flag} needs a url substring")
            match = a[i + 1]
            del a[i:i + 2]
    if not a:
        sys.exit(SUMMARY)
    budget = 180
    if "--budget" in a:
        i = a.index("--budget")
        if i + 1 >= len(a):
            sys.exit("--budget needs a number of seconds")
        budget = int(a[i + 1])
        del a[i:i + 2]
    size = None
    if "--size" in a:
        i = a.index("--size")
        try:
            w, h = a[i + 1].lower().split("x")
            size = (int(w), int(h))
        except (IndexError, ValueError):
            sys.exit("--size needs <width>x<height>, for example 1280x800")
        del a[i:i + 2]
    force = "--force" in a
    if force:
        a.remove("--force")
    if "--first" in a:
        FIRST = True
        a.remove("--first")
    if not a:
        sys.exit(SUMMARY)
    a = ["full" if x == "--full" else x for x in a]
    if len(a) > 1 and not many and a[0] in OPS and a[1].split(" ")[0] not in OPS:
        a = [" ".join(a)]

    if a[0] != "start":  # everything else needs the browser, so this is said here once
        _need_browser()
        if a[0] != "reap":
            atexit.register(_reap_if_due)
    stop = lambda: _spent(budget)
    if many or a[0] == "each":
        if many:
            jobs = _groups(a)
        else:
            urls = [x for x in a[1:] if x.split(" ")[0] not in OPS]
            ops = [x for x in a[1:] if x.split(" ")[0] in OPS]
            jobs = [(u, None, u if "://" in u else "https://" + u, ops) for u in urls]
        if not jobs or not all(ops for _, _, _, ops in jobs):
            sys.exit("give every tab something to do: each <url> <url> 'text h1', or -t one 'text h1' -t two 'click #go'")
        for op in {op for job in jobs for op in job[3]}:
            parse(op)
        cdp_host.limit(budget, stop)
        several(jobs, size)
    elif a[0] == "login":
        import cdp_login
        cdp_host.limit(budget, stop)
        cdp_login.main(a[1:], match)
    elif a[0] == "tabs":
        tabs()
    elif a[0] == "close":
        close(a[1] if len(a) > 1 else None, match)
    elif a[0] == "loadext":
        loadext(a[1])
    elif a[0] == "isolated":
        if a[1] == "--as":
            isolated(a[3], a[2])
        else:
            isolated(a[1])
    elif a[0] == "share-logins":
        print(f"copied {share_logins()} cookies into every separate login")
    elif a[0] == "front":
        front(a[1])
    elif a[0] == "targets":
        targets()
    elif a[0] == "follow":
        follow()
    elif a[0] == "windows":
        windows()
    elif a[0] == "newtab":
        newtab(a[1])
    elif a[0] == "reap":
        reap(int(a[1]) if len(a) > 1 else IDLE_MIN)
    elif a[0] == "start":
        start(force)
    elif a[0] == "hold":
        hold(match, int(a[1]) if len(a) > 1 else 1800)
    else:
        for w in _unstrand(_pick(match, quiet=True) if match else None):
            _log(f"promoted stranded window {w}")
            print(f"promoted stranded window {w} to fullscreen", file=sys.stderr)
        cdp_host.limit(budget, stop)
        run(a, match, size)


if __name__ == "__main__":
    main()
