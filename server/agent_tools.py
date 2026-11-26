"""Mock business backend + tool schemas for function calling.

A voice agent that can't look anything up answers every question with
invented filler — which is what "reading off a script" actually is.
These tools ground the agent: it looks up REAL (mock) state and can act
on it. Swap this dict for a real CRM/orders API and the agent is live.
"""
import json

ORDERS = {
    "A112": {"item": "Nimbus Pro Mattress", "status": "in transit",
             "eta": "tomorrow by 6pm", "ordered_on": "Nov 24"},
    "A113": {"item": "Aurora Lamp", "status": "delivered",
             "delivered_on": "Nov 25"},
    "A114": {"item": "DeskStand Mini", "status": "processing",
             "eta": "Nov 29", "ordered_on": "Nov 26"},
}

STORE_INFO = {
    "support_hours": "9am to 9pm, all days",
    "warehouse_address": "PLOT 42, HOSUR ROAD, BENGALURU 560100",
    "support_email": "help@samvad-demo.in",
}


def _lookup(order_id: str) -> dict | None:
    return ORDERS.get(order_id.strip().upper())


def get_order_status(order_id: str) -> str:
    o = _lookup(order_id)
    if not o:
        return json.dumps({"error": f"no order found with id {order_id}"})
    return json.dumps({"order_id": order_id.strip().upper(), **o})


def cancel_order(order_id: str) -> str:
    o = _lookup(order_id)
    if not o:
        return json.dumps({"error": f"no order found with id {order_id}"})
    if o["status"] == "delivered":
        return json.dumps({"error": "order already delivered — offer a refund instead"})
    o["status"] = "cancelled"
    return json.dumps({"order_id": order_id.strip().upper(),
                       "result": "cancelled successfully"})


def initiate_refund(order_id: str, reason: str = "") -> str:
    o = _lookup(order_id)
    if not o:
        return json.dumps({"error": f"no order found with id {order_id}"})
    o["status"] = "refund initiated"
    return json.dumps({"order_id": order_id.strip().upper(),
                       "result": "refund initiated",
                       "timeline": "3-5 business days",
                       "reason": reason or "not stated"})


def get_store_info() -> str:
    return json.dumps(STORE_INFO)


TOOLS = [
    {"type": "function", "function": {
        "name": "get_order_status",
        "description": "Get the current status, item and delivery ETA for an order id",
        "parameters": {"type": "object",
                       "properties": {"order_id": {"type": "string"}},
                       "required": ["order_id"]}}},
    {"type": "function", "function": {
        "name": "cancel_order",
        "description": "Cancel an order that has not been delivered yet",
        "parameters": {"type": "object",
                       "properties": {"order_id": {"type": "string"}},
                       "required": ["order_id"]}}},
    {"type": "function", "function": {
        "name": "initiate_refund",
        "description": "Start a refund for an order (delivered or not)",
        "parameters": {"type": "object",
                       "properties": {"order_id": {"type": "string"},
                                      "reason": {"type": "string"}},
                       "required": ["order_id"]}}},
    {"type": "function", "function": {
        "name": "get_store_info",
        "description": "Support hours, warehouse address and support email",
        "parameters": {"type": "object", "properties": {}}}},
]

EXECUTORS = {
    "get_order_status": lambda args: get_order_status(args.get("order_id", "")),
    "cancel_order": lambda args: cancel_order(args.get("order_id", "")),
    "initiate_refund": lambda args: initiate_refund(args.get("order_id", ""),
                                                    args.get("reason", "")),
    "get_store_info": lambda args: get_store_info(),
}


def execute(name: str, arguments: str) -> str:
    fn = EXECUTORS.get(name)
    if not fn:
        return json.dumps({"error": f"unknown tool {name}"})
    try:
        return fn(json.loads(arguments or "{}"))
    except Exception as e:  # malformed args must not kill the call
        return json.dumps({"error": str(e)[:200]})
