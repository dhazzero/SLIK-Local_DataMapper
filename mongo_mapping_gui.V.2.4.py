import csv
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from datetime import datetime
import calendar
import numpy as np
from pymongo import MongoClient


# ==========================
#   KONFIGURASI KONSTAN
# ==========================

PK_D01 = "NOMOR CIF DEBITUR"
PK_F01 = "NOMOR REKENING FASILITAS"
JHT_COL = "JUMLAH HARI TUNGGAKAN"
KOLEK_COL = "KODE KOLEKTIBILITAS"
POSSIBLE_DUE_COLS = ["TANGGAL JATUH TEMPO", "TGL JATUH TEMPO"]


# ==========================
#   UTILITIES
# ==========================

def last_day_of_month(yyyymm: str) -> datetime:
    year = int(yyyymm[:4])
    month = int(yyyymm[4:])
    last_day = calendar.monthrange(year, month)[1]
    return datetime(year, month, last_day)


def parse_int_safe(value, default=0):
    if value is None:
        return default
    value = str(value).strip()
    if value == "":
        return default
    try:
        return int(float(value))
    except Exception:
        return default


def parse_date_safe(value):
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None

    # Coba beberapa format umum
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt)
        except Exception:
            continue
    # Jika gagal semua, kembalikan None
    return None


def read_pipe_file(path: str):
    """
    Membaca file dengan delimiter pipe '|' dan header di baris pertama.
    Mengembalikan list of dict.
    """
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="|")
        for row in reader:
            # Trim key dan value
            clean_row = {}
            for k, v in row.items():
                if k is None:
                    continue
                key = k.strip()
                val = "" if v is None else str(v).strip()
                clean_row[key] = val
            rows.append(clean_row)
    return rows


def save_collection(db, coll_name: str, docs):
    """
    Drop collection jika ada, lalu insert docs.
    Jika docs kosong, tetap buat collection kosong.
    """
    if coll_name in db.list_collection_names():
        db[coll_name].drop()
    if docs:
        db[coll_name].insert_many(docs)
    else:
        db.create_collection(coll_name)


def build_index(db, coll_name: str, key: str):
    try:
        db[coll_name].create_index(key)
    except Exception:
        pass


# ==========================
#   APLIKASI GUI
# ==========================

