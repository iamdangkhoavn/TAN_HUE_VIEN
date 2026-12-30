import re
from collections import Counter
from datetime import datetime
import streamlit as st
from database import get_conn
from quan_ly.tien_ich import chay, ghi, bao, QUAN

# ===== Ngưỡng phân hạng và nhắc chăm sóc (sửa theo quán) =====
NGUONG_THAN_THIET = (3, 300_000)     # từ 3 đơn hoặc 300.000 đ
NGUONG_VIP = (10, 1_000_000)         # từ 10 đơn hoặc 1.000.000 đ
SO_NGAY_VANG = 30                    # quá số ngày này chưa quay lại thì nhắc chăm sóc
TOI_DA_HIEN = 100                    # số khách tối đa hiện trong bảng

TI_LE = [0.5, 1.6, 1.3, 1.9, 0.8, 1.2, 1.3, 1.7, 1.0, 0.8]
TIEU_DE = ["ID", "Họ tên", "SĐT", "Địa chỉ", "Số đơn", "Chi tiêu", "Hạng", "Ghi chú chăm sóc", "Lịch sử", "Xóa"]
HANG_LOC = ["Tất cả", "🆕 Mới", "🙂 Thường", "💛 Thân thiết", "👑 VIP"]
_TRONG = {"don": [], "so_don": 0, "chi_tieu": 0, "cuoi": None, "cho": 0}

CSS = """
<style>
.kh-h { background:linear-gradient(90deg,#ffd9bf,#ffb38a); color:#4a2c1a; font-weight:800;
        padding:10px 6px; border-radius:10px; text-align:center; font-size:.9rem; }
.kh-id { font-weight:700; text-align:center; font-size:.92rem; }
div[data-testid="stHorizontalBlock"]:has(.kh-id) .stButton > button {
    padding:.35rem .5rem !important; min-height:0 !important; width:100% !important;
    border-radius:12px !important; animation:none !important; }
div[data-testid="stHorizontalBlock"]:has(.kh-id) .stButton > button p { font-size:.9rem !important; }
div[data-testid="stHorizontalBlock"]:has(.kh-id) [data-testid="stPopover"] button { width:100% !important; padding:.35rem .3rem !important; }
</style>
"""


