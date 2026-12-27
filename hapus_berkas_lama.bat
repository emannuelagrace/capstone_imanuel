@echo off
rem Jalankan dari folder utama proyek (yang berisi docker-compose.yml)
if not exist docker-compose.yml (echo Jalankan dari folder utama proyek. & exit /b 1)
del /q "app\corpus\crawler.py" 2>nul
del /q "app\corpus\drive.py" 2>nul
del /q "web\src\AmbilOtomatis.tsx" 2>nul
rmdir /s /q "data\korpus\10_TAHUN_2026-b69415" 2>nul
rmdir /s /q "data\korpus\11_TAHUN_2026-65f378" 2>nul
rmdir /s /q "data\korpus\13_TAHUN_2026-d7c6db" 2>nul
rmdir /s /q "data\korpus\16_POJK_04_2020-397689" 2>nul
rmdir /s /q "data\korpus\16_TAHUN_2026-33ec95" 2>nul
rmdir /s /q "data\korpus\18_TAHUN_2026-a67973" 2>nul
rmdir /s /q "data\korpus\1_POJK_04_2021-8c76f5" 2>nul
rmdir /s /q "data\korpus\1_TAHUN_2026-954383" 2>nul
rmdir /s /q "data\korpus\21_TAHUN_2011-88cfb4" 2>nul
rmdir /s /q "data\korpus\21_TAHUN_2026-46b334" 2>nul
rmdir /s /q "data\korpus\23_SEOJK_06_2025-16f54e" 2>nul
rmdir /s /q "data\korpus\23_TAHUN_2026-0ae3f7" 2>nul
rmdir /s /q "data\korpus\23_Tahun_1999-9130a1" 2>nul
rmdir /s /q "data\korpus\24_TAHUN_2026-04926f" 2>nul
rmdir /s /q "data\korpus\25_TAHUN_2026-1ee67f" 2>nul
rmdir /s /q "data\korpus\28_TAHUN_2026-2c6536" 2>nul
rmdir /s /q "data\korpus\33_TAHUN_2026-e574f5" 2>nul
rmdir /s /q "data\korpus\3_TAHUN_2011-b63ced" 2>nul
rmdir /s /q "data\korpus\4_2023-af1ca2" 2>nul
rmdir /s /q "data\korpus\4_TAHUN_2023-a9ee4f" 2>nul
rmdir /s /q "data\korpus\5_TAHUN_2026-9a5ff4" 2>nul
rmdir /s /q "data\korpus\6_TAHUN_2026-8ca303" 2>nul
rmdir /s /q "data\korpus\7_TAHUN_2011-c6b127" 2>nul
rmdir /s /q "data\korpus\7_TAHUN_2026-a7270e" 2>nul
rmdir /s /q "data\korpus\NOMOR_15_TAHUN_2026-d88329" 2>nul
echo Selesai.