class SLIKMappingApp:

    def __init__(self, root):
        self.root = root
        self.root.title("SLIK D01 & F01 Mapping - MongoDB")

        # Mongo config
        self.mongo_uri_var = tk.StringVar(value="mongodb://localhost:27017")
        self.db_name_var = tk.StringVar(value="SLIK_DB_Data")

        # File path
        self.d01_master_path = tk.StringVar()
        self.d01_new_path = tk.StringVar()
        self.f01_master_path = tk.StringVar()
        self.f01_new_path = tk.StringVar()

        # Detail mapping params
        self.report_month_var = tk.StringVar()  # YYYYMM
        self.additional_days_var = tk.StringVar(value="0")

        # Progress bar
        self.progress_var = tk.DoubleVar(value=0.0)

        self._build_gui()

    # ---------------- GUI LAYOUT ----------------

    def _build_gui(self):
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True)

        frame_main = ttk.Frame(nb)
        frame_detail = ttk.Frame(nb)

        nb.add(frame_main, text="Mapping")
        nb.add(frame_detail, text="Detail & JHT")

        # === Frame Mapping ===
        self._build_mapping_tab(frame_main)

        # === Frame Detail ===
        self._build_detail_tab(frame_detail)

        # Progress bar global
        progress_frame = ttk.Frame(self.root)
        progress_frame.pack(fill="x", padx=10, pady=(0, 5))
        ttk.Label(progress_frame, text="Progress:").pack(side="left")
        pb = ttk.Progressbar(
            progress_frame,
            variable=self.progress_var,
            maximum=100,
            mode="determinate",
            length=400
        )
        pb.pack(side="left", padx=5)

    def _build_mapping_tab(self, frame):
        # MongoDB Connection
        conn_frame = ttk.LabelFrame(frame, text="MongoDB Connection")
        conn_frame.pack(fill="x", padx=10, pady=10)

        ttk.Label(conn_frame, text="Mongo URI:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(conn_frame, textvariable=self.mongo_uri_var, width=50).grid(row=0, column=1, sticky="w", pady=2)

        ttk.Label(conn_frame, text="Database Name:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(conn_frame, textvariable=self.db_name_var, width=50).grid(row=1, column=1, sticky="w", pady=2)

        # File selection
        file_frame = ttk.LabelFrame(frame, text="File Selection")
        file_frame.pack(fill="x", padx=10, pady=10)

        ttk.Button(file_frame, text="Select D01 Master", command=self._select_d01_master)\
            .grid(row=0, column=0, padx=5, pady=2, sticky="w")
        ttk.Entry(file_frame, textvariable=self.d01_master_path, width=70).grid(row=0, column=1, padx=5, pady=2)

        ttk.Button(file_frame, text="Select D01 New", command=self._select_d01_new)\
            .grid(row=1, column=0, padx=5, pady=2, sticky="w")
        ttk.Entry(file_frame, textvariable=self.d01_new_path, width=70).grid(row=1, column=1, padx=5, pady=2)

        ttk.Button(file_frame, text="Select F01 Master", command=self._select_f01_master)\
            .grid(row=2, column=0, padx=5, pady=2, sticky="w")
        ttk.Entry(file_frame, textvariable=self.f01_master_path, width=70).grid(row=2, column=1, padx=5, pady=2)

        ttk.Button(file_frame, text="Select F01 New", command=self._select_f01_new)\
            .grid(row=3, column=0, padx=5, pady=2, sticky="w")
        ttk.Entry(file_frame, textvariable=self.f01_new_path, width=70).grid(row=3, column=1, padx=5, pady=2)

        # Action buttons
        act_frame = ttk.Frame(frame)
        act_frame.pack(fill="x", padx=10, pady=10)

        ttk.Button(act_frame, text="Import Master to MongoDB", command=self.import_masters)\
            .grid(row=0, column=0, padx=5, pady=2)

        ttk.Button(act_frame, text="Map D01", command=self.map_d01)\
            .grid(row=0, column=1, padx=5, pady=2)

        ttk.Button(act_frame, text="Map F01", command=self.map_f01)\
            .grid(row=0, column=2, padx=5, pady=2)

    def _build_detail_tab(self, frame):
        top = ttk.LabelFrame(frame, text="Detail Unmatched & JHT Calculation")
        top.pack(fill="x", padx=10, pady=10)

        ttk.Label(top, text="Reporting Month (YYYYMM):").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(top, textvariable=self.report_month_var, width=10).grid(row=0, column=1, padx=5, pady=2, sticky="w")

        ttk.Label(top, text="Additional Days:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(top, textvariable=self.additional_days_var, width=10).grid(row=1, column=1, padx=5, pady=2, sticky="w")

        ttk.Button(top, text="Process Detail (Unmatched + JHT + Kolektibilitas)",
                   command=self.process_detail).grid(row=2, column=0, columnspan=2, padx=5, pady=10)

        self.detail_text = tk.Text(frame, height=20)
        self.detail_text.pack(fill="both", expand=True, padx=10, pady=10)

    # ---------------- FILE PICKERS ----------------

    def _select_d01_master(self):
        path = filedialog.askopenfilename(title="Select D01 Master File")
        if path:
            self.d01_master_path.set(path)

    def _select_d01_new(self):
        path = filedialog.askopenfilename(title="Select D01 New File")
        if path:
            self.d01_new_path.set(path)

    def _select_f01_master(self):
        path = filedialog.askopenfilename(title="Select F01 Master File")
        if path:
            self.f01_master_path.set(path)

    def _select_f01_new(self):
        path = filedialog.askopenfilename(title="Select F01 New File")
        if path:
            self.f01_new_path.set(path)

    # ---------------- DB HELPER ----------------

    def _get_db(self):
        uri = self.mongo_uri_var.get().strip()
        db_name = self.db_name_var.get().strip()
        if not uri or not db_name:
            raise ValueError("Mongo URI dan Database Name wajib diisi.")
        client = MongoClient(uri)
        return client[db_name]

    # ---------------- IMPORT MASTERS ----------------

    def import_masters(self):
        try:
            db = self._get_db()
        except Exception as e:
            messagebox.showerror("Error", f"Gagal koneksi ke MongoDB: {e}")
            return

        self.progress_var.set(0)
        self.root.update_idletasks()

        # D01 Master
        if self.d01_master_path.get():
            d01_master_rows = read_pipe_file(self.d01_master_path.get())
            save_collection(db, "master_d01", d01_master_rows)
            build_index(db, "master_d01", PK_D01)

        self.progress_var.set(25)
        self.root.update_idletasks()

        # F01 Master
        if self.f01_master_path.get():
            f01_master_rows = read_pipe_file(self.f01_master_path.get())
            save_collection(db, "master_f01", f01_master_rows)
            build_index(db, "master_f01", PK_F01)

        self.progress_var.set(50)
        self.root.update_idletasks()

        messagebox.showinfo("Success", "Master D01 & F01 berhasil di-import ke MongoDB.")
        self.progress_var.set(100)
        self.root.update_idletasks()

    # ---------------- MAPPING D01 ----------------

    def map_d01(self):
        try:
            db = self._get_db()
        except Exception as e:
            messagebox.showerror("Error", f"Gagal koneksi ke MongoDB: {e}")
            return

        if not self.d01_new_path.get():
            messagebox.showerror("Error", "Silakan pilih file D01 New terlebih dahulu.")
            return

        self.progress_var.set(0)
        self.root.update_idletasks()

        master_d01 = list(db["master_d01"].find())
        master_by_pk = {str(r.get(PK_D01, "")).strip(): r for r in master_d01}

        new_d01_rows = read_pipe_file(self.d01_new_path.get())

        # Drop mapped D01 sebelumnya
        coll_name = "mapped_d01"
        save_collection(db, coll_name, [])

        mapped_docs = []
        processed = 0
        total = max(len(new_d01_rows), 1)

        for row in new_d01_rows:
            pk = str(row.get(PK_D01, "")).strip()
            master_row = master_by_pk.get(pk, {})
            merged = dict(master_row)  # start with master
            # overwrite dengan data baru jika tidak kosong
            for k, v in row.items():
                if v != "":
                    merged[k] = v
            mapped_docs.append(merged)
            processed += 1
            self.progress_var.set(100 * processed / total)
            self.root.update_idletasks()

        save_collection(db, coll_name, mapped_docs)
        messagebox.showinfo("Success", f"Mapping D01 selesai. Total record: {len(mapped_docs)}")

    # ---------------- MAPPING F01 ----------------

    def map_f01(self):
        try:
            db = self._get_db()
        except Exception as e:
            messagebox.showerror("Error", f"Gagal koneksi ke MongoDB: {e}")
            return

        if not self.f01_new_path.get():
            messagebox.showerror("Error", "Silakan pilih file F01 New terlebih dahulu.")
            return

        self.progress_var.set(0)
        self.root.update_idletasks()

        master_f01 = list(db["master_f01"].find())
        master_by_pk = {str(r.get(PK_F01, "")).strip(): r for r in master_f01}

        new_f01_rows = read_pipe_file(self.f01_new_path.get())

        coll_name = "mapped_f01"
        save_collection(db, coll_name, [])

        mapped_docs = []
        processed = 0
        total = max(len(new_f01_rows), 1)

        for row in new_f01_rows:
            pk = str(row.get(PK_F01, "")).strip()
            master_row = master_by_pk.get(pk, {})
            merged = dict(master_row)
            for k, v in row.items():
                if v != "":
                    merged[k] = v
            # di tahap mapping F01 ini kita belum mengubah JHT detail_unmatched;
            # JHT final & kolektibilitas akan dihandle di process_detail().
            mapped_docs.append(merged)
            processed += 1
            self.progress_var.set(100 * processed / total)
            self.root.update_idletasks()

        save_collection(db, coll_name, mapped_docs)
        messagebox.showinfo("Success", f"Mapping F01 selesai. Total record: {len(mapped_docs)}")

    # ---------------- DETAIL (UNMATCHED + JHT) ----------------

    def process_detail(self):
        try:
            db = self._get_db()
        except Exception as e:
            messagebox.showerror("Error", f"Gagal koneksi ke MongoDB: {e}")
            return

        yyyymm = self.report_month_var.get().strip()
        if len(yyyymm) != 6 or not yyyymm.isdigit():
            messagebox.showerror("Error", "Reporting Month harus format YYYYMM.")
            return

        try:
            additional_days = int(self.additional_days_var.get().strip() or "0")
        except Exception:
            messagebox.showerror("Error", "Additional Days harus berupa angka.")
            return

        report_end_date = last_day_of_month(yyyymm)

        self.progress_var.set(0)
        self.root.update_idletasks()

        # ----- LOAD MASTER & NEW -----
        master_d01 = list(db["master_d01"].find())
        master_f01 = list(db["master_f01"].find())

        if not self.d01_new_path.get() or not self.f01_new_path.get():
            messagebox.showerror("Error", "File D01 New dan F01 New harus dipilih untuk detail process.")
            return

        new_d01_rows = read_pipe_file(self.d01_new_path.get())
        new_f01_rows = read_pipe_file(self.f01_new_path.get())

        new_d01_pk = {str(r.get(PK_D01, "")).strip() for r in new_d01_rows}
        new_f01_pk = {str(r.get(PK_F01, "")).strip() for r in new_f01_rows}

        # ----- UNMATCHED D01 -----
        unmatched_d01 = []
        for r in master_d01:
            pk = str(r.get(PK_D01, "")).strip()
            if pk and pk not in new_d01_pk:
                unmatched_d01.append(r)

        save_collection(db, f"detail_unmatched_d01_{yyyymm}", unmatched_d01)

        self.progress_var.set(20)
        self.root.update_idletasks()

        # ----- UNMATCHED F01 -----
        unmatched_f01 = []
        for r in master_f01:
            pk = str(r.get(PK_F01, "")).strip()
            if pk and pk not in new_f01_pk:
                unmatched_f01.append(r)

        # hitung JHT final + kolektibilitas di unmatched F01
        self._calculate_jht_and_kolek(unmatched_f01, report_end_date, additional_days)

        save_collection(db, f"detail_unmatched_f01_{yyyymm}", unmatched_f01)

        self.progress_var.set(100)
        self.root.update_idletasks()

        # Tampilkan ringkasan
        self.detail_text.delete("1.0", "end")
        self.detail_text.insert("end", f"Detail processing selesai untuk reporting month {yyyymm}.\n")
        self.detail_text.insert("end", f"Unmatched D01: {len(unmatched_d01)}\n")
        self.detail_text.insert("end", f"Unmatched F01: {len(unmatched_f01)}\n")
        self.detail_text.insert("end", f"Additional Days      : {additional_days}\n")
        self.detail_text.insert("end", f"Collections:\n")
        self.detail_text.insert("end", f"  detail_unmatched_d01_{yyyymm}\n")
        self.detail_text.insert("end", f"  detail_unmatched_f01_{yyyymm}\n")

        messagebox.showinfo("Success", "Detail unmatched & perhitungan JHT/Kolektibilitas selesai.")

    def _calculate_jht_and_kolek(self, rows, report_end_date: datetime, additional_days: int):
        """
        Logic:
        1) Jika kolom JUMLAH HARI TUNGGAKAN ada dan nilainya ≤ 30:
            - Cek TANGGAL JATUH TEMPO:
                a) Jika TJT > akhir bulan pelaporan:
                    FINAL_JHT = MASTER_JHT + additional_days
                b) Jika TJT <= akhir bulan pelaporan:
                    FINAL_JHT = (report_end_date - TJT).days + additional_days
        2) Jika nilainya > 30:
            FINAL_JHT = MASTER_JHT + additional_days

        Jika hasil FINAL_JHT < 0 atau NaN → fallback: MASTER_JHT + additional_days.

        Kolektibilitas:
        0 hari  -> 1
        1-30    -> 2
        31-60   -> 3
        61-90   -> 4
        >= 91   -> 5
        """
        if not rows:
            return

        # Cari nama kolom TJT yang ada
        due_col_name = None
        example = rows[0]
        for cand in POSSIBLE_DUE_COLS:
            if cand in example:
                due_col_name = cand
                break

        for row in rows:
            master_jht = parse_int_safe(row.get(JHT_COL, 0), 0)

            tjt = None
            if due_col_name:
                tjt = parse_date_safe(row.get(due_col_name, ""))

            if master_jht <= 30:
                if tjt is not None and tjt > report_end_date:
                    final_jht = master_jht + additional_days
                elif tjt is not None and tjt <= report_end_date:
                    selisih = (report_end_date - tjt).days
                    final_jht = selisih + additional_days
                else:
                    final_jht = master_jht + additional_days
            else:
                final_jht = master_jht + additional_days

            if final_jht is None or final_jht < 0:
                final_jht = master_jht + additional_days

            row[JHT_COL] = str(int(final_jht))

            # Kolektibilitas
            d = int(final_jht)
            if d == 0:
                kode = "1"
            elif 1 <= d <= 30:
                kode = "2"
            elif 31 <= d <= 60:
                kode = "3"
            elif 61 <= d <= 90:
                kode = "4"
            else:
                kode = "5"

            row[KOLEK_COL] = kode


# ==========================
#   MAIN
# ==========================

if __name__ == "__main__":
    root = tk.Tk()
    app = SLIKMappingApp(root)
    root.mainloop()
