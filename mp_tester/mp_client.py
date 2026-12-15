"""Amadeus MasterPricerTravelBoardSearch 호출 로직 (SOAP Header 4.0, 무상태 WS-Security 인증)."""
import os, re, math, time, select, socket, ssl, http.client, base64, hashlib, uuid, datetime, urllib.request, urllib.error, urllib.parse
from xml.sax.saxutils import escape, quoteattr
import xml.etree.ElementTree as ET

# SOAP Header 4.0 (WSAP 1ASIWIBETOP). 세션(Security_Authenticate/SignOut) 없이 호출마다
# WS-Security UsernameToken(PasswordDigest) + WS-Addressing 헤더로 인증한다 (웹서비스자료/세션성공 RQ샘플 기준).
ENDPOINT = os.environ.get("AMADEUS_ENDPOINT", "https://nodeD1.production.webservices.amadeus.com/1ASIWIBETOP")
ACTION_BASE = os.environ.get("AMADEUS_ACTION_BASE", "http://webservices.amadeus.com/")
MP_VER = "FMPTBQ_24_1_1A"
MP_ACTION = MP_VER
MP_NS = f"http://xml.amadeus.com/{MP_VER}"
DEFAULT_OID = "SELK13800"
DEFAULT_USER = "WSTOPIBE"
WSA = "http://www.w3.org/2005/08/addressing"
WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
SOAPSEC = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary"
PWDDIGEST = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest"
AUTO = "[호출 시 자동 생성]"


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _first_text(root, name):
    for e in root.iter():
        if _local(e.tag) == name:
            return e.text
    return None


def header_xml(oid, user, nonce=AUTO, digest=AUTO, created=AUTO, message_id=AUTO, to=None):
    """SOAP Header 4.0 헤더 (WS-Addressing + WS-Security UsernameToken + AMA_SecurityHostedUser)."""
    to = to or ENDPOINT
    return (f'<add:MessageID xmlns:add="{WSA}">{escape(message_id)}</add:MessageID>'
            f'<add:Action xmlns:add="{WSA}">{ACTION_BASE}{MP_ACTION}</add:Action>'
            f'<add:To xmlns:add="{WSA}">{escape(to)}</add:To>'
            '<link:TransactionFlowLink xmlns:link="http://wsdl.amadeus.com/2010/06/ws/Link_v1"/>'
            f'<oas:Security xmlns:oas="{WSSE}"><oas:UsernameToken oas1:Id="UsernameToken-1" xmlns:oas1="{WSU}">'
            f'<oas:Username>{escape(user)}</oas:Username>'
            f'<oas:Nonce EncodingType="{SOAPSEC}">{escape(nonce)}</oas:Nonce>'
            f'<oas:Password Type="{PWDDIGEST}">{escape(digest)}</oas:Password>'
            f'<oas1:Created>{escape(created)}</oas1:Created></oas:UsernameToken></oas:Security>'
            '<AMA_SecurityHostedUser xmlns="http://xml.amadeus.com/2010/06/Security_v1">'
            f'<UserID AgentDutyCode="SU" POS_Type="1" PseudoCityCode={quoteattr(oid)} RequestorType="U"/>'
            '</AMA_SecurityHostedUser>')


def password_digest(pwd_b64, nonce_raw, created):
    """PasswordDigest = Base64(SHA1(nonce + created + SHA1(비밀번호 평문)))."""
    pwd = base64.b64decode(pwd_b64)
    return base64.b64encode(hashlib.sha1(nonce_raw + created.encode("utf-8") + hashlib.sha1(pwd).digest()).digest()).decode()


