# Seoul Haneul — Hướng Dẫn Bản Mở Rộng 11 Thành Phố (8:00 AM Local) & Git Source Control

> File này được tạo **thêm** (giữ nguyên [README.md](./README.md) cũ) để giải thích ngắn gọn, dễ hiểu toàn bộ nâng cấp trên nhánh `feat/add-daily-8am-cities`, trả lời các câu hỏi về giờ địa phương / GitHub Actions / Free Quota, và hướng dẫn cách **Push / Merge / Revert** trên Git & VS Code mà không bị rối.

---

## 1. Những gì đã làm trên nhánh mới (`feat/add-daily-8am-cities`)

Nhánh này mở rộng pipeline từ **5 thành phố** lên **11 thành phố** với 2 lịch lấy mẫu khác nhau, dùng chung 1 bảng cấu hình duy nhất:

- **Nhóm 5 thành phố cũ (`6h_utc` — 4 mốc/ngày: `00:00`, `06:00`, `12:00`, `18:00 UTC`):**
  `tokyo`, `seoul`, `busan`, `taipei`, `hong_kong`
- **Nhóm 6 thành phố mới (`daily_8am_local` — 1 mốc/ngày lúc `08:00` sáng giờ địa phương):**
  `sapporo`, `beijing`, `hcmc` (TP.HCM), `singapore`, `seattle`, `auckland`

### Các file đã thêm / chỉnh sửa

| File | Vai trò |
| :--- | :--- |
| `src/cities.py` *(mới)* | Bảng cấu hình trung tâm cho cả 11 thành phố (tọa độ, múi giờ IANA `local_timezone`, kiểu lịch `6h_utc` hoặc `daily_8am_local`) và hàm `is_scheduled_timestamp()` dùng chung để không lặp code. |
| `src/extract.py` | Đọc cấu hình từ `src/cities.py`; với nhóm 6 thành phố mới, tự quy đổi giờ UTC sang giờ địa phương bằng `ZoneInfo` và chỉ giữ đúng mốc `08:00` sáng của từng thành phố. |
| `src/validate.py` | Cập nhật chốt chặn chất lượng: kiểm tra đủ **11 thành phố**, không có dữ liệu rỗng/trùng, và đúng giờ quy định của từng nhóm (6h UTC vs 8am local). |
| `src/load_d1.py` | Bỏ điều kiện cứng `% 6 = 0` trong SQL DuckDB, thay bằng kiểm tra `is_scheduled_timestamp()` và ép chuẩn múi giờ `AT TIME ZONE 'UTC'` trước khi `INSERT OR REPLACE` vào Cloudflare D1. |
| `sql/schema.sql` | Thêm 6 thành phố mới vào bảng `dim_city` (bắt buộc vì `hourly_weather` có khóa ngoại `FOREIGN KEY (city) REFERENCES dim_city(city)`). |
| `sql/analytics.sql` | Sửa Query #1 dùng `ROW_NUMBER()` theo từng thành phố để hiển thị **đủ cả 11 thành phố** (thay vì lọc theo `MAX(recorded_at)` chung vốn chỉ khớp nhóm 6h), và thêm cột `snapshots` (`4` vs `1`) ở Query #2. |

### Kết quả test thực tế vừa chạy
- `python src/extract.py` → Kéo **312 dòng** (`5 × 48 + 6 × 12`) qua **132 file Parquet** trong `data/bronze/`.
- `python src/validate.py` → **6/6 PASS** (đủ 11 thành phố, 0 dòng sai giờ, 0 dòng lỗi).
- `python src/load_d1.py` → Nạp thành công **312 dòng sạch** lên Cloudflare D1 (`seoul-haneul`), dung lượng toàn database hiện chỉ **0.09 MB**.

---

## 2. Giải đáp 3 câu hỏi về 8:00 AM Local Time, GitHub Server & Free Quota

### Câu hỏi 1: Lấy đúng 8:00 AM giờ địa phương thay vì `00:00 UTC` có được không?
**Được hoàn toàn!** Cách hoạt động rất thông minh và tự động xử lý cả **giờ mùa hè/mùa đông (DST)**:
1. Python lấy múi giờ chuẩn quốc tế (ví dụ `America/Los_Angeles` cho Seattle, `Pacific/Auckland` cho Auckland) từ `ZoneInfo` có sẵn trong Python.
2. Khi Open-Meteo trả về dữ liệu từng giờ theo UTC, `extract.py` quy đổi sang giờ địa phương của đúng thành phố đó và chỉ giữ lại đúng giờ `08:00` sáng.
3. Khi lưu vào Parquet và D1, cột `recorded_at` vẫn giữ ở **giờ UTC chuẩn (`...Z`)** — đây là chuẩn vàng của Data Engineering để không bao giờ bị trùng giờ khi đổi mùa DST và luôn sắp xếp được thời gian toàn cầu trên cùng một trục.

