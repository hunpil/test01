# MP Travelboard 테스트 웹페이지

Amadeus `Fare_MasterPricerTravelBoardSearch` 13_3 의 요청(RQ)/응답(RS)을 브라우저에서 확인하는 도구.

## 실행
```
AMADEUS_PWD_B64=<Base64 비밀번호> python mp_tester/server.py
# http://127.0.0.1:8080  (PORT 환경변수로 변경)
```
- 의존성 없음 (Python 3 표준 라이브러리). 선택: `AMADEUS_USER`(기본 WSTOPIBE), `AMADEUS_ENDPOINT`.
- 비밀번호는 서버 환경변수로만 사용하며 브라우저/로그/저장소에 노출되지 않는다.
# $env:AMADEUS_PWD_B64="UUMkVzV5VS1BZWFH"; python mp_tester/server.py


## 사용법
- RQ 기본값: OID SELK13800, 왕복, SEL→OSA, 2027.2.25 출발 / 2027.2.27 귀국, 성인 1, Y 클래스. RQ는 자유롭게 수정 가능.
- RS는 비어 있고, **호출** 클릭 시 `Security_Authenticate → MP 호출 → Security_SignOut`을 수행해 응답 전문을 표시.
- RQ의 `wbs:Session` 헤더는 서버가 호출 시 실제 세션값으로 채운다.

## 테스트
`python -I -m unittest discover -s tests`
