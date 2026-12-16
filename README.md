# HEMIS Yordamchi (MVP Skelet)

Talabalar uchun topshiriq va muddatlarni kuzatish, shartlarni tushunish va hujjat tayyorlashga yordam beradigan PWA ilovaning boshlang‘ich skeleti.

## Texnologiyalar
- **Frontend:** Vite + React + TypeScript + `vite-plugin-pwa`
- **Backend:** Python FastAPI + SQLAlchemy + Alembic (`psycopg` 3 drayveri)
- **Database:** PostgreSQL 16 (Docker Compose orqali)

---

## Ishga tushirish (Linux / macOS)

### 1. Muhit o‘zgaruvchilari va PostgreSQL (Docker)
```bash
cp .env.example .env
docker compose up -d
```

### 2. Backend va Alembic migratsiyasi
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend (Vite + React + TypeScript PWA)
```bash
cd frontend
npm install
npm run dev
```

Brauzerda oching: `http://localhost:5173`

### 4. Testlar (Linux / macOS)
Testlar jadvallarni tozalashi (`drop_all`) sababli **faqat alohida `hemis_yordamchi_test` bazasida** ishga tushirilishi kerak:
```bash
docker compose exec postgres psql -U hemis_user -d hemis_yordamchi -c "CREATE DATABASE hemis_yordamchi_test;"
cd backend
TEST_DATABASE_URL="postgresql+psycopg://hemis_user:hemis_pass@localhost:5432/hemis_yordamchi_test" python3 -m unittest discover -s tests -v
```

---

## Ishga tushirish (Windows PowerShell)

### 1. Muhit o‘zgaruvchilari va PostgreSQL (Docker)
```powershell
Copy-Item .env.example .env
docker compose up -d
```

### 2. Backend va Alembic migratsiyasi
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend (Vite + React + TypeScript PWA)
Yangi PowerShell oynasida:
```powershell
cd frontend
npm install
npm run dev
```

### 4. Testlar (Windows PowerShell)
Testlar **faqat `hemis_yordamchi_test` bazasida** ishga tushiriladi (asosiy `hemis_yordamchi` bazasiga ulanmang):
```powershell
docker compose exec postgres psql -U hemis_user -d hemis_yordamchi -c "CREATE DATABASE hemis_yordamchi_test;"
cd backend
$env:TEST_DATABASE_URL="postgresql+psycopg://hemis_user:hemis_pass@localhost:5432/hemis_yordamchi_test"
python -m unittest discover -s tests -v
```

---

## Ommaviy ishga tushirishdan oldingi xavfsizlik eslatmalari
- **Production e-mail va PUBLIC_APP_URL:** `APP_ENV=production` da `EMAIL_PROVIDER=mock` taqiqlanadi (haqiqiy SMTP yoki tashqi provayder ulangan bo‘lishi shart) va `PUBLIC_APP_URL` `https://` bilan boshlanishi majburiy.
- **Reverse proxy:** `TRUST_PROXY_HEADERS` default holatda `false` turadi. Uni faqat ishonchli reverse proxy orqasida va `TRUSTED_PROXY_IPS` aniq ko‘rsatilganda yoqing.
