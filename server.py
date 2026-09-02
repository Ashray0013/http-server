import socket
import os
import hashlib
import json
import threading
import time
import uuid
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlsplit

HOST = 'localhost'
PORT = 8080
BUFFER_SIZE = 4096

CACHE_MAX_AGE = {
    '.html':  600,
    '.svg':   5,
    '.css':   3600,
    '.js':    3600,
    'default': 300,
}

CONTENT_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.svg':  'image/svg+xml',
    '.css':  'text/css',
    '.js':   'application/javascript',
    '.png':  'image/png',
    '.jpg':  'image/jpeg',
    '.ico':  'image/x-icon',
}

KEEP_ALIVE_TIMEOUT = 15
MAX_REQUESTS = 100

session_lock = threading.Lock()
sessions = {}
active_connections = {}

sfd = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sfd.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sfd.bind((HOST, PORT))
sfd.listen(5)
print(f'Server listening on http://{HOST}:{PORT}')
print(f'Serving from: {os.getcwd()}')

def get_cookie_value(request_headers, name):
    """Return one cookie value from the request, or None if it is missing."""
    cookie_header = request_headers.get('cookie', '')
    cookies = SimpleCookie()
    cookies.load(cookie_header)
    cookie = cookies.get(name)
    return cookie.value if cookie else None


def get_or_create_session(request_headers, addr):
    """Return the browser session ID and its stored session record."""
    session_id = get_cookie_value(request_headers, 'session_id') or uuid.uuid4().hex[:12]
    username = get_cookie_value(request_headers, 'username') or 'Guest'
    with session_lock:
        session = sessions.setdefault(session_id, {
            'session_id': session_id,
            'username': username,
            'created_at': time.time(),
            'requests': [],
        })
        session['username'] = username
        session['last_seen'] = time.time()
    return session_id, username


def record_request(session_id, connection_id, addr, method, path, request_headers):
    """Keep a small, educational history of requests for this browser session."""
    request = {
        'time': time.strftime('%H:%M:%S'),
        'method': method,
        'path': path,
        'headers': dict(sorted(request_headers.items())),
        'connection_id': connection_id,
        'ip': addr[0],
        'port': addr[1],
    }
    with session_lock:
        session = sessions[session_id]
        session['requests'].append(request)
        session['requests'] = session['requests'][-20:]
        session['last_seen'] = time.time()


def handle_session(path, request_headers, addr, connection_id, session_id, keep_alive):
    """Return session, connection, cookie, and prior-header data as JSON."""
    parsed = urlsplit(path)
    if parsed.path != '/api/session':
        return None

    query_username = parse_qs(parsed.query).get('username', [''])[0].strip()
    cookie_username = get_cookie_value(request_headers, 'username') or 'Guest'
    username = query_username[:40] or cookie_username
    if query_username:
        with session_lock:
            sessions[session_id]['username'] = username

    with session_lock:
        session = sessions[session_id]
        connections = [
            {
                'connection_id': connection['connection_id'],
                'ip': connection['ip'],
                'port': connection['port'],
                'session_id': connection['session_id'],
                'requests': connection['requests'],
            }
            for connection in active_connections.values()
        ]
        payload = {
            'session_id': session_id,
            'username': session['username'],
            'requests': session['requests'],
            'connections': connections,
        }

    extra_headers = (
        b'Cache-Control: no-store\r\n'
        + f'Set-Cookie: session_id={session_id}; Path=/; HttpOnly; SameSite=Lax\r\n'.encode()
        + f'Set-Cookie: username={username}; Path=/; SameSite=Lax\r\n'.encode()
    )
    body = json.dumps(payload).encode('utf-8')
    return build_response('200 OK', 'application/json; charset=utf-8', body,
                          extra_headers, keep_alive=keep_alive)


def handle_cookie_demo(path, request_headers, keep_alive):
    """Demonstrate identifying a browser across stateless HTTP requests."""
    if path.split('?', 1)[0] != '/cookie':
        return None

    user_id = get_cookie_value(request_headers, 'user_id')
    if user_id:
        body = f'<h1>Welcome back, {user_id}!</h1>'.encode()
        extra_headers = b'Cache-Control: no-store\r\n'
    else:
        user_id = 'User123'
        body = b'<h1>Welcome, User123!</h1>'
        extra_headers = (
            b'Set-Cookie: user_id=User123; Path=/; '
            b'HttpOnly; SameSite=Lax\r\n'
            b'Cache-Control: no-store\r\n'
        )

    return build_response(
        '200 OK',
        'text/html; charset=utf-8',
        body,
        extra_headers,
        keep_alive=keep_alive
    )

def generate_etag(file_path):
    """Generate ETag using MD5 hash of file contents."""
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()



def find_file(path):
    filename = path.lstrip('/')
    if not filename:
        filename = 'index.html'

    if os.path.exists(filename):
        return filename

    if filename.find('?') != -1:
        filename = filename.split('?', 1)[0]

    if os.path.exists(filename):
        return filename

    if '.' not in filename:
        for ext in ['.svg', '.html', '.css', '.js']:
            candidate = filename + ext
            if os.path.exists(candidate):
                return candidate

    return None


def parse_headers(data):
    headers = {}
    head, _, _ = data.partition(b'\r\n\r\n')
    lines = head.split(b'\r\n')
    for line in lines[1:]:
        if b':' in line:
            k, v = line.split(b':', 1)
            headers[k.strip().lower().decode()] = v.strip().decode()
    return headers


