import json
import os
from pathlib import Path
from datetime import datetime, timedelta, timezone, date
from math import ceil
from threading import Lock
from time import sleep
import httpx
API = "https://partner-api.yclients.ru/api/v1"
CONFIG = Path(__file__).parent / "kompanii.json"
lock = Lock()

def otpr(path, params):
    token = os.environ.get("YCLIENTS_TOKEN")
    if not token:
        raise ValueError("Укажите токен YCLIENTS")
    headers = {"Authorization": "Bearer " + token,
               "Accept": "application/vnd.yclients.v2+json",
               "Content-Type": "application/json"}
    with lock:
        sleep(0.35)
        response = httpx.get(API + path, headers=headers,
                             params=params, timeout=10)
    response.raise_for_status()
    data = response.json()
    if not data.get("success"):
        raise ValueError("Ошибка запроса YCLIENTS")
    return data["data"]

def polych(ogr, ids=None):
    if ids == []:
        return []
    if not CONFIG.exists():
        raise ValueError("Создайте kompanii.json по примеру kompanii.example.json")
    with open(CONFIG, encoding="utf-8") as file:
        companies = json.load(file)
    if not companies:
        raise ValueError("Добавьте организации")
    today = datetime.now(timezone(timedelta(hours=3))).date()
    res = []
    if ids is None:
        zanatie = ogr["zanatie"].lower()
        city = ogr["city"].lower()
    for company in companies:
        companyid = company["companyid"]
        staffid = company["staffid"]
        serviceid = company["serviceid"]
        if companyid <= 0 or staffid <= 0 or serviceid <= 0:
            raise ValueError("Укажите реальные ID филиала, сотрудника и услуги")
        prefix = f"{companyid}|{staffid}|{serviceid}|"
        days = []
        if ids is not None:
            for slotid in ids:
                if slotid[:len(prefix)] == prefix:
                    parts = slotid.split("|")
                    if len(parts) != 5:
                        raise ValueError("Некорректный id записи")
                    day = date.fromisoformat(parts[3])
                    if day >= today and day not in days:
                        days.append(day)
        else:
            if city not in company["city"].lower():
                continue
            first = date.fromisoformat(ogr["datefrom"])
            last = date.fromisoformat(ogr["dateto"])
            if first < today:
                first = today
            while first <= last:
                days.append(first)
                first += timedelta(days=1)
        if not days:
            continue
        path = "/book_services/" + str(companyid)
        params = {"staff_id": staffid}
        services = otpr(path, params)
        service = None
        for item in services["services"]:
            if item["id"] == serviceid:
                service = item
                break
        if service is None:
            raise ValueError("Услуга не найдена в каталоге выбранного сотрудника")
        title = service["title"]
        price = service.get("price_max")
        if price is None or price <= 0:
            price = None
        else:
            price = ceil(price)
        if ids is None:
            if zanatie not in title.lower():
                continue
            if ogr["maxiprice"] != -1:
                if price is None or price > ogr["maxiprice"]:
                    continue
        for day in days:
            daystr = day.isoformat()
            path = f"/book_times/{companyid}/{staffid}/{daystr}"
            times = otpr(path, {"service_ids[]": serviceid})
            for item in times:
                slotid = prefix + daystr + "|" + item["time"]
                if ids is not None and slotid not in ids:
                    continue
                res.append({"id": slotid,
                            "provider": company["provider"],
                            "zanatie": title,
                            "city": company["city"],
                            "date": daystr,
                            "time": item["time"],
                            "price": price,
                            "pricefrom": service.get("price_min")})
    return res
