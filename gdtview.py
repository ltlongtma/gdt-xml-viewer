#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["signxml>=4", "cryptography>=43"]
# ///
"""Xem file XML của Cục Thuế (tờ khai, thông báo, hóa đơn điện tử) dạng dễ đọc và kiểm tra chữ ký số.

Dùng: gdtview.py FILE.xml [FILE.xml ...]  ->  tạo trang HTML trong thư mục tạm rồi mở bằng trình duyệt.
"""

import base64
import html
import re
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives.serialization import pkcs7
from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID
from lxml import etree
from signxml import SignatureConfiguration, XMLVerifier
from signxml.algorithms import DigestAlgorithm, SignatureMethod
from signxml.exceptions import InvalidDigest, InvalidSignature

DS = "http://www.w3.org/2000/09/xmldsig#"
ROOTS_DIR = Path(__file__).resolve().parent / "roots"
CACHE_DIR = Path.home() / "Library/Caches/gdt-xml-viewer"
GOV_ROOTS = {"RootCA chuyên dùng Chính phủ G2"}
VN_TZ = timezone(timedelta(hours=7))
# File tải về là dữ liệu không tin cậy: không nạp entity/DTD, không truy cập mạng.
PARSER = etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True, remove_pis=True)

MSG_OK = "Chữ ký số hợp lệ: nội dung chưa bị sửa kể từ lúc ký."
MSG_TAMPERED = "Nội dung đã bị sửa sau khi ký"
MSG_BAD_SIG = "Chữ ký không khớp với chứng thư số"
MSG_NO_CHAIN = "Chứng thư số không thuộc CA gốc tin cậy (hoặc không tải được CA trung gian)"
MSG_NO_SIG = "Tài liệu không có chữ ký số, không xác minh được nguồn gốc."
MSG_NOT_GOV = "Đây là thông báo thuế nhưng không có chữ ký hợp lệ của cơ quan nhà nước."
MSG_UNSIGNED = "trường nằm ngoài phần được ký (tô vàng), có thể đã bị thêm/sửa mà chữ ký không phát hiện"

