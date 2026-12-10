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

    def test_inject_session_replaces(self):
        out = mp_client.inject_session(mp_client.build_default_rq(), "SID", 2, "TOK")
        self.assertIn("<wbs:SessionId>SID</wbs:SessionId>", out)
        self.assertEqual(out.count("Session>"), 2)  # 열고 닫는 태그 1쌍만
        ET.fromstring(out)

    def test_inject_session_adds_when_missing(self):
        rq = ('<e:Envelope xmlns:e="x" xmlns:wbs="y"><e:Header></e:Header><e:Body/></e:Envelope>')
        self.assertIn("<wbs:SecurityToken>T</wbs:SecurityToken>", mp_client.inject_session(rq, "S", 2, "T"))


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
