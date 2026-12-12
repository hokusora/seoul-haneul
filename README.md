# Seoul Haneul — Automated Weather & Air Quality DE Pipeline

> **Language / Ngôn ngữ:** [English Version](#english-version) | [Phiên bản Tiếng Việt](#phiên-bản-tiếng-việt)

---

## English Version

A minimal, beginner-friendly, end-to-end **Data Engineering (ELT) pipeline** that automatically collects real weather and air quality observations every 6 hours for **Tokyo, Seoul, Busan, Taipei, and Hong Kong** from the free [Open-Meteo APIs](https://open-meteo.com/), stores partitioned raw snapshots in **Apache Parquet** (Bronze), runs **Fail-Fast Data Quality checks** and **DuckDB** transformations (Silver/Gold), and upserts clean data into **Cloudflare D1** (`seoul-haneul`) via **GitHub Actions**.

### 1. Pipeline Architecture

```text
GitHub Actions (runs automatically every 6h: 00:15, 06:15, 12:15, 18:15 UTC)
   │
   ▼
Open-Meteo Forecast + Air Quality APIs (past 7 days + 5-day forecast, 6-hour grain)
   │
   ▼  [Step 1: Extract]      src/extract.py (requests + pandas + pyarrow)
data/bronze/city=<city>/date=<YYYY-MM-DD>/raw.parquet
   │
   ▼  [Step 2: Validate]     src/validate.py (DuckDB Fail-Fast Data Quality Gate)
   │   ↳ stops pipeline immediately if NULL keys, duplicates, or impossible values appear
   ▼  [Step 3: Transform]    src/load_d1.py (DuckDB deduplication + AQI classification)
   │
   ▼  [Step 4: Load / Gold]  Cloudflare D1: seoul-haneul (~0.08 MB)
       ├── dim_city                (Dimension table: 5 cities metadata)
       ├── hourly_weather          (Fact table: 6-hour weather, air quality, aqi_category)
       └── gold_daily_city_summary (Gold SQL View: zero-storage daily rollups)
```

### 2. Every File Created & Its Exact Path

Project root: `/home/khuong/seoul-haneul`

```text
/home/khuong/seoul-haneul/
├── .github/
│   └── workflows/
│       └── pipeline.yml       # GitHub Actions 6-hour automated ETL workflow
├── .gitignore                 # Excludes data/, __pycache__/, .wrangler/, .env
├── README.md                  # Bilingual English + Vietnamese documentation
├── requirements.txt           # Minimal 4 Python packages used by GitHub Actions runner
├── wrangler.toml              # Connects Wrangler CLI to Cloudflare D1 (seoul-haneul)
├── sql/
│   ├── schema.sql             # Mini Star Schema (dim_city, hourly_weather, gold_daily_city_summary)
│   └── analytics.sql          # Ready-to-run analytical SQL queries for D1
├── src/
│   ├── extract.py             # Fetches real Open-Meteo data -> 6h Bronze Parquet partitions
│   ├── validate.py            # Fail-Fast Data Quality checks before loading to D1
│   └── load_d1.py             # DuckDB clean/transform/AQI label -> upsert into Cloudflare D1
└── data/                      # (Git-ignored) Local Bronze Parquet files created by extract.py
```

### 3. Run Locally (Manual WSL Commands)

```bash
cd ~/seoul-haneul
source ~/ml-env/bin/activate

# Full pipeline: Extract -> Validate -> Transform & Load into Cloudflare D1
python src/extract.py && python src/validate.py && python src/load_d1.py
```

### 4. Activate 24/7 Hands-Free Automation (GitHub Actions + Cloudflare D1)

Because GitHub Actions runs on free Ubuntu cloud runners, your laptop and VS Code can stay completely turned off — no PostgreSQL or paid server required.

1. **Create an empty GitHub repository** named `seoul-haneul` at [github.com/new](https://github.com/new) (do **not** add a README or `.gitignore` there).
2. **Create a scoped Cloudflare API Token** at [dash.cloudflare.com/profile/api-tokens](https://dash.cloudflare.com/profile/api-tokens):
   - Click **Create Token** → **Create Custom Token**
   - Permissions: **Account → D1 → Edit**
   - Account Resources: **Include → Hoangkhuong2146**
   - Copy the generated token (never paste it into code or chat).
3. **Add 2 Repository Secrets on GitHub** (`Settings → Secrets and variables → Actions → New repository secret`):
   - `CLOUDFLARE_API_TOKEN` = your new D1 API token
   - `CLOUDFLARE_ACCOUNT_ID` = `4cd36e23605a1cd64727530afdd19d5b`
4. **Push your `main` branch from WSL:**
   ```bash
   cd ~/seoul-haneul
   git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/seoul-haneul.git
   git push -u origin main
   ```
5. Open your GitHub repo → **Actions** tab → **Seoul Haneul 6-Hour Weather ETL** → click **Run workflow** once to test immediately. From then on, it runs automatically every 6 hours!

### 5. Query Live Analytics in Cloudflare D1

See all 4 queries in `sql/analytics.sql`, or run one directly:

```bash
# Latest weather & AQI across all 5 cities (Star Schema join)
npx wrangler d1 execute seoul-haneul --remote --command \
  "SELECT c.city_name, c.country, w.recorded_at, w.temperature_2m AS temp_c, w.pm2_5, w.aqi_category FROM hourly_weather w JOIN dim_city c ON w.city = c.city WHERE w.recorded_at = (SELECT MAX(recorded_at) FROM hourly_weather WHERE pm2_5 IS NOT NULL) ORDER BY w.pm2_5 DESC;"

# Daily city rollup from the Gold view
npx wrangler d1 execute seoul-haneul --remote --command \
  "SELECT obs_date_utc, city_name, avg_temp_c, total_precip_mm, avg_pm2_5, max_uv_index FROM gold_daily_city_summary ORDER BY obs_date_utc DESC, avg_pm2_5 DESC LIMIT 10;"
```

### 6. Git Version Control & Safe Rollback

Your Git history keeps clean checkpoints so you can safely experiment anytime:
- `feat/day1-day2-pipeline` — minimal Day 1 & Day 2 checkpoint (extract + load only)
- `feat/day3-day7-automation` — full Day 3–7 upgrades (validation, Star Schema, analytics, GitHub Actions, bilingual README)
- `main` — merged production-ready branch (required by GitHub Actions scheduled cron)

```bash
git status                              # Check branch & modified files
git checkout -b try-something           # Experiment safely on a new branch
git checkout -- .                       # Discard broken unsaved edits
git checkout feat/day1-day2-pipeline    # Jump back to the minimal Day 1-2 version anytime
```

### 7. Data Engineering Concepts Learned (Real-World First → Technical Term)

1. **Cooking in your own kitchen (`~/`) vs. crossing the street (`/mnt/c/`):**
   - *Technical term:* **Native Linux Filesystem (`ext4`) vs. WSL 9P Bridge** — keeping files in `/home/khuong/seoul-haneul` gives native disk speed for Parquet I/O and Git, matching Ubuntu cloud runners.
2. **Putting groceries in the fridge before cooking:**
   - *Technical term:* **ELT & Bronze Layer (Medallion Architecture)** — `extract.py` saves raw snapshots in `data/bronze/` first, so downstream bugs never require re-downloading from the API.
3. **Labeled containers instead of plain-text receipts:**
   - *Technical term:* **Apache Parquet & Explicit Schema (`pyarrow`)** — columnar compression keeps files tiny and preserves exact numeric and UTC timestamp types across every run.
4. **Sorting receipts into `city=.../date=...` folders instead of one giant box:**
   - *Technical term:* **Hive-Style Data Lake Partitioning** — query engines can scan only specific cities or dates without opening unrelated files.
5. **Checking weather 4 times a day instead of every hour:**
   - *Technical term:* **Data Granularity Trade-off** — 6-hour snapshots (`00:00`, `06:00`, `12:00`, `18:00` UTC) cut database growth by **6×** (~0.08 MB total) while preserving full day/night patterns.
6. **Checking ingredients for spoilage BEFORE cooking:**
   - *Technical term:* **Fail-Fast Data Quality Gate (`src/validate.py`)** — if an API returns negative PM2.5, humidity over 100%, NULL timestamps, or missing cities, the script exits with code `1` and stops the pipeline before bad data pollutes D1.
7. **Running SQL directly over a folder of files without installing a database server:**
   - *Technical term:* **In-Process OLAP Engine (`DuckDB`)** — queries all 60 Parquet files in milliseconds, deduplicates with `QUALIFY ROW_NUMBER()`, and labels `aqi_category`.
8. **Separating fixed city info from changing weather measurements:**
   - *Technical term:* **Star Schema (`dim_city` + Fact `hourly_weather`) & Gold View (`gold_daily_city_summary`)** — stores city names, countries, and coordinates once in `dim_city` instead of repeating them on every row, and computes daily summaries on-the-fly with a SQL View (zero extra storage).
9. **Updating an existing phone contact instead of creating duplicates:**
   - *Technical term:* **Idempotency, Composite Primary Key & Upsert (`INSERT OR REPLACE`)** — `PRIMARY KEY (city, recorded_at)` ensures running the pipeline 1 time or 100 times produces the exact same clean rows.
10. **Setting an alarm clock on a cloud server instead of keeping your laptop awake:**
    - *Technical term:* **CI/CD Workflow Orchestration (GitHub Actions `cron`) & Secrets Management** — GitHub boots a fresh Ubuntu machine every 6 hours, injects your Cloudflare token securely from Secrets, runs `extract → validate → load`, and shuts down automatically.
11. **Tracking recipes in Git, not cooked meals:**
    - *Technical term:* **Code vs. Data Separation (`.gitignore`)** — Git tracks lightweight source code (`.py`, `.sql`, `.yml`), while `data/` stays excluded and reproducible.

---

## Phiên bản Tiếng Việt

Dự án **Data Engineering (ELT) tối giản, tự động hóa 100%** giúp tự động thu thập dữ liệu thời tiết và chất lượng không khí thực tế mỗi **6 tiếng** cho 5 thành phố **Tokyo, Seoul, Busan, Taipei và Hong Kong** từ API miễn phí của [Open-Meteo](https://open-meteo.com/), lưu trữ dữ liệu thô phân vùng dưới dạng **Apache Parquet** (tầng Bronze), kiểm tra chất lượng dữ liệu **Fail-Fast**, làm sạch/phân loại AQI bằng **DuckDB** và tự động nạp vào **Cloudflare D1** (`seoul-haneul`) thông qua **GitHub Actions**.

### 1. Tổng quan luồng dữ liệu (Architecture)

1. **GitHub Actions (tự chạy mỗi 6 tiếng: 00:15, 06:15, 12:15, 18:15 UTC)** tự khởi động máy ảo Ubuntu miễn phí trên cloud (bạn có thể tắt VS Code và tắt hẳn laptop).
2. **`src/extract.py` (Extract):** Gọi 2 API thật của Open-Meteo (Thời tiết + Không khí, 7 ngày gần nhất + 5 ngày dự báo), lọc mốc **6 tiếng/lần** (`00:00`, `06:00`, `12:00`, `18:00` UTC) để DB siêu nhẹ, lưu ra các file Parquet theo thư mục `data/bronze/city=<thành_phố>/date=<ngày>/raw.parquet`.
3. **`src/validate.py` (Validate — Chốt chặn Fail-Fast):** Dùng DuckDB kiểm tra 6 tiêu chí (đủ 5 thành phố, không NULL khóa chính, không trùng giờ, đúng mốc 6 tiếng, nhiệt độ/độ ẩm/PM2.5 nằm trong miền thực tế). Nếu có dữ liệu lỗi, pipeline **dừng ngay lập tức** để không làm bẩn D1.
4. **`src/load_d1.py` (Transform & Load):** Dùng DuckDB lọc trùng lần cuối, phân loại cột `aqi_category` (*Good, Moderate, Unhealthy for Sensitive, Unhealthy...*) theo chuẩn PM2.5, cập nhật bảng chiều `dim_city` và **Upsert** (`INSERT OR REPLACE`) vào bảng sự kiện `hourly_weather` trên Cloudflare D1 (`seoul-haneul`).

### 2. Danh sách đầy đủ các file đã tạo

Thư mục gốc: `/home/khuong/seoul-haneul`

| Đường dẫn file | Chức năng |
| --- | --- |
| `/home/khuong/seoul-haneul/.github/workflows/pipeline.yml` | File cấu hình GitHub Actions tự động chạy ETL mỗi 6 tiếng và cho phép bấm chạy tay 1 nút |
| `/home/khuong/seoul-haneul/requirements.txt` | Danh sách 4 thư viện gọn nhẹ (`requests`, `pandas`, `pyarrow`, `duckdb`) cho máy chủ GitHub Actions |
| `/home/khuong/seoul-haneul/wrangler.toml` | Kết nối Wrangler CLI với Cloudflare D1 database `seoul-haneul` |
| `/home/khuong/seoul-haneul/sql/schema.sql` | Mô hình **Star Schema tối giản**: bảng chiều `dim_city`, bảng sự kiện `hourly_weather` và view Gold `gold_daily_city_summary` |
| `/home/khuong/seoul-haneul/sql/analytics.sql` | 4 câu truy vấn SQL phân tích thực tế (tình trạng mới nhất, tổng hợp theo ngày, tỷ lệ mức ô nhiễm AQI, so sánh mưa vs bụi mịn PM2.5) |
| `/home/khuong/seoul-haneul/src/extract.py` | Kéo dữ liệu thật từ Open-Meteo, lọc mốc 6 tiếng và xuất file Parquet phân vùng tầng Bronze |
| `/home/khuong/seoul-haneul/src/validate.py` | Chốt chặn kiểm tra chất lượng dữ liệu (Fail-Fast Data Quality) bằng DuckDB |
| `/home/khuong/seoul-haneul/src/load_d1.py` | Làm sạch, gắn nhãn `aqi_category` bằng DuckDB và Upsert vào Cloudflare D1 |
| `/home/khuong/seoul-haneul/.gitignore` | Loại trừ `data/`, `__pycache__/`, `.wrangler/`, `.env` khỏi lịch sử Git |
| `/home/khuong/seoul-haneul/README.md` | Tài liệu hướng dẫn song ngữ Anh – Việt |

### 3. Lệnh chạy thủ công trên WSL (khi cần test ở máy)

```bash
cd ~/seoul-haneul
source ~/ml-env/bin/activate

# Chạy trọn bộ: Kéo dữ liệu -> Kiểm tra chất lượng -> Nạp lên Cloudflare D1
python src/extract.py && python src/validate.py && python src/load_d1.py
```

### 4. Cách bật tự động chạy 24/7 trên GitHub Actions (Hoàn toàn miễn phí, dùng thẳng D1 không cần PostgreSQL)

1. **Tạo 1 repository trống trên GitHub** tên `seoul-haneul` tại [github.com/new](https://github.com/new) (**không** tick thêm README hay `.gitignore`).
2. **Tạo Cloudflare API Token riêng cho D1** tại [dash.cloudflare.com/profile/api-tokens](https://dash.cloudflare.com/profile/api-tokens):
   - Chọn **Create Token** → **Create Custom Token**
   - Permissions: **Account → D1 → Edit**
   - Account Resources: **Include → Hoangkhuong2146**
   - Copy token vừa tạo (tuyệt đối không dán vào code hay khung chat).
3. **Lưu 2 biến bí mật (Secrets) trên GitHub** (`Settings → Secrets and variables → Actions → New repository secret`):
   - `CLOUDFLARE_API_TOKEN` = mã API Token vừa tạo
   - `CLOUDFLARE_ACCOUNT_ID` = `4cd36e23605a1cd64727530afdd19d5b`
4. **Đẩy code nhánh `main` từ WSL lên GitHub:**
   ```bash
   cd ~/seoul-haneul
   git remote add origin https://github.com/<USERNAME_GITHUB_CUA_BAN>/seoul-haneul.git
   git push -u origin main
   ```
5. Vào tab **Actions** trên GitHub → chọn **Seoul Haneul 6-Hour Weather ETL** → bấm **Run workflow** để kiểm tra chạy thử lần đầu. Từ đó trở đi hệ thống tự kéo và cập nhật dữ liệu mỗi 6 tiếng hoàn toàn miễn phí!

### 5. Quản lý phiên bản Git (Yên tâm thử nghiệm, quay xe bất cứ lúc nào)

- Nhánh `feat/day1-day2-pipeline`: Mốc bản tối giản Ngày 1–2 (chỉ có Extract + Load).
- Nhánh `feat/day3-day7-automation`: Bản đầy đủ Ngày 3–7 (thêm Validate, Star Schema, Analytics, GitHub Actions, README song ngữ).
- Nhánh `main`: Đã gộp bản hoàn chỉnh sẵn sàng đẩy lên GitHub (GitHub Actions chỉ chạy lịch `cron` trên nhánh mặc định `main`).

```bash
git status                              # Xem đang ở nhánh nào, sửa file gì
git checkout -b thu-nghiem              # Tạo nhánh mới để thử code không sợ hỏng bản chính
git checkout -- .                       # Xóa mọi sửa đổi đang viết lỗi chưa commit
git checkout feat/day1-day2-pipeline    # Quay về bản tối giản Ngày 1-2 bất cứ lúc nào
```

### 6. Kiến thức Data Engineering học được (Đi từ trực giác thực tế → Thuật ngữ kỹ thuật)

1. **Nấu ăn trong bếp nhà mình (`~/`) thay vì chạy sang nhà hàng xóm (`/mnt/c/`):**
   - *Thuật ngữ:* **Native Linux Filesystem (`ext4`) vs. WSL 9P Bridge** — lưu project ở `/home/khuong/seoul-haneul` giúp đọc/ghi Parquet và Git nhanh hơn hẳn, đồng thời giống hệt môi trường Ubuntu trên GitHub Actions.
2. **Đi chợ về bỏ tủ lạnh trước rồi mới nấu:**
   - *Thuật ngữ:* **ELT & Tầng Bronze (Medallion Architecture)** — lưu dữ liệu thô xuống `data/bronze/` trước; nếu bước nạp DB bị lỗi hay muốn đổi cách tính toán, dữ liệu gốc vẫn còn nguyên không cần gọi lại API.
3. **Đóng hộp có dán nhãn rõ ràng thay vì ghi giấy nháp:**
   - *Thuật ngữ:* **Apache Parquet & Explicit Schema (`pyarrow`)** — file Parquet nén theo cột giúp nhẹ gấp nhiều lần CSV và luôn giữ chính xác kiểu số thực, kiểu thời gian UTC.
4. **Chia hóa đơn theo thư mục `city=.../date=...` thay vì nhét chung 1 thùng:**
   - *Thuật ngữ:* **Data Lake Partitioning (Hive-style)** — khi chỉ cần xem thời tiết Seoul trong 1 ngày, engine chỉ mở đúng thư mục đó thay vì quét toàn bộ dữ liệu.
5. **Ghi nhiệt độ 4 lần/ngày thay vì ghi mỗi giờ:**
   - *Thuật ngữ:* **Data Granularity (Độ mịn dữ liệu)** — lấy mốc 6 tiếng (`00:00`, `06:00`, `12:00`, `18:00` UTC) giúp giảm **6 lần** dung lượng database (~0.08 MB) mà vẫn đủ theo dõi sáng–trưa–tối–đêm.
6. **Kiểm tra nguyên liệu có bị hỏng không TRƯỚC KHI cho vào nồi:**
   - *Thuật ngữ:* **Fail-Fast Data Quality Gate (`src/validate.py`)** — nếu API trả về độ ẩm > 100%, PM2.5 âm, thiếu thành phố hay trùng khóa, script báo lỗi dừng ngay lập tức trước khi dữ liệu bẩn lọt vào D1.
7. **Chạy SQL thẳng lên cả thư mục file mà không cần cài server database nặng máy:**
   - *Thuật ngữ:* **In-Process OLAP Engine (`DuckDB`)** — đọc gộp 60 file Parquet trong vài mili-giây, lọc trùng bằng `QUALIFY ROW_NUMBER()` và gắn nhãn mức ô nhiễm `aqi_category`.
8. **Tách thông tin cố định của thành phố khỏi số đo thay đổi theo giờ:**
   - *Thuật ngữ:* **Star Schema (`dim_city` + Fact `hourly_weather`) & Gold View (`gold_daily_city_summary`)** — tên nước, tọa độ, múi giờ chỉ lưu 1 lần ở `dim_city` thay vì lặp lại hàng nghìn dòng; thống kê theo ngày dùng SQL View nên không tốn thêm dung lượng lưu trữ.
9. **Lưu lại số điện thoại của bạn cũ thì cập nhật đè chứ không tạo 5 danh bạ trùng:**
   - *Thuật ngữ:* **Idempotency (Tính lũy đẳng), Composite Primary Key & Upsert (`INSERT OR REPLACE`)** — nhờ khóa chính kép `(city, recorded_at)`, dù bạn bấm chạy pipeline 10 lần trong cùng một ngày thì dữ liệu vẫn sạch, tuyệt đối không bao giờ nhân đôi dòng.
10. **Đặt hẹn giờ trên máy chủ đám mây để tắt laptop vẫn tự chạy:**
    - *Thuật ngữ:* **CI/CD Workflow Orchestration (GitHub Actions `cron`) & Secrets Management** — GitHub tự bật máy Linux miễn phí mỗi 6 tiếng, đọc API Token bảo mật từ GitHub Secrets, chạy trọn chuỗi `extract → validate → load` rồi tự tắt.
11. **Git dùng để lưu công thức nấu ăn (code), không lưu ảnh chụp từng bữa ăn (file dữ liệu):**
    - *Thuật ngữ:* **Tách biệt Code & Data (`.gitignore`)** — Git chỉ quản lý file mã nguồn nhẹ (`.py`, `.sql`, `.yml`), còn `data/` được bỏ qua và luôn có thể tái tạo lại bất cứ lúc nào.
