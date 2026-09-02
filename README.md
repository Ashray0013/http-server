# HTTP Caching and Threaded Server Demo

This project is a small, practical example of how a web server handles files, caching, and connection reuse in a real HTTP workflow.

It is not a big framework or app. It is a lightweight learning project built around:

- a Python HTTP server
- static files like HTML and SVG images
- browser cache behavior
- threading for handling multiple clients
- a benchmark page that compares request modes
- cookies and browser sessions
- a request observatory showing connection and header details

## What this directory covers

This directory touches several important web/server topics:

- HTTP basics
  - GET requests
  - status codes like 200 OK and 304 Not Modified
  - Content-Type and Content-Length headers
  - Connection: keep-alive

- HTTP caching
  - Cache-Control: public, max-age=...
  - ETag validation
  - If-None-Match conditional requests
  - browser behavior with default, no-cache, and reload modes

- Threading / concurrency
  - accept loop in the main server thread
  - one thread per client connection
  - daemon threads for short-lived request handling

- Static file serving
  - serving HTML, SVG, CSS, JavaScript, and other files from disk
  - file lookup and path handling
  - extension-based content type mapping

- Performance testing
  - measuring request speed for a single image and multiple images
  - comparing cached vs uncached behavior

- Cookies and sessions
  - username and session ID cookies
  - session history for the latest requests
  - client IP address, port, and connection ID
  - request headers sent by the browser

## Project structure

- `server.py` — the main HTTP server
- `server.c` — a tiny C stub showing a blocking loop
- `index.html` — demo page that tests cache behavior
- `img1.svg`, `img2.svg`, `img3.svg`, `youtube.svg` — test assets used in the benchmark

## Key terms explained

Here are the most important keywords used in this project, in simple language:

- HTTP: the protocol used by browsers and servers to exchange web pages and files.
- GET request: a browser asking the server for a resource, such as an image or HTML page.
- Status code: a short server response like `200 OK` meaning “success” or `304 Not Modified` meaning “the browser already has the latest version”.
- Cache: temporary storage used to avoid downloading the same thing again.
- Cache-Control: a header that tells the browser how long a resource can be reused before checking again.
- ETag: a unique tag for a file version, like a fingerprint. If the file changes, the ETag changes.
- If-None-Match: a request header sent by the browser to ask, “Does the server still have the same version?”
- `304 Not Modified`: a lightweight response from the server saying, “nothing changed; use the cached copy”.
- Keep-alive: keeping one TCP connection open so multiple requests can reuse it instead of creating a new connection each time.
- Socket: a communication endpoint that lets a server talk to a client over a network.
- Thread: a smaller execution path inside a program that can run independently while other work happens at the same time.
- Daemon thread: a background thread that does not block program shutdown when the main task finishes.
- Concurrency: doing more than one task in overlapping time windows, even if not all of them run at the exact same instant.
- Static file server: a server that serves files already stored on disk, such as `.html`, `.svg`, `.css`, and `.js` files.
- Benchmark: a way to measure and compare performance under different conditions.
- `accept()`: the server call that waits for and accepts an incoming client connection.
- `recv()`: reads incoming bytes from a socket.
- `sendall()`: sends the HTTP response bytes to the client.
- `Content-Type`: tells the browser what kind of file is being sent, such as `image/svg+xml` or `text/html`.
- `Content-Length`: tells the browser how many bytes are in the response body.
- `max-age`: a cache setting that tells the browser how long a resource can be considered valid.

## How the server works

The Python server starts on localhost:8080 and listens for incoming connections.

For each client connection:

1. it accepts the socket
2. creates a thread to handle the request
3. reads the HTTP request
4. finds the file on disk
5. checks the ETag
6. returns either:
   - `200 OK` with the file, or
   - `304 Not Modified` when the browser already has the latest version

This is the key idea behind browser caching: the server does not need to send the whole file again when it has not changed.

## HTTP caching in simple terms

Caching is about avoiding waste.

If the browser already has a file and it is still valid, it should not download it again. That saves:

- bandwidth
- server work
- page load time

The server here supports this in a basic way:

- `Cache-Control: public, max-age=...` tells the browser how long it can reuse the file
- `ETag` is a version fingerprint of the file
- `If-None-Match` is sent by the browser on later requests
- if the ETag matches, the server responds with `304 Not Modified`

That means the browser can reuse the file from cache instead of downloading it again.

### Why 304 matters

A `304` is not a full file response. It is a lightweight “nothing changed” response.

