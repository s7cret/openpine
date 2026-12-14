"""Verify optional arguments independently of per-overload metadata."""
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from tests.test_trading_data import SavedSession
from tests.test_trading_strategy import market


class OptionalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def check(self, version, body, expected):
        p = self.s.compile(f'//@version={version}\nindicator("Options")\n'+body)
        result = self.s.execute(p, data=market([101.25,102.25]))
        self.assertEqual(tuple(line.values[0] for line in result.outputs), expected)

    def test_round_precision_switches_signature(self):
        for v in (5,6):
            self.check(v, '''n=input.float(1.25)
plot(math.round(1.25))
plot(math.round(1.25,precision=1))
plot(math.round(n,1))
plot(math.round(1.25*timeframe.multiplier,1))
plot(math.round(close,1))''',(1,1.3,1.3,1.3,101.3))

    def test_numeric_and_color_nz_defaults(self):
        self.check(6, '''plot(nz(int(na)))
plot(nz(float(na)))
plot(nz(color(na)) == #00000000 ? 1 : 0)
plot(nz(int(close[1])))
plot(nz(close[1]))
plot(nz(close>0?color(na):color.red) == #00000000 ? 1 : 0)
plot(nz(int(close[1]),7))
plot(nz(close[1],1.5))
plot(nz(color(na),color.red)==color.red?1:0)''',(0,0,1,0,0,1,7,1.5,1))

    def test_session_and_timezone_omission(self):
        self.check(6, '''plot(time("1"))
plot(time("1","0000-0000"))
plot(time("1","0000-0000","UTC"))
plot(time_close("1"))
plot(time_close("1","0000-0000"))
plot(time_close("1","0000-0000","UTC"))
plot(dayofmonth(time))
plot(dayofmonth(time,"UTC-5"))
plot(dayofweek(time))
plot(dayofweek(time,"UTC-5"))
plot(weekofyear(time))
plot(weekofyear(time,"UTC"))''',(0,0,0,60000,60000,60000,1,31,5,4,1,1))
        for name in ('time','time_close'):
            with self.assertRaises(OpenPineError):
                self.s.compile(f'//@version=6\nindicator("T")\nplot({name}("1",timezone="UTC"))')
