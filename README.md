# 🌧 พยากรณ์ฝนล่วงหน้า 72 ชั่วโมง — 44 สถานี ภาคเหนือ/ตะวันตกของไทย

เว็บแอปรันบนเครื่อง (local) แสดงพยากรณ์ฝน 3 วันข้างหน้า + ฝนตรวจวัดจริงจากดาวเทียมแบบ near-real-time
สำหรับสถานีวัดฝน 44 จุด โดยใช้ **Google Earth Engine (GEE)** เป็นแหล่งข้อมูลหลัก

**ความสามารถ**
- แผนที่ดาวเทียม (Esri World Imagery / Sentinel-2) + **ขอบเขตตำบล** 13 จังหวัด + หมุด 44 สถานีพร้อม label ภาษาไทย
- **Animation** ฝน/เมฆเคลื่อนที่: ย้อนหลัง 24 ชม. (ดาวเทียม GSMaP) → ล่วงหน้า 72 ชม. (GFS+ECMWF) พร้อมแถบเวลา เล่น/หยุด
- ปุ่มสร้าง **วิดีโอ GIF** (เรนเดอร์บนเซิร์ฟเวอร์ GEE) ทั้งย้อนหลังและพยากรณ์
- **สถิติต่อสถานี**: ฝนราย 3 ชม. แยกโมเดล (GFS / ECMWF / Blend), ฝนรายวัน, รวม 72 ชม., ฝนจริง 24/48 ชม., เทียบค่าปกติ (CHIRPS 1991–2020), โอกาสเกิดฝน, ลม, เมฆ
- เรดาร์กรมอุตุฯ (TMD) ล่าสุดผ่าน RainViewer (เปิด/ปิดได้)
- ตารางจัดอันดับ 44 สถานี เรียงตามฝนพยากรณ์/ฝนจริง คลิกเลือกดูรายละเอียด

---

## 1) สิ่งที่ต้องมี (KEY ที่จำเป็น)

มี **key เดียว** ที่ต้องเตรียม คือสิทธิ์เข้าใช้ Google Earth Engine:

| สิ่งที่ต้องมี | รายละเอียด |
|---|---|
| บัญชี Google + **Google Cloud Project** | สร้างฟรีที่ console.cloud.google.com |
| เปิดใช้ **Earth Engine API** ใน project | APIs & Services → Enable "Google Earth Engine API" |
| **ลงทะเบียน project กับ Earth Engine** | https://code.earthengine.google.com/register — เลือก Noncommercial (ฟรี) และ**ต้องตอบแบบสอบถาม eligibility** (บังคับตั้งแต่ ก.ย. 2025) |
| ตั้งค่า `EE_PROJECT` | ใส่ project id ของคุณ (ดูข้อ 2) |

> ❌ ไม่ต้องมี key อื่นเลย — Esri basemap, EOX Sentinel-2, Open-Meteo, RainViewer ใช้ฟรีแบบไม่มี key (แสดง attribution ตามเงื่อนไขแล้วใน UI)

## 2) ติดตั้งและรัน (ครั้งแรก)

> 💡 **ทางลัด:** เปิด [main.ipynb](main.ipynb) แล้วรันเซลล์จากบนลงล่าง — notebook พาทำครบทุกขั้นตอน (ติดตั้ง → authorize EE → เช็คทุกบริการ → ดูผลลัพธ์ทุก process → เปิดเว็บแอป) หรือทำผ่าน command line ตามด้านล่างก็ได้

```powershell
cd "d:\GEE _project"

# 1. สร้าง venv + ติดตั้ง dependencies + ดาวน์โหลดขอบเขตตำบล (GADM)
.\run.ps1 -Setup

# 2. ยืนยันตัวตน Earth Engine (เปิด browser ครั้งเดียว แล้ว token ถูกจำไว้)
.\.venv\Scripts\earthengine.exe authenticate

# 3. ตั้ง project id ของคุณ (ทำครั้งเดียว — สร้างไฟล์เก็บไว้ถาวร)
Set-Content -Encoding utf8 data\ee_project.txt "your-project-id"
#    (หรือจะใช้  $env:EE_PROJECT = "your-project-id"  ต่อ shell ก็ได้)

# 4. รัน
.\run.ps1
```

เปิด **http://localhost:8000**

ครั้งถัดไป: แค่ `.\run.ps1` (project id ถูกจำไว้ใน `data\ee_project.txt` แล้ว)