This is much faster than sending the full file again, especially for large assets.

## Threading implementation

The threading piece is simple but important.

In `server.py`, the code does this:

```python
while True:
    conn, addr = sfd.accept()
    handle_client_thread(conn, addr)
```

Then:

```python
thread = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
thread.start()
```

This means each new client connection is processed in a separate thread, so the server can keep accepting new requests without waiting for one client to finish.

This is a basic form of concurrency and is a good introduction to how real-world web servers handle multiple connections at once.

## Keep-alive and connection reuse

The server also supports HTTP keep-alive.

Instead of opening a brand-new connection for every request, it keeps a connection open for multiple requests when possible:

- `Connection: keep-alive`
- `MAX_REQUESTS` limit per connection
- connection closes when the client asks for close or after timeout

This improves efficiency and reduces setup overhead.

## Cookies, sessions, and request history

The page includes a **Request Observatory** for seeing what happens across
multiple HTTP requests. Enter a username and select **Save username**. The
server stores it in a `username` cookie and creates a `session_id` cookie so
later requests can be associated with the same browser session.

The observatory calls:

```text
GET /api/session
```

This endpoint returns JSON containing:

- the current username and session ID
- active TCP connections with client IP, port, connection ID, and request count
- the latest request paths and headers received for the session

The request history makes headers such as `User-Agent`, `Accept`, `Cookie`,
`If-None-Match`, and `Connection` visible. This is useful for connecting the
browser controls to the raw HTTP protocol. The server keeps only a small,
in-memory history, so restarting `server.py` clears the sessions.

## Files tested

The benchmark page compares performance across the following files:

- `img1.svg`
- `img2.svg`
- `img3.svg`
- `youtube.svg`

These are used to test how requests behave under different cache states.

## Benchmark summary

The following results were collected for the demo:

### Single request (youtube.svg)

| Mode     |     Mean |   Median |      Min |      Max | Std Dev |      P95 |
| -------- | -------: | -------: | -------: | -------: | ------: | -------: |
| default  | 57.94 ms | 56.25 ms | 53.80 ms | 64.20 ms | 4.20 ms | 64.20 ms |
| no-cache | 61.91 ms | 59.20 ms | 55.40 ms | 71.90 ms | 5.37 ms | 71.90 ms |
| reload   | 68.07 ms | 67.80 ms | 58.40 ms | 82.30 ms | 6.76 ms | 82.30 ms |

### Bulk request (4 images via Promise.all)

| Mode     |     Mean |   Median |      Min |      Max | Std Dev |      P95 |
| -------- | -------: | -------: | -------: | -------: | ------: | -------: |
| default  | 36.13 ms | 34.75 ms | 33.70 ms | 43.00 ms | 3.21 ms | 43.00 ms |
| no-cache | 39.07 ms | 39.35 ms | 36.90 ms | 41.50 ms | 1.45 ms | 41.50 ms |
| reload   | 42.25 ms | 41.25 ms | 36.60 ms | 54.50 ms | 4.76 ms | 54.50 ms |

## Speedup analysis

| Comparison          | Result                  | Meaning                             |
| ------------------- | ----------------------- | ----------------------------------- |
| default vs reload   | 1.17x faster (default)  | disk cache is fastest               |
| no-cache vs reload  | 1.08x faster (no-cache) | a 304 was not detected consistently |
| default vs no-cache | 1.08x                   | browser cache still helps           |

## Simple interpretation

The numbers say the same thing a browser does in real life:

- using cache is faster
- reloading or bypassing cache adds extra work
- the server is more efficient when it can send a lightweight `304` rather than a whole file again
- for multiple assets, cache reuse gives even more benefit

In plain English: the browser is not doing useless work when it reuses a file it already has.

## Conclusion

This project is a very good example of how web performance works behind the scenes.

It combines a few important ideas:

- HTTP caching saves time and bandwidth
- ETags and `304 Not Modified` are smart validation tools
- keep-alive reduces repeated connection overhead
- threading helps the server serve multiple clients
- benchmarking shows that even small decisions can noticeably affect speed

The main lesson is simple:

A well-designed web server does not send data it does not need to send.

When cache headers are correct and the server validates content efficiently, the user experience becomes noticeably faster.

## How to run it

From this directory:

```bash
python3 server.py
```

Then open:

```text
http://localhost:8080/
```

The page will let you test request modes and observe the cache behavior in action.
It also lets you enter a username and inspect the current session, active
connections, and previous request headers.
