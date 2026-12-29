import unittest
from install_neotraining import (
    rows, row_block, set_field, ensure_response, ensure_treasure, register_mod
)


def table(table_name, ident, **cols):
    fields = {"id": ident} | cols
    return ("<table name=\"" + table_name + "\">" +
            "".join(f'<column name="{k}">{v}</column>' for k,v in fields.items()) +
            "</table>").encode()


def doc(*blocks):
    return b"<pma_xml_export><database>" + b"".join(blocks) + b"</database></pma_xml_export>"


class CompatibilityTests(unittest.TestCase):
    def test_preserve_existing_response_tokens_and_gates(self):
        r = table("encounters", "1500", aResponses="90.20x1=1883x1x0x0x0,=1500x1x0x0x0",
                  aPreConditions="-551")
        new = ensure_response(r,"90.23","TRN:3000","1500")
        self.assertEqual(rows(doc(new))[("encounters","1500")]["aPreConditions"], "-551")
        self.assertEqual(rows(doc(new))[("encounters","1500")]["aResponses"],
                         "90.20x1=1883x1x0x0x0,90.23x1=TRN:3000x1x0x0x0,=1500x1x0x0x0")
        self.assertEqual(ensure_response(new,"90.23","TRN:3000","1500"),new)

    def test_conflict_refused(self):
        r = table("encounters", "1500", aResponses="90.23x1=9999x1x0x0x0,=1500x1x0x0x0")
        with self.assertRaises(ValueError):
            ensure_response(r,"90.23","TRN:3000","1500")

    def test_preserve_duplicate_unrelated_rows(self):
        a,b = table("encounters","1405",strName="first"),table("encounters","1405",strName="second")
        t = table("encounters","1500",aResponses="=1500x1x0x0x0")
        original=doc(a,b,t)
        result=original.replace(t,ensure_response(t,"90.23","TRN:3000","1500"))
        self.assertEqual(rows(result)[("encounters","1405")]["strName"],"first")
        self.assertEqual(rows(result)[("encounters","1405",2)]["strName"],"second")
        with self.assertRaises(ValueError):
            row_block(original,"encounters","1405")

    def test_treasure_both_tokens(self):
        original=doc(table("treasuretable","562",aTreasures="90.20x1x1"))
        new=ensure_treasure(original,"562","90.23")
        self.assertEqual(rows(new)[("treasuretable","562")]["aTreasures"],"90.20x1x1,90.23x1x1")
        self.assertEqual(ensure_treasure(new,"562","90.23"),new)

    def test_mod_order(self):
        original=(b"nRows=2\r\n&strModName0=NSE&strModURL0=Mods/NeoScavExtended/NSExtended\r\n"
                  b"&strModName1=0&strModURL1=Mods/NeoScavExtended/NSEoverride\r\n"
                  b"&strModName2=NSEtT&strModURL2=Mods/NeoScavExtended/NSEtestTools\r\n")
        new=register_mod(original)
        self.assertIn(b"nRows=3",new)
        self.assertIn(b"&strModName1=TRN&strModURL1=Mods/NeoScavExtended/TrainingMod",new)
        self.assertIn(b"&strModName2=0",new)
        self.assertIn(b"&strModName3=NSEtT",new)
        self.assertEqual(register_mod(new),new)
        with self.assertRaises(ValueError):
            register_mod(new.replace(b"strModName1=TRN",b"strModName1=Other"))


if __name__ == "__main__":
    unittest.main()