def _tao_bang():
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS khach_hang (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        khoa TEXT NOT NULL UNIQUE,       -- sdt:<số> hoặc ten:<tên> dùng để nối với đơn hàng
        ho_ten TEXT NOT NULL,
        sdt TEXT,
        dia_chi TEXT,
        ghi_chu TEXT,
        ngay_tao TEXT DEFAULT (datetime('now','localtime'))
    );
    """)
    conn.commit()
    conn.close()


_tao_bang()


# ===================== XỬ LÝ DỮ LIỆU =====================
def _khoa(ten, sdt):
    sdt = (sdt or "").strip()
    return f"sdt:{sdt}" if sdt else f"ten:{(ten or '').strip().lower()}"


def _dong_bo(don):
    """Tự thêm khách mới từ các đơn hàng (đơn sắp xếp cũ → mới nên lấy thông tin mới nhất)."""
    da_co = {r["khoa"] for r in chay("SELECT khoa FROM khach_hang")}
    moi = {}
    for d in don:
        ten = (d["ten_khach"] or "").strip()
        k = _khoa(ten, d["sdt"])
        if ten and k not in da_co:
            moi[k] = (ten, (d["sdt"] or "").strip() or None, (d["dia_chi"] or "").strip() or None)
    if moi:
        conn = get_conn()
        conn.executemany("INSERT OR IGNORE INTO khach_hang (khoa, ho_ten, sdt, dia_chi) VALUES (?,?,?,?)",
                         [(k, *v) for k, v in moi.items()])
        conn.commit()
        conn.close()


def _thong_ke(don):
    tk = {}
    for d in don:
        t = tk.setdefault(_khoa(d["ten_khach"], d["sdt"]),
                          {"don": [], "so_don": 0, "chi_tieu": 0, "cuoi": None, "cho": 0})
        t["don"].append(d)
        if d["trang_thai"] == "Hoàn thành":
            t["so_don"] += 1
            t["chi_tieu"] += d["tong_tien"]
        if d["trang_thai"] in ("Chờ xử lý", "Đang chế biến"):
            t["cho"] += 1
        if d["trang_thai"] != "Đã hủy":
            t["cuoi"] = d["thoi_gian"]
    return tk


def _hang(so_don, chi_tieu):
    if so_don >= NGUONG_VIP[0] or chi_tieu >= NGUONG_VIP[1]:
        return "👑 VIP", "#e8a317"
    if so_don >= NGUONG_THAN_THIET[0] or chi_tieu >= NGUONG_THAN_THIET[1]:
        return "💛 Thân thiết", "#2e7d32"
    if so_don >= 1:
        return "🙂 Thường", "#ff8f00"
    return "🆕 Mới", "#9e9e9e"


def _so_ngay(thoi_gian):
    try:
        return (datetime.now() - datetime.strptime(str(thoi_gian)[:19], "%Y-%m-%d %H:%M:%S")).days
    except ValueError:
        return None


def _ngay_vang(t):
    """Số ngày khách chưa quay lại (chỉ tính khách đã từng hoàn thành đơn), không vắng thì trả về None."""
    if t["so_don"] < 1 or not t["cuoi"]:
        return None
    n = _so_ngay(t["cuoi"])
    return n if n is not None and n >= SO_NGAY_VANG else None


def _don_mon():
    """Các món trong từng đơn: {mã đơn: [(tên món, số lượng), ...]}"""
    kq = {}
    for r in chay("SELECT c.don_id, m.ten, c.so_luong FROM chi_tiet_don c JOIN mon_an m ON m.id = c.mon_id"):
        kq.setdefault(r["don_id"], []).append((r["ten"], r["so_luong"]))
    return kq


def _mon_hay_mua(t, don_mon):
    dem = Counter()
    for d in t["don"]:
        if d["trang_thai"] != "Đã hủy":
            for ten, sl in don_mon.get(d["id"], []):
                dem[ten] += sl
    return dem.most_common(3)


def _sdt_hop_le(sdt):
    return not sdt or re.fullmatch(r"\+?\d{9,12}", sdt) is not None


# ===================== GIAO DIỆN =====================
def _the_tong_quan(ds, tk):
    tong_chi = sum(t["chi_tieu"] for t in tk.values())
    than_thiet = sum(1 for c in ds
                     if _hang(tk.get(c["khoa"], _TRONG)["so_don"], tk.get(c["khoa"], _TRONG)["chi_tieu"])[0].startswith(("💛", "👑")))
    vang = sum(1 for c in ds if _ngay_vang(tk.get(c["khoa"], _TRONG)) is not None)
    the = [("s1", "👥", len(ds), "Tổng số khách"),
           ("s3", "💛", than_thiet, "Thân thiết và VIP"),
           ("s4", "💰", f"{tong_chi:,} đ", "Tổng chi tiêu"),
           ("s2", "🔔", vang, f"Vắng quá {SO_NGAY_VANG} ngày")]
    for col, (lop, ic, so, nhan) in zip(st.columns(4), the):
        col.markdown(f'<div class="stat {lop}"><div class="ic">{ic}</div><div class="so">{so}</div>'
                     f'<div class="nhan">{nhan}</div></div>', unsafe_allow_html=True)


def _lich_su(c, t, don_mon):
    st.markdown(f"**{c['ho_ten']}** · {c['sdt'] or 'chưa có SĐT'}")
    st.markdown(f"Đơn hoàn thành: **{t['so_don']}** · Tổng chi tiêu: **{t['chi_tieu']:,} đ**")
    if t["cho"]:
        st.markdown(f"Đang có **{t['cho']}** đơn chờ xử lý hoặc đang chế biến")
    hay = _mon_hay_mua(t, don_mon)
    if hay:
        st.markdown("Món hay mua: " + ", ".join(f"{ten} ({sl})" for ten, sl in hay))
    if t["don"]:
        st.dataframe([{"Mã đơn": f"#{d['id']}", "Thời gian": str(d["thoi_gian"]), "Hình thức": d["loai_don"],
                       "Tổng tiền": f"{d['tong_tien']:,} đ", "Trạng thái": d["trang_thai"]}
                      for d in reversed(t["don"][-10:])], hide_index=True)
    else:
        st.caption("Chưa có đơn hàng nào")


def _dong_them(ds):
    c = st.columns(TI_LE, vertical_alignment="center")
    c[0].markdown('<div class="kh-id">➕</div>', unsafe_allow_html=True)
    ten = c[1].text_input("Họ tên", key="kh_new_ten", placeholder="Họ tên khách...", label_visibility="collapsed")
    sdt = c[2].text_input("SĐT", key="kh_new_sdt", placeholder="Số điện thoại", label_visibility="collapsed")
    dia = c[3].text_input("Địa chỉ", key="kh_new_dia", placeholder="Địa chỉ", label_visibility="collapsed")
    for i in (4, 5, 6):
        c[i].markdown('<div class="kh-id">—</div>', unsafe_allow_html=True)
    gc = c[7].text_input("Ghi chú", key="kh_new_gc", placeholder="Ghi chú chăm sóc", label_visibility="collapsed")

    if c[8].button("➕ Thêm", key="kh_them"):
        ten, sdt = ten.strip(), sdt.strip()
        if not ten:
            st.error("Vui lòng nhập họ tên khách")
        elif not _sdt_hop_le(sdt):
            st.error("Số điện thoại chỉ gồm chữ số, dài 9 đến 12 số")
        elif _khoa(ten, sdt) in {x["khoa"] for x in ds}:
            st.error("Khách này đã có trong danh sách")
        else:
            ghi("INSERT INTO khach_hang (khoa, ho_ten, sdt, dia_chi, ghi_chu) VALUES (?,?,?,?,?)",
                (_khoa(ten, sdt), ten, sdt or None, dia.strip() or None, gc.strip() or None))
            for k in ("kh_new_ten", "kh_new_sdt", "kh_new_dia", "kh_new_gc"):
                if k in st.session_state:
                    del st.session_state[k]
            bao(f"Đã thêm khách {ten}")


def _dong_khach(c, t, nhan, mau, don_mon):
    cid = c["id"]
    cols = st.columns(TI_LE, vertical_alignment="center")
    cols[0].markdown(f'<div class="kh-id">{cid}</div>', unsafe_allow_html=True)
    ten = cols[1].text_input("Họ tên", value=c["ho_ten"], key=f"kh_ten_{cid}", label_visibility="collapsed")
    sdt = cols[2].text_input("SĐT", value=c["sdt"] or "", key=f"kh_sdt_{cid}", label_visibility="collapsed")
    dia = cols[3].text_input("Địa chỉ", value=c["dia_chi"] or "", key=f"kh_dia_{cid}", label_visibility="collapsed")
    cols[4].markdown(f'<div class="kh-id">{t["so_don"]}</div>', unsafe_allow_html=True)
    cols[5].markdown(f'<div class="kh-id">{t["chi_tieu"]:,} đ</div>', unsafe_allow_html=True)
    cols[6].markdown(f'<div class="kh-id"><span class="badge" style="background:{mau}">{nhan}</span></div>',
                     unsafe_allow_html=True)
    gc = cols[7].text_input("Ghi chú", value=c["ghi_chu"] or "", key=f"kh_gc_{cid}", label_visibility="collapsed",
                            placeholder="VD: hay đặt bàn 6, thích ít cay")

    with cols[8].popover("🕘"):
        _lich_su(c, t, don_mon)

    with cols[9].popover("🗑️"):
        so_don_tat_ca = len(t["don"])
        if so_don_tat_ca:
            st.info(f"Khách này đã có {so_don_tat_ca} đơn hàng nên không xóa được (để giữ lịch sử).")
        else:
            st.markdown(f"Xóa khách **{c['ho_ten']}**?")
            if st.button("🗑️ Xác nhận xóa", key=f"kh_xoa_{cid}"):
                ghi("DELETE FROM khach_hang WHERE id=?", (cid,))
                bao(f"Đã xóa khách {c['ho_ten']}")
    return c, ten, sdt, dia, gc


def _luu_tat_ca(ds, sua):
    sdt_cuoi = {c["id"]: (c["sdt"] or "") for c in ds}
    for c, _, sdt, _, _ in sua:
        sdt_cuoi[c["id"]] = sdt.strip()

    loi, cap_nhat = [], []
    for c, ten, sdt, dia, gc in sua:
        moi = (ten.strip(), sdt.strip() or None, dia.strip() or None, gc.strip() or None)
        cu = (c["ho_ten"], c["sdt"] or None, c["dia_chi"] or None, c["ghi_chu"] or None)
        if moi == cu:
            continue
        if not moi[0]:
            loi.append(f"Khách #{c['id']}: họ tên không được để trống")
        elif not _sdt_hop_le(moi[1] or ""):
            loi.append(f"Khách #{c['id']}: số điện thoại chỉ gồm chữ số, dài 9 đến 12 số")
        elif moi[1] and moi[1] in [s for k, s in sdt_cuoi.items() if k != c["id"]]:
            loi.append(f"Khách #{c['id']}: số điện thoại {moi[1]} bị trùng với khách khác")
        else:
            cap_nhat.append((*moi, c["id"]))

    if loi:
        for t in loi:
            st.error(t)
    elif not cap_nhat:
        st.info("Chưa có thay đổi nào để lưu")
    else:
        conn = get_conn()
        conn.executemany("UPDATE khach_hang SET ho_ten=?, sdt=?, dia_chi=?, ghi_chu=? WHERE id=?", cap_nhat)
        conn.commit()
        conn.close()
        bao(f"Đã lưu thay đổi của {len(cap_nhat)} khách")


# ===================== CHĂM SÓC KHÁCH HÀNG =====================
def _cham_soc(ds, tk):
    st.markdown('<div class="tieude">💌 Chăm sóc khách hàng</div>', unsafe_allow_html=True)

    vang = []
    for c in ds:
        t = tk.get(c["khoa"], _TRONG)
        n = _ngay_vang(t)
        if n is not None:
            vang.append({"Khách": c["ho_ten"], "SĐT": c["sdt"] or "—",
                         "Hạng": _hang(t["so_don"], t["chi_tieu"])[0],
                         "Đơn gần nhất": str(t["cuoi"])[:10], "Đã vắng": f"{n} ngày"})
    if vang:
        st.markdown(f"**{len(vang)} khách** quá {SO_NGAY_VANG} ngày chưa quay lại, nên liên hệ mời ghé quán:")
        st.dataframe(vang, hide_index=True)
    else:
        st.markdown(f'<div class="rong">🎉 Chưa có khách nào vắng quá {SO_NGAY_VANG} ngày</div>', unsafe_allow_html=True)

    if not ds:
        return
    st.write("")
    a, b = st.columns([2, 1])
    chon = a.selectbox("Soạn tin nhắn cho khách", [f'{c["id"]} - {c["ho_ten"]}' for c in ds], key="kh_tn_chon")
    mau = b.selectbox("Mẫu tin", ["Cảm ơn sau bữa ăn", "Mời quay lại", "Ưu đãi khách thân thiết"], key="kh_tn_mau")
    ten = chon.split(" - ", 1)[1]
    quan, dt = QUAN["ten"].title(), QUAN["hotline"]
    tin = {
        "Cảm ơn sau bữa ăn": f"Chào {ten}, {quan} cảm ơn bạn đã ghé quán. Chúc bạn và gia đình nhiều sức khỏe, "
                             f"hẹn sớm gặp lại bạn! Cần đặt món, bạn gọi {dt} nhé.",
        "Mời quay lại": f"Chào {ten}, lâu rồi {quan} chưa được phục vụ bạn. Mời bạn ghé quán thưởng thức món ngon nhé, "
                        f"quán luôn chờ bạn. Đặt món: {dt}.",
        "Ưu đãi khách thân thiết": f"Chào {ten}, cảm ơn bạn đã luôn ủng hộ {quan}. Quán xin gửi bạn ưu đãi dành riêng "
                                  f"cho khách thân thiết, bạn báo tên và số điện thoại khi gọi món. Hotline: {dt}.",
    }[mau]
    st.code(tin, language=None)
    st.caption("Bấm biểu tượng copy ở góc khung để chép tin rồi gửi qua Zalo hoặc tin nhắn. "
               "Bạn tự sửa nội dung ưu đãi cho đúng với chương trình thật của quán.")


# ===================== HÀM CHÍNH CỦA TAB =====================
def hien_thi():
    st.markdown(CSS, unsafe_allow_html=True)
    don = chay("SELECT id, ten_khach, loai_don, sdt, dia_chi, tong_tien, trang_thai, thoi_gian FROM don_hang ORDER BY id")
    _dong_bo(don)
    ds = chay("SELECT * FROM khach_hang ORDER BY id")
    tk = _thong_ke(don)
    don_mon = _don_mon()

    _the_tong_quan(ds, tk)
    st.write("")

    f1, f2 = st.columns([2, 1])
    loc = f1.radio("Hạng khách", HANG_LOC, horizontal=True, key="kh_loc")
    tim = f2.text_input("🔍 Tìm theo tên hoặc SĐT", key="kh_tim").strip().lower()

    hien = []
    for c in ds:
        t = tk.get(c["khoa"], _TRONG)
        nhan, mau = _hang(t["so_don"], t["chi_tieu"])
        if loc != "Tất cả" and nhan != loc:
            continue
        if tim and tim not in c["ho_ten"].lower() and tim not in (c["sdt"] or ""):
            continue
        hien.append((c, t, nhan, mau))

    # Bảng: tiêu đề → dòng thêm khách → các dòng khách (sửa, xóa ngay trên từng dòng)
    for col, tieu_de in zip(st.columns(TI_LE), TIEU_DE):
        col.markdown(f'<div class="kh-h">{tieu_de}</div>', unsafe_allow_html=True)
    _dong_them(ds)

    if not hien:
        st.markdown('<div class="rong">Không có khách nào phù hợp</div>', unsafe_allow_html=True)
    sua = [_dong_khach(c, t, nhan, mau, don_mon) for c, t, nhan, mau in hien[:TOI_DA_HIEN]]
    if len(hien) > TOI_DA_HIEN:
        st.caption(f"Đang hiện {TOI_DA_HIEN} trên {len(hien)} khách, hãy dùng ô tìm kiếm để thu hẹp.")

    st.write("")
    if sua and st.button("💾 LƯU TẤT CẢ THAY ĐỔI", key="kh_luu_tat_ca"):
        _luu_tat_ca(ds, sua)

    _cham_soc(ds, tk)