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


if __name__ == "__main__":
    unittest.main()
