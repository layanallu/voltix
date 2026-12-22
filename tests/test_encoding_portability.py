"""Windows cp1252 regression: catalog fixtures always use explicit UTF-8."""
import json
import locale
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from voltix.store import Store, ROOT

class EncodingPortability(unittest.TestCase):
    def test_arabic_catalog_read_with_cp1252_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog=Path(tmp)/'catalog.json'
            catalog.write_bytes((ROOT/'data'/'catalog.json').read_bytes())
            # Emulate Windows' ANSI default: explicit UTF-8 code must be unaffected.
            with patch.object(locale, 'getencoding', return_value='cp1252'):
                store=Store(Path(tmp)/'store.sqlite', catalog)
                data=store.public_catalog()
                self.assertTrue(any('\u0600' <= c <= '\u06ff' for c in json.dumps(data, ensure_ascii=False)))
                raw=json.loads(catalog.read_text(encoding='utf-8'))
                raw['policies']['return_days']=7
                catalog.write_text(json.dumps(raw,ensure_ascii=False),encoding='utf-8')
                self.assertEqual(store.catalog().policies.return_days,7)

if __name__=='__main__':
    unittest.main()