def build_response(status, content_type, body, extra_headers=b'', keep_alive=True):
    if keep_alive:
        connection = b'keep-alive'
    else:
        connection = b'close'

    return (
        f'HTTP/1.1 {status}\r\n'.encode() +
        f'Content-Type: {content_type}\r\n'.encode() +
        f'Content-Length: {len(body)}\r\n'.encode() +
        b'Connection: ' + connection + b'\r\n' +
        extra_headers +
        b'\r\n' +
        body
    )


def build_304(etag, keep_alive=True):
    """
    Build a PROPER 304 response according to RFC 7232.
    ⚠️ NO Content-Length header!
    ⚠️ NO Cache-Control header!
    """
    connection = b'keep-alive' if keep_alive else b'close'
    return (
        b'HTTP/1.1 304 Not Modified\r\n'
        b'ETag: "' + etag.encode() + b'"\r\n'
        b'Connection: ' + connection + b'\r\n'
        b'\r\n'  # Empty body - CRITICAL
    )


def handle_get(path, request_headers, keep_alive):
    print(f"\n🔍 Handling GET: {path}")
    print(f"📋 Headers: {request_headers}")

    found = find_file(path)
    if not found:
        body = f'<h1>404 Not Found</h1><p>Path: {path}</p>'.encode()
        return build_response('404 Not Found', 'text/html; charset=utf-8',
                              body, keep_alive=keep_alive)

    # Generate ETag from file stats
    etag = generate_etag(found)
    if_none_match = request_headers.get('if-none-match', '').strip()

    # DEBUG: Print everything
    print(f"📁 File: {found}")
    print(f"🔑 ETag generated: '{etag}'")
    print(f"📨 If-None-Match: '{if_none_match}'")

    # Check for 304 - STRIP quotes for comparison
    if_none_match_clean = if_none_match.strip('"')

    if if_none_match_clean and if_none_match_clean == etag:
        print(f"✅ Returning 304 (ETag matched)")
        return build_304(etag, keep_alive=keep_alive)

    # Read and send file (200 response)
    with open(found, 'rb') as f:
        body = f.read()

    ext = os.path.splitext(found)[1].lower()
    content_type = CONTENT_TYPES.get(ext, 'application/octet-stream')
    max_age = CACHE_MAX_AGE.get(ext, CACHE_MAX_AGE['default'])

    extra = f'Cache-Control: public, max-age={max_age}\r\n'.encode()
    extra += f'ETag: "{etag}"\r\n'.encode()

    print(f"📤 Returning 200 ({len(body)} bytes)")
    return build_response('200 OK', content_type, body, extra, keep_alive=keep_alive)


def read_request(conn):
    """Read one complete HTTP request."""
    buffer = b''
    conn.settimeout(KEEP_ALIVE_TIMEOUT)

    while True:
        header_end = buffer.find(b'\r\n\r\n')
        if header_end != -1:
            head = buffer[:header_end].decode('latin-1', errors='replace')
            content_length = 0
            for line in head.split('\r\n')[1:]:
                if line.lower().startswith('content-length:'):
                    try:
                        content_length = int(line.split(':', 1)[1].strip())
                    except ValueError:
                        content_length = 0
                    break

            total_size = header_end + 4 + content_length
            if len(buffer) >= total_size:
                return buffer[:total_size], buffer[total_size:]

        try:
            chunk = conn.recv(BUFFER_SIZE)
        except socket.timeout:
            return None, buffer

        if not chunk:
            return None, buffer

        buffer += chunk


def handle_client(conn, addr):
    """Handle one client connection (may include multiple requests)."""
    print(f'\n[{addr}] Connected')
    request_count = 0
    connection_id = uuid.uuid4().hex[:10]
    session_id = None
    active_connections[connection_id] = {
        'connection_id': connection_id,
        'ip': addr[0],
        'port': addr[1],
        'session_id': 'pending',
        'requests': 0,
    }

    try:
        while request_count < MAX_REQUESTS:
            request_data, leftover = read_request(conn)
            if not request_data:
                break

            # Parse request
            request_line = request_data.split(b'\r\n', 1)[0].decode('latin-1', errors='replace')
            print(f'[{addr}] {request_line}')
            parts = request_line.split(' ')
            if len(parts) < 3:
                break

            method, path, version = parts[0], parts[1], parts[2]
            headers = parse_headers(request_data)
            session_id, _ = get_or_create_session(headers, addr)
            with session_lock:
                active_connections[connection_id]['session_id'] = session_id
                active_connections[connection_id]['requests'] += 1
            record_request(session_id, connection_id, addr, method, path, headers)

            # Determine keep-alive
            if version == 'HTTP/1.0':
                keep_alive = headers.get('connection', '').lower() == 'keep-alive'
            else:
                keep_alive = headers.get('connection', '').lower() != 'close'

            # Handle request
            if method == 'GET':
                response = handle_session(path, headers, addr, connection_id, session_id, keep_alive)
                if response is None:
                    response = handle_cookie_demo(path, headers, keep_alive)
                if response is None:
                    response = handle_get(path, headers, keep_alive)
            else:
                response = request_data

            conn.sendall(response)
            request_count += 1

            if not keep_alive:
                break

    except Exception as e:
        print(f'[{addr}] Error: {e}')
    finally:
        conn.close()
        with session_lock:
            active_connections.pop(connection_id, None)
        print(f'[{addr}] Closed after {request_count} requests')


def handle_client_thread(conn, addr):
    """Run handle_client in a separate thread."""
    thread = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
    thread.start()


# --- Main loop ---
try:
    while True:
        conn, addr = sfd.accept()
        handle_client_thread(conn, addr)

except KeyboardInterrupt:
    print('\nShutting down...')
finally:
    sfd.close()