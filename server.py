import json
import os
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from threading import Lock
from mcp.server.fastmcp import FastMCP
real = os.environ.get("USE_YCLIENTS") == "1"
if real:
    from yclients import polych
else:
    from polych import polych
BASE = Path(__file__).parent
WATCHES = BASE / ("realwatches.json" if real else "demowatches.json")
http = True
mcp = FastMCP("Appointment Hunter", host="127.0.0.1", port=8000)
lock = Lock()

def now():
    return datetime.now(timezone(timedelta(hours=3)))

def readjson():
    if not WATCHES.exists():
        return {"nextid": 1, "watches": []}
    with open(WATCHES, encoding="utf-8") as file:
        return json.load(file)

def savejson(data):
    temp = WATCHES.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=4)
    temp.replace(WATCHES)

def ogran(zanatie, city, datefrom, dateto, timee, timel, maxiprice):
    datefrom = str(date.fromisoformat(datefrom))
    dateto = str(date.fromisoformat(dateto))
    timee = datetime.strptime(timee, "%H:%M").strftime("%H:%M")
    timel = datetime.strptime(timel, "%H:%M").strftime("%H:%M")
    if datefrom > dateto or timee > timel or maxiprice < -1:
        raise ValueError("Неправильные границы поиска")
    return {"zanatie": zanatie.strip(),
            "city": city.strip(),
            "datefrom": datefrom,
            "dateto": dateto,
            "timee": timee,
            "timel": timel,
            "maxiprice": maxiprice}

def us(ogr):
    slots = polych(ogr)
    res = []
    actual = now().strftime("%Y-%m-%d %H:%M")
    for slot in slots:
        if timeanddata(slot) <= actual:
            continue
        if not ogr["timee"] <= slot["time"] <= ogr["timel"]:
            continue
        res.append(slot)
    return res

def price(slot):
    if slot["price"] is None:
        return float("inf")
    return slot["price"]

def timeanddata(slot):
    return slot["date"] + " " + slot["time"]

@mcp.tool()
def search(datefrom: str, dateto: str, zanatie: str = "",
           city: str = "", timee: str = "00:00",
           timel: str = "23:59", maxiprice: int = -1,
           sortby: str = "earliest") -> dict:
    ogr = ogran(zanatie, city, datefrom, dateto, timee,
                timel, maxiprice)
    if sortby not in ("earliest", "cheapest"):
        raise ValueError("sortby: earliest или cheapest")
    res = us(ogr)
    if sortby == "cheapest":
        res.sort(key=price)
    else:
        res.sort(key=timeanddata)
    return {"results": res}

@mcp.tool()
def cheaperandearlier(ids: list[str]) -> dict:
    slots = polych(None, ids)
    res = []
    actual = now().strftime("%Y-%m-%d %H:%M")
    for slot in slots:
        if timeanddata(slot) > actual:
            res.append(slot)
    zn = [slot for slot in res if slot["price"] is not None]
    deshe = min(zn, key=price, default=None)
    time = min(res, key=timeanddata, default=None)
    return {"results": res,
            "cheapest": deshe, "earliest": time}

@mcp.tool()
def new(datefrom: str, dateto: str, zanatie: str = "",
        city: str = "", timee: str = "00:00",
        timel: str = "23:59", maxiprice: int = -1) -> dict:
    ogr = ogran(zanatie, city, datefrom, dateto, timee,
                timel, maxiprice)
    z = []
    for slot in us(ogr):
        z.append(slot["id"])
    with lock:
        data = readjson()
        watch = {"id": data["nextid"], "ogr": ogr, "z": z}
        data["watches"].append(watch)
        data["nextid"] += 1
        savejson(data)
    return {"watchid": watch["id"], "existingmatches": len(z)}

def sravn(watch):
    actual = []
    res = []
    for slot in us(watch["ogr"]):
        actual.append(slot["id"])
        if slot["id"] not in watch["z"]:
            res.append(slot)
    watch["z"] = actual
    return res

@mcp.tool()
def checknew(watchid: int = 0) -> dict:
    nsob = []
    with lock:
        data = readjson()
        for watch in data["watches"]:
            if watchid != 0 and watch["id"] != watchid:
                continue
            nsob.extend(sravn(watch))
        savejson(data)
    return {"newappointments": nsob}

@mcp.tool()
def show() -> dict:
    with lock:
        data = readjson()
    return {"watches": data["watches"]}

@mcp.tool()
def remove(watchid: int) -> dict:
    with lock:
        data = readjson()
        for watch in data["watches"]:
            if watch["id"] == watchid:
                data["watches"].remove(watch)
                savejson(data)
                return {"deleted": True}
    return {"deleted": False}
if __name__ == "__main__":
    if http:
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