def build_default_rq(dep="250227", ret="270227", org="SEL", dst="OSA", adt=1, cabin="Y", max_rec=250, oid=DEFAULT_OID, user=DEFAULT_USER):
    """기본 샘플 RQ. 날짜 형식 ddmmyy. 헤더의 인증값은 호출 시 서버가 채운다."""
    def itin(n, o, d, dt):
        return (f"<itinerary><requestedSegmentRef><segRef>{n}</segRef></requestedSegmentRef>"
                f"<departureLocalization><depMultiCity><locationId>{o}</locationId></depMultiCity></departureLocalization>"
                f"<arrivalLocalization><arrivalMultiCity><locationId>{d}</locationId></arrivalMultiCity></arrivalLocalization>"
                f"<timeDetails><firstDateTimeDetail><date>{dt}</date></firstDateTimeDetail></timeDetails></itinerary>")
    refs = "".join(f"<traveller><ref>{i}</ref></traveller>" for i in range(1, adt + 1))
    body = (f'<Fare_MasterPricerTravelBoardSearch xmlns="{MP_NS}">'
            f"<numberOfUnit><unitNumberDetail><numberOfUnits>{adt}</numberOfUnits><typeOfUnit>PX</typeOfUnit></unitNumberDetail>"
            f"<unitNumberDetail><numberOfUnits>{max_rec}</numberOfUnits><typeOfUnit>RC</typeOfUnit></unitNumberDetail>"
            # MTK: 왕복(RT) 운임과 편도(OWO 가는 편/OWI 오는 편) 운임을 한 번에 조회 -> 편도+편도 결합은 서버에서 조합
            f"<unitNumberDetail><numberOfUnits>{max_rec * 3 // 5}</numberOfUnits><typeOfUnit>RT</typeOfUnit></unitNumberDetail>"
            f"<unitNumberDetail><numberOfUnits>{max_rec // 5}</numberOfUnits><typeOfUnit>OWO</typeOfUnit></unitNumberDetail>"
            f"<unitNumberDetail><numberOfUnits>{max_rec // 5}</numberOfUnits><typeOfUnit>OWI</typeOfUnit></unitNumberDetail></numberOfUnit>"
            f"<paxReference><ptc>ADT</ptc>{refs}</paxReference>"
            f"<fareOptions><pricingTickInfo><pricingTicketing><priceType>RP</priceType><priceType>RU</priceType>"
            f"<priceType>TAC</priceType><priceType>MTK</priceType></pricingTicketing></pricingTickInfo></fareOptions>"
            f"<travelFlightInfo><cabinId><cabin>{cabin}</cabin></cabinId></travelFlightInfo>"
            f"{itin(1, org, dst, dep)}{itin(2, dst, org, ret)}</Fare_MasterPricerTravelBoardSearch>")
    return wrap_envelope(header_xml(oid, user), body)


def wrap_envelope(header, body):
    return ('<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<soapenv:Header>{header}</soapenv:Header><soapenv:Body>{body}</soapenv:Body></soapenv:Envelope>')


def inject_header(rq, header):
    """RQ의 soapenv:Header 내용을 실제 인증 헤더로 교체(Header가 없으면 Envelope 바로 아래에 삽입)."""
    head = re.search(r"<(\w+:)?Header\b[^>]*>(.*?)</(\w+:)?Header>", rq, re.S)
    if head:
        return rq[:head.start(2)] + header + rq[head.end(2):]
    env = re.search(r"<(\w+:)?Envelope\b[^>]*>", rq)
    if not env:
        raise ValueError("RQ에 soapenv:Envelope 가 없습니다.")
    pre = env.group(1) or ""
    return rq[:env.end()] + f"<{pre}Header>{header}</{pre}Header>" + rq[env.end():]


