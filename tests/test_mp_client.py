import os, sys, unittest
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "mp_tester"))
import mp_client


class DefaultRq(unittest.TestCase):
    def test_default_values(self):
        rq = mp_client.build_default_rq()
        ET.fromstring(rq)
        for s in ("<locationId>SEL</locationId>", "<locationId>OSA</locationId>", "<date>250227</date>",
                  "<date>270227</date>", "<cabin>Y</cabin>", "<ptc>ADT</ptc>", "<numberOfUnits>1</numberOfUnits>"):
            self.assertIn(s, rq)
        self.assertEqual(rq.count("<itinerary>"), 2)  # 왕복

    def test_inject_header_replaces(self):
        out = mp_client.inject_header(mp_client.build_default_rq(), "<X>1</X>")
        self.assertIn("<X>1</X>", out)
        self.assertNotIn("UsernameToken", out)
        self.assertEqual(out.count("<soapenv:Header>"), 1)
        ET.fromstring(out)

    def test_inject_header_adds_when_missing(self):
        out = mp_client.inject_header('<e:Envelope xmlns:e="x"><e:Body/></e:Envelope>', "<X/>")
        self.assertIn("<e:Header><X/></e:Header>", out)
        ET.fromstring(out)

    def test_header4_stateless_and_version(self):
        rq = mp_client.build_default_rq()
        ET.fromstring(rq)
        self.assertIn('xmlns="http://xml.amadeus.com/FMPTBQ_24_1_1A"', rq)
        for s in ("UsernameToken", "PasswordDigest", "add:MessageID", 'PseudoCityCode="SELK13800"', "WSTOPIBE"):
            self.assertIn(s, rq)
        for s in ("Session", "Security_Authenticate", "wbs:"):
            self.assertNotIn(s, rq)
        self.assertIn("/1ASIWIBETOP", mp_client.ENDPOINT)
        self.assertEqual(mp_client.MP_ACTION, "FMPTBQ_24_1_1A")

    def test_password_digest(self):
        import base64, hashlib
        pw = base64.b64encode(b"secret").decode()
        nonce, created = b"0123456789abcdef", "2026-12-15T01:02:03Z"
        exp = base64.b64encode(hashlib.sha1(nonce + created.encode() + hashlib.sha1(b"secret").digest()).digest()).decode()
        self.assertEqual(mp_client.password_digest(pw, nonce, created), exp)


    def test_default_rq_mtk(self):
        rq = mp_client.build_default_rq()
        self.assertIn("<priceType>MTK</priceType>", rq)
        for t in ("RT", "OWO", "OWI"):
            self.assertIn(f"<typeOfUnit>{t}</typeOfUnit>", rq)
        self.assertIn("<numberOfUnits>150</numberOfUnits><typeOfUnit>RT</typeOfUnit>", rq)
        self.assertIn("<numberOfUnits>50</numberOfUnits><typeOfUnit>OWO</typeOfUnit>", rq)

    def test_combine_oneways(self):
        def leg(c, f):
            return {"carriers": [c], "flights": f, "dep_date": "d", "dep_time": "t"}

        def ow(seg, c, f, price):
            return {"no": f, "stock": c, "price": str(price), "tax": "1000", "taxes": [], "seats": 5, "seg": seg,
                    "legs": [leg(c, f)]}
        rt = [{"no": str(i), "stock": "KE", "price": "100", "tax": "0", "taxes": [], "seats": None,
               "legs": [leg("KE", f"KE{i}"), leg("KE", f"KE{i}b")]} for i in range(8)]
        fares = {"items": rt, "ow": [ow(1, "KE", "KE1", 50), ow(1, "7C", "7C1", 40), ow(2, "KE", "KE2", 60),
                                     ow(2, "7C", "7C2", 45), ow(2, "LJ", "LJ2", 30)]}
        info = mp_client.combine_oneways(fares, 0.2)
        # 8건의 20% -> 결합 2건 (전체 10건 중 2건)
        self.assertEqual((info["added"], info["total"], info["mixed"]), (2, 10, 2))
        added = fares["items"][-2:]
        self.assertTrue(all(i["mixed"] and i["combined"] for i in added))
        self.assertEqual(added[0]["price"], "70")  # 7C1(40)+LJ2(30) 가장 저렴한 서로 다른 항공사 조합
        self.assertNotIn("ow", fares)
        # 비율 0이거나 편도 없으면 추가 없음
        self.assertEqual(mp_client.combine_oneways({"items": rt, "ow": []}, 0.2)["added"], 0)
        self.assertEqual(mp_client.combine_oneways({"items": rt, "ow": [ow(1, "KE", "a", 1)]}, 0)["added"], 0)


SAMPLE_RS = (
    '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><R xmlns="x">'
    '<flightIndex><requestedSegmentRef><segRef>1</segRef></requestedSegmentRef><groupOfFlights>'
    '<propFlightGrDetail><flightProposal><ref>1</ref></flightProposal></propFlightGrDetail>'
    '<flightDetails><flightInformation><productDateTime><dateOfDeparture>250227</dateOfDeparture><timeOfDeparture>0900</timeOfDeparture>'
    '<dateOfArrival>250227</dateOfArrival><timeOfArrival>1100</timeOfArrival></productDateTime>'
    '<location><locationId>ICN</locationId></location><location><locationId>KIX</locationId></location>'
    '<companyId><marketingCarrier>KE</marketingCarrier></companyId><flightOrtrainNumber>723</flightOrtrainNumber>'
    '</flightInformation></flightDetails></groupOfFlights></flightIndex>'
    '<recommendation><itemNumber><itemNumberId><number>1</number></itemNumberId></itemNumber>'
    '<segmentFlightRef><referencingDetail><refQualifier>S</refQualifier><refNumber>1</refNumber></referencingDetail></segmentFlightRef>'
    '<paxFareProduct><paxFareDetail><totalFareAmount>351500</totalFareAmount>'
    '<codeShareDetails><transportStageQualifier>V</transportStageQualifier><company>KE</company></codeShareDetails></paxFareDetail>'
    '<paxReference><ptc>ADT</ptc></paxReference>'
    '<fareDetails><segmentRef><segRef>1</segRef></segmentRef><groupOfFares><productInformation><cabinProduct><rbd>Y</rbd></cabinProduct>'
    '</productInformation></groupOfFares></fareDetails></paxFareProduct></recommendation></R></s:Body></s:Envelope>')


class ParseFares(unittest.TestCase):
    def test_parse(self):
        rows = mp_client.parse_fares(SAMPLE_RS)["items"]
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["stock"], r["price"]), ("KE", "351500"))
        leg = r["legs"][0]
        self.assertEqual((leg["route"], leg["dep"], leg["arr"], leg["flights"], leg["cls"], leg["stops"]),
                         ("ICN - KIX", "2027-02-25 09:00", "2027-02-25 11:00", "KE723", "Y", 0))

    def test_fault_gives_empty(self):
        fault = '<s:Envelope xmlns:s="x"><s:Body><s:Fault><faultcode>c</faultcode></s:Fault></s:Body></s:Envelope>'
        self.assertEqual(mp_client.parse_fares(fault)["items"], [])


if __name__ == "__main__":
    unittest.main()
