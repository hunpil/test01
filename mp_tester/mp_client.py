"""Amadeus MasterPricerTravelBoardSearch 호출 로직 (인증 -> 검색 -> 로그아웃)."""
import os, re, base64, urllib.request, urllib.error
import xml.etree.ElementTree as ET

ENDPOINT = os.environ.get("AMADEUS_ENDPOINT", "https://nodeD1.production.webservices.amadeus.com")
WBS = "http://xml.amadeus.com/ws/2009/01/WBS_Session-2.0.xsd"
ACTION_BASE = "http://webservices.amadeus.com/1ASIWIBETOP/"
MP_ACTION = "FMPTBQ_13_3_1A"
DEFAULT_OID = "SELK13800"
DEFAULT_USER = "WSTOPIBE"


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _first_text(root, name):
    for e in root.iter():
        if _local(e.tag) == name:
            return e.text
    return None


def session_xml(sid="", seq="", tok=""):
    return (f"<wbs:Session><wbs:SessionId>{sid}</wbs:SessionId><wbs:SequenceNumber>{seq}</wbs:SequenceNumber>"
            f"<wbs:SecurityToken>{tok}</wbs:SecurityToken></wbs:Session>")


def build_default_rq(dep="250227", ret="270227", org="SEL", dst="OSA", adt=1, cabin="Y", max_rec=250):
    """기본 샘플 RQ. 날짜 형식 ddmmyy."""
    def itin(n, o, d, dt):
        return (f"<itinerary><requestedSegmentRef><segRef>{n}</segRef></requestedSegmentRef>"
                f"<departureLocalization><depMultiCity><locationId>{o}</locationId></depMultiCity></departureLocalization>"
                f"<arrivalLocalization><arrivalMultiCity><locationId>{d}</locationId></arrivalMultiCity></arrivalLocalization>"
                f"<timeDetails><firstDateTimeDetail><date>{dt}</date></firstDateTimeDetail></timeDetails></itinerary>")
    refs = "".join(f"<traveller><ref>{i}</ref></traveller>" for i in range(1, adt + 1))
    body = (f'<Fare_MasterPricerTravelBoardSearch xmlns="http://xml.amadeus.com/FMPTBQ_13_3_1A">'
            f"<numberOfUnit><unitNumberDetail><numberOfUnits>{adt}</numberOfUnits><typeOfUnit>PX</typeOfUnit></unitNumberDetail>"
            f"<unitNumberDetail><numberOfUnits>{max_rec}</numberOfUnits><typeOfUnit>RC</typeOfUnit></unitNumberDetail></numberOfUnit>"
            f"<paxReference><ptc>ADT</ptc>{refs}</paxReference>"
            f"<fareOptions><pricingTickInfo><pricingTicketing><priceType>RP</priceType><priceType>RU</priceType>"
            f"<priceType>TAC</priceType></pricingTicketing></pricingTickInfo></fareOptions>"
            f"<travelFlightInfo><cabinId><cabin>{cabin}</cabin></cabinId></travelFlightInfo>"
            f"{itin(1, org, dst, dep)}{itin(2, dst, org, ret)}</Fare_MasterPricerTravelBoardSearch>")
    return wrap_envelope(session_xml(), body)


def wrap_envelope(header, body):
    return ('<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
            f'xmlns:wbs="{WBS}"><soapenv:Header>{header}</soapenv:Header><soapenv:Body>{body}</soapenv:Body></soapenv:Envelope>')


def inject_session(rq, sid, seq, tok):
    """RQ의 wbs:Session 헤더를 실제 세션값으로 교체(없으면 Header에 삽입)."""
    sess = session_xml(sid, seq, tok)
    pat = re.compile(r"<(\w+:)?Session\b[^>]*?(/>|>.*?</(\w+:)?Session>)", re.S)
    head = re.search(r"<(\w+:)?Header\b[^>]*>(.*?)</(\w+:)?Header>", rq, re.S)
    if head and pat.search(head.group(2)):
        new_inner = pat.sub(sess, head.group(2), count=1)
        return rq[:head.start(2)] + new_inner + rq[head.end(2):]
    if head:
        return rq[:head.end(2)] + sess + rq[head.end(2):]
    raise ValueError("RQ에 soapenv:Header 가 없습니다.")


def _post(action, xml, timeout=90):
    req = urllib.request.Request(ENDPOINT, data=xml.encode("utf-8"), method="POST",
                                 headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": ACTION_BASE + action})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def authenticate(oid, user, pwd_b64):
    ln = len(base64.b64decode(pwd_b64))
    body = (f'<Security_Authenticate xmlns="http://xml.amadeus.com/VLSSLQ_06_1_1A"><userIdentifier><originIdentification>'
            f"<sourceOffice>{oid}</sourceOffice></originIdentification><originatorTypeCode>U</originatorTypeCode>"
            f"<originator>{user}</originator></userIdentifier><dutyCode><dutyCodeDetails><referenceQualifier>DUT</referenceQualifier>"
            f"<referenceIdentifier>SU</referenceIdentifier></dutyCodeDetails></dutyCode><systemDetails><organizationDetails>"
            f"<organizationId></organizationId></organizationDetails></systemDetails><passwordInfo><dataLength>{ln}</dataLength>"
            f"<dataType>E</dataType><binaryData>{pwd_b64}</binaryData></passwordInfo></Security_Authenticate>")
    status, text = _post("VLSSLQ_06_1_1A", wrap_envelope(session_xml(), body))
    root = ET.fromstring(text)
    sid, seq, tok = (_first_text(root, n) for n in ("SessionId", "SequenceNumber", "SecurityToken"))
    if not sid or any(_local(e.tag) == "applicationError" for e in root.iter()):
        raise RuntimeError(f"인증 실패: {_first_text(root, 'errorCode')} {_first_text(root, 'freeText')}")
    return sid, int(seq), tok


def sign_out(sid, seq, tok):
    body = '<Security_SignOut xmlns="http://xml.amadeus.com/VLSSOQ_04_1_1A"/>'
    return _post("VLSSOQ_04_1_1A", wrap_envelope(session_xml(sid, seq, tok), body))[1]


def call_mp(rq, oid, user, pwd_b64):
    """RQ 전문을 실제 호출하고 (status, RS 문자열)을 반환. 세션은 항상 로그아웃한다."""
    ET.fromstring(rq)  # 형식 오류를 서버 호출 전에 검출
    sid, seq, tok = authenticate(oid, user, pwd_b64)
    seq += 1
    try:
        status, rs = _post(MP_ACTION, inject_session(rq, sid, seq, tok))
        try:
            seq = int(_first_text(ET.fromstring(rs), "SequenceNumber") or seq)
        except ET.ParseError:
            pass
        return status, rs
    finally:
        try:
            sign_out(sid, seq + 1, tok)
        except Exception:
            pass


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

    rows = []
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
            for i, ref in enumerate(refs, start=1):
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
                bref = bag_refs[i - 1] if len(bag_refs) == len(refs) else (bag_refs[0] if bag_refs else "")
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
                rows.append({"no": n, "stock": stock, "price": price, "tax": tax, "taxes": taxes,
                             "seats": min(seats) if seats else None, "legs": legs})
    return {"currency": currency, "items": rows}


def _ddmmyy(iso):
    """'2027-02-25' -> '250227'"""
    return f"{iso[8:10]}{iso[5:7]}{iso[2:4]}" if iso else ""
