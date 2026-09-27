from http.server import BaseHTTPRequestHandler, HTTPServer
import datetime
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n=int(self.headers.get('Content-Length',0)); body=self.rfile.read(n).decode('utf-8',errors='replace')
        with open('webhook_received2.log','a') as f:
            f.write(f"[{datetime.datetime.now().isoformat()}] {self.path} {body[:500]}\n")
        self.send_response(200); self.end_headers(); self.wfile.write(b'ok')
    def log_message(self,*a): pass
HTTPServer(('0.0.0.0',39998),H).serve_forever()
