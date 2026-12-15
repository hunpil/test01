# MP Travelboard 테스트 웹페이지

Amadeus `Fare_MasterPricerTravelBoardSearch` 24_1 (SOAP Header 4.0 무세션 인증, WSAP 1ASIWIBETOP) 의 요청(RQ)/응답(RS)을 브라우저에서 확인하는 도구.

## 실행
```
AMADEUS_PWD_B64=<Base64 비밀번호> python mp_tester/server.py
# http://127.0.0.1:8080  (PORT 환경변수로 변경)
```
- 의존성 없음 (Python 3 표준 라이브러리). 선택: `AMADEUS_USER`(기본 WSTOPIBE), `AMADEUS_ENDPOINT`.
- 비밀번호는 서버 환경변수로만 사용하며 브라우저/로그/저장소에 노출되지 않는다.
# 1단계 : 파워쉘에서 실행 $env:AMADEUS_PWD_B64="<Base64 비밀번호>"; python mp_tester/server.py
# 2단계 : 브라우저에서 실행 http://127.0.0.1:8080 

## 사용법
- RQ 기본값: OID SELK13800, 왕복, SEL→OSA, 2027.2.25 출발 / 2027.2.27 귀국, 성인 1, Y 클래스. RQ는 자유롭게 수정 가능.
- RS는 비어 있고, **호출** 클릭 시 `Security_Authenticate → MP 호출 → Security_SignOut`을 수행해 응답 전문을 표시.
- RQ의 SOAP Header 4.0 헤더(WS-Addressing / WS-Security UsernameToken PasswordDigest / AMA_SecurityHostedUser)는 서버가 호출 시 Nonce·Digest·Created·OID로 채운다. 세션(Security_Authenticate/SignOut) 호출은 없다.

## 테스트
`python -I -m unittest discover -s tests`

## 타항공사 결합 요금 (MTK)
- 기본 RQ는 `priceType`에 `MTK`를 넣고 `RT`(왕복) / `OWO`(가는 편 편도) / `OWI`(오는 편 편도) 건수를 나눠 요청한다. **MP 1회 호출**로 왕복 운임과 편도 운임이 함께 온다.
- 서버가 편도 가는 편 + 편도 오는 편을 **서로 다른 항공사끼리** 합산해 결합 요금으로 추가한다. 결합 비율은 화면의 "타항공사 결합 %"(기본 20, 0이면 끔). 결합 요금은 별도 발권 합산 요금이다.