Bảng đối chiếu mốc **08:00 sáng địa phương** của 6 thành phố mới:

| Thành phố | Múi giờ (`local_timezone`) | Mốc UTC tương ứng trong D1 |
| :--- | :--- | :--- |
| **Sapporo** | `Asia/Tokyo` (UTC+9) | `23:00:00Z` *(ngày hôm trước UTC)* |
| **Beijing** | `Asia/Shanghai` (UTC+8) | `00:00:00Z` |
| **Singapore** | `Asia/Singapore` (UTC+8) | `00:00:00Z` |
| **TP.HCM (`hcmc`)** | `Asia/Ho_Chi_Minh` (UTC+7) | `01:00:00Z` |
| **Seattle** | `America/Los_Angeles` (PST/PDT) | `16:00:00Z` *(mùa đông)* / `15:00:00Z` *(mùa hè DST)* |
| **Auckland** | `Pacific/Auckland` (NZDT/NZST) | `19:00:00Z` *(mùa hè NZ)* / `20:00:00Z` *(mùa đông NZ)* |

---

### Câu hỏi 2: Nếu lấy 8:00 AM nhiều múi giờ như vậy thì có phải wake up GitHub server nhiều lần hơn không?
**KHÔNG! Giữ nguyên đúng 4 lần/ngày như cũ (`cron: '15 */6 * * *'`).**

Lý do rất đơn giản:
- Mỗi lần chạy, API của Open-Meteo **luôn trả về trọn bộ 24 giờ mỗi ngày** (gồm **7 ngày quá khứ + 5 ngày dự báo**, tức 288 giờ/thành phố) trong **1 lần gọi duy nhất**.
- Vì thế, GitHub Actions chỉ cần thức dậy đúng 4 khung giờ cũ (`00:15`, `06:15`, `12:15`, `18:15 UTC`) là tự động nhặt được hết mốc `08:00` sáng địa phương của cả 6 thành phố mới (dữ liệu thực tế mới nhất luôn được cập nhật trong vòng tối đa 6 tiếng sau 8h sáng ở mỗi nơi, và dự báo cho 5 ngày tới cũng được làm mới liên tục).
- Không cần sửa `.github/workflows/pipeline.yml`, không cần thêm cron job mới!

---

### Câu hỏi 3: Thêm 6 thành phố nữa có bị hết Quota Free không?
**Hoàn toàn KHÔNG, còn dư tới >97% hạn mức miễn phí:**

- **GitHub Actions:** Repo `hokusora/seoul-haneul` đang ở chế độ **Public** nên được chạy **miễn phí không giới hạn phút**. Mỗi lần chạy vẫn chỉ chạy **4 lần/ngày**, mất ~55–65 giây (thêm 6 thành phố chỉ tốn thêm vài giây gọi API Open-Meteo).
- **Cloudflare D1 (Gói Free):**
  - Giới hạn miễn phí: **500 MB / database**, ghi tối đa **100.000 dòng / ngày**, đọc **5.000.000 dòng / ngày**.
  - Thực tế hiện tại với **11 thành phố**:
    - Số dòng mới sinh ra mỗi ngày: `5 × 4 + 6 × 1 = 26 dòng mới / ngày` (chỉ khoảng **9.490 dòng / năm**).
    - Mỗi lần GitHub Actions chạy upsert 312 dòng (4 lần/ngày ≈ **2.500 lượt ghi/ngày**, chỉ bằng **2.5%** giới hạn `100.000` lượt ghi/ngày).
    - Dung lượng database sau khi nạp cả 11 thành phố mới chỉ **0.09 MB / 500 MB**!

---

## 3. Hướng dẫn Source Control (Git & VS Code) cho người mới — Không bao giờ rối

Hãy nhớ quy tắc vàng chỉ có **2 khái niệm** trong dự án này:
1. **`feat/add-daily-8am-cities` (Nhánh thử nghiệm):** Nơi chứa code mới của 11 thành phố mà bạn đang đứng hiện tại.
2. **`main` (Nhánh chính / Production):** Nơi **GitHub Actions đọc code để tự động chạy mỗi 6 tiếng**.
   > **Lưu ý quan trọng:** Hiện tại mọi thứ đã test xong trên máy WSL và nằm gọn trên nhánh `feat/add-daily-8am-cities`. **Chừng nào bạn chưa merge (gộp) nhánh này vào `main` và đẩy `main` lên GitHub**, thì robot GitHub Actions vẫn chỉ chạy code cũ 5 thành phố trên `main`!

### Bước 0: Luôn biết mình đang đứng ở nhánh nào
- Nhìn **góc dưới bên trái cùng của cửa sổ VS Code**: nó hiện tên nhánh hiện tại (ví dụ `feat/add-daily-8am-cities` hoặc `main`).
- Hoặc gõ trong terminal WSL:
  ```bash
  cd ~/seoul-haneul
  git branch
  ```
  *(Dòng có dấu `*` màu xanh là nhánh bạn đang đứng.)*

---

### Cách A: Muốn đẩy nhánh mới lên GitHub để lưu/xem (CHƯA đụng tới `main`)
Dùng khi bạn muốn đưa nhánh `feat/add-daily-8am-cities` lên GitHub làm bản sao dự phòng hoặc xem thay đổi trên web trước khi gộp vào `main`:

- **Trong VS Code (Source Control):** Bấm nút **`Publish Branch`** (nếu có file chưa commit thì nhập message và bấm **Commit** trước, rồi bấm **Publish Branch**).
- **Hoặc bằng Terminal:**
  ```bash
  cd ~/seoul-haneul
  git push -u origin feat/add-daily-8am-cities
  ```

---

### Cách B: Chốt chạy thật cho cả 11 thành phố (Gộp vào `main` & Push)
Khi bạn hài lòng với 11 thành phố và muốn GitHub Actions tự chạy mỗi 6 tiếng cho cả 11 thành phố:

1. **Chuyển về nhánh `main` và gộp code mới vào:**
   ```bash
   cd ~/seoul-haneul
   git checkout main
   git merge --no-ff feat/add-daily-8am-cities
   ```
2. **Đẩy `main` lên GitHub:**
   - Bấm nút **`Sync Changes`** trong tab **Source Control** của VS Code, **hoặc** chạy:
     ```bash
     git push origin main
     ```
3. *(Tùy chọn)* Vào tab **Actions** trên GitHub → chọn **Seoul Haneul 6-Hour Weather ETL** → bấm **Run workflow** để thấy cả 11 thành phố chạy xanh ngay lập tức.

---

### Cách C: Hướng dẫn Revert / Quay xe an toàn (3 tình huống hay gặp)

| Tình huống | Mục tiêu | Làm đúng lệnh sau |
| :--- | :--- | :--- |
| **1. Đang sửa dở, CHƯA commit**, muốn bỏ hết sửa lại từ đầu | Xóa mọi chỉnh sửa chưa lưu về đúng commit gần nhất | **VS Code:** Bấm biểu tượng mũi tên quay vòng (**Discard All Changes**) ở Source Control.<br>**Terminal:** `git checkout -- .` |
| **2. Đang ở nhánh mới (`feat/add-daily-8am-cities`) đã commit**, nhưng đổi ý không thích nữa, muốn quay lại bản 5 thành phố cũ | Bỏ nhánh thử nghiệm, giữ `main` nguyên vẹn 100% | `git checkout main`<br>`git branch -D feat/add-daily-8am-cities` |
| **3. Lỡ merge vào `main` và push lên GitHub rồi** mới phát hiện lỗi | Tạo 1 commit đảo ngược hoàn toàn bản merge đó về trạng thái trước, không làm hỏng lịch sử Git | `git checkout main`<br>`git revert -m 1 HEAD`<br>`git push origin main` |

> **Mẹo nhớ nhanh:** Nếu bị rối ở màn hình Source Control của VS Code, chỉ cần nhìn xem **góc dưới bên trái** đang là `main` hay `feat/...`, và nhớ `git status` luôn cho bạn biết chính xác đang có gì chưa lưu mà không làm thay đổi bất kỳ file nào!

---

## 4. Lệnh kiểm tra nhanh dữ liệu 11 thành phố trên Cloudflare D1

