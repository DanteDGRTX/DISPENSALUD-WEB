"""Opt-in stock estimates from new, armed hand-entry edges; never clinical intake."""
from copy import deepcopy

CAPABILITY = "HAND_ACCESS_ESTIMATE"


def inventory(device, capabilities):
    return [{"slot": index, "stock": slot.get("stock", 0), "threshold": slot.get("threshold", 3),
             "units": slot.get("units", 1), "decrementOnAccess": slot.get("decrementOnAccess", False),
             "stockMode": slot.get("stockMode", "SCHEDULED_ACCESS"), "stockSetAt": slot.get("stockSetAt", 0),
             "lowStock": bool(slot.get("treatmentId") and slot.get("stock", 0) <= slot.get("threshold", 3)),
             "handAccessSupported": CAPABILITY in capabilities}
            for index, slot in enumerate(device["slots"], 1)]


def apply(event, device, runtime, message, now):
    """Called only for an unseen hardware event inside the exchange transaction."""
    result = {"stockApplied": False, "stockReviewRequired": False, "estimatedUnits": 0}
    if event["kind"] != "SENSOR_CHANGED":
        return result, None
    slot = device["slots"][event["slot"] - 1]
    if slot.get("stockMode", "SCHEDULED_ACCESS") != "HAND_ACCESS" or not slot.get("decrementOnAccess"):
        return result, None
    edges = runtime.setdefault("handStockEdges", {})
    previous = edges.get(str(event["slot"]), {})
    if previous.get("bootId") != message["bootId"]:
        previous = {"bootId": message["bootId"], "sequence": 0, "armed": False}
    if CAPABILITY not in message["capabilities"] or event["bootId"] != message["bootId"]:
        result["stockReviewRequired"] = event["value"]
        return result, None
    if event["sequence"] <= previous["sequence"]:
        result["stockReviewRequired"] = event["value"]
        return result, None
    armed = previous["armed"]
    testing = event["source"] != "IDLE"
    edges[str(event["slot"])] = {"bootId": message["bootId"], "sequence": event["sequence"],
                                 "armed": not testing and not event["value"]}
    if testing or not event["value"]:
        return result, None
    observed = event["observedAt"]
    valid = (armed and observed is not None and observed >= slot.get("stockSetAt", 0)
             and bool(slot.get("treatmentId")) and slot.get("units", 1) == 1)
    if not valid or slot["stock"] == 0:
        result["stockReviewRequired"] = True
        return result, None
    before = slot["stock"]
    slot["stock"] = max(0, before - 1)
    result.update(stockApplied=True, estimatedUnits=1, meaning="ESTIMATED_HAND_REMOVAL")
    ledger = {"kind": "ESTIMATED_HAND_REMOVAL", "before": before, "after": slot["stock"], "units": 1,
              "at": now, "observedAt": observed, "slot": event["slot"],
              "patientId": slot.get("patientId"), "treatmentId": slot.get("treatmentId")}
    return result, deepcopy(ledger)