LABELS = {
    # Chung
    "TTinChung": "Thông tin chung", "mst": "Mã số thuế", "MST": "Mã số thuế", "tenNNT": "Tên người nộp thuế",
    "ngayKy": "Ngày ký", "nguoiKy": "Người ký", "ghiChu": "Ghi chú", "PLuc": "Phụ lục",
    "TTinDVu": "Dịch vụ", "DVu": "Dịch vụ", "maDVu": "Mã dịch vụ", "tenDVu": "Tên dịch vụ",
    "pbanDVu": "Phiên bản dịch vụ", "ttinNhaCCapDVu": "Nhà cung cấp dịch vụ",
    "maCQTQuanLy": "Mã CQT quản lý", "tenCQTQuanLy": "Cơ quan thuế quản lý",
    "maCQTQuanLyCapTren": "Mã CQT cấp trên", "tenCQTQuanLyCapTren": "Cơ quan thuế cấp trên",
    "maCQTNoiNop": "Mã CQT nơi nộp", "tenCQTNoiNop": "Cơ quan thuế nơi nộp",
    "DLyThue": "Đại lý thuế", "tenDLyThue": "Tên đại lý thuế", "mstDLyThue": "MST đại lý thuế",
    # Tờ khai
    "HSoKhaiThue": "Hồ sơ khai thuế", "TTinTKhaiThue": "Thông tin tờ khai", "TKhaiThue": "Tờ khai",
    "maTKhai": "Mã tờ khai", "tenTKhai": "Tên tờ khai", "moTaBMau": "Mô tả biểu mẫu",
    "pbanTKhaiXML": "Phiên bản XML", "loaiTKhai": "Loại tờ khai (C: chính thức, B: bổ sung)", "soLan": "Lần",
    "KyKKhaiThue": "Kỳ kê khai", "kieuKy": "Kiểu kỳ (M: tháng, Q: quý, Y: năm)", "kyKKhai": "Kỳ kê khai",
    "kyKKhaiTuNgay": "Từ ngày", "kyKKhaiDenNgay": "Đến ngày", "kyKKhaiTuThang": "Từ tháng",
    "kyKKhaiDenThang": "Đến tháng", "ngayLapTKhai": "Ngày lập tờ khai", "ngayNhanTKhai": "Ngày nhận tờ khai",
    "noiNhanTKhai": "Nơi nhận tờ khai", "nghiepVuCapMST": "Nghiệp vụ cấp MST",
    "nhanKQQuaBuuDien": "Nhận kết quả qua bưu điện", "nganhNgheKD": "Ngành nghề kinh doanh",
    "NNT": "Người nộp thuế", "dchiNNT": "Địa chỉ", "tenHuyenNNT": "Quận/huyện", "tenTinhNNT": "Tỉnh/thành phố",
    "dthoaiNNT": "Điện thoại", "emailNNT": "Email", "CTieuTKhaiChinh": "Chỉ tiêu tờ khai chính",
    "nopThayNTNN": "Nộp thay nhà thầu nước ngoài", "hopTacKDCanhan": "Hợp tác kinh doanh với cá nhân",
    "nopThayNCCNN": "Nộp thay nhà cung cấp nước ngoài", "tMDTNopThayNCCNN": "Sàn TMĐT nộp thay nhà cung cấp nước ngoài",
    "khac": "Khác", "tenToChucCaNhan": "Tên tổ chức, cá nhân", "mstDaCap": "MST đã cấp",
    "CT4": "Địa chỉ trụ sở", "CT5": "Địa chỉ nhận thông báo thuế", "CT6": "Người đại diện",
    "soNha": "Số nhà, đường", "tenPhuong": "Phường/xã", "tenQuan": "Quận/huyện", "tenTinh": "Tỉnh/thành phố",
    "dienThoai": "Điện thoại", "fax": "Fax", "e_mail": "Email", "maPhuong": "Mã phường/xã",
    "maQuan": "Mã quận/huyện", "maTinh": "Mã tỉnh", "ma_loaiTien": "Mã loại tiền",
    "NhaThauNN": "Nhà thầu nước ngoài", "ChiTietNhaThauNN": "Hợp đồng nhà thầu nước ngoài",
    "deNghiCapMa13": "Đề nghị cấp MST 13 số", "soHD": "Số hợp đồng", "ngayHD": "Ngày hợp đồng",
    "giaTriHD_so": "Giá trị hợp đồng", "giaTriHD_text": "Giá trị bằng chữ", "loaiTien": "Loại tiền",
    "mstNhaThauNN": "MST nhà thầu", "tenNhaThauNN": "Tên nhà thầu", "diaDiemHD": "Địa điểm thực hiện",
    "thoiGianHD": "Thời gian thực hiện", "Tu": "Từ", "Den": "Đến",
    # Thông báo
    "TBaoThue": "Thông báo thuế", "CQT": "Cơ quan thuế", "NNhanTBaoThue": "Người nhận thông báo",
    "diaChiTT": "Địa chỉ trụ sở", "diaChiCT": "Địa chỉ chi tiết", "TTinTBaoThue": "Thông tin thông báo",
    "maTBao": "Mã thông báo", "tenTBao": "Tên thông báo", "pbanTBao": "Phiên bản", "soTBao": "Số thông báo",
    "ngayTBao": "Ngày thông báo", "NDungTBao": "Nội dung thông báo", "trangThai": "Trạng thái",
    "loaiNNT": "Loại người nộp thuế", "ngayNopThucTe": "Ngày nộp thực tế", "HoSoThue": "Hồ sơ thuế",
    "CTietHoSoThue": "Chi tiết hồ sơ", "tenHoSo_ChungTu": "Tên hồ sơ/chứng từ", "mauSo": "Mẫu số",
    "loaiHoSo_ChungTu": "Loại hồ sơ", "kyTinhThue": "Kỳ tính thuế", "lanNop": "Lần nộp",
    "ma_HoSo": "Mã hồ sơ", "maGiaoDichDTu": "Mã giao dịch điện tử", "hoSo_Hoan_mien_giam": "Hồ sơ hoàn/miễn/giảm",
    "ngayChapNhan": "Ngày chấp nhận", "ngayHoanThanh": "Ngày hoàn thành", "HoSo_DKTCapMoi": "Đăng ký thuế cấp mới",
    "HoSoLanDau": "Hồ sơ lần đầu", "LyDo": "Lý do / lỗi", "tenLoi": "Tên lỗi", "huongDanXuLy": "Hướng dẫn xử lý",
    "duongDan": "Đường dẫn tra cứu", "email": "Email",
    # Hóa đơn điện tử
    "HDon": "Hóa đơn", "DLHDon": "Dữ liệu hóa đơn", "TTChung": "Thông tin chung", "THDon": "Tên hóa đơn",
    "KHMSHDon": "Ký hiệu mẫu số", "KHHDon": "Ký hiệu", "SHDon": "Số hóa đơn", "NLap": "Ngày lập",
    "DVTTe": "Đơn vị tiền tệ", "TGia": "Tỷ giá", "HTTToan": "Hình thức thanh toán", "NDHDon": "Nội dung hóa đơn",
    "NBan": "Người bán", "NMua": "Người mua", "Ten": "Tên", "DChi": "Địa chỉ", "SDThoai": "Điện thoại",
    "DCTDTu": "Email", "STKNHang": "Số tài khoản", "TNHang": "Ngân hàng", "HVTNMHang": "Họ tên người mua",
    "DSHHDVu": "Hàng hóa, dịch vụ", "HHDVu": "Dòng hàng", "TChat": "Tính chất", "STT": "STT",
    "MHHDVu": "Mã hàng", "THHDVu": "Tên hàng hóa, dịch vụ", "DVTinh": "Đơn vị tính", "SLuong": "Số lượng",
    "DGia": "Đơn giá", "TLCKhau": "Tỷ lệ CK", "STCKhau": "Tiền chiết khấu", "ThTien": "Thành tiền",
    "TSuat": "Thuế suất", "TToan": "Thanh toán", "THTTLTSuat": "Tổng hợp theo thuế suất", "LTSuat": "Thuế suất",
    "TThue": "Tiền thuế", "TgTCThue": "Tổng tiền chưa thuế", "TgTThue": "Tổng tiền thuế",
    "TTCKTMai": "Tổng tiền chiết khấu", "TgTTTBSo": "Tổng thanh toán (số)", "TgTTTBChu": "Tổng thanh toán (chữ)",
    "MCCQT": "Mã của cơ quan thuế", "TTKhac": "Thông tin khác", "TTin": "Thông tin", "TTruong": "Trường",
    "KDLieu": "Kiểu dữ liệu", "DLieu": "Giá trị",
}
AMOUNT = re.compile(r"^(ct\d+[a-z]?|giaTri\w*_so|soTien\w*|ThTien|DGia|TThue|TgT\w+|STCKhau|TTCKTMai)$")
ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}:\d{2})[\d.]*(?:Z|[+-]\d{2}:\d{2})?)?$")


def local(tag):
    return etree.QName(tag).localname


def label(tag):
    m = re.match(r"^ct(\d+[a-z]?)(?:_(.+))?$", tag)  # ct21 -> Chỉ tiêu [21], ct6_a -> [6a], ct4a_soNha -> [4a] Số nhà
    if m:
        return f"[{m[1]}] {label(m[2])}" if m[2] and len(m[2]) > 1 else f"Chỉ tiêu [{m[1]}{m[2] or ''}]"
    return LABELS.get(tag, tag)


def fmt(tag, v):
    if v in ("true", "false"):
        return "Có" if v == "true" else "Không"
    if m := ISO.match(v):
        return f"{m[3]}/{m[2]}/{m[1]}" + (f" {m[4]}" if m[4] else "")
    if AMOUNT.match(tag) and re.fullmatch(r"-?\d+(\.\d+)?", v) and not re.match(r"-?0\d", v):
        ip, _, fp = v.partition(".")
        return f"{int(ip):,}".replace(",", ".") + (f",{fp}" if fp else "")
    return v


# ---------- Chữ ký số ----------

def load_certs(data):
    loaders = (x509.load_pem_x509_certificates, lambda d: [x509.load_der_x509_certificate(d)],
               pkcs7.load_der_pkcs7_certificates, pkcs7.load_pem_pkcs7_certificates)
    for load in loaders:
        try:
            return load(data)
        except Exception:
            pass
    return []


def load_roots():
    return [c for f in sorted(ROOTS_DIR.glob("*.pem")) for c in load_certs(f.read_bytes())]


def fetch_issuers(cert):
    """Tải CA trung gian theo AIA trong chứng thư (có cache). Không cần tin nguồn tải: chỉ chấp nhận nếu dẫn về CA gốc."""
    try:
        aia = cert.extensions.get_extension_for_class(x509.AuthorityInformationAccess).value
    except x509.ExtensionNotFound:
        return []
    out = []
    for d in aia:
        url = d.access_location.value
        if d.access_method != AuthorityInformationAccessOID.CA_ISSUERS or not url.startswith(("http://", "https://")):
            continue
        f = CACHE_DIR / (sha256(url.encode()).hexdigest() + ".crt")
        if not f.exists():
            try:
                with urllib.request.urlopen(url, timeout=10) as r:
                    data = r.read(500_000)
            except OSError:
                continue
            if not load_certs(data):
                continue
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
        out += load_certs(f.read_bytes())
    return out


def is_ca(c):
    try:
        if not c.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
            return False
    except x509.ExtensionNotFound:
        return False
    try:
        return c.extensions.get_extension_for_class(x509.KeyUsage).value.key_cert_sign
    except x509.ExtensionNotFound:
        return True


def issued_by(child, cand):
    try:
        child.verify_directly_issued_by(cand)  # kiểm tra cả tên issuer lẫn chữ ký
        return True
    except Exception:
        return False


def build_chain(leaf, roots, at):
    """Trả về (chuỗi, lỗi). ponytail: không kiểm tra thu hồi (CRL/OCSP); thêm khi cần phát hiện chứng thư bị thu hồi."""
    chain = [leaf]
    for _ in range(6):
        cert = chain[-1]
        root = next((r for r in roots if issued_by(cert, r)), None)
        if root:
            chain.append(root)
            break
        nxt = next((c for c in fetch_issuers(cert) if c not in chain and is_ca(c) and issued_by(cert, c)), None)
        if not nxt:
            return chain, MSG_NO_CHAIN
        chain.append(nxt)
    else:
        return chain, MSG_NO_CHAIN
    for c in chain:
        if not c.not_valid_before_utc <= at <= c.not_valid_after_utc:
            return chain, f"Chứng thư {name_attr(c.subject, NameOID.COMMON_NAME)} không còn hiệu lực tại thời điểm ký"
    return chain, None


def name_attr(name, oid):
    a = name.get_attributes_for_oid(oid)
    return str(a[0].value) if a else ""


def describe(name):
    parts = [name_attr(name, o) for o in (NameOID.COMMON_NAME, NameOID.ORGANIZATION_NAME, NameOID.USER_ID,
                                          NameOID.LOCALITY_NAME)]
    return " – ".join(p for p in parts if p)


def by_id(root, uri):
    if uri == "":
        return [root]
    if uri.startswith("#"):
        return root.xpath("//*[@*[local-name()='Id' or local-name()='ID' or local-name()='id']=$v]", v=uri[1:])
    return []


def sig_location(root, sig):
    """Đường dẫn ElementPath tới cha của chữ ký, để signxml kiểm tra đúng chữ ký này khi file có nhiều chữ ký."""
    parts, el = [], sig.getparent()
    while el is not root:
        parent = el.getparent()
        same = [c for c in parent if c.tag == el.tag]
        parts.append(f"{el.tag}[{same.index(el) + 1}]/")
        el = parent
    return "./" + "".join(reversed(parts))


def verify(root, sig, roots):
    r = {"status": "bad", "msg": "", "signer": "", "issuer": "", "time": "", "valid": "", "root": "", "covered": []}
    b64 = sig.findtext(f".//{{{DS}}}X509Certificate")
    if not b64:
        r["msg"] = "Chữ ký không kèm chứng thư số"
        return r
    cert = x509.load_der_x509_certificate(base64.b64decode(b64))
    r["signer"], r["issuer"] = describe(cert.subject), describe(cert.issuer)
    r["valid"] = f"{cert.not_valid_before_utc:%d/%m/%Y} – {cert.not_valid_after_utc:%d/%m/%Y}"
    refs = sig.findall(f"{{{DS}}}SignedInfo/{{{DS}}}Reference")
    if [c.tag for c in sig.getparent()].count(sig.tag) > 1:
        r["msg"] = "Không hỗ trợ nhiều chữ ký trong cùng một thẻ"
        return r
    cfg = SignatureConfiguration(
        location=sig_location(root, sig), expect_references=len(refs),
        signature_methods=frozenset(m for m in SignatureMethod if not m.name.startswith("HMAC")),
        digest_algorithms=frozenset(DigestAlgorithm))
    try:
        XMLVerifier().verify(root, x509_cert=cert, validate_schema=False, expect_config=cfg)
    except InvalidDigest:
        r["msg"] = MSG_TAMPERED
        return r
    except InvalidSignature:
        r["msg"] = MSG_BAD_SIG
        return r
    except Exception as e:
        r["msg"] = f"Không kiểm tra được chữ ký: {e}"
        return r
    r["covered"] = [el for ref in refs for el in by_id(root, ref.get("URI", ""))]
    at = datetime.now(timezone.utc)
    st = sig.xpath(".//*[local-name()='SigningTime']")
    if st and covered(st[0], r["covered"]):  # chỉ tin thời điểm ký nếu nó nằm trong phần được ký
        try:
            t = datetime.fromisoformat(st[0].text.strip())
            at = (t if t.tzinfo else t.replace(tzinfo=VN_TZ)).astimezone(timezone.utc)
            r["time"] = t.strftime("%d/%m/%Y %H:%M:%S")
        except ValueError:
            pass
    chain, err = build_chain(cert, roots, at)
    r["root"] = name_attr(chain[-1].subject, NameOID.COMMON_NAME) if not err else ""
    r["status"], r["msg"] = ("warn", err) if err else ("ok", "Hợp lệ")
    return r


def covered(el, cover):
    return any(a in cover for a in el.iterancestors()) or el in cover


def in_signature(el):
    return el.tag == f"{{{DS}}}Signature" or any(a.tag == f"{{{DS}}}Signature" for a in el.iterancestors())


# ---------- Hiển thị ----------

def has_data(el):
    return any((d.text or "").strip() and not in_signature(d) for d in el.iter() if isinstance(d.tag, str))


def kids(el):
    return [c for c in el if isinstance(c.tag, str) and c.tag != f"{{{DS}}}Signature" and has_data(c)]


def cell(el, cover):
    cls = ' class="unsigned" title="Không nằm trong phần được ký"' if cover is not None and not covered(el, cover) else ""
    return f"<td{cls}>{html.escape(fmt(local(el.tag), el.text.strip()))}</td>"


def render_children(el, depth, cover):
    out, rows, ks, i = [], [], kids(el), 0

    def flush():
        if rows:
            out.append("<table>" + "".join(rows) + "</table>")
            rows.clear()

    while i < len(ks):
        c = ks[i]
        if not kids(c):  # trường lá có dữ liệu (thẻ rỗng/xsi:nil đã bị kids() loại)
            rows.append(f'<tr><td class="k">{html.escape(label(local(c.tag)))}</td>{cell(c, cover)}</tr>')
            i += 1
            continue
        flush()
        j = i
        while j < len(ks) and ks[j].tag == c.tag:
            j += 1
        group = ks[i:j]
        if len(group) > 1 and all(not kids(k) for g in group for k in kids(g)):  # danh sách bản ghi phẳng -> bảng
            cols = list(dict.fromkeys(local(k.tag) for g in group for k in kids(g)))
            head = "".join(f"<th>{html.escape(label(t))}</th>" for t in cols)
            body = ""
            for g in group:
                vals = {local(k.tag): k for k in kids(g)}
                body += "<tr>" + "".join(cell(vals[t], cover) if t in vals else "<td></td>" for t in cols) + "</tr>"
            out.append(f"<h{min(depth + 2, 4)}>{html.escape(label(local(c.tag)))}</h{min(depth + 2, 4)}>"
                       f"<table><tr>{head}</tr>{body}</table>")
        else:
            out += [section(g, depth, cover) for g in group]
        i = j
    flush()
    return "".join(out)


def section(el, depth, cover):
    ks = kids(el)
    if len(ks) == 1 and kids(ks[0]):  # thẻ bọc chỉ có một nhóm con: bỏ tiêu đề
        return render_children(el, depth, cover)
    h = min(depth + 2, 4)
    return f"<section><h{h}>{html.escape(label(local(el.tag)))}</h{h}>{render_children(el, depth + 1, cover)}</section>"


CSS = """
body{font-family:"Times New Roman",Georgia,serif;font-size:15px;line-height:1.5;color:#111;background:#eee;margin:0}
.page{max-width:880px;margin:24px auto;background:#fff;padding:36px 52px;box-shadow:0 1px 4px rgba(0,0,0,.15)}
.src{font:12px system-ui,sans-serif;color:#666;word-break:break-all}
h1{text-align:center;font-size:20px;margin:16px 0 4px}.sub{text-align:center;margin:0 0 16px}
h2{font-size:17px;margin:24px 0 8px;border-bottom:1px solid #999}h3{font-size:15px;margin:16px 0 6px}
h4{font-size:15px;font-style:italic;margin:12px 0 6px}
table{border-collapse:collapse;width:100%;margin-bottom:8px}
td,th{border:1px solid #aaa;padding:4px 8px;vertical-align:top;text-align:left}th{background:#f2f2f2}
td.k{width:38%;color:#444}td.unsigned{background:#fff3cd}
.banner{font:600 15px system-ui,sans-serif;padding:10px 14px;margin:12px 0;border:2px solid}
.ok{color:#1b5e20;border-color:#1b5e20;background:#e8f5e9}.warn{color:#8a5300;border-color:#c77800;background:#fff8e1}
.bad{color:#b71c1c;border-color:#b71c1c;background:#ffebee}.banner ul{margin:4px 0 0;padding-left:20px}
@media print{body{background:#fff}.page{box-shadow:none;margin:0;padding:0}}
"""


def render(path, roots):
    root = etree.parse(str(path), PARSER).getroot()
    sigs = root.iter(f"{{{DS}}}Signature")
    results = [verify(root, s, roots) for s in sigs]
    cover = {el for r in results if r["status"] != "bad" for el in r["covered"]}

    problems = [r["msg"] for r in results if r["status"] != "ok"]
    if not results:
        problems.append(MSG_NO_SIG)
    if local(root.tag).startswith("TBaoThue") and not any(r["status"] == "ok" and r["root"] in GOV_ROOTS for r in results):
        problems.append(MSG_NOT_GOV)
    level = "bad" if any(r["status"] == "bad" for r in results) else "warn" if problems else "ok"
    unsigned = [local(e.tag) for e in root.iter() if isinstance(e.tag, str) and len(e) == 0
                and (e.text or "").strip() and not in_signature(e) and not covered(e, cover)]
    if results and level != "bad" and unsigned:  # chữ ký hỏng thì đã cảnh báo toàn bộ, không liệt kê thêm
        problems.append(f"Có {len(unsigned)} {MSG_UNSIGNED}: {', '.join(unsigned[:10])}")
        level = "warn"
    banner = ("CẢNH BÁO – không tin nội dung file này:" if level == "bad" else "Cần lưu ý:") if problems else MSG_OK
    banner = html.escape(banner) + ("<ul>" + "".join(f"<li>{html.escape(p)}</li>" for p in problems) + "</ul>"
                                    if problems else "")

    sig_rows = "".join(
        f"<tr><td>{html.escape(r['signer'])}</td><td>{html.escape(r['time'])}</td><td>{html.escape(r['issuer'])}"
        f"<br><small>Gốc: {html.escape(r['root'] or '—')}</small></td><td>{html.escape(r['valid'])}</td>"
        f'<td class="{r["status"]}">{html.escape(r["msg"])}</td></tr>' for r in results)
    sig_table = ("<h2>Chữ ký số</h2><table><tr><th>Người ký</th><th>Thời điểm ký</th><th>Cấp bởi</th>"
                 f"<th>Hiệu lực chứng thư (GMT)</th><th>Kết quả</th></tr>{sig_rows}</table>") if results else ""

    def first(*tags):
        q = " or ".join(f"local-name()='{t}'" for t in tags)
        return root.xpath(f"normalize-space((//*[{q}])[1])")

    title = first("tenTKhai", "tenTBao", "THDon") or local(root.tag)
    who = " – MST ".join(x for x in (first("tenNNT", "Ten"), first("mst", "MST")) if x)
    return (f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}</style></head><body><div class="page"><p class="src">File gốc: {html.escape(str(path))}'
            f' — bản đọc, file XML có chữ ký số mới là bản gốc.</p><h1>{html.escape(title)}</h1>'
            f'<p class="sub">{html.escape(who)}</p><div class="banner {level}">{banner}</div>{sig_table}'
            f"{render_children(root, 0, cover if results else None)}</div></body></html>")


def main(argv):
    if not argv:
        print(__doc__.strip())
        return 2
    roots, outdir, rc = load_roots(), Path(tempfile.gettempdir()) / "gdt-xml-viewer", 0
    outdir.mkdir(exist_ok=True)
    for p in map(Path, argv):
        try:
            page = render(p, roots)
        except (OSError, etree.XMLSyntaxError) as e:
            print(f"{p}: không đọc được file XML: {e}", file=sys.stderr)
            rc = 1
            continue
        out = outdir / (p.stem + ".html")
        out.write_text(page, encoding="utf-8")
        subprocess.run(["open", str(out)], check=False)  # ponytail: chỉ macOS; Linux dùng xdg-open nếu cần
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
