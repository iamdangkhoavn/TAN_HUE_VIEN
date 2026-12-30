import streamlit as st
from database import get_conn
from xuat_excel import tao_hoa_don_excel
from quan_ly.tien_ich import (chay, ghi, esc, bao, tieu_de, QUAN, TAI_KHOAN,
                              TRANG_THAI, ICON_TT, CLASS_TT, MIME_XLSX)


@st.cache_data(show_spinner=False)
def _excel(don, chi_tiet):
    return tao_hoa_don_excel(don, chi_tiet, QUAN, TAI_KHOAN)


def _doi_tt(don_id, trang_thai):
    ghi("UPDATE don_hang SET trang_thai=? WHERE id=?", (trang_thai, don_id))
    bao(f"Đơn #{don_id} chuyển sang: {trang_thai}")


def _xac_nhan_tien(don_id):
    ghi("UPDATE don_hang SET da_thanh_toan=1, thoi_gian_tt=datetime('now','localtime') WHERE id=?", (don_id,))
    bao(f"Đã xác nhận thanh toán đơn #{don_id}")


# ===================== CHỈNH SỬA ĐƠN =====================
def _form_sua(d, mon):
    with st.form(f"sua_don_{d['id']}"):
        ten_moi = st.text_input("Tên khách", value=d["ten_khach"])
        if d["loai_don"] == "Ăn tại quán":
            ban_moi = st.text_input("Số bàn", value=d["so_ban"] or "")
            sdt_moi = dia_moi = None
        else:
            ban_moi = None
            sdt_moi = st.text_input("Số điện thoại", value=d["sdt"] or "")
            dia_moi = st.text_input("Địa chỉ", value=d["dia_chi"] or "")
        st.caption("Đặt số lượng về 0 để bỏ món khỏi đơn.")
        sl_moi = {m["ct_id"]: st.number_input(m["ten"], 0, 50, int(m["so_luong"]), key=f"sl_sua_{m['ct_id']}")
                  for m in mon}
        luu = st.form_submit_button("💾 LƯU CHỈNH SỬA")

    if luu:
        if not ten_moi.strip():
            st.error("Tên khách không được để trống")
        elif sum(sl_moi.values()) == 0:
            st.error("Đơn phải còn ít nhất 1 món. Muốn bỏ đơn thì bấm Hủy đơn.")
        else:
            conn = get_conn()
            conn.execute("UPDATE don_hang SET ten_khach=?, so_ban=?, sdt=?, dia_chi=? WHERE id=?",
                         (ten_moi.strip(), ban_moi, sdt_moi, dia_moi, d["id"]))
            for ct_id, sl in sl_moi.items():
                if sl == 0:
                    conn.execute("DELETE FROM chi_tiet_don WHERE id=?", (ct_id,))
                else:
                    conn.execute("UPDATE chi_tiet_don SET so_luong=? WHERE id=?", (sl, ct_id))
            conn.execute("UPDATE don_hang SET tong_tien=(SELECT COALESCE(SUM(so_luong*don_gia),0) "
                         "FROM chi_tiet_don WHERE don_id=?) WHERE id=?", (d["id"], d["id"]))
            conn.commit()
            conn.close()
            bao(f"Đã sửa đơn #{d['id']}")


