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


def build_default_rq(dep="250227", ret="270227", org="SEL", dst="OSA", adt=1, cabin="Y", max_rec=20):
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
