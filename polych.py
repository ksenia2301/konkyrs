import json
from pathlib import Path
BASE = Path(__file__).parent
DATA = BASE / "zapisi.json"

def polych(ogr, ids=None):
    with open(DATA, encoding="utf-8") as file:
        slots = json.load(file)
    res = []
    for slot in slots:
        if ids is not None:
            if slot["id"] in ids:
                res.append(slot)
            continue
        if ogr["zanatie"].lower() not in slot["zanatie"].lower():
            continue
        if ogr["city"].lower() not in slot["city"].lower():
            continue
        if not ogr["datefrom"] <= slot["date"] <= ogr["dateto"]:
            continue
        if ogr["maxiprice"] != -1:
            if slot["price"] is None or slot["price"] > ogr["maxiprice"]:
                continue
        res.append(slot)
    return res
