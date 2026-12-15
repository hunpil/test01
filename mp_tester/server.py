#!/usr/bin/env python3
"""MP Travelboard 테스트 웹서버 (표준 라이브러리만 사용).

실행:  AMADEUS_PWD_B64=<Base64 비밀번호> python mp_tester/server.py  ->  http://127.0.0.1:8080
비밀번호는 서버 환경변수로만 보관하며 브라우저로 내려가지 않는다.
"""
import json, os, sys, re, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.dom import minidom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mp_client

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "webservice")
PWD = os.environ.get("AMADEUS_PWD_B64", "")
USER = os.environ.get("AMADEUS_USER", mp_client.DEFAULT_USER)


def pretty(xml):
    try:
        out = minidom.parseString(xml.encode("utf-8")).toprettyxml(indent="  ")
        return "\n".join(l for l in out.splitlines() if l.strip())
    except Exception:
        return xml


WS_NAME = "Fare_MasterPricerTravelBoardSearch"


def save_log(oid, rq, rs, ws=WS_NAME):
    """호출할 때마다 RQ/RS를 logs/webservice 에 별도 파일로 저장한다 (비밀번호는 RQ/RS에 없음)."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        base = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3] + "_" + re.sub(r"\W", "", oid or "") + "_" + ws
        for kind, body in (("RQ", rq), ("RS", rs)):
            with open(os.path.join(LOG_DIR, f"{base}_{kind}.xml"), "w", encoding="utf-8") as f:
                f.write(body or "")
    except Exception as e:
        sys.stderr.write(f"로그 저장 실패: {e}\n")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif self.path == "/api/default":
            self._send(200, json.dumps({"oid": mp_client.DEFAULT_OID,
                                         "rq": pretty(mp_client.build_default_rq(user=USER))}, ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/api/call":
            return self._send(404, json.dumps({"error": "not found"}))
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n).decode("utf-8"))
            if not PWD:
                raise RuntimeError("서버에 AMADEUS_PWD_B64 환경변수가 설정되지 않았습니다.")
            oid = req.get("oid") or mp_client.DEFAULT_OID
            t0 = time.perf_counter()
            status, rs, net = mp_client.call_mp(req["rq"], oid, USER, PWD)
            t1 = time.perf_counter()  # t0~t1: Amadeus 호출(전송+대기+수신)
            rs_pretty = pretty(rs)
            save_log(oid, req["rq"], rs_pretty)
            try:
                fares = mp_client.parse_fares(rs)
            except Exception:  # 오류 응답 등 표로 만들 수 없는 경우
                fares = {"currency": "", "items": [], "ow": []}
            mix = mp_client.combine_oneways(fares, float(req.get("mix") or 0) / 100)
            t2 = time.perf_counter()  # t1~t2: 서버 후처리(XML 정리, 로그 저장, 파싱, 결합)
            timing = dict(net, amadeus_ms=round((t1 - t0) * 1000), server_ms=round((t2 - t1) * 1000))
            self._send(200, json.dumps({"status": status, "rs": rs_pretty, "fares": fares, "mix": mix, "timing": timing}, ensure_ascii=False))
        except Exception as e:  # 사용자에게 원인을 그대로 보여준다
            self._send(200, json.dumps({"status": 0, "error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))

    def log_message(self, fmt, *args):  # 요청 본문/세션은 로그에 남기지 않는다
        sys.stderr.write("%s %s\n" % (self.command, self.path))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"http://127.0.0.1:{port}  (비밀번호 설정: {'O' if PWD else 'X'})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
