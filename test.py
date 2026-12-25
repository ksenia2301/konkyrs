import json
import os
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import server
import yclients
import polych

def slot(day, time, price, serviceid=3):
    return {"id": f"1|2|{serviceid}|{day}|{time}",
            "provider": "Тестовый филиал",
            "zanatie": "Маникюр",
            "city": "Москва",
            "date": day,
            "time": time,
            "price": price,
            "pricefrom": price}

class Tests(unittest.TestCase):

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.day = (server.now().date() + timedelta(days=1)).isoformat()
        p = patch.object(server, "WATCHES", Path(self.temp.name) / "watches.json")
        p.start()
        self.addCleanup(p.stop)

    def test_search(self):
        a = slot(self.day, "10:00", 1500)
        b = slot(self.day, "12:00", 1000)
        c = slot(self.day, "09:00", 500)
        with patch.object(server, "polych", return_value=[b, c, a]):
            res = server.search(self.day, self.day, timee="10:00")
            self.assertEqual(res["results"], [a, b])
            res = server.search(self.day, self.day, timee="10:00", sortby="cheapest")
            self.assertEqual(res["results"], [b, a])

    def test_empty(self):
        with patch.object(server, "polych", return_value=[]):
            self.assertEqual(server.search(self.day, self.day), {"results": []})
            self.assertEqual(server.cheaperandearlier([]),
                             {"results": [], "cheapest": None, "earliest": None})

    def test_past(self):
        yesterday = (server.now().date() - timedelta(days=1)).isoformat()
        a = slot(yesterday, "23:59", 1000)
        b = slot(self.day, "12:00", 1500)
        with patch.object(server, "polych", return_value=[a, b]):
            self.assertEqual(server.search(yesterday, self.day)["results"], [b])

    def test_invalid(self):
        with patch.object(server, "polych") as api:
            with self.assertRaises(ValueError):
                server.search(self.day, self.day, timee="19:00", timel="10:00")
            with self.assertRaises(ValueError):
                server.search(self.day, self.day, maxiprice=-2)
            with self.assertRaises(ValueError):
                server.search(self.day, self.day, sortby="wrong")
            api.assert_not_called()

    def test_compare(self):
        a = slot(self.day, "10:00", None)
        b = slot(self.day, "11:00", 1500)
        c = slot(self.day, "12:00", 900)
        with patch.object(server, "polych", return_value=[b, c, a]):
            res = server.cheaperandearlier([a["id"], b["id"], c["id"]])
            self.assertEqual(res["earliest"], a)
            self.assertEqual(res["cheapest"], c)

    def test_watches(self):
        a = slot(self.day, "10:00", 1500)
        b = slot(self.day, "12:00", 900)
        with patch.object(server, "polych", side_effect=[[a], [a, b], [a, b], [a], [a, b]]):
            result = server.new(self.day, self.day, zanatie="Маникюр")
            watchid = result["watchid"]
            self.assertEqual(result["existingmatches"], 1)
            self.assertEqual(server.show()["watches"][0]["z"], [a["id"]])
            self.assertEqual(server.checknew(watchid)["newappointments"], [b])
            self.assertEqual(server.checknew(watchid)["newappointments"], [])
            self.assertEqual(server.checknew(watchid)["newappointments"], [])
            self.assertEqual(server.checknew(watchid)["newappointments"], [b])
            self.assertEqual(server.remove(watchid), {"deleted": True})
            self.assertEqual(server.remove(watchid), {"deleted": False})
            self.assertEqual(server.show()["watches"], [])

    def test_demo_filters(self):
        data = Path(self.temp.name) / "zapisi.json"
        a = slot(self.day, "10:00", 1500)
        b = slot(self.day, "12:00", 900)
        c = slot(self.day, "16:00", 800, 4)
        c["zanatie"] = "Стрижка"
        data.write_text(json.dumps([a, b, c]), encoding="utf-8")
        ogr = server.ogran("МАНИКЮР", "МОСКВА", self.day, self.day,
                          "00:00", "23:59", 1000)
        with patch.object(polych, "DATA", data):
            self.assertEqual(polych.polych(ogr), [b])
            self.assertEqual(polych.polych(None, [a["id"]]), [a])
            self.assertEqual(polych.polych(None, []), [])
            ogr["city"] = "Казань"
            self.assertEqual(polych.polych(ogr), [])

    def test_demo_watches(self):
        data = Path(self.temp.name) / "zapisi.json"
        a = slot(self.day, "10:00", 1500)
        b = slot(self.day, "12:00", 900)
        data.write_text(json.dumps([a]), encoding="utf-8")
        with patch.object(polych, "DATA", data):
            with patch.object(server, "polych", polych.polych):
                result = server.new(self.day, self.day, zanatie="Маникюр")
                self.assertEqual(result["existingmatches"], 1)
                data.write_text(json.dumps([a, b]), encoding="utf-8")
                self.assertEqual(server.checknew(result["watchid"])["newappointments"], [b])
                self.assertEqual(server.checknew(result["watchid"])["newappointments"], [])
                self.assertEqual(server.remove(result["watchid"]), {"deleted": True})

    def test_request(self):
        response = Mock()
        response.json.return_value = {"success": True, "data": ["ok"]}
        with patch.dict(os.environ, {"YCLIENTS_TOKEN": "test-token"}):
            with patch.object(yclients, "sleep"):
                with patch.object(yclients.httpx, "get", return_value=response) as get:
                    self.assertEqual(yclients.otpr("/test", {"a": 1}), ["ok"])
                    self.assertEqual(get.call_args.args[0], yclients.API + "/test")
                    self.assertEqual(get.call_args.kwargs["headers"]["Authorization"],
                                     "Bearer test-token")
                    response.raise_for_status.assert_called_once()
        with patch.dict(os.environ, {"YCLIENTS_TOKEN": ""}):
            with self.assertRaises(ValueError):
                yclients.otpr("/test", {})

    def test_api_filters(self):
        config = Path(self.temp.name) / "kompanii.json"
        config.write_text(json.dumps([{"companyid": 1, "staffid": 2,
                                      "serviceid": 3, "provider": "Салон",
                                      "city": "Москва"}]), encoding="utf-8")
        services = {"services": [{"id": 3, "title": "Маникюр",
                                  "price_min": 900, "price_max": 1000}]}
        times = [{"time": "10:00"}, {"time": "12:00"}]
        ogr = server.ogran("МАНИКЮР", "МОСКВА", self.day, self.day,
                          "00:00", "23:59", 1000)
        with patch.object(yclients, "CONFIG", config):
            with patch.object(yclients, "otpr", side_effect=[services, times]) as api:
                res = yclients.polych(ogr)
                self.assertEqual(len(res), 2)
                self.assertEqual(res[0]["price"], 1000)
                self.assertEqual(api.call_args_list[1].args,
                                 (f"/book_times/1/2/{self.day}", {"service_ids[]": 3}))
            ogr["maxiprice"] = 999
            with patch.object(yclients, "otpr", return_value=services) as api:
                self.assertEqual(yclients.polych(ogr), [])
                self.assertEqual(api.call_count, 1)
            with patch.object(yclients, "otpr", side_effect=[services, times]):
                res = yclients.polych(None, [f"1|2|3|{self.day}|12:00"])
                self.assertEqual(len(res), 1)
                self.assertEqual(res[0]["time"], "12:00")
            ogr["city"] = "Владивосток"
            with patch.object(yclients, "otpr") as api:
                self.assertEqual(yclients.polych(ogr), [])
                api.assert_not_called()

if __name__ == "__main__":
    unittest.main()