# ===================== MỘT ĐƠN TRONG DANH SÁCH =====================
def _the_don(d):
    tt = d["trang_thai"]
    da_tt = bool(d["da_thanh_toan"])
    nhan = (f'{ICON_TT.get(tt, "•")} #{d["id"]} · {d["ten_khach"]} · {d["loai_don"]} · {d["tong_tien"]:,} đ · {tt}'
            + (" · 💰 Đã thu tiền" if da_tt else ""))

    with st.expander(nhan, expanded=(tt == "Chờ xử lý")):
        mon = chay("""SELECT c.id AS ct_id, m.ten, m.loai, c.so_luong, c.don_gia, c.ghi_chu
                      FROM chi_tiet_don c JOIN mon_an m ON m.id = c.mon_id
                      WHERE c.don_id = ? ORDER BY c.id""", (d["id"],))
        dong = "".join(
            f'<div class="dong"><span>{esc(m["ten"])} × {m["so_luong"]}'
            + (f'<br><small style="opacity:.8">📝 {esc(m["ghi_chu"])}</small>' if m["ghi_chu"] else "")
            + f'</span><b>{m["so_luong"] * m["don_gia"]:,} đ</b></div>'
            for m in mon)
        if d["loai_don"] == "Ăn tại quán":
            noi = f'🪑 Bàn: <b>{esc(d["so_ban"] or "")}</b>'
        else:
            noi = f'📞 {esc(d["sdt"] or "")} &nbsp;|&nbsp; 📍 {esc(d["dia_chi"] or "")}'
        if da_tt:
            nhan_tt = f'<span class="badge xong">✅ Đã thanh toán lúc {esc(str(d["thoi_gian_tt"] or ""))}</span>'
        else:
            nhan_tt = '<span class="badge cho">⏳ Chưa thanh toán</span>'
        st.markdown(
            f'<div class="ct"><div class="thongtin"><span class="badge {CLASS_TT.get(tt, "cho")}">{ICON_TT.get(tt, "")} {tt}</span> '
            f'&nbsp; 🕓 {esc(str(d["thoi_gian"]))}<br>{noi}<br>'
            f'💳 Khách chọn: <b>{esc(d["phuong_thuc"] or "Chưa chọn")}</b> &nbsp; {nhan_tt}</div>{dong}'
            f'<div class="tong">Tổng: <b>{d["tong_tien"]:,} đ</b></div></div>',
            unsafe_allow_html=True)

        b1, b2, b3 = st.columns([1, 1, 1.5])
        if tt == "Chờ xử lý":
            if b1.button("🔥 Nhận đơn", key=f"nhan_{d['id']}"):
                _doi_tt(d["id"], "Đang chế biến")
            if b2.button("❌ Hủy đơn", key=f"huy_{d['id']}"):
                _doi_tt(d["id"], "Đã hủy")
        elif tt == "Đang chế biến":
            if b1.button("✅ Hoàn thành", key=f"xong_{d['id']}"):
                _doi_tt(d["id"], "Hoàn thành")
            if b2.button("❌ Hủy đơn", key=f"huy_{d['id']}"):
                _doi_tt(d["id"], "Đã hủy")

        if tt != "Đã hủy":
            if not da_tt:
                if b3.button("💰 Xác nhận đã nhận tiền", key=f"tt_{d['id']}"):
                    _xac_nhan_tien(d["id"])
            else:
                b3.download_button(
                    "📥 Tải hóa đơn Excel",
                    data=_excel(dict(d), [dict(m) for m in mon]),
                    file_name=f"hoa_don_HD{d['id']:06d}.xlsx",
                    mime=MIME_XLSX, key=f"xl_{d['id']}")

        # Chỉ cho sửa khi đơn chưa thu tiền và chưa xong
        if not da_tt and tt not in ("Hoàn thành", "Đã hủy"):
            if st.toggle("✏️ Chỉnh sửa đơn", key=f"bt_sua_{d['id']}"):
                _form_sua(d, mon)


# ===================== DANH SÁCH ĐƠN =====================
def _danh_sach():
    c1, c2, c3 = st.columns([2, 1, 1])
    loc = c1.radio("Trạng thái đơn", ["Tất cả"] + TRANG_THAI, horizontal=True, key="dh_loc")
    loc_tt = c2.selectbox("Thanh toán", ["Tất cả", "Chưa thanh toán", "Đã thanh toán"], key="dh_tt")
    tim = c3.text_input("🔍 Tên khách hoặc mã đơn", key="dh_tim").strip()

    ds = chay("SELECT * FROM don_hang ORDER BY id DESC LIMIT 100")
    hien = [d for d in ds
            if (loc == "Tất cả" or d["trang_thai"] == loc)
            and (loc_tt == "Tất cả" or bool(d["da_thanh_toan"]) == (loc_tt == "Đã thanh toán"))
            and (not tim or tim.lower() in d["ten_khach"].lower() or tim.lstrip("#") == str(d["id"]))]

    if not hien:
        st.markdown('<div class="rong">📭 Không có đơn hàng nào phù hợp</div>', unsafe_allow_html=True)
    for d in hien:
        _the_don(d)


