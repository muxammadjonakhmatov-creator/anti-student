from datetime import datetime, timedelta, timezone
from dataclasses import replace
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.modules.billing import service as billing_service
from app.modules.email.provider import get_email_provider
from tests.test_app import bootstrap_and_register


class BillingFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        Base.metadata.create_all(bind=self.engine)

        def _override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_get_db
        self._orig_admin_emails = billing_service.settings.admin_emails
        billing_service.settings = replace(
            billing_service.settings,
            admin_emails=("admin@example.com",),
        )
        self.client = TestClient(app)

    def tearDown(self) -> None:
        billing_service.settings = replace(
            billing_service.settings,
            admin_emails=self._orig_admin_emails,
        )
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_paid_only_flow_payment_request_admin_approval_and_email(self) -> None:
        # 1. Oddiy talaba ro'yxatdan o'tadi — bepul obuna yo'q
        csrf = bootstrap_and_register(
            self.client,
            email="talaba@example.com",
            full_name="Ali Valiyev",
        )
        status_res = self.client.get("/api/v1/billing/status")
        self.assertEqual(status_res.status_code, 200, status_res.text)
        status_data = status_res.json()
        self.assertFalse(status_data["is_admin"])
        self.assertFalse(status_data["has_active_subscription"])
        self.assertIsNone(status_data["subscription"])
        self.assertEqual(len(status_data["plans"]), 2)

        # 2. Topshiriq yaratish bepul, lekin AI tahlil va HEMIS sinxronizatsiya 402 qaytaradi
        deadline = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
        create_res = self.client.post(
            "/api/v1/assignments",
            json={
                "course_name": "Matematika",
                "title": "1-laboratoriya",
                "instructions": "Hisob-kitob",
                "deadline_at": deadline,
            },
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(create_res.status_code, 201, create_res.text)
        assignment_id = create_res.json()["id"]

        analyze_blocked = self.client.post(
            f"/api/v1/assignments/{assignment_id}/analyze",
            json={"ai_consent_accepted": True},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(analyze_blocked.status_code, 402, analyze_blocked.text)

        draft_blocked = self.client.post(
            f"/api/v1/assignments/{assignment_id}/drafts",
            json={"ai_consent_accepted": True},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(draft_blocked.status_code, 402, draft_blocked.text)

        export_blocked = self.client.post(
            f"/api/v1/assignments/{assignment_id}/drafts/{uuid4()}/export",
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(export_blocked.status_code, 402, export_blocked.text)

        hemis_blocked = self.client.post(
            "/api/v1/hemis/sync",
            json={"base_url": "https://student.adu.uz"},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(hemis_blocked.status_code, 402, hemis_blocked.text)

        # 3. Talaba karta oxirgi 4 raqamini kiritib "To'lov qildim" so'rovini yuboradi
        pay_res = self.client.post(
            "/api/v1/billing/payment-requests",
            json={"plan_code": "monthly_pro", "card_last4": "4821"},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(pay_res.status_code, 201, pay_res.text)
        pay_data = pay_res.json()
        self.assertTrue(pay_data["reference_code"].startswith("HY-"))
        self.assertEqual(pay_data["card_last4"], "4821")
        self.assertEqual(pay_data["status"], "pending")
        payment_id = pay_data["id"]

        # Oddiy foydalanuvchi admin endpointiga kira olmaydi
        forbidden_admin = self.client.get("/api/v1/billing/admin/payments")
        self.assertEqual(forbidden_admin.status_code, 403)

        # 4. Admin kirib to'lovni tasdiqlaydi
        admin_client = TestClient(app)
        admin_csrf = bootstrap_and_register(
            admin_client,
            email="admin@example.com",
            full_name="Admin User",
        )
        admin_status = admin_client.get("/api/v1/billing/status")
        self.assertTrue(admin_status.json()["is_admin"])

        list_res = admin_client.get("/api/v1/billing/admin/payments?status=pending")
        self.assertEqual(list_res.status_code, 200, list_res.text)
        self.assertEqual(len(list_res.json()), 1)

        provider = get_email_provider()
        if hasattr(provider, "sent_messages"):
            provider.sent_messages.clear()

        approve_res = admin_client.post(
            f"/api/v1/billing/admin/payments/{payment_id}/approve",
            headers={"X-CSRF-Token": admin_csrf},
        )
        self.assertEqual(approve_res.status_code, 200, approve_res.text)
        self.assertEqual(approve_res.json()["status"], "approved")

        # Email xabarnomasi yuborilganini tekshirish
        self.assertGreaterEqual(len(provider.sent_messages), 1)
        sent = provider.sent_messages[-1]
        self.assertEqual(sent.to_email, "talaba@example.com")
        self.assertEqual(sent.subject, "Siz tarifga ulandingiz — HEMIS Yordamchi")
        self.assertIn("Talaba Pro", sent.text_body)

        # 5. Endi talabada obuna faol va AI tahlil 402 qaytarmaydi
        after_status = self.client.get("/api/v1/billing/status").json()
        self.assertTrue(after_status["has_active_subscription"])
        self.assertIsNone(after_status["pending_payment"])
        self.assertEqual(after_status["subscription"]["plan_code"], "monthly_pro")

        analyze_ok = self.client.post(
            f"/api/v1/assignments/{assignment_id}/analyze",
            json={"ai_consent_accepted": True},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertNotEqual(analyze_ok.status_code, 402)
        self.assertEqual(analyze_ok.status_code, 200, analyze_ok.text)


if __name__ == "__main__":
    unittest.main()
