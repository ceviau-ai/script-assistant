# What postflow must send and receive

Postflow is the main web UI. It has the login. This tool runs beside it on the server, only answers
that computer, and refuses every request that postflow did not sign.

Contract version: `v1`. The example at the end is checked by `tests/test_postflow.py`.

## 1. Set up, once

1. In `config.json` of this tool: `"login": "postflow"`, and the right `"station"`: see the README.
2. Make the secret, with the same macOS account that runs postflow:

   ```bash
   python3 -m script_assistant secret
   ```

3. Postflow reads that file. By default, it is `data/postflow_secret` in the folder of this tool.

The file has 64 hexadecimal characters and a line end. **The key is the 32 bytes that they stand
for**, not the text. The two programs refuse the file if another account can read it. Never put it
in Git, a log, a message or a page.

This tool never starts postflow, and postflow never starts this tool. If postflow has a demo, it must
not use the real tool: its database holds real requests. A demo uses a copy of this program, with
`"station": "demo"`: made-up requests can be read, approved and rejected, but nothing is written by the
model and nothing uses Resolve. The pages say so once, in one short line, instead of what is missing.

## 2. Addresses

Postflow sends `/script` and everything under `/script/` to `http://127.0.0.1:8765`, **with the full
path and query unchanged**.

| Menu of postflow | Opens | Roles |
|---|---|---|
| Script Assistant (`script`) | `/script/` | assistant, lead, boss |
| Script approvals (`script_ok`) | `/script/inbox` | td, boss |
| Script library (`script_lib`) | `/script/library` | td, boss |

A fourth page, `/script/status`, is the configuration (td, boss). It is not in the menu: the other pages
have a link to it, and the menu of postflow then shows the library as open.

**These addresses give a part of a page, not a whole one.** Postflow puts it in its own page, below its
header and beside its menu: see [section 6](#6-the-page-of-postflow-around-it). There is no frame.

| Role | What this tool allows |
|---|---|
| assistant, lead | Requests, and the approved scripts: search, preview, run, undo |
| td | Approvals, library and configuration |
| boss | Everything |
| coordinator, reception, freelance | Nothing: status 403 |

**This tool checks the role itself on every page and action.** Postflow can also refuse coordinator,
reception and freelance before sending anything. For the other roles, it only has to send the
request: it does not need to know the addresses under `/script/api/`.

## 3. Before sending a request

1. Read the session, as for any other page. Nobody logged in: a page goes to `/login?next=...`, and
   an address under `/script/api/` answers `{"error": "err_session"}`.
2. Refuse an account that is closed, or that must change its password first.
3. For a POST: refuse another `Origin` than postflow itself, and any type other than
   `application/json`.
4. Allow a body of 65,536 bytes. The limit of 10,000 bytes used elsewhere in postflow is too small
   for the code of a script.
5. Only GET and POST exist.

**Start from an empty list of headers.** Never pass on what the browser sent, except `Content-Type`.
So `Cookie`, `Authorization`, `Origin`, `X-Forwarded-...` and every `X-Postflow-...` of the browser
are dropped.

## 4. Headers to send

`Host: 127.0.0.1:8765`, `Content-Type` and `Content-Length`, then these eight, once each:

| Header | Value |
|---|---|
| `X-Postflow-User` | The number (id) of the account, never its login. It must never change for a person |
| `X-Postflow-Name` | The name, in UTF-8, percent-encoded: in Python, `urllib.parse.quote(name, safe="")` |
| `X-Postflow-Role` | `assistant`, `lead`, `coordinator`, `td`, `boss`, `reception` or `freelance` |
| `X-Postflow-Lang` | `en` or `fr`: the language of the account |
| `X-Postflow-Local` | `1` if the browser is on the same computer as the server, else `0` |
| `X-Postflow-Time` | Unix time, in whole seconds |
| `X-Postflow-Nonce` | 32 random hexadecimal characters, in small letters, new for each request |
| `X-Postflow-Signature` | See below |

**`X-Postflow-Local` decides who can use the Resolve of the server.** Postflow must take it from the
network connection itself: `1` only if the address of the visitor is a loopback address
(`127.0.0.1`, `::1`, `::ffff:127.0.0.1`), or the same address as the one of the server on that
connection (in Python, `self.connection.getsockname()[0] == self.client_address[0]`). Never from a
header. If postflow is itself behind another program, such as an HTTPS proxy on the same computer,
everyone would look local: send `0` until that is solved.

### Signature

HMAC-SHA256 with the secret, written as 64 small hexadecimal characters, of these 11 lines. They are
joined with one line feed (`\n`), with none at the end, in UTF-8:

1. `v1`
2. the method, `GET` or `POST`
3. the path with its query, exactly as sent on the first line of the request
4. SHA-256 of the body, in hexadecimal. Without a body: that of nothing, `e3b0c442...b855`
5. `X-Postflow-User`
6. `X-Postflow-Name`, still percent-encoded
7. `X-Postflow-Role`
8. `X-Postflow-Lang`
9. `X-Postflow-Local`
10. `X-Postflow-Time`
11. `X-Postflow-Nonce`

A request is refused with status 401 if a header is missing, repeated, unknown or in another form; if
the signature is wrong; if the time is more than 30 seconds away; if the nonce was already used; or if
it was signed before this tool started. So **never send the same signed request again**: to try
again, sign it again. Only try a GET again: a POST may already have done its work.

## 5. What comes back

- A page is an answer to `GET`, not under `/script/api/`, in `text/html` with status 200. Postflow puts
  it in its own page, and sends it with **its own** headers: see section 6. With another status, postflow
  shows its own "not found" page.
- Everything else, the `.js` and `.css` files included: pass on the status and the body, unchanged.
- Pass on only these headers: `Content-Type`, `Content-Length`, `Content-Security-Policy`,
  `X-Content-Type-Options`, `Referrer-Policy`, `Cache-Control`, and `Location` if it starts with
  `/script/`. Do not add a second `Content-Security-Policy`.
- Never pass on `Set-Cookie`. This tool sends none in this mode.
- An address under `/script/api/` answers in JSON. An error is `{"error": "a sentence"}`, already in the
  language of the person: these are not keys of postflow's own texts.
- Status 401 means that the set up is wrong, not that the person is logged out. The Terminal of this
  tool gives the reason. Do not send the person to the login page. On a page, show it like a tool
  that is not running.
- If nobody answers at `127.0.0.1:8765`, show that the tool is not running, in English and French,
  with status 502.
- Wait up to 90 seconds for an answer. The pages ask for news every second while something is running.

## 6. The page of postflow around it

Each page of this tool is `<link rel="stylesheet">`, one `<div class="sa_tool">`, and one
`<script type="module">`. It has no header, no menu, no title, no language or theme buttons, and no way
back: postflow has them.

What postflow does:

1. Put it, unchanged, in the `<main>` of its page, after its bar with the title. That `<main>` must be a
   column (`display: flex; flex-direction: column`) with a fixed height: this part takes the rest, and has
   the only scroll bar.
2. Show which of the three pages is open in its menu.
3. Allow scripts, styles and requests from its own address in its `Content-Security-Policy`. There is no
   script or style inside the HTML.

| What | How |
|---|---|
| Colours and theme | The variables of `web/pages/style.css`: `--panel`, `--bar`, `--field`, `--edge`, `--line`, `--text`, `--strong`, `--dim`, `--sel`, `--sel-text`, `--sel-bg`, `--row`, `--row-text`, `--go`, `--go2`, `--ok`, `--bad`, `--demo`, `--demo-text`, and the look of its buttons and inputs |
| When to start | If there is a global `STARTED`, a promise, the script waits for it: the page can then be seen |
| EN / FR | Postflow saves the language of the account, then sends the event `langsaved` to `window`. This part then loads the page again, so the new language must be in `X-Postflow-Lang` at the next request |
| Session ended | An address under `/script/api/` answers `{"error": "err_session"}`: this part opens `/login?next=...` |

**The two never mix.** Every class and id of this tool starts with `sa_`, every rule of its style sheet
too, and its script is a module: none of its names reaches the scripts of postflow. In return, postflow
never uses a name that starts with `sa_`.

## 7. Backup

Postflow's backup does not hold the data of this tool. This command can run while the tool works. It
makes a new folder with a checked copy, and never replaces one:

```bash
python3 -m script_assistant backup "/path/of/an/existing/folder"
```

It ends with 0 if the copy is good, and 1 if not. The secret is not copied: after a restore, make a
new one.

## 8. Later: a helper on each computer

Not built. It is part 2 in `SPEC.md`. Postflow has nothing to prepare, except HTTPS.

## Complete example

The secret, **made up, never to be used**:

```text
000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
```

Robin Maple, an assistant, whose browser is on the server, sends a new request. The 11 lines to
sign:

```text
v1
POST
/script/api/requests
4b8804b5391f9929f41c72e8e0c64d62a2b89dbfce891d30e2dcb2175aa923d5
11
Robin%20Maple
assistant
en
1
1767268800
00112233445566778899aabbccddeeff
```

What postflow sends:

```http
POST /script/api/requests HTTP/1.1
Host: 127.0.0.1:8765
Content-Type: application/json
Content-Length: 45
X-Postflow-User: 11
X-Postflow-Name: Robin%20Maple
X-Postflow-Role: assistant
X-Postflow-Lang: en
X-Postflow-Local: 1
X-Postflow-Time: 1767268800
X-Postflow-Nonce: 00112233445566778899aabbccddeeff
X-Postflow-Signature: 3bc151cb0482d19697be87a69de4953c7f8cd7924c37a904fe7e4a023afc7938

{"text": "Put a blue marker at the playhead"}
```

To check the signature without this tool, put the 11 lines in a file without a line end after the
last one, then:

```bash
openssl dgst -sha256 -mac HMAC -macopt hexkey:000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f lines.txt
```

The time of the example is long past: a running tool refuses it. Use it to test the calculation only.
