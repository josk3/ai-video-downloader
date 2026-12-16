"""离线测试：只模拟 Stripe 托管收银台，使用临时数据库和本地测试密钥。"""
import hmac
import json
import os
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

import stripe
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api_auth
import api_payment
import database


def test_payment_offline():
    app = FastAPI()
    app.include_router(api_auth.router)
    app.include_router(api_payment.router)
    checkout = SimpleNamespace(id="cs_test_offline", url="https://example.invalid/checkout")
    secret = "whsec_offline"
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(database, "DB_PATH", os.path.join(tmp, "test.db")),
        patch.dict(os.environ, STRIPE_SECRET_KEY="sk_test_offline", STRIPE_PRICE_ID_MONTHLY="price_offline", STRIPE_WEBHOOK_SECRET=secret),
        patch.object(stripe, "api_key", None),
        patch.object(stripe.checkout.Session, "create", return_value=checkout) as create,
        TestClient(app) as client,
    ):
        database.init_db()
        account = client.post("/api/auth/register", json={"email": "vip@example.com", "password": "test-only"}).json()["data"]
        client.headers["Authorization"] = f"Bearer {account['token']}"
        order = client.post("/api/payment/create-checkout", json={"plan_type": "monthly"}).json()["data"]
        assert create.call_args.kwargs["mode"] == "payment"
        assert "payment_method_types" not in create.call_args.kwargs
        assert create.call_args.kwargs["allowed_payment_method_types"] == ["card"]
        assert order["session_id"] == checkout.id
        assert database.get_order_by_no(order["order_no"])["status"] == "pending"

        def notify(status, key=secret):
            session = {"id": checkout.id, "object": "checkout.session", "payment_status": status, "payment_intent": "pi_test_offline"}
            body = json.dumps({"id": "evt_test_offline", "object": "event", "type": "checkout.session.completed", "data": {"object": session}})
            timestamp = int(time.time())
            signature = hmac.digest(key.encode(), f"{timestamp}.{body}".encode(), "sha256").hex()
            return client.post("/api/payment/webhook", content=body, headers={"Stripe-Signature": f"t={timestamp},v1={signature}"})

        assert notify("paid", "wrong-key").status_code == 400
        assert notify("unpaid").status_code == 200
        assert not client.get("/api/auth/me").json()["data"]["is_vip"]
        assert notify("paid").status_code == 200
        assert client.get("/api/payment/orders").json()["data"][0]["status"] == "paid"
        member = client.get("/api/auth/me").json()["data"]
        assert member["is_vip"] and member["vip_expire_at"]
        assert notify("paid").status_code == 200
        assert client.get("/api/auth/me").json()["data"]["vip_expire_at"] == member["vip_expire_at"]


if __name__ == "__main__":
    test_payment_offline()
    print("离线支付测试通过：注册、下单、验签、未付款不授权、付款开通 VIP、重复通知不重复续期。")
