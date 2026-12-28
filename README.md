# cdp-cli

`cdp` is a command that drives a real Chrome browser, one you are signed in to, from a terminal or a script.
It clicks, types, reads pages and takes screenshots in background tabs, so you can keep using your computer while it works.
It talks to the browser over the Chrome DevTools Protocol, which is where the name comes from.

## Example

```console
$ cdp newtab http://localhost:8765/
opened in a new background tab http://localhost:8765/ 0123456789ABCDEF0123456789ABCDEF
drive it with -t id:0123456789ABCDEF0123456789ABCDEF

$ cdp -t localhost:8765 look
Tea shop | http://localhost:8765/
heading "Green tea"
#1 textbox "Quantity" = "1"
#2 button "Add to basket"
#3 link "Basket (0)"

$ cdp -t localhost:8765 'fill #1 2' 'click #2'
filled #1
clicked #2
~ #1 textbox "Quantity" = "2"
~ #3 link "Basket (2)"
text: Added to your basket
```

`-t` picks the tab by any part of its address. Without it, you get the tab you last looked at. `look` numbers the controls on the page. The last three lines are what the two steps changed.

## Install

You need Python 3.10 or newer, and Chrome or another browser built on Chromium.

```sh
pipx install git+https://github.com/Matthew-odea/cdp-cli
cdp start
```

Without pipx, use `python3 -m pip install git+https://github.com/Matthew-odea/cdp-cli`, in a virtual environment if your system asks for one.

`cdp start` opens a browser window with its own profile, separate from your everyday one, because Chrome doesn't allow this kind of control
over your main profile. Sign in to the sites you need there once, by hand or with `cdp login`. It stays signed in until the site signs you out.

## What to know before you run it

- It drives a browser you are signed in to. A click it makes is a click you made: it can send, buy and delete things as you.
- Any program on this computer that can reach the debug port (9222) controls that browser and everything it is signed in to. Keep the port on
  localhost. Never forward it or open it to a network. Other people's accounts on the same computer can reach it too, so don't use `cdp` on a
  computer you share.
- `login` reads passwords from your system's password store: the one for the site you name, or the one for Google if it signs in that way.
  When the site sends a code or a link, it looks through new emails for one from that site or that names its address, and on a Mac through new
  texts too. Many texts don't say which site they are for, so a code another service texts you in those minutes could be typed instead.
- During `login`, what is on the page is sent to Anthropic, through your Claude Code account, for a model to read: the page's text, its address,
  and the names and contents of its controls. So are the account name and, if no password is found, the names of stored items that come close.
  The passwords and codes it types are not.
- When a page opens one of the browser's own OK/Cancel boxes, the answer is OK, unless the question is about deleting, losing or paying for
  something. Then the answer is Cancel and the run stops, and `dialog accept` before that step agrees to it. It only looks for English words
  such as "delete", "discard", "unsaved", "cancel" and "pay", so a question put another way, or in another language, gets an OK. So does
  "Send to 400 people?".
- Every command is written to a log on this computer, `~/.local/state/cdp/cdp.log` (`%LOCALAPPDATA%\cdp\cdp.log` on Windows). The text you give
  `type`, `fill` and `insert` is left out, and only its length is kept. Passwords typed by `secret` and `login` are never written. The rest is
  written as you typed it, including web addresses and the code you give `eval`. Errors in it can quote the page.
- Use it on your own accounts, and within the rules of the sites you visit. It doesn't get past robot checks. It hands them to you.

## What is different about it

- **Background tabs.** Tabs open and work behind whatever you are doing. Browsers put background tabs to sleep, and `cdp` wakes the one it needs.
- **It doesn't take focus.** No window jumps to the front. The exceptions are the ones you ask for: `cdp front <id>`, which
  shows you a tab, and `secret <sel> ask:<label>`, which asks you for a password. On a Mac where every other browser window is full screen,
  the window with the tab you name is made full screen too, because you couldn't get to it otherwise.
- **Several tabs at once.** Up to four, each with its own steps. Reading four public pages at once took 5.2 s, against 16.5 s one after another
  with an older version (the middle of three runs on a busy Mac). On a single page it makes no difference.
- **It says what changed.** A run that ends with an action waits for the page to settle, then lists what appeared, changed and went away.
- **It stops when you touch its tab.** If you click or type in the tab during a run, the run ends before its next action. It doesn't notice
  clicks inside a frame embedded in the page.
- **It signs in.** `cdp login <site>` does the whole sign-in, codes included.

## Commands

A run is any number of steps, each in quotes, done in order in one tab. It stops at the first step that fails and says why.
`<sel>` is a CSS selector or a number from `look`. In Windows' `cmd.exe`, use double quotes round each step.

| To | Use |
| --- | --- |
| See the page | `look [text]`, `text <sel>`, `value <sel>`, `count <sel>`, `eval <js>` |
| Go somewhere | `nav <url>`, `loaded <url>`, `reload` |
| Click | `click <sel>`, `clicktext <text>`, `hover <sel>` |
| Type | `fill <sel> <text>`, `type <sel> <text>`, `choose <sel> <option>`, `press <keys>` |
| Type a stored password | `secret <sel> keychain:<site>`, or `op://<vault>/<item>/<field>` for 1Password. Only `keychain:` checks that the page is on that site |
| Wait | `wait <sel>`, `gone <sel>`, `until <js>`, `quiet` |
| Take a picture | `shot <file> [full]`, `shotel <sel> <file>` |
| Move files | `upload <sel> <file>`, `downloadclick <folder> <sel>` |
| Answer the next question a page asks | `dialog accept`, `dialog dismiss` |

These are commands of their own:

| Command | What it does |
| --- | --- |
| `cdp start` | open the browser, or say that it is already open |
| `cdp tabs` | list the tabs |
| `cdp newtab <url>` | open a background tab. A later `cdp` command closes it once it has gone 30 minutes without use, unless it is the one showing in its window |
| `cdp close <id>` | close a tab |
| `cdp each <url> <url> 'text h1'` | do the same steps on several pages at once |
| `cdp -t one 'text h1' -t two 'click #go'` | do different steps in several tabs at once |
| `cdp login <site> [account]` | sign in |
| `cdp isolated <url>` | open a page in a second window with its own cookies. It starts with a copy of your logins, except on the sites in `own_cookies`: list a site there to use another account on it |

`cdp help` is a one-page summary. `cdp help all` has every command and option, with notes on Google Docs, Sheets, Slides and Figma.

## Signing in with `login`

```sh
cdp login github.com
cdp login github.com you@example.com     # when more than one account is stored
```

