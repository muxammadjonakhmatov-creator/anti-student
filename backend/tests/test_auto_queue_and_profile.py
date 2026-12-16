import asyncio
from datetime import datetime, timedelta, timezone
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.modules.assignments.auto_queue import process_auto_preparation_queue
from app.modules.assignments.models import Assignment
from app.modules.auth.models import User
from app.modules.billing.models import Subscription
from app.modules.email.provider import get_email_provider
from app.modules.hemis.models import HemisConnection, SubjectResource
from app.modules.hemis.service import _apply_hemis_profile, get_subject_resources_context
from tests.test_app import bootstrap_and_register


class AutoQueueAndProfileTests(unittest.TestCase):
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
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_profile_lock_and_avatar_edit_plus_auto_queue_priority_and_email(self) -> None:
        csrf = bootstrap_and_register(
            self.client,
            email="student@example.com",
            full_name="Ali Valiyev",
        )

        # 1. HEMIS profil sinxronizatsiyasi & PATCH /api/v1/auth/me faqat ism va rasmni o'zgartira olishi
        db = self.SessionLocal()
        try:
            user = db.query(User).filter(User.email == "student@example.com").one()
            _apply_hemis_profile(
                user,
                {
                    "student_id_number": "301261104114",
                    "university": {"name": "Andijon davlat universiteti"},
                    "level": {"name": "2-kurs"},
                    "specialty": {"name": "Axborot tizimlari"},
                    "avg_gpa": "4.3",
                },
                "https://student.adu.uz",
            )
            now = datetime.now(timezone.utc)
            db.add(
                Subscription(
                    user_id=user.id,
                    plan_code="monthly_pro",
                    plan_name="Talaba Pro (1 oy)",
                    status="active",
                    starts_at=now - timedelta(days=1),
                    expires_at=now + timedelta(days=29),
                )
            )
            db.add(
                HemisConnection(
                    user_id=user.id,
                    base_url="https://student.adu.uz",
                    hemis_login="301261104114",
                    encrypted_token="dummy",
                    auto_prepare_enabled=True,
                    auto_upload_enabled=False,
                )
            )
            # 2 ta topshiriq: yaqin muddatli birinchi tayyorlanishi kerak! + 1 ta muddati o'tgan (o'tkazib yuboriladi)
            expired = Assignment(
                user_id=user.id,
                course_name="Eski fan",
                title="Muddati o'tgan",
                instructions="Test",
                deadline_at=now - timedelta(hours=2),
                status="new",
            )
            far_task = Assignment(
                user_id=user.id,
                course_name="Tarix",
                title="Keyingi referat",
                instructions="Mustaqillik davri haqida batafsil referat yozing",
                deadline_at=now + timedelta(days=5),
                status="new",
            )
            urgent_task = Assignment(
                user_id=user.id,
                course_name="Oliy matematika",
                title="Shoshilinch laboratoriya",
                instructions="Aniq integrallarni hisoblang va xulosa yozing",
                deadline_at=now + timedelta(hours=4),
                status="new",
            )
            db.add_all([expired, far_task, urgent_task])
            db.commit()
            urgent_id = urgent_task.id
            far_id = far_task.id
            expired_id = expired.id
        finally:
            db.close()

        # Ism va rasmni yangilash (student_id_number o'zgarmaydi)
        patch_res = self.client.patch(
            "/api/v1/auth/me",
            json={
                "full_name": "Ali Valiyev Updated",
                "avatar_data_url": "data:image/png;base64,AAAA",
                "student_id_number": "999999999",
            },
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(patch_res.status_code, 200, patch_res.text)
        pdata = patch_res.json()
        self.assertEqual(pdata["full_name"], "Ali Valiyev Updated")
        self.assertEqual(pdata["avatar_data_url"], "data:image/png;base64,AAAA")
        self.assertEqual(pdata["student_id_number"], "301261104114")
        self.assertEqual(pdata["university_name"], "Andijon davlat universiteti")
        self.assertEqual(pdata["course_year"], "2-kurs")

        # 2. Navbat birinchi marta ishlaganda eng yaqin muddatli (urgent_task) tayyorlanadi va email ketadi
        provider = get_email_provider()
        if hasattr(provider, "sent_messages"):
            provider.sent_messages.clear()

        db = self.SessionLocal()
        try:
            count1 = asyncio.run(process_auto_preparation_queue(db))
            self.assertEqual(count1, 1)

            u_row = db.get(Assignment, urgent_id)
            f_row = db.get(Assignment, far_id)
            e_row = db.get(Assignment, expired_id)
            self.assertEqual(u_row.status, "file_ready")
            self.assertEqual(u_row.prep_progress, 100)
            self.assertEqual(f_row.status, "new")
            self.assertEqual(e_row.status, "new")
        finally:
            db.close()

        self.assertGreaterEqual(len(provider.sent_messages), 1)
        self.assertEqual(provider.sent_messages[-1].subject, "Topshiriq tayyor — HEMIS Student")

        # 3. Navbat ikkinchi marta ishlaganda keyingi topshiriq (far_task) tayyorlanadi
        db = self.SessionLocal()
        try:
            count2 = asyncio.run(process_auto_preparation_queue(db))
            self.assertEqual(count2, 1)
            f_row = db.get(Assignment, far_id)
            self.assertEqual(f_row.status, "file_ready")
            self.assertEqual(f_row.prep_progress, 100)
        finally:
            db.close()



    def test_vague_assignment_pauses_for_clarification_and_uses_subject_resources(self) -> None:
        csrf = bootstrap_and_register(
            self.client,
            email="student2@example.com",
            full_name="Vali Aliyev",
        )
        db = self.SessionLocal()
        try:
            user = db.query(User).filter(User.email == "student2@example.com").one()
            now = datetime.now(timezone.utc)
            db.add(
                Subscription(
                    user_id=user.id,
                    plan_code="monthly_pro",
                    plan_name="Talaba Pro (1 oy)",
                    status="active",
                    starts_at=now - timedelta(days=1),
                    expires_at=now + timedelta(days=29),
                )
            )
            db.add(
                SubjectResource(
                    user_id=user.id,
                    course_name="Fizika",
                    semester_code="11",
                    external_id="res-101",
                    title="1-ma'ruza: Nyuton qonunlari",
                    extracted_text="Nyutonning ikkinchi qonuni F = m * a formulasi bilan ifodalanadi.",
                )
            )
            vague_task = Assignment(
                user_id=user.id,
                course_name="Fizika",
                title="1-topshiriq",
                instructions="Bajaring",
                deadline_at=now + timedelta(hours=5),
                status="new",
            )
            db.add(vague_task)
            db.commit()
            vague_id = vague_task.id
            user_id = user.id

            # Fan resursi konteksti olinishini tekshirish
            ctx_list = get_subject_resources_context(db, user_id, "Fizika")
            self.assertEqual(len(ctx_list), 1)
            self.assertIn("Nyutonning ikkinchi qonuni", ctx_list[0])

            # Navbat ishga tushganda izoh yetarli emasligi sababli needs_info da to'xtaydi
            processed = asyncio.run(process_auto_preparation_queue(db))
            self.assertEqual(processed, 0)

            row = db.get(Assignment, vague_id)
            self.assertEqual(row.status, "needs_info")
            self.assertEqual(row.prep_stage, "Talabadan izoh kutilmoqda...")
            self.assertGreaterEqual(len(row.clarifications), 1)
            q_id = row.clarifications[0].id
        finally:
            db.close()

        # Talaba izohga javob bergandan so'ng topshiriq yana preparing holatiga qaytadi
        ans_res = self.client.post(
            f"/api/v1/assignments/{vague_id}/clarifications/{q_id}/answer",
            json={"answer_text": "O'qituvchi Nyutonning 2-qonuni bo'yicha 3 ta masala yechishni so'radi."},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(ans_res.status_code, 200, ans_res.text)

        db = self.SessionLocal()
        try:
            processed2 = asyncio.run(process_auto_preparation_queue(db))
            self.assertEqual(processed2, 1)
            row2 = db.get(Assignment, vague_id)
            self.assertEqual(row2.status, "file_ready")
            self.assertEqual(row2.prep_progress, 100)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