# ===================== TẠO ĐƠN TẠI QUẦY =====================
def _tao_don_quay():
    menu = chay("SELECT * FROM mon_an WHERE con_ban=1 ORDER BY loai, id")
    loai_don = st.radio("Hình thức", ["Ăn tại quán", "Online mang về"], horizontal=True, key="qt_loai")
    ten = st.text_input("👤 Tên khách", key="qt_ten")
    so_ban = sdt = dia_chi = None
    if loai_don == "Ăn tại quán":
        so_ban = st.text_input("🪑 Số bàn", key="qt_ban")
    else:
        c1, c2 = st.columns(2)
        sdt = c1.text_input("📞 Số điện thoại", key="qt_sdt")
        dia_chi = c2.text_input("📍 Địa chỉ", key="qt_dc")

    theo_nhan = {f'{m["id"]} - {m["ten"]} ({m["gia"]:,} đ)': m for m in menu}
    chon = st.multiselect("🍽️ Chọn món", list(theo_nhan), key="qt_mon")
    gio = []
    for nhan in chon:
        m = theo_nhan[nhan]
        c1, c2 = st.columns([1, 2])
        sl = c1.number_input(m["ten"], 1, 50, 1, key=f"qt_sl_{m['id']}")
        gc = c2.text_input("Ghi chú", key=f"qt_gc_{m['id']}", placeholder="VD: ít cay")
        gio.append((m["id"], sl, m["gia"], gc.strip()))

    pt = st.radio("💳 Hình thức thanh toán", ["Tiền mặt tại quầy", "Chuyển khoản ngân hàng"],
                  horizontal=True, key="qt_pt")
    da_thu = st.checkbox("Đã thu tiền ngay", key="qt_thu")
    tong = sum(sl * gia for _, sl, gia, _ in gio)
    tieu_de(f"Tổng: {tong:,} đ")

    if st.button("✅ TẠO ĐƠN", key="qt_tao"):
        if not ten.strip() or not gio:
            st.error("Vui lòng nhập tên khách và chọn ít nhất 1 món")
        elif loai_don == "Ăn tại quán" and not so_ban.strip():
            st.error("Vui lòng nhập số bàn")
        elif loai_don == "Online mang về" and not (sdt.strip() and dia_chi.strip()):
            st.error("Vui lòng nhập số điện thoại và địa chỉ")
        else:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO don_hang (ten_khach, loai_don, so_ban, sdt, dia_chi, tong_tien, phuong_thuc) "
                "VALUES (?,?,?,?,?,?,?)",
                (ten.strip(), loai_don, so_ban, sdt, dia_chi, tong, pt))
            don_id = cur.lastrowid
            cur.executemany(
                "INSERT INTO chi_tiet_don (don_id, mon_id, so_luong, don_gia, ghi_chu) VALUES (?,?,?,?,?)",
                [(don_id, mid, sl, gia, gc or None) for mid, sl, gia, gc in gio])
            if da_thu:
                cur.execute("UPDATE don_hang SET da_thanh_toan=1, thoi_gian_tt=datetime('now','localtime') WHERE id=?",
                            (don_id,))
            conn.commit()
            conn.close()
            for k in [k for k in st.session_state if k.startswith("qt_")]:
                del st.session_state[k]          # xóa form để tạo đơn tiếp
            bao(f"Đã tạo đơn #{don_id}")


# ===================== HÀM CHÍNH CỦA TAB =====================
def hien_thi():
    t1, t2 = st.tabs(["📋 Danh sách đơn", "➕ Tạo đơn tại quầy"])
    with t1:
        _danh_sach()
    with t2:
        _tao_don_quay()