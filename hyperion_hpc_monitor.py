import streamlit as st
import psutil
import pandas as pd
import time
import platform
from datetime import datetime

# ==============================================================
# KONFIGURASI HALAMAN
# ==============================================================
st.set_page_config(
    page_title="HyperION: HPC Resource Monitor",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==============================================================
# SESSION STATE INIT
# (menyimpan nilai sebelumnya agar bisa hitung delta Disk I/O
#  dan menghitung jumlah refresh tanpa memory leak)
# ==============================================================
if "prev_disk_io" not in st.session_state:
    st.session_state.prev_disk_io = psutil.disk_io_counters()
    st.session_state.prev_time = time.time()

if "refresh_count" not in st.session_state:
    st.session_state.refresh_count = 0

# ==============================================================
# HEADER / IDENTITAS APLIKASI
# ==============================================================
st.title("⚡ HyperION: HPC Resource Monitor")
st.caption(
    "Real-Time Hardware Monitoring Tool — Tugas Besar Mata Kuliah Komputasi "
    "Tingkat Tinggi (High Performance Computing). Memantau CPU, GPU, RAM, dan "
    "Disk I/O secara langsung, lengkap dengan analisis proses multitasking dan "
    "rekomendasi optimasi berbasis rule-based AI."
)
st.markdown(
    f"**Waktu Pembaruan Terakhir:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  |  "
    f"**Siklus Refresh ke-:** {st.session_state.refresh_count}"
)
st.divider()

# ==============================================================
# SIDEBAR
# ==============================================================
with st.sidebar:
    st.header("⚙️ Pengaturan")
    refresh_interval = st.slider("Interval Refresh (detik)", min_value=1, max_value=10, value=2)
    st.info("Aplikasi ini melakukan auto-refresh secara berkala untuk menampilkan data real-time.")
    st.markdown("---")
    st.markdown("**Info Sistem**")
    st.text(f"Sistem Operasi : {platform.system()} {platform.release()}")
    st.text(f"Core Logical   : {psutil.cpu_count(logical=True)}")
    st.text(f"Core Physical  : {psutil.cpu_count(logical=False)}")
    st.text(f"Arsitektur     : {platform.machine()}")

# ==============================================================
# 1. METRIK CPU
# ==============================================================
st.subheader("🧠 CPU (Central Processing Unit)")

cpu_total = psutil.cpu_percent(interval=0.5)
cpu_per_core = psutil.cpu_percent(interval=0.5, percpu=True)

col1, col2, col3 = st.columns(3)

with col1:
    st.metric("Total Penggunaan CPU", f"{cpu_total:.1f} %")

with col2:
    try:
        freq = psutil.cpu_freq()
        if freq is not None and freq.current:
            current_ghz = freq.current / 1000
            st.metric("Clock Speed Saat Ini", f"{current_ghz:.2f} GHz")
        else:
            st.metric("Clock Speed Saat Ini", "Tidak Tersedia")
    except Exception:
        st.metric("Clock Speed Saat Ini", "Diblokir OS")
        st.caption("⚠️ Pembacaan clock speed diblokir oleh sistem operasi (umum terjadi di Windows).")

with col3:
    try:
        temps = psutil.sensors_temperatures()
        if temps:
            first_sensor = list(temps.values())[0]
            temp_val = first_sensor[0].current
            st.metric("Suhu CPU (approx)", f"{temp_val:.1f} °C")
        else:
            st.metric("Suhu CPU", "Sensor Tidak Terdeteksi")
    except Exception:
        st.metric("Suhu CPU", "Diblokir OS")
        st.caption("⚠️ Pembacaan suhu CPU tidak didukung / diblokir oleh sistem operasi (umum terjadi di Windows).")

st.markdown("**Utilisasi Per-Core (%)**")
df_cores = pd.DataFrame({
    "Core": [f"Core {i}" for i in range(len(cpu_per_core))],
    "Penggunaan (%)": cpu_per_core
}).set_index("Core")
st.bar_chart(df_cores)

st.divider()

# ==============================================================
# 2. METRIK GPU (dengan fail-safe jika tidak ada dedicated GPU)
# ==============================================================
st.subheader("🎮 GPU (Graphics Processing Unit)")

gpu_detected = False
try:
    import GPUtil
    gpus = GPUtil.getGPUs()
    if gpus:
        gpu_detected = True
        gpu_cols = st.columns(len(gpus))
        for idx, gpu in enumerate(gpus):
            with gpu_cols[idx]:
                st.metric(f"GPU {idx}: {gpu.name}", f"{gpu.load * 100:.1f} %")
                st.progress(min(max(gpu.load, 0.0), 1.0))
                st.caption(
                    f"VRAM: {gpu.memoryUsed:.0f}/{gpu.memoryTotal:.0f} MB | "
                    f"Suhu: {gpu.temperature:.0f} °C"
                )
except ImportError:
    gpu_detected = False
except Exception:
    gpu_detected = False

if not gpu_detected:
    st.info(
        "ℹ️ Dedicated GPU (Nvidia/AMD) tidak terdeteksi, atau library 'GPUtil' belum "
        "terpasang. Kemungkinan sistem hanya menggunakan Integrated GPU (mis. Intel "
        "UHD/Iris Xe) yang tidak memiliki metrik beban standar melalui psutil. "
        "Jalankan `pip install gputil` untuk mendukung monitoring GPU Nvidia."
    )

st.divider()

# ==============================================================
# 3. METRIK MEMORI (RAM)
# ==============================================================
st.subheader("💾 Memori (RAM)")

mem = psutil.virtual_memory()
mem_used_gb = mem.used / (1024 ** 3)
mem_total_gb = mem.total / (1024 ** 3)
mem_available_gb = mem.available / (1024 ** 3)

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("RAM Terpakai", f"{mem_used_gb:.2f} GB")
with col2:
    st.metric("RAM Tersedia", f"{mem_available_gb:.2f} GB")
with col3:
    st.metric("Total Persentase Konsumsi", f"{mem.percent:.1f} %")

st.progress(min(mem.percent / 100, 1.0))
st.caption(f"Total Kapasitas RAM Terpasang: {mem_total_gb:.2f} GB")

st.divider()

# ==============================================================
# 4. METRIK PENYIMPANAN (DISK I/O)
# ==============================================================
st.subheader("🗄️ Penyimpanan (Disk I/O)")

current_disk_io = psutil.disk_io_counters()
current_time = time.time()

time_delta = current_time - st.session_state.prev_time
if time_delta <= 0:
    time_delta = 1e-6

read_bytes_delta = current_disk_io.read_bytes - st.session_state.prev_disk_io.read_bytes
write_bytes_delta = current_disk_io.write_bytes - st.session_state.prev_disk_io.write_bytes

read_speed_mbps = max((read_bytes_delta / time_delta) / (1024 ** 2), 0)
write_speed_mbps = max((write_bytes_delta / time_delta) / (1024 ** 2), 0)

col1, col2 = st.columns(2)
with col1:
    st.metric("Kecepatan Baca (Read)", f"{read_speed_mbps:.2f} MB/s")
with col2:
    st.metric("Kecepatan Tulis (Write)", f"{write_speed_mbps:.2f} MB/s")

try:
    disk_usage = psutil.disk_usage('/')
    st.caption(
        f"Kapasitas Disk: {disk_usage.used / (1024 ** 3):.1f} GB terpakai dari "
        f"{disk_usage.total / (1024 ** 3):.1f} GB ({disk_usage.percent}%)"
    )
except Exception:
    st.caption("⚠️ Informasi kapasitas disk tidak tersedia untuk path ini.")

# simpan nilai saat ini untuk perhitungan delta di siklus berikutnya
st.session_state.prev_disk_io = current_disk_io
st.session_state.prev_time = current_time

st.divider()

# ==============================================================
# 5. ANALISIS MULTITASKING (PROSES INTENSIF)
# ==============================================================
st.subheader("📊 Analisis Proses Multitasking Intensif")
st.caption("Deteksi otomatis proses browser & aplikasi video conference yang memakan daya komputasi tinggi.")

target_keywords = ["chrome", "msedge", "firefox", "brave", "opera", "zoom", "teams"]

# priming: psutil memerlukan dua kali pemanggilan cpu_percent untuk hasil akurat
for proc in psutil.process_iter():
    try:
        proc.cpu_percent(None)
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        continue

time.sleep(0.15)

process_list = []
for proc in psutil.process_iter(['pid', 'name', 'memory_percent']):
    try:
        pname = proc.info['name'] or ""
        pname_lower = pname.lower()
        if any(keyword in pname_lower for keyword in target_keywords):
            cpu_p = proc.cpu_percent(None)
            mem_p = proc.info['memory_percent'] or 0.0
            process_list.append({
                "PID": proc.info['pid'],
                "Nama Proses": pname,
                "CPU (%)": round(cpu_p, 2),
                "Memori (%)": round(mem_p, 2)
            })
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        continue

df_proc = pd.DataFrame()
if process_list:
    df_proc = pd.DataFrame(process_list)
    df_proc = df_proc.sort_values(by="CPU (%)", ascending=False).reset_index(drop=True)
    st.dataframe(df_proc, use_container_width=True)
    total_target_cpu = df_proc["CPU (%)"].sum()
    st.caption(f"Total kontribusi CPU dari proses browser/video-conference terdeteksi: **{total_target_cpu:.1f}%**")
else:
    st.success("✅ Tidak ada proses browser atau video conference intensif yang terdeteksi saat ini.")

st.divider()

# ==============================================================
# 6. REKOMENDASI ASISTEN AI (RULE-BASED)
# ==============================================================
st.subheader("🤖 Rekomendasi Asisten AI")

if cpu_total > 80 or mem.percent > 85:
    warning_msg = "**Beban sistem tinggi terdeteksi!** Berikut rekomendasi optimasi:\n\n"
    if cpu_total > 80:
        warning_msg += (
            f"- Penggunaan CPU saat ini **{cpu_total:.1f}%**, mendekati batas maksimal. "
            "Pertimbangkan menutup beberapa tab browser (Chrome/Edge/Firefox) yang tidak digunakan.\n"
        )
    if mem.percent > 85:
        warning_msg += (
            f"- Penggunaan RAM saat ini **{mem.percent:.1f}%**, sudah cukup tinggi. "
            "Tutup aplikasi latar belakang yang tidak diperlukan agar terhindar dari swapping berlebih.\n"
        )
    if not df_proc.empty:
        top_proc = df_proc.iloc[0]
        warning_msg += (
            f"- Proses **{top_proc['Nama Proses']}** (PID {top_proc['PID']}) menggunakan "
            f"**{top_proc['CPU (%)']:.1f}%** CPU. Jika ini adalah Zoom/Teams, coba matikan video "
            "HD atau efek latar belakang virtual untuk mengurangi beban komputasi.\n"
        )
    warning_msg += (
        "- Batasi multitasking berat (rendering, kompilasi, streaming) hingga beban sistem kembali normal.\n"
        "- Pertimbangkan restart aplikasi yang mengalami memory leak "
        "(penggunaan memori terus naik tanpa pernah turun)."
    )
    st.warning(warning_msg)
else:
    st.success(
        f"✅ Performa sistem multi-core berjalan **optimal**. "
        f"CPU: {cpu_total:.1f}% | RAM: {mem.percent:.1f}%. "
        "Tidak ada indikasi bottleneck signifikan. Sistem siap menerima beban kerja tambahan."
    )

st.divider()
st.caption("HyperION HPC Resource Monitor — dibangun dengan Streamlit & psutil.")

# ==============================================================
# 7. MEKANISME AUTO-REFRESH (aman, tanpa infinite loop membekukan UI)
# ==============================================================
# Pola ini menjeda eksekusi skrip sejenak lalu memicu rerun terkontrol
# oleh Streamlit sendiri (bukan while True manual), sehingga tidak
# menimbulkan memory leak maupun freeze pada browser.
st.session_state.refresh_count += 1
time.sleep(refresh_interval)
st.rerun()