> เซิร์ฟเวอร์มี **cache warmer** อุ่นข้อมูล GEE ล่วงหน้าตั้งแต่เปิดและ refresh ทุก ~25 นาที — คำขอแรกหลังเปิดเซิร์ฟเวอร์ใหม่อาจช้า ~30–60 วินาที (ถ้าเปิดหน้าเว็บก่อน warmer ทำงานเสร็จ) หลังจากนั้นเร็วตลอด

## 3) แหล่งข้อมูล (ตรวจสอบกับ GEE Catalog จริง เมื่อ 2026-07-06)

| ชุดข้อมูล | บทบาท | ความละเอียด | ความถี่ | ความสด (latency) |
|---|---|---|---|---|
| `JAXA/GPM_L3/GSMaP/v8/operational` (band `hourlyPrecipRateGC` — ปรับแก้ด้วยสถานีวัดจริงแล้ว) | **ฝนตรวจวัดจริง** (หลัก) | 0.1° (~11 กม.) | รายชั่วโมง | ~12–24 ชม. ใน GEE |
| `NOAA/GFS0P25` | **พยากรณ์หลัก**: ฝน เมฆ ลม อุณหภูมิ | 0.25° (~28 กม.) | รอบใหม่ทุก 6 ชม., step รายชั่วโมง | ~4–8 ชม.หลังรอบ |
| `ECMWF/NRT_FORECAST/IFS/OPER` | **พยากรณ์ร่วม** (โมเดลที่แม่นสุดในกลุ่ม NWP) | 0.25° | รอบ 00z/12z, step 3 ชม. | ~7–9 ชม.หลังรอบ |
| `UCSB-CHG/CHIRPS/DAILY` | ค่าปกติ (climatology 1991–2020) | 0.05° | รายวัน | ~5 สัปดาห์ (ใช้เฉพาะ normals) |
| Open-Meteo API | โอกาสเกิดฝน + เทียบโมเดลรายจุด (best_match/ECMWF/GFS) | จุดพิกัด | รายชั่วโมง | เกือบ real-time |
| RainViewer + เรดาร์ TMD | เรดาร์จริงย้อนหลัง 2 ชม. (ตั้งแต่ 1 ม.ค. 2026 เหลือเฉพาะ past radar) | เรดาร์ | 10 นาที | นาที |

**เกร็ดเทคนิคสำคัญที่โค้ดจัดการให้แล้ว**
- GFS: `total_precipitation_surface` เป็นค่าสะสมแบบ **รีเซ็ตทุก 6 ชม.** (สูตร `((F-1)%6)+1`) → โค้ด de-accumulate เป็นราย 3 ชม. ให้ถูกต้อง
- ECMWF: `total_precipitation_sfc` เป็น **เมตร สะสมจากชั่วโมง 0** → โค้ดลบค่าต่อเนื่อง ×1000 เป็น มม./3 ชม.
- เลือก "รอบพยากรณ์ล่าสุดที่ครบ 72 ชม." อัตโนมัติ (กันรอบที่ ingest ยังไม่ครบ)
- ภาพเมฆ: GEE **ไม่มี Himawari** → ใช้เมฆพยากรณ์ GFS (`total_cloud_cover_entire_atmosphere`) ซึ่งเป็นชั้นบรรยากาศจากโมเดล ไม่ใช่ภาพถ่ายดาวเทียมตรง
- WeatherNext 2 (โมเดล AI ของ Google DeepMind ใน GEE) แม่นมากแต่**ต้องขอสิทธิ์ผ่านฟอร์มก่อน** — ยังไม่เปิดใช้ในแอป (ดู "อัปเกรดต่อ" ด้านล่าง)

## 4) วิธีคำนวณ

- **Blend พยากรณ์** = 0.5×ECMWF + 0.5×GFS (ราย 3 ชม. ต่อสถานี) — งานวิจัย multi-model ensemble ชี้ว่าการรวมโมเดลลด error กว่าโมเดลเดี่ยว; แสดงช่วงความไม่แน่นอน (spread) = |GFS−ECMWF|
- **ฝนจริงต่อสถานี** = ค่าพิกเซล GSMaP (gauge-calibrated) ที่ตำแหน่งสถานี รวม 24/48 ชม.
- **% ของค่าปกติ** = ฝนจริง 24 ชม. ÷ ค่าเฉลี่ยรายวัน CHIRPS (1991–2020, ±10 วันรอบวันนี้)
- ⚠ พิกเซลข้อมูล 11–28 กม. — ค่าที่แสดงคือ **ค่าเฉลี่ยพื้นที่** รอบสถานี ไม่ใช่ปริมาณที่หัววัดพอดี โดยเฉพาะฝน convective ภูเขาอาจต่างจากจุดจริงได้มาก

## 5) งานวิจัยอ้างอิง (ความแม่นยำของแหล่งข้อมูล/วิธีการ)

**ดาวเทียมวัดฝน (GSMaP / IMERG) ในไทย–เอเชียตะวันออกเฉียงใต้**
1. Mega T. et al. (2019) "Gauge-Adjusted Global Satellite Mapping of Precipitation" *IEEE Trans. Geosci. Remote Sens.* 57(4) — วิธี gauge-calibration ของ band `hourlyPrecipRateGC` ที่แอปนี้ใช้ doi:10.1109/TGRS.2018.2870199
2. Kubota T. et al. (2020) "Global Satellite Mapping of Precipitation (GSMaP) Products in the GPM Era" ใน *Satellite Precipitation Measurement*, Springer doi:10.1007/978-3-030-24568-9_20
3. Dandridge C. et al. (2019) "Evaluation of Satellite-Based Rainfall Estimates in the Lower Mekong River Basin" *Remote Sensing* 11(22):2709 — ประเมินดาวเทียมฝนในลุ่มโขง (ครอบคลุมไทย) doi:10.3390/rs11222709
4. Chokngamwong R. & Chiu L. (2008) "Thailand Daily Rainfall and Comparison with TRMM Products" *J. Hydrometeorology* 9(2) — งานตรวจสอบกับสถานีไทยโดยตรง (ยุค TRMM) doi:10.1175/2007JHM876.1
5. Huffman G. et al. (2023) *IMERG V07 Algorithm Theoretical Basis Document*, NASA GSFC — V07 ปรับปรุงความแม่นในเขตร้อนชัดเจนจาก V06

**ความแม่นของโมเดลพยากรณ์ (NWP / AI)**
6. Haiden T. et al. (2023) "Evaluation of ECMWF forecasts" *ECMWF Tech. Memo* — ยืนยัน IFS เป็น NWP ที่ skill สูงสุดในกลุ่ม global model (เหตุผลที่ blend ให้น้ำหนัก ECMWF)
7. Lam R. et al. (2023) "Learning skillful medium-range global weather forecasting" (**GraphCast**) *Science* 382:1416–1421 — AI ชนะ ECMWF HRES ~90% ของตัวชี้วัด doi:10.1126/science.adi2336
8. Price I. et al. (2025) "Probabilistic weather forecasting with machine learning" (**GenCast**) *Nature* 637:84–90 — ชนะ ECMWF ENS 97% ของตัวชี้วัด (พื้นฐานของ WeatherNext ใน GEE) doi:10.1038/s41586-024-08252-9
9. Lang S. et al. (2024) "AIFS — ECMWF's data-driven forecasting system" arXiv:2406.01465
10. Zhang Y. et al. (2023) "Skilful nowcasting of extreme precipitation with NowcastNet" *Nature* 619:526–532 doi:10.1038/s41586-023-06184-4

**การรวมโมเดล / ปรับแก้อคติ**
11. Cannon A. et al. (2015) "Bias correction of GCM precipitation by quantile mapping" *J. Climate* 28(17) doi:10.1175/JCLI-D-14-00754.1
12. Krishnamurti T.N. et al. (2000) "Multimodel Ensemble Forecasts for Weather and Seasonal Climate" *J. Climate* 13 — รากฐานว่า multi-model blend แม่นกว่าโมเดลเดี่ยว

> หมายเหตุ: รายการนี้เรียบเรียงจากฐานความรู้ของผู้พัฒนา ควรตรวจ DOI ก่อนอ้างอิงเชิงวิชาการ

## 6) โครงสร้างโปรเจกต์

```
GEE _project\
├── backend\
│   ├── main.py          # FastAPI endpoints + เสิร์ฟ frontend
│   ├── config.py        # dataset IDs, bbox, palette, weights
│   ├── gee_service.py   # EE init, เลือกรอบพยากรณ์, เฟรม animation, GIF
│   ├── gee_stats.py     # สถิติต่อสถานี (observed/forecast/climatology)
│   ├── openmeteo.py     # พยากรณ์รายจุด 44 สถานี (1 call)
│   └── cache.py         # TTL cache
├── frontend\            # Leaflet + ECharts (ไทย)
│   └── data\            # tambon.geojson + stations.json (สร้างโดย prepare script)
├── scripts\prepare_boundaries.py   # ดาวน์โหลดขอบตำบล → กรอง 13 จังหวัด → tag สถานี
├── data\stations.json   # พิกัด 44 สถานี (ต้นฉบับ)
├── requirements.txt
└── run.ps1
```

## 7) ข้อจำกัด & อัปเกรดต่อ

- **ขอบเขตตำบล**: ใช้ OpenGISData-Thailand (ครบ 7,367 ตำบล มีชื่อไทยทุกระดับ — ตรวจแล้วแม่นยำ) แต่ repo ไม่ระบุ license → เหมาะกับใช้ส่วนตัวบนเครื่องเท่านั้น ถ้าจะเผยแพร่แอป ให้เปลี่ยนเป็น OCHA/HDX COD-AB (CC BY-IGO จากกรมแผนที่ทหาร, มี `ADM3_TH`): https://data.humdata.org/dataset/cod-ab-tha — หมายเหตุ: GADM 4.1 ถูกทดสอบแล้วพบว่าใช้ไม่ได้ (ตำบลหายไป ~20%, ไม่มีชื่อไทย)
- **WeatherNext 2** (`projects/gcp-public-data-weathernext/assets/weathernext_2_0_0_mean`): AI forecast ของ DeepMind ใน GEE — สมัครฟรีผ่าน WeatherNext Data Request form แล้วเพิ่มเป็นโมเดลที่สามใน blend ได้ (โครงโค้ดรองรับใน `config.BLEND_WEIGHTS`)
- ภาพเมฆเป็นผลโมเดล GFS ไม่ใช่ภาพถ่าย Himawari (GEE ไม่มี Himawari) — ถ้าต้องการภาพเมฆถ่ายจริง ต้องต่อ tile จากแหล่งนอก GEE เช่น JMA/NICT
- ลิงก์ tile/GIF ของ GEE หมดอายุใน ~2 ชม. — backend refresh cache อัตโนมัติทุก 30 นาที
- IMERG V08 และ ECMWF AIFS ยังไม่เข้า GEE (ตรวจ 2026-07-06) — ควรเช็คซ้ำเป็นระยะ

## 8) การเตรียมข้อมูลย้อนหลัง (Historical Data)

ระบบมี Background Task สำหรับดึงข้อมูลย้อนหลังรายสถานี (CHIRPS, ERA5-Land, GSMaP) เพื่อนำมาประเมินความแม่นยำ (Verification) และปรับแก้ (Bias Correction) ในอนาคต ข้อมูลจะถูกบันทึกในแฟ้ม `data/historical/` แบบ JSONL

**วิธีสั่ง Build:**
สามารถเรียกผ่าน HTTP POST (เช่น ใช้ cURL หรือ Postman) ขณะที่ Server กำลังรันอยู่:
```powershell
curl -X POST "http://localhost:8000/api/historical/build?start_year=2024&start_month=1&end_year=2024&end_month=12"
```

**วิธีดูสถานะการ Build:**
```powershell
curl "http://localhost:8000/api/historical/status"
```

**วิธีดึงข้อมูลย้อนหลังรายสถานี:**
```powershell
# ดึงข้อมูลรายวัน
curl "http://localhost:8000/api/historical/station/s01?freq=daily"

# ดึงข้อมูลรายชั่วโมง
curl "http://localhost:8000/api/historical/station/s01?freq=hourly"
```
*หมายเหตุ: งานดึงข้อมูลย้อนหลังเป็นงานที่ใช้เวลานานและมีการเรียก GEE ค่อนข้างมาก ควรหลีกเลี่ยงการสั่งดึงข้อมูลจำนวนหลายปีรวดเดียว หรือสั่งขณะที่ระบบมีคนใช้งานหนาแน่น*

## 9) การทดสอบระบบ (Testing)

หลังจากติดตั้งหรือแก้ไขโค้ด สามารถรันการทดสอบได้ดังนี้:

**1. Unit Tests**
```powershell
pytest tests/
```

**2. Smoke Test (ต้องเปิด Server ทิ้งไว้)**
รันสคริปต์เพื่อเช็คว่า API หลักทั้งหมดทำงานได้ปกติ:
```powershell
python scripts/smoke_test.py
```