def _post(action, xml, timeout=90):
    """SOAP 호출. (status, 응답문자열, 구간별 시간[ms]) 을 반환한다.

    구간: dns(이름 해석) / tcp(연결) / tls(핸드셰이크) / send(요청 전송) / wait(요청 전송 후 응답 첫 바이트가
    소켓에 도착하기까지 = Amadeus 처리 대기) / download(첫 바이트 도착 ~ 본문 끝까지 수신) / total. 프록시 환경변수가 있으면 구간 분해 없이 total 만 잰다.
    """
    data = xml.encode("utf-8")
    headers = {"Content-Type": "text/xml; charset=utf-8", "SOAPAction": ACTION_BASE + action}
    ms = lambda a, b: round((b - a) * 1000)
    t0 = time.perf_counter()
    if urllib.request.getproxies().get("https"):
        req = urllib.request.Request(ENDPOINT, data=data, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status, body = r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            status, body = e.code, e.read().decode("utf-8", "replace")
        return status, body, {"total": ms(t0, time.perf_counter()), "req_bytes": len(data), "rs_bytes": len(body.encode("utf-8"))}
    u = urllib.parse.urlsplit(ENDPOINT)
    https = u.scheme == "https"
    host, port = u.hostname, u.port or (443 if https else 80)
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    t1 = time.perf_counter()
    sock = socket.create_connection(infos[0][4][:2], timeout=timeout)
    t2 = time.perf_counter()
    if https:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
    t3 = time.perf_counter()
    conn = (http.client.HTTPSConnection if https else http.client.HTTPConnection)(host, port, timeout=timeout)
    conn.sock = sock  # 직접 연결한 소켓을 사용(연결/TLS 시간을 따로 재기 위함)
    try:
        conn.request("POST", u.path or "/", body=data, headers=headers)
        t4 = time.perf_counter()
        # 응답의 첫 바이트가 소켓에 도착할 때까지 대기(TLS 레코드 첫 바이트). 이후부터 본문 끝까지가 '응답수신'.
        if not select.select([sock], [], [], timeout)[0]:
            raise TimeoutError("Amadeus 응답 대기 시간 초과")
        t5 = time.perf_counter()
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", "replace")
        t6 = time.perf_counter()
        status = resp.status
    finally:
        conn.close()
    return status, body, {"dns": ms(t0, t1), "tcp": ms(t1, t2), "tls": ms(t2, t3), "send": ms(t3, t4),
                          "wait": ms(t4, t5), "download": ms(t5, t6), "total": ms(t0, t6),
                          "req_bytes": len(data), "rs_bytes": len(body.encode("utf-8"))}


def call_mp(rq, oid, user, pwd_b64):
    """RQ 전문을 실제 호출하고 (status, RS 문자열, 구간별 시간)을 반환. 세션 없이 호출마다 Nonce/Digest 로 인증한다."""
    ET.fromstring(rq)  # 형식 오류를 서버 호출 전에 검출
    nonce = os.urandom(16)
    created = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = header_xml(oid, user, base64.b64encode(nonce).decode(), password_digest(pwd_b64, nonce, created),
                        created, "urn:uuid:" + str(uuid.uuid4()))
    return _post(MP_ACTION, inject_header(rq, header))


def _fmt_dt(d, t):
    """ddmmyy + hhmm -> 'YYYY-MM-DD HH:MM'"""
    if not d or len(d) != 6:
        return ""
    s = f"20{d[4:6]}-{d[2:4]}-{d[0:2]}"
    return f"{s} {t[:2]}:{t[2:4]}" if t and len(t) >= 4 else s


def _date(d):
    return f"20{d[4:6]}-{d[2:4]}-{d[0:2]}" if d and len(d) == 6 else ""


def _time(t):
    return f"{t[:2]}:{t[2:4]}" if t and len(t) >= 4 else ""


def _elapsed(eft):
    """'0155' -> '1시간 55분'"""
    if not eft or len(eft) < 4 or not eft.isdigit():
        return ""
    h, m = int(eft[:-2]), int(eft[-2:])
    return (f"{h}시간 " if h else "") + (f"{m}분" if m else "") if (h or m) else ""


def parse_fares(rs_xml):
    """MP 응답에서 운임검색결과 화면용 데이터를 만든다.

    반환: {"currency": "KRW", "items": [{no, stock, price, tax, taxes, seats, legs:[...]}]}
    한 추천(recommendation)에 항공편 조합(segmentFlightRef)이 여러 개면 조합마다 1건씩 낸다.
    """
    root = ET.fromstring(rs_xml)
    kids = lambda e, n: [c for c in e if _local(c.tag) == n]
    kid = lambda e, n: (kids(e, n) or [None])[0]

    def val(e, n):
        c = kid(e, n) if e is not None else None
        return (c.text or "").strip() if c is not None else ""

    body = next((c[0] for c in root if _local(c.tag) == "Body" and len(c)), None)
    if body is None:
        return {"currency": "", "items": []}
    currency = ""
    for cr in kids(body, "conversionRate"):
        currency = next((val(d, "currency") for d in kids(cr, "conversionRateDetail") if val(d, "currency")), "")

    # 무료수하물: {번호: '20kg' | '2개'}
    bags = {}
    for sf in kids(body, "serviceFeesGrp"):
        for g in kids(sf, "freeBagAllowanceGrp"):
            bd = next((x for x in g.iter() if _local(x.tag) == "baggageDetails"), None)
            num = next((x.text for x in g.iter() if _local(x.tag) == "number"), "")
            if bd is not None:
                a, q = val(bd, "freeAllowance"), val(bd, "quantityCode")
                bags[num] = f"{a}kg" if q == "W" else (f"{a}개" if q == "N" else a)

    # flightIndex: {segRef: {proposalRef: (총소요, [flightInformation...])}}
    flights = {}
    for fi in kids(body, "flightIndex"):
        seg = val(kid(fi, "requestedSegmentRef"), "segRef")
        for g in kids(fi, "groupOfFlights"):
            pg = kid(g, "propFlightGrDetail")
            props = kids(pg, "flightProposal") if pg is not None else []
            ref = val(props[0], "ref") if props else ""
            eft = next((val(p, "ref") for p in props if val(p, "unitQualifier") == "EFT"), "")
            flights.setdefault(seg, {})[ref] = (eft, [kid(fd, "flightInformation") for fd in kids(g, "flightDetails")])

    def segment(fi, fare):
        loc = kids(fi, "location")
        pdt = kid(fi, "productDateTime")
        cid = kid(fi, "companyId")
        dd = val(pdt, "dateOfDeparture")
        return {"carrier": val(cid, "marketingCarrier"), "operating": val(cid, "operatingCarrier"),
                "flight": f"{val(cid, 'marketingCarrier')}{val(fi, 'flightOrtrainNumber')}",
                "aircraft": val(kid(fi, "productDetail"), "equipmentType"),
                "dep_airport": val(loc[0], "locationId"), "dep_terminal": val(loc[0], "terminal"),
                "arr_airport": val(loc[1], "locationId"), "arr_terminal": val(loc[1], "terminal"),
                "dep_date": _date(dd), "dep_time": _time(val(pdt, "timeOfDeparture")),
                "arr_date": _date(val(pdt, "dateOfArrival") or dd), "arr_time": _time(val(pdt, "timeOfArrival")),
                **fare}

    rows, ow_rows = [], []
    for rec in kids(body, "recommendation"):
        n = next((x.text for x in rec.iter() if _local(x.tag) == "number"), "")
        pfps = kids(rec, "paxFareProduct")
        pfp = next((p for p in pfps if any(_local(x.tag) == "ptc" and (x.text or "") == "ADT" for x in p.iter())),
                   pfps[0] if pfps else None)
        stock, price, tax, taxes, fares_by_seg = "", "", "", [], {}
        if pfp is not None:
            pd = kid(pfp, "paxFareDetail")
            if pd is not None:
                price, tax = val(pd, "totalFareAmount"), val(pd, "totalTaxAmount")
                for c in kids(pd, "codeShareDetails"):
                    if val(c, "transportStageQualifier") == "V":
                        stock = val(c, "company")
            for pt in kids(pfp, "passengerTaxDetails"):
                for t in kids(pt, "taxDetails"):
                    taxes.append({"type": val(t, "type"), "amount": val(t, "rate")})
            for fd in kids(pfp, "fareDetails"):
                seg = val(kid(fd, "segmentRef"), "segRef")
                lst = []
                for gf in kids(fd, "groupOfFares"):
                    pi = kid(gf, "productInformation")
                    cp = kid(pi, "cabinProduct") if pi is not None else None
                    fpd = kid(pi, "fareProductDetail") if pi is not None else None
                    lst.append({"cls": val(cp, "rbd"), "cabin": val(cp, "cabin"), "avl": val(cp, "avlStatus"),
                                "fare_basis": val(fpd, "fareBasis")})
                fares_by_seg[seg] = lst
        for sfr in kids(rec, "segmentFlightRef"):
            det = kids(sfr, "referencingDetail")
            refs = [val(r, "refNumber") for r in det if val(r, "refQualifier") == "S"]
            bag_refs = [val(r, "refNumber") for r in det if val(r, "refQualifier") == "B"]
            legs, seats = [], []
            # MTK 편도 추천: 운임이 한 여정(segRef)에만 있고 일정 참조도 1개 -> 해당 여정의 편도 운임
            ow_seg = next(iter(fares_by_seg)) if (len(flights) > 1 and len(refs) == 1 and len(fares_by_seg) == 1) else None
            for i, ref in (((int(ow_seg), refs[0]),) if ow_seg else enumerate(refs, start=1)):
                found = flights.get(str(i), {}).get(ref)
                if not found:
                    continue
                eft, infos = found
                fl = fares_by_seg.get(str(i), [])
                segs = [segment(fi, fl[k] if k < len(fl) else {"cls": "", "cabin": "", "avl": "", "fare_basis": ""})
                        for k, fi in enumerate(infos)]
                avls = [int(x["avl"]) for x in segs if x["avl"].isdigit()]
                if avls:
                    seats.append(min(avls))
                bref = bag_refs[0 if ow_seg else i - 1] if len(bag_refs) == len(refs) else (bag_refs[0] if bag_refs else "")
                a, b = segs[0], segs[-1]
                legs.append({
                    "route": " - ".join([a["dep_airport"]] + [x["arr_airport"] for x in segs]),
                    "dep": _fmt_dt(_ddmmyy(a["dep_date"]), a["dep_time"].replace(":", "")),
                    "arr": _fmt_dt(_ddmmyy(b["arr_date"]), b["arr_time"].replace(":", "")),
                    "dep_airport": a["dep_airport"], "dep_terminal": a["dep_terminal"], "dep_date": a["dep_date"], "dep_time": a["dep_time"],
                    "arr_airport": b["arr_airport"], "arr_terminal": b["arr_terminal"], "arr_date": b["arr_date"], "arr_time": b["arr_time"],
                    "flights": " / ".join(x["flight"] for x in segs),
                    "cls": "/".join(x["cls"] for x in segs if x["cls"]),
                    "duration": _elapsed(eft), "stops": len(segs) - 1,
                    "carriers": [a["carrier"]] + [x["carrier"] for x in segs[1:] if x["carrier"] != a["carrier"]],
                    "baggage": bags.get(bref, ""), "segments": segs})
            if legs:
                row = {"no": n, "stock": stock, "price": price, "tax": tax, "taxes": taxes,
                       "seats": min(seats) if seats else None, "legs": legs}
                if ow_seg:
                    ow_rows.append(dict(row, seg=int(ow_seg)))
                else:
                    rows.append(row)
    return {"currency": currency, "items": rows, "ow": ow_rows}


def _leg_key(l):
    return (l["flights"], l["dep_date"], l["dep_time"])


def combine_oneways(fares, ratio):
    """MTK 응답의 편도 운임(가는 편 + 오는 편)을 서로 다른 항공사끼리 결합해 왕복 요금으로 추가한다.

    결합 건수는 '전체(왕복+결합) 중 결합 비율이 ratio'가 되도록 맞추고(최대한 저렴한 순),
    이미 왕복 운임으로 나온 항공편 조합은 중복으로 넣지 않는다. 결합 요금 = 가는 편 편도 + 오는 편 편도.
    """
    items, ow = fares.get("items", []), fares.pop("ow", [])
    for it in items:
        it["mixed"] = len({l["carriers"][0] for l in it["legs"]}) > 1
    info = {"ratio": ratio, "added": 0, "mixed": sum(it["mixed"] for it in items), "total": len(items),
            "oneway": len(ow)}
    if not (0 < ratio < 0.5) or not ow:
        return info
    need = math.ceil(len(items) * ratio / (1 - ratio)) - info["mixed"]
    seen = {tuple(_leg_key(l) for l in it["legs"]) for it in items}
    outs = [x for x in ow if x["seg"] == 1]
    ins = [x for x in ow if x["seg"] == 2]
    cand = []
    for o in outs:
        for i in ins:
            if o["legs"][0]["carriers"][0] == i["legs"][0]["carriers"][0]:
                continue  # 같은 항공사는 왕복 운임이 따로 있으므로 결합 대상이 아님
            try:
                price, tax = float(o["price"]) + float(i["price"]), float(o["tax"] or 0) + float(i["tax"] or 0)
            except ValueError:
                continue
            key = (_leg_key(o["legs"][0]), _leg_key(i["legs"][0]))
            if key in seen:
                continue
            cand.append((price, key, o, i, tax))
    cand.sort(key=lambda c: c[0])
    for price, key, o, i, tax in cand:
        if info["added"] >= need:
            break
        if key in seen:
            continue
        seen.add(key)
        seats = [x for x in (o["seats"], i["seats"]) if x is not None]
        items.append({"no": f"{o['no']}+{i['no']}", "stock": f"{o['stock']}+{i['stock']}",
                      "price": str(int(price)) if price == int(price) else str(price),
                      "tax": str(int(tax)) if tax == int(tax) else str(tax), "taxes": o["taxes"] + i["taxes"],
                      "seats": min(seats) if seats else None, "legs": [o["legs"][0], i["legs"][0]],
                      "mixed": True, "combined": True})
        info["added"] += 1
    info["mixed"] += info["added"]
    info["total"] = len(items)
    return info


def _ddmmyy(iso):
    """'2027-02-25' -> '250227'"""
    return f"{iso[8:10]}{iso[5:7]}{iso[2:4]}" if iso else ""