```bash
cd ~/seoul-haneul
npx wrangler d1 execute seoul-haneul --remote --command \
  "SELECT c.city_name, c.local_timezone, COUNT(*) AS rows, MAX(w.recorded_at) AS latest_utc FROM hourly_weather w JOIN dim_city c ON w.city = c.city GROUP BY c.city_name, c.local_timezone ORDER BY rows DESC, c.city_name;"
```

---

## 5. Tính năng Historical Backfill (Kéo dữ liệu các ngày lịch sử cụ thể)

### Việc đã làm
Đã nâng cấp [src/extract.py](./src/extract.py) hỗ trợ tùy chọn `--dates YYYY-MM-DD ...` và chạy kéo hoàn chỉnh **8 mốc ngày lịch sử** cho đủ **11 thành phố** (5 thành phố nhóm 6h UTC × 4 mốc/ngày + 6 thành phố nhóm 8am local × 1 mốc/ngày):

- **8 ngày đã kéo:** `2022-08-01`, `2024-04-21`, `2025-04-21`, `2026-02-14`, `2026-04-21`, `2026-06-06`, `2026-08-15`, `2026-10-10`.
- **Kết quả thực tế:**
  - `extract.py --dates ...` kéo **208 dòng lịch sử** (`88` file Parquet mới), cộng với **312 dòng hiện tại** = **520 dòng tổng cộng** (`220` file Parquet).
  - `validate.py` đạt **6/6 PASS** (`0` dòng trùng, `0` dòng sai lịch).
  - `load_d1.py` nạp sạch **520 dòng** lên Cloudflare D1 `seoul-haneul` (`80` dòng/thành phố nhóm 6h; `20` dòng/thành phố nhóm 8am; dung lượng toàn DB chỉ **0.13 MB**).

### Nguyên lý tư duy Data Engineering đằng sau

1. **Dùng Archive API thay vì Forecast API:**
   Endpoint dự báo (`api.open-meteo.com/v1/forecast`) chỉ giữ dữ liệu quá khứ khoảng ~3 tháng gần nhất. Để lấy lại dữ liệu các năm 2022–2026, `extract.py` tự động chuyển sang **`archive-api.open-meteo.com/v1/archive`** (kho lưu trữ thời tiết lịch sử) khi có cờ `--dates`.
2. **Tại sao phải kéo dư `±1 ngày UTC` (`target_date - 1` đến `target_date + 1`) rồi mới lọc?**
   Vì mốc `08:00` sáng giờ địa phương ở phía Đông (như **Sapporo** `23:00Z` hay **Auckland** `19:00Z`/`20:00Z`) nằm ở **ngày hôm trước theo giờ UTC**! Kéo dư ±1 ngày bảo đảm mọi thành phố đều lấy đúng ngày dương lịch địa phương của mình (kể cả tự động đổi `15:00Z` ↔ `16:00Z` ở Seattle và `19:00Z` ↔ `20:00Z` ở Auckland theo DST).
3. **Tái sử dụng 1 pipeline duy nhất (Zero Bloat & Idempotency):**
   - Không viết script rời rạc: chế độ `--dates` dùng chung hàm lọc lịch (`filter_city_schedule`), dùng chung chốt kiểm tra `validate.py` và dùng chung `load_d1.py` (`INSERT OR REPLACE` theo khóa chính `(city, recorded_at)`).
   - GitHub Actions mỗi 6 tiếng vẫn chạy `python src/extract.py` **không có `--dates`**, nên robot tự động vẫn chỉ kéo cửa sổ gần đây cực nhẹ như cũ.
4. **Dữ liệu thật có thể thiếu cảm biến ở quá khứ xa (`2022-08-01`):**
   Open-Meteo Archive có đủ nhiệt độ/độ ẩm/mưa cho `2022-08-01`, nhưng nguồn Air Quality (`pm2_5`...) bắt đầu phủ dữ liệu sau mốc này nên `2022-08-01` có `pm2_5 = NULL` và `aqi_category = 'Unknown'`. Vì pipeline đã thiết kế cho phép `NULL` hợp lệ ở các chỉ số cảm biến thiếu, `validate.py` vẫn cho qua an toàn thay vì làm sập cả lô dữ liệu.

### Cách tự kéo thêm ngày lịch sử khác bất cứ lúc nào
```bash
cd ~/seoul-haneul
source ~/ml-env/bin/activate
python src/extract.py --dates 2023-12-25 2024-01-01
python src/validate.py
python src/load_d1.py
```
