from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from validate_rules import classical, domain, pattern_overlap, read_entries


class ValidatorTests(unittest.TestCase):
    def test_classical_logic(self):
        result = classical("AND,((NETWORK,TCP),(IP-CIDR6,2001:db8::/32,no-resolve),(DST-PORT,443/2197/5223))")
        self.assertEqual(result[0], "AND")
        self.assertEqual(len(result[1]), 3)
        self.assertEqual(result[1][1], ("IP-CIDR6", "2001:db8::/32", "no-resolve"))
        for bad in ("AND,((NETWORK,UDP))", "AND,((NETWORK,UDP),(DST-PORT,123)", "AND,((NETWORK,UDP),DST-PORT,123)", "NETWORK,ICMP"):
            with self.subTest(rule=bad), self.assertRaises(ValueError):
                classical(bad)

    def test_strict_cidr_and_port(self):
        for bad in ("IP-CIDR,1.2.3.4/24", "IP-CIDR6,1.2.3.4/32",
                    "IP-CIDR,1.2.3.4", "DST-PORT,65536", "SRC-PORT,20-10"):
            with self.subTest(rule=bad), self.assertRaises(ValueError):
                classical(bad)

    def test_duplicate_case_and_comments(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.list"
            path.write_text("# ignored\nDOMAIN-SUFFIX,Example.COM\nDOMAIN-SUFFIX,example.com\n")
            errors = []
            self.assertEqual(len(read_entries(path, classical, errors)), 2)
            self.assertEqual(len(errors), 1)
            self.assertIn("duplicate", errors[0])

    def test_fake_ip_patterns(self):
        self.assertEqual(domain("+.STUN.*.CN", wild=True), "+.stun.*.cn")
        with self.assertRaises(ValueError):
            domain("Mijia Cloud", wild=True)
        self.assertEqual(pattern_overlap("ntp.tencent.com", "ntp.*.com"), "ntp.tencent.com")
        self.assertEqual(pattern_overlap("+.cn.pool.ntp.org", "+.pool.ntp.org"), "cn.pool.ntp.org")
        self.assertEqual(pattern_overlap("alibaba.cdn.steampipe.steamcontent.com", "+.steamcontent.com"),
                         "alibaba.cdn.steampipe.steamcontent.com")
        self.assertIsNone(pattern_overlap("*.example.com", "deep.sub.example.com"))
        self.assertIsNone(pattern_overlap("+.example.com", "+.notexample.com"))
        self.assertIsNone(pattern_overlap("*", "www.example.com"))


if __name__ == "__main__":
    unittest.main()
