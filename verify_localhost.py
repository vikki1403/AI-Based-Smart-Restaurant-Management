import threading
import time
import urllib.request
from app import create_app

def run_server():
    app = create_app()
    app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)

if __name__ == '__main__':
    t = threading.Thread(target=run_server, daemon=True)
    t.start()
    time.sleep(2)

    endpoints = [
        '/health',
        '/', '/tables', '/menu', '/orders', '/reservations',
        '/queue', '/api/queue/estimate?party_size=4',
        '/vision', '/api/vision/status',
        '/analytics', '/analytics/export/csv', '/analytics/export/powerbi',
        '/pricing', '/api/recommendations?preference=Vegetarian',
        '/settings'
    ]
    failed = []
    for ep in endpoints:
        url = f'http://127.0.0.1:5000{ep}'
        print(f"Connecting to {url} ...")
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                print(f"  HTTP Status: {resp.status} - Content Length: {len(resp.read())} bytes")
                if resp.status != 200:
                    failed.append((url, f"HTTP {resp.status}"))
        except Exception as e:
            print(f"  FAILED to connect to {url}: {e}")
            failed.append((url, str(e)))
    if failed:
        print(f"\n{len(failed)} ENDPOINT(S) FAILED!")
        raise SystemExit(1)
    print("ALL LOCALHOST ENDPOINTS VERIFIED SUCCESSFULLY!")
