"""Isolated TALK fixtures. No provider calls or live dialing."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from admin.policies import policy_center as c
from phone.inbound import demo_shops as demo
from phone.kat import kat_phone as kat
from service.quality_release import simulate_turn


class DemoStoreTest(unittest.TestCase):
    def test_standalone_catalog(self):
        source=(Path(__file__).resolve().parents[1]/'talk/stores/shops.js').read_text('utf8')
        rows=re.findall(r"\['([^']+)','([a-z]+)',(?:true|false),\d+,\d+,\d+,'([^']+)','([^']+)','([^']+)'",source)
        self.assertEqual(len(rows),13)
        cats=dict(hair='미용실',food='음식점',cafe='카페',park='주차장',clinic='병원')
        self.assertEqual([(n,cats[k],a,b,d) for n,k,a,b,d in rows],[r[1:6] for r in demo.STORES])
        self.assertEqual(len({s[0] for s in demo.STORES}),13)

    def test_real_routing_all(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, \
                patch.object(c,'DB',Path(folder)/'center'),patch.object(demo,'development',return_value=True):
            cfg=c.sqlstore.target(c.DB)
            self.assertTrue(not cfg or cfg['database'].startswith('chqa_'))
            mapping=demo.seed()
            self.assertEqual(demo.seed(),mapping)
            self.assertEqual(len(set(m['project'] for m in mapping.values())),13)
            failures=[]
            for store in demo.STORES:
                code,name,category=store[:3]
                match=kat.service(code)
                self.assertEqual(match['project'],mapping[code]['project'])
                call=match['call']
                self.assertIn(name,call.p['greeting'])
                from copy import deepcopy
                for i,q in enumerate(demo.questions(category)):
                    answer,plan=simulate_turn(deepcopy(call),q,True)
                    if demo.facts(store)[i] not in answer:
                        failures.append((code,q,answer,plan))
            self.assertFalse(failures, failures[:6])

    def test_no_prod_seed(self):
        with patch.dict('os.environ',CG_DB_NAME='callharu',CALLHARU_ENV='prod'):
            with self.assertRaises(RuntimeError):
                demo.seed()
