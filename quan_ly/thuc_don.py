import os
import re
import time
import unicodedata
from PIL import Image
import streamlit as st
from quan_ly.tien_ich import chay, ghi, bao

NHOM = ["Món ăn", "Đồ uống", "Tráng miệng"]
DUOI_ANH = ["jpg", "jpeg", "png"]
TI_LE = [0.5, 2.4, 1.5, 1.4, 1.3, 1.1, 0.9]      # ID, Tên, Nhóm, Giá, Ảnh, Đang bán, Xóa
TIEU_DE = ["ID", "Tên món", "Nhóm", "Giá (đ)", "Ảnh", "Đang bán", "Xóa"]

CSS = """
<style>
.td-h { background:linear-gradient(90deg,#ffd9bf,#ffb38a); color:#4a2c1a; font-weight:800;
        padding:10px 8px; border-radius:10px; text-align:center; }
.td-id { font-weight:800; text-align:center; }
div[data-testid="stHorizontalBlock"]:has(.td-id) .stButton > button {
    padding:.35rem .5rem !important; min-height:0 !important; width:100% !important;
    border-radius:12px !important; animation:none !important; }
div[data-testid="stHorizontalBlock"]:has(.td-id) .stButton > button p { font-size:.9rem !important; }
div[data-testid="stHorizontalBlock"]:has(.td-id) [data-testid="stPopover"] button { width:100% !important; padding:.35rem .4rem !important; }
</style>
"""


def _khong_dau(ten):
    """Đổi tên món thành tên file không dấu."""
    s = unicodedata.normalize("NFD", ten)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("đ", "d").replace("Đ", "D")
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower() or "mon"


def _luu_anh(file_anh, ten):
    """Lưu ảnh vào thư mục images (thu nhỏ cho nhẹ) rồi trả về đường dẫn."""
    os.makedirs("images", exist_ok=True)
    duong_dan = f"images/{_khong_dau(ten)}_{int(time.time())}.jpg"   # thêm số để ảnh mới luôn được nạp lại
    img = Image.open(file_anh).convert("RGB")
    img.thumbnail((1000, 1000))
    img.save(duong_dan, quality=85)
    return duong_dan


def _con_ban(m):
    return int(m["con_ban"]) if m["con_ban"] is not None else 1


# ===================== DÒNG THÊM MÓN (nằm ngay đầu bảng) =====================
def _dong_them(menu):
    c = st.columns(TI_LE, vertical_alignment="center")
    c[0].markdown('<div class="td-id">➕</div>', unsafe_allow_html=True)
    ten = c[1].text_input("Tên món mới", key="td_new_ten", placeholder="Nhập tên món mới...",
                          label_visibility="collapsed")
    loai = c[2].selectbox("Nhóm", NHOM, key="td_new_loai", label_visibility="collapsed")
    gia = c[3].number_input("Giá", min_value=0, step=1000, value=30000, key="td_new_gia",
                            label_visibility="collapsed")
    with c[4].popover("➕ Ảnh"):
        anh = st.file_uploader("Ảnh món mới (jpg, png)", type=DUOI_ANH, key="td_new_anh")
    ban = c[5].toggle("Đang bán", value=True, key="td_new_ban", label_visibility="collapsed")

    if c[6].button("➕ Thêm", key="td_them"):
        ten = ten.strip()
        if not ten:
            st.error("Vui lòng nhập tên món mới")
        elif ten.lower() in [m["ten"].lower() for m in menu]:
            st.error("Tên món này đã có trong thực đơn")
        elif gia <= 0:
            st.error("Giá phải lớn hơn 0")
        else:
            hinh = _luu_anh(anh, ten) if anh else None
            ghi("INSERT INTO mon_an (ten, loai, gia, hinh, con_ban) VALUES (?,?,?,?,?)",
                (ten, loai, int(gia), hinh, 1 if ban else 0))
            for k in ("td_new_ten", "td_new_loai", "td_new_gia", "td_new_anh", "td_new_ban"):
                if k in st.session_state:
                    del st.session_state[k]        # làm trống dòng thêm cho món tiếp theo
            bao(f"Đã thêm món {ten}")


# ===================== MỘT DÒNG MÓN TRONG BẢNG =====================
def _dong_mon(m, dung):
    mid = m["id"]
    co_anh = bool(m["hinh"]) and os.path.isfile(m["hinh"])
    c = st.columns(TI_LE, vertical_alignment="center")

    c[0].markdown(f'<div class="td-id">{mid}</div>', unsafe_allow_html=True)
    ten = c[1].text_input("Tên", value=m["ten"], key=f"td_ten_{mid}", label_visibility="collapsed")
    opts = NHOM if m["loai"] in NHOM else NHOM + [m["loai"]]
    loai = c[2].selectbox("Nhóm", opts, index=opts.index(m["loai"]), key=f"td_loai_{mid}",
                          label_visibility="collapsed")
    gia = c[3].number_input("Giá", min_value=0, step=1000, value=int(m["gia"]), key=f"td_gia_{mid}",
                            label_visibility="collapsed")

    with c[4].popover("🖼️ Đổi" if co_anh else "➕ Ảnh"):
        if co_anh:
            st.image(m["hinh"], width=160)
        file = st.file_uploader("Chọn ảnh (jpg, png)", type=DUOI_ANH, key=f"td_anh_{mid}")
        if st.button("💾 Dùng ảnh này", key=f"td_luuanh_{mid}"):
            if file is None:
                st.warning("Bạn chưa chọn ảnh")
            else:
                ghi("UPDATE mon_an SET hinh=? WHERE id=?", (_luu_anh(file, ten.strip() or m["ten"]), mid))
                bao(f"Đã đổi ảnh món {m['ten']}")

    ban = c[5].toggle("Đang bán", value=bool(_con_ban(m)), key=f"td_ban_{mid}", label_visibility="collapsed")

    with c[6].popover("🗑️"):
        so_dong = dung.get(mid, 0)
        if so_dong:
            st.info(f"Món này đã nằm trong {so_dong} dòng đơn hàng nên không xóa được. "
                    "Hãy tắt Đang bán rồi bấm Lưu.")
        else:
            st.markdown(f"Xóa món **{m['ten']}**?")
            if st.button("🗑️ Xác nhận xóa", key=f"td_xoa_{mid}"):
                ghi("DELETE FROM mon_an WHERE id=?", (mid,))
                bao(f"Đã xóa món {m['ten']}")

    return m, ten, loai, gia, ban


# ===================== LƯU TẤT CẢ THAY ĐỔI =====================
def _luu_tat_ca(menu, sua):
    # Tên sau khi sửa của mọi món (món đang bị lọc ẩn thì giữ tên cũ)
    ten_cuoi = {m["id"]: m["ten"] for m in menu}
    for m, ten, _, _, _ in sua:
        ten_cuoi[m["id"]] = ten.strip()

    loi, cap_nhat = [], []
    for m, ten, loai, gia, ban in sua:
        moi = (ten.strip(), loai, int(gia), 1 if ban else 0)
        cu = (m["ten"], m["loai"], int(m["gia"]), _con_ban(m))
        if moi == cu:
            continue
        if not moi[0]:
            loi.append(f"Món #{m['id']}: tên không được để trống")
        elif moi[0].lower() in [t.lower() for k, t in ten_cuoi.items() if k != m["id"]]:
            loi.append(f"Món #{m['id']}: tên “{moi[0]}” bị trùng với món khác")
        elif moi[2] <= 0:
            loi.append(f"Món #{m['id']}: giá phải lớn hơn 0")
        else:
            cap_nhat.append((*moi, m["id"]))

    if loi:
        for t in loi:
            st.error(t)
    elif not cap_nhat:
        st.info("Chưa có thay đổi nào để lưu")
    else:
        conn = ghi_nhieu = None
        from database import get_conn
        conn = get_conn()
        conn.executemany("UPDATE mon_an SET ten=?, loai=?, gia=?, con_ban=? WHERE id=?", cap_nhat)
        conn.commit()
        conn.close()
        bao(f"Đã lưu thay đổi của {len(cap_nhat)} món")


# ===================== HÀM CHÍNH CỦA TAB =====================
def hien_thi():
    st.markdown(CSS, unsafe_allow_html=True)
    menu = chay("SELECT * FROM mon_an ORDER BY loai, id")
    dung = {r["mon_id"]: r["n"] for r in chay("SELECT mon_id, COUNT(*) AS n FROM chi_tiet_don GROUP BY mon_id")}

    loc = st.radio("Nhóm", ["Tất cả"] + NHOM, horizontal=True, key="td_loc")
    hien = [m for m in menu if loc == "Tất cả" or m["loai"] == loc]

    # Tiêu đề bảng
    for col, t in zip(st.columns(TI_LE), TIEU_DE):
        col.markdown(f'<div class="td-h">{t}</div>', unsafe_allow_html=True)

    _dong_them(menu)                          # dòng thêm món nằm ngay dưới tiêu đề

    if not hien:
        st.markdown('<div class="rong">Chưa có món nào trong nhóm này</div>', unsafe_allow_html=True)
    sua = [_dong_mon(m, dung) for m in hien]

    st.write("")
    if sua and st.button("💾 LƯU TẤT CẢ THAY ĐỔI", key="td_luu_tat_ca"):
        _luu_tat_ca(menu, sua)
    st.caption("Sửa trực tiếp trong bảng rồi bấm Lưu tất cả. Ảnh, xóa và thêm món có nút riêng ngay trên từng dòng.")