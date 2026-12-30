import html
import streamlit as st
from database import get_conn

esc = html.escape

TRANG_THAI = ["Chờ xử lý", "Đang chế biến", "Hoàn thành", "Đã hủy"]
ICON_TT = {"Chờ xử lý": "🕒", "Đang chế biến": "🔥", "Hoàn thành": "✅", "Đã hủy": "❌"}
CLASS_TT = {"Chờ xử lý": "cho", "Đang chế biến": "dang", "Hoàn thành": "xong", "Đã hủy": "huy"}
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Thông tin quán và tài khoản nhận tiền (dùng cho hóa đơn Excel). Sửa cho đúng thật.
QUAN = {
    "ten": "TÂN HUÊ VIÊN",
    "dia_chi": "153 Quốc lộ 1A, ấp Phụng Hiệp, xã An Ninh, TP. Cần Thơ",
    "hotline": "0857646406",
    "email": "tanhuevien@gmail.com",
    "fanpage": "facebook.com/tanhuevien",
    "loi_chuc": "Cảm ơn quý khách, chúc quý khách luôn dồi dào sức khỏe và ngon miệng!",
}
TAI_KHOAN = {"bin": "970436", "so_tk": "0123456789", "ten_tk": "TAN HUE VIEN"}


def chay(sql, tham_so=()):
    """Chạy câu SELECT, trả về danh sách dòng."""
    conn = get_conn()
    rows = conn.execute(sql, tham_so).fetchall()
    conn.close()
    return rows


def ghi(sql, tham_so=()):
    """Chạy câu INSERT, UPDATE, DELETE."""
    conn = get_conn()
    conn.execute(sql, tham_so)
    conn.commit()
    conn.close()


def tieu_de(text):
    st.markdown(f'<div class="tieude">{text}</div>', unsafe_allow_html=True)


def bao(text):
    """Báo thông báo ở góc màn hình rồi tải lại trang."""
    st.session_state.tb = text
    st.rerun()