from http.server import BaseHTTPRequestHandler, HTTPServer
import datetime
LOG="/tmp/alert_sink.log"
class H(BaseHTTPRequestHandler):
    def _h(self):
        n=int(self.headers.get('Content-Length',0)); b=self.rfile.read(n).decode('utf-8','replace')
        with open(LOG,"a") as f: f.write(f"{datetime.datetime.now().isoformat()} {self.command} {self.path} {b}\n")
        self.send_response(200); self.send_header('Content-Type','text/plain'); self.end_headers(); self.wfile.write(b'ok')
    do_POST=_h; do_GET=_h
    def log_message(self,*a): pass
HTTPServer(("0.0.0.0",8099),H).serve_forever()
