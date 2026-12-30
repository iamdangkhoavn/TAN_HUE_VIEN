import streamlit as st
from database import get_conn
from quan_ly.tien_ich import chay, ghi, esc, bao


def _tao_bang():
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS nguyen_lieu (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ten TEXT NOT NULL UNIQUE,
        don_vi TEXT NOT NULL,
        ton REAL NOT NULL DEFAULT 0,
        muc_canh_bao REAL NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS phieu_kho (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nl_id INTEGER NOT NULL,
        loai TEXT NOT NULL,           -- Nhập | Xuất | Kiểm kê
        so_luong REAL NOT NULL,       -- Nhập, Xuất: số lượng; Kiểm kê: chênh lệch (+ hoặc -)
        ghi_chu TEXT,
        thoi_gian TEXT DEFAULT (datetime('now','localtime')),
        FOREIGN KEY (nl_id) REFERENCES nguyen_lieu(id)
    );
    """)
    conn.commit()
    conn.close()


_tao_bang()


def _phieu(nl_id, loai, so_luong, delta, ghi_chu):
    """Lập phiếu và cộng hoặc trừ tồn kho trong cùng một lần ghi."""
    conn = get_conn()
    conn.execute("UPDATE nguyen_lieu SET ton = ton + ? WHERE id=?", (delta, nl_id))
    conn.execute("INSERT INTO phieu_kho (nl_id, loai, so_luong, ghi_chu) VALUES (?,?,?,?)",
                 (nl_id, loai, so_luong, ghi_chu or None))
    conn.commit()
    conn.close()


def _nhan_nl(r):
    return f'{r["id"]} - {r["ten"]} (tồn {r["ton"]:g} {r["don_vi"]})'


def _trang_thai(r):
    if r["ton"] <= 0:
        return "huy", "Hết hàng"
    if r["ton"] <= r["muc_canh_bao"]:
        return "cho", "⚠️ Sắp hết"
    return "xong", "✅ Đủ"


# ===================== TỒN KHO =====================
def _them_nl():
    with st.form("kho_them", clear_on_submit=True):
        a, b, c, d = st.columns([2, 1, 1, 1])
        ten = a.text_input("Tên nguyên liệu")
        don_vi = b.text_input("Đơn vị", value="kg")
        ton = c.number_input("Tồn ban đầu", min_value=0.0, step=1.0, value=0.0)
        muc = d.number_input("Mức cảnh báo", min_value=0.0, step=1.0, value=5.0)
        ok = st.form_submit_button("➕ THÊM NGUYÊN LIỆU")
    if ok:
        ten = ten.strip()
        if not ten or not don_vi.strip():
            st.error("Vui lòng nhập tên và đơn vị")
        elif ten.lower() in [r["ten"].lower() for r in chay("SELECT ten FROM nguyen_lieu")]:
            st.error("Nguyên liệu này đã có trong kho")
        else:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("INSERT INTO nguyen_lieu (ten, don_vi, ton, muc_canh_bao) VALUES (?,?,?,?)",
                        (ten, don_vi.strip(), ton, muc))
            if ton > 0:
                cur.execute("INSERT INTO phieu_kho (nl_id, loai, so_luong, ghi_chu) VALUES (?,?,?,?)",
                            (cur.lastrowid, "Nhập", ton, "Tồn ban đầu"))
            conn.commit()
            conn.close()
            bao(f"Đã thêm nguyên liệu {ten}")


def _sua_nl(ds):
    with st.expander("⚙️ Sửa mức cảnh báo hoặc xóa nguyên liệu"):
        chon = st.selectbox("Nguyên liệu", [_nhan_nl(r) for r in ds], key="kho_sua_chon")
        nid = int(chon.split(" - ")[0])
        r = next(x for x in ds if x["id"] == nid)
        muc = st.number_input(f'Mức cảnh báo ({r["don_vi"]})', min_value=0.0, step=1.0,
                              value=float(r["muc_canh_bao"]), key=f"kho_muc_{nid}")
        if st.button("💾 Lưu mức cảnh báo", key=f"kho_luu_{nid}"):
            ghi("UPDATE nguyen_lieu SET muc_canh_bao=? WHERE id=?", (muc, nid))
            bao(f"Đã cập nhật mức cảnh báo của {r['ten']}")
        xn = st.checkbox("Tôi chắc chắn muốn xóa (xóa luôn lịch sử nhập, xuất của nguyên liệu này)", key=f"kho_xn_{nid}")
        if st.button("🗑️ Xóa nguyên liệu", key=f"kho_xoa_{nid}", disabled=not xn):
            ghi("DELETE FROM phieu_kho WHERE nl_id=?", (nid,))
            ghi("DELETE FROM nguyen_lieu WHERE id=?", (nid,))
            bao(f"Đã xóa nguyên liệu {r['ten']}")


def _ton_kho(ds):
    sap_het = [r for r in ds if r["ton"] <= r["muc_canh_bao"]]
    if sap_het:
        ten = ", ".join(f'{r["ten"]} (còn {r["ton"]:g} {r["don_vi"]})' for r in sap_het)
        st.markdown(f'<div class="chuong">⚠️ Nguyên liệu sắp hết: {esc(ten)}</div>', unsafe_allow_html=True)

    if ds:
        hang = ""
        for r in ds:
            lop, nhan = _trang_thai(r)
            hang += (f'<tr><td><b>{esc(r["ten"])}</b></td><td>{esc(r["don_vi"])}</td><td>{r["ton"]:g}</td>'
                     f'<td>{r["muc_canh_bao"]:g}</td><td><span class="badge {lop}">{nhan}</span></td></tr>')
        st.markdown(
            f'<table class="bang"><tr><th>Nguyên liệu</th><th>Đơn vị</th><th>Tồn kho</th><th>Mức cảnh báo</th><th>Tình trạng</th></tr>{hang}</table>',
            unsafe_allow_html=True)
    else:
        st.markdown('<div class="rong">Kho đang trống, hãy thêm nguyên liệu bên dưới</div>', unsafe_allow_html=True)

    st.write("")
    _them_nl()
    if ds:
        _sua_nl(ds)


# ===================== NHẬP / XUẤT =====================
def _nhap_xuat(ds):
    if not ds:
        st.info("Hãy thêm nguyên liệu ở mục Tồn kho trước")
        return
    with st.form("kho_nx", clear_on_submit=True):
        a, b, c = st.columns([2, 1, 1])
        chon = a.selectbox("Nguyên liệu", [_nhan_nl(r) for r in ds])
        loai = b.radio("Loại phiếu", ["Nhập", "Xuất"], horizontal=True)
        sl = c.number_input("Số lượng", min_value=0.0, step=1.0, value=1.0)
        ghi_chu = st.text_input("Ghi chú", placeholder="VD: nhập từ chợ đầu mối, xuất nấu nước dùng...")
        ok = st.form_submit_button("✅ LẬP PHIẾU")
    if ok:
        nid = int(chon.split(" - ")[0])
        r = next(x for x in ds if x["id"] == nid)
        if sl <= 0:
            st.error("Số lượng phải lớn hơn 0")
        elif loai == "Xuất" and sl > r["ton"]:
            st.error(f'Trong kho chỉ còn {r["ton"]:g} {r["don_vi"]}, không xuất được {sl:g}')
        else:
            _phieu(nid, loai, sl, sl if loai == "Nhập" else -sl, ghi_chu.strip())
            bao(f'Đã {loai.lower()} kho {sl:g} {r["don_vi"]} {r["ten"]}')


# ===================== KIỂM KÊ =====================
def _kiem_ke(ds):
    if not ds:
        st.info("Hãy thêm nguyên liệu ở mục Tồn kho trước")
        return
    chon = st.selectbox("Nguyên liệu cần kiểm kê", [_nhan_nl(r) for r in ds], key="kk_chon")
    nid = int(chon.split(" - ")[0])
    r = next(x for x in ds if x["id"] == nid)

    thuc_te = st.number_input(f'Số lượng đếm thực tế ({r["don_vi"]})', min_value=0.0, step=1.0,
                              value=float(r["ton"]), key=f"kk_tt_{nid}")
    ghi_chu = st.text_input("Ghi chú", key=f"kk_gc_{nid}", placeholder="VD: hao hụt, hư hỏng...")
    chenh = round(thuc_te - r["ton"], 4)
    st.markdown(f'Sổ sách ghi: <b>{r["ton"]:g} {esc(r["don_vi"])}</b> &nbsp;|&nbsp; Chênh lệch: '
                f'<b>{chenh:+g} {esc(r["don_vi"])}</b>', unsafe_allow_html=True)

    if st.button("🧮 CHỐT KIỂM KÊ", key=f"kk_chot_{nid}"):
        if chenh == 0:
            st.info("Số liệu khớp, không cần điều chỉnh")
        else:
            _phieu(nid, "Kiểm kê", chenh, chenh, ghi_chu.strip() or "Điều chỉnh tồn sau kiểm kê")
            bao(f'Đã kiểm kê {r["ten"]}: tồn mới {thuc_te:g} {r["don_vi"]}')


# ===================== LỊCH SỬ =====================
def _lich_su():
    rows = chay("""SELECT p.thoi_gian, n.ten, n.don_vi, p.loai, p.so_luong, p.ghi_chu
                   FROM phieu_kho p JOIN nguyen_lieu n ON n.id = p.nl_id
                   ORDER BY p.id DESC LIMIT 50""")
    if not rows:
        st.markdown('<div class="rong">Chưa có phiếu nhập, xuất nào</div>', unsafe_allow_html=True)
        return
    hang = ""
    for r in rows:
        so = -r["so_luong"] if r["loai"] == "Xuất" else r["so_luong"]
        lop = {"Nhập": "xong", "Xuất": "huy"}.get(r["loai"], "dang")
        hang += (f'<tr><td>{esc(str(r["thoi_gian"]))}</td><td><b>{esc(r["ten"])}</b></td>'
                 f'<td><span class="badge {lop}">{r["loai"]}</span></td>'
                 f'<td>{so:+g} {esc(r["don_vi"])}</td><td>{esc(r["ghi_chu"] or "")}</td></tr>')
    st.markdown(
        f'<table class="bang"><tr><th>Thời gian</th><th>Nguyên liệu</th><th>Loại</th><th>Số lượng</th><th>Ghi chú</th></tr>{hang}</table>',
        unsafe_allow_html=True)
    st.caption("Hiển thị 50 phiếu gần nhất.")


# ===================== HÀM CHÍNH CỦA TAB =====================
def hien_thi():
    ds = chay("SELECT * FROM nguyen_lieu ORDER BY ten")
    t1, t2, t3, t4 = st.tabs(["📋 Tồn kho", "⬆️ Nhập / xuất", "🧮 Kiểm kê", "🕘 Lịch sử"])
    with t1:
        _ton_kho(ds)
    with t2:
        _nhap_xuat(ds)
    with t3:
        _kiem_ke(ds)
    with t4:
        _lich_su()