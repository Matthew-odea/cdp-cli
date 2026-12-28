"""Passwords, from the store the system already has: the login keychain on macOS, the Secret Service on Linux, Credential Manager on
Windows. An item is a service, which is the site's name, and an account, which is who signs in. Python's `keyring` files them the same
way. Nothing here prints or logs a value."""
import ctypes, functools, re, subprocess, sys
import cdp_host


def store():
    """What the store is called, for messages."""
    return "login keychain" if cdp_host.MAC else "Windows Credential Manager" if cdp_host.WINDOWS else "Secret Service keyring"


def items(site=""):
    """The names of what the store holds, without values. On Linux only what is filed under `site`: it can't list everything."""
    return _mac_items() if cdp_host.MAC else _windows_items() if cdp_host.WINDOWS else _linux_items(site)


def read(item):
    """The value of one of those items, or None if the store won't give it."""
    if cdp_host.MAC and item["kind"] == "inet":
        return _security("find-internet-password", "-s", item["server"], "-a", item["account"])
    if cdp_host.MAC:
        return _security("find-generic-password", "-s", item["service"], *(["-a", item["account"]] if item["account"] else []))
    if cdp_host.WINDOWS:
        return _windows_read(item["target"])
    return _secret_tool("lookup", *(x for pair in item["attributes"].items() for x in pair), stdout=subprocess.PIPE).stdout.rstrip("\n") or None


def find(site, account=""):
    """The password for exactly this site, or None."""
    if cdp_host.MAC:
        who = ["-s", site] + (["-a", account] if account else [])
        return _security("find-internet-password", *who) or _security("find-generic-password", *who)
    fits = (i for i in items(site) if site.lower() in (i["service"].lower(), i["server"].lower()) and account.lower() in ("", i["account"].lower()))
    return next(filter(None, map(read, fits)), None)


def save(site, account, value):
    """Store a password, over the one already there for this site and account."""
    label = f"{site}: {account}" if account else site
    if cdp_host.MAC:  # through stdin, because other programs can read a command's arguments
        quote = lambda s: '"' + re.sub(r'(["\\])', r"\\\1", s) + '"'
        line = f"add-generic-password -U -s {quote(site)} -a {quote(account or site)} -l {quote(label)} -X {value.encode().hex()}\n"
        ok = not subprocess.run(["security", "-i"], input=line, capture_output=True, text=True).returncode
    elif cdp_host.WINDOWS:
        ok = _windows_save(f"{account}@{site}" if account else site, account, value)
    else:
        ok = not _secret_tool("store", "--label=" + label, "service", site, *(["username", account] if account else []),
                              input=value, stdout=subprocess.DEVNULL).returncode
    if not ok:
        sys.exit(f"the {store()} did not store the password for {label}")


@functools.cache
def _note(text):  # once each: one sign-in looks more than once
    print(f"note: {text}", file=sys.stderr, flush=True)


# macOS

def _security(*find):
    r = subprocess.run(["security", *find, "-w"], capture_output=True, text=True)
    value = "" if r.returncode else r.stdout.rstrip("\n")
    if re.fullmatch(r"([0-9a-fA-F]{2})+", value):  # how -w shows a value with an accent in it. Whether this is one, only -g says
        if re.search(r"^password: 0x", subprocess.run(["security", *find, "-g"], capture_output=True, text=True, errors="replace").stderr, re.M):
            value = bytes.fromhex(value).decode("utf-8", "replace")
    return value or None


def _mac_items():
    text = subprocess.run(["security", "dump-keychain"], capture_output=True, text=True, errors="replace").stdout  # without -d it prints no values
    for item in re.split(r"^keychain: ", text, flags=re.M)[1:]:
        get = lambda k: (re.search(k + r'\s*<blob>=(?:0x[0-9A-F]+\s+)?"(.*)"$', item, re.M) or ["", ""])[1]
        if m := re.search(r'^class: "?(inet|genp)', item, re.M):
            yield {"kind": m[1], "label": get("0x00000007"), "service": get('"svce"'), "server": get('"srvr"'), "account": get('"acct"')}


# Linux

def _secret_tool(*args, **kw):
    try:
        r = subprocess.run(["secret-tool", *args], stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **kw)
    except FileNotFoundError:
        _note("stored passwords can't be used without the secret-tool command. Install libsecret-tools (Debian, Ubuntu) or libsecret (Fedora, Arch)")
        return subprocess.CompletedProcess(args, 127, "", "")
    if r.returncode and (said := re.findall(r"^secret-tool: (.+)", r.stderr, re.M)):
        _note(f"the {store()} can't be used: {said[-1]}")
    return r


def _linux_items(site):
    """`secret-tool` can't list a keyring: `search` wants an attribute to match, and shows the value of everything it finds. But the
    values, and the labels, go to stdout and the attributes to stderr. So this looks up the site by the attributes passwords are filed
    under, has stdout thrown away before it gets here, and does without labels. --unlock asks for the keyring's own password only if it
    is locked and holds a match."""
    parts = site.split(".")
    over = [".".join(parts[i:]) for i in range(max(1, len(parts) - 1))]  # gist.github.com, then github.com, which covers it
    for key, name in [x for s in over for x in (("service", s), ("service", s + " 2FA"), ("server", s))]:  # server: what GNOME's network passwords use
        said = _secret_tool("search", "--all", "--unlock", key, name, stdout=subprocess.DEVNULL).stderr
        found = [{}]
        for k, v in re.findall(r"^attribute\.(.+?) = (.*)$", said, re.M):
            if k in found[-1]:  # nothing marks where the next item starts, but no item has one attribute twice
                found.append({})
            found[-1][k] = v
        for a in filter(None, found):
            yield {"kind": "secret", "label": name, "service": a.get("service", ""), "server": a.get("server", ""),
                   "account": a.get("username") or a.get("user") or a.get("account", ""), "attributes": a}


# Windows

_U32, _STR = ctypes.c_uint32, ctypes.c_wchar_p
_GENERIC = 1  # the one type a program may read back


class _Credential(ctypes.Structure):  # CREDENTIALW in wincred.h
    _fields_ = [("Flags", _U32), ("Type", _U32), ("TargetName", _STR), ("Comment", _STR), ("LastWritten", _U32 * 2),
                ("CredentialBlobSize", _U32), ("CredentialBlob", ctypes.c_void_p), ("Persist", _U32), ("AttributeCount", _U32),
                ("Attributes", ctypes.c_void_p), ("TargetAlias", _STR), ("UserName", _STR)]


_ONE = ctypes.POINTER(_Credential)


def _advapi():
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    # without these, ctypes would cut 64-bit pointers down to 32
    api.CredEnumerateW.argtypes = [_STR, _U32, ctypes.POINTER(_U32), ctypes.POINTER(ctypes.POINTER(_ONE))]
    api.CredReadW.argtypes = [_STR, _U32, _U32, ctypes.POINTER(_ONE)]
    api.CredWriteW.argtypes = [_ONE, _U32]
    api.CredFree.argtypes, api.CredFree.restype = [ctypes.c_void_p], None
    return api


def _windows_items():
    api, count, found = _advapi(), _U32(), ctypes.POINTER(_ONE)()
    if not api.CredEnumerateW(None, 0, ctypes.byref(count), ctypes.byref(found)):
        if (why := ctypes.get_last_error()) != 1168:  # ERROR_NOT_FOUND: there are none
            _note(f"{store()} can't be read from here (error {why})")
        return []
    try:
        names = [(c.TargetName or "", c.UserName or "") for c in (found[i].contents for i in range(count.value)) if c.Type == _GENERIC]
    finally:
        api.CredFree(found)
    # a target is unique, so a second account for one site is filed as account@site
    short = lambda target, user: target.removeprefix(user + "@") if user else target
    return [{"kind": "generic", "label": short(t, u), "service": short(t, u), "server": "", "account": u, "target": t} for t, u in names]


def _windows_read(target):
    api, found = _advapi(), _ONE()
    if not api.CredReadW(target, _GENERIC, 0, ctypes.byref(found)):
        return None
    try:
        size = found.contents.CredentialBlobSize
        blob = ctypes.string_at(found.contents.CredentialBlob, size) if size else b""
    finally:
        api.CredFree(found)
    # whoever wrote it chose the encoding. UTF-16 has a zero byte in every plain letter, and UTF-8 has none
    for code in ("utf-16-le", "utf-8") if b"\0" in blob else ("utf-8", "utf-16-le"):
        try:
            return blob.decode(code).rstrip("\0") or None
        except UnicodeDecodeError:
            pass


def _windows_save(target, account, value):
    blob = value.encode("utf-16-le")
    kept = ctypes.create_string_buffer(blob, len(blob))
    return _advapi().CredWriteW(ctypes.byref(_Credential(Type=_GENERIC, TargetName=target, CredentialBlobSize=len(blob), Persist=2,  # on this computer
                                                         CredentialBlob=ctypes.cast(kept, ctypes.c_void_p), UserName=account or None)), 0)