`login` works through a site's sign-in pages in a background tab. A small model reads each page and picks the next step. It runs through the
`claude` command, so you need Claude Code (https://claude.com/claude-code) installed and signed in. Nothing else in `cdp` needs it.

It uses the password stored for the site. If there is none, it tries "Sign in with Google", and then a code or link sent by email.
For those by email it needs your address: `cdp login example.com you@example.com`.

| | Passwords | Codes and links the site sends |
| --- | --- | --- |
| macOS | login keychain | the Mail and Messages apps, or IMAP |
| Linux | Secret Service keyring (GNOME Keyring, KWallet), through `secret-tool` | Thunderbird, or IMAP |
| Windows | Credential Manager | Thunderbird, or IMAP |

On a Mac, the app you run `cdp` from needs Full Disk Access in System Settings to read Mail and Messages. Everything you run from that app can
then read them too. While `login` waits for an email, it opens Mail in the background and has it look for new messages. To do without all this,
use IMAP: see Settings below.

Passwords saved in a browser or in a password manager's own app are not in these stores. To add one, run the line for your system. Each asks for
the password, so it stays out of your shell history.

```sh
security add-generic-password -s github.com -a you@example.com -w                       # macOS
secret-tool store --label=github.com service github.com username you@example.com        # Linux
cmdkey /generic:github.com /user:you@example.com /pass                                  # Windows
```

File it under the site's address. `github.com` covers `gist.github.com` too, and nothing else. Where strangers can have an address under
the site's, as on `wordpress.com`, it covers the site alone, but only for the well-known sites of that kind (`SHARED` in `cdp_inbox.py`). On macOS and Windows a bare name such as `GitHub`
also works, but it fits any address with that name in front of its ending, `github.xyz` included. For a second account on Windows, put it in
front: `/generic:me@example.com@github.com`.

For the codes from an authenticator app, store the setup key the site gave you in the same way, under the name `github.com 2FA`.

It types a password only on the site it is stored for, and tries it once, or once more if a robot check came in between. It stops and says why when:

- the site refuses the password, or takes only a passkey
- the site asks for permission to read or change data in another account. The model is told to stop there, and nothing else checks that it does
- no code arrives in 3 minutes, twice over
- it isn't done after 15 pages, or 3 minutes besides the waiting
- nobody passes a robot check within 10 minutes. It shows a banner and marks the tab's name when there is one to pass

## From a script or a coding agent

Install it in the script's own environment with pip, then:

```python
import cdp

with cdp.Tab("localhost:8765") as tab:      # picks the tab as -t does
    cdp.op_fill(tab, ["#qty", "2"])         # every step is op_<name>(tab, [arguments])
    cdp.op_click(tab, ["#add"])
    print(tab.js("document.title"))         # run JavaScript and get the value back
```

A step that fails raises `SystemExit` with the reason. The package `chrome-devtools-protocol` also installs a module called `cdp`, so the two
can't share an environment.

A coding agent can use the command as it is. Two habits save it the most time:

- Put every step it is sure of in one command, `cdp -t shop 'fill #qty 2' 'click #add' 'click #checkout'`, instead of one command per step.
- Read the report at the end of the run instead of taking a screenshot or looking again.

A line such as this in the agent's instructions is enough: "For anything in a browser, use `cdp`. Run `cdp help` first."

## Settings

All of these are optional. They go in `~/.config/cdp/config.json`, or `%APPDATA%\cdp\config.json` on Windows.

| Key | What it is | If not set |
| --- | --- | --- |
| `browser` | path of the browser to start | the newest Chrome for Testing, else Chrome, Chromium, Edge or Brave |
| `profile` | folder for that browser's profile | `~/.chrome-debug-profile` |
| `state` | folder for `cdp`'s own notes | `~/.local/state/cdp`, or `%LOCALAPPDATA%\cdp` on Windows |
| `log` | the log file | `cdp.log` in the `state` folder |
| `own_cookies` | sites that each separate login (`cdp isolated`) keeps its own cookies for | `["localhost"]` |
| `imap` | mailboxes `login` may read codes and links from | none |
| `model` | the model `login` uses | `claude-haiku-5-5` |

```json
{
  "browser": "/usr/bin/chromium",
  "own_cookies": ["localhost", "example.com"],
  "imap": [{"host": "imap.example.com", "user": "you@example.com"}]
}
```

To use another port than 9222, set `CHROME_DEBUG_PORT` in the environment.

The mailbox password is not kept in this file. Store it like any other password, with the mail server as the site: `imap.example.com`.
Many mail services want an app password there.

## What works where

| | macOS | Linux | Windows |
| --- | --- | --- | --- |
| Tabs, clicks, typing, reading, pictures, files | yes | yes | yes |
| `cdp start` leaves your window in front | yes | not always: the desktop decides | yes, it starts minimised |
| Stored passwords | yes | needs `secret-tool` | yes |
| Codes and links from email | yes | yes | yes |
| Codes from texts | yes, if your phone forwards them to the Mac | no | no |
| `secret <sel> ask:<label>`, a box that asks you for a password | yes | needs `zenity` or `kdialog` | yes |
| Banner when a robot check needs you | yes | needs `notify-send` | yes |
| `pipe`, which lends the tab to another program | yes | yes | no |

macOS is where it has had real use. On Linux and Windows the tests drive a real browser, but the password stores, mail, boxes and banners there
have only been tested with stand-ins.

## Running the tests

```sh
git clone https://github.com/Matthew-odea/cdp-cli
cd cdp-cli
python3 -m pip install .
python3 cdp_test.py
python3 login_test.py
python3 cdp_test.py --live
```

The first two test runs need no browser and no network. `--live` starts a hidden browser of its own, with its own profile, so the one you use
is not touched. It takes the browser in `$CDP_TEST_BROWSER`, else Playwright's headless shell if you have it, else your installed Chrome.

## Credits

Parts are adapted from Parachute (https://github.com/andrewmlu/parachute, MIT). See `NOTICE`.
