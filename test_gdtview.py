# /// script
# requires-python = ">=3.10"
# dependencies = ["signxml>=4", "cryptography>=43"]
# ///
"""Kiểm tra nhanh: uv run --script test_gdtview.py  (dữ liệu giả, tự sinh CA và ký trong lúc chạy)."""

import datetime as dt
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from lxml import etree
from signxml import XMLSigner, methods

import gdtview as g

NS = "http://kekhaithue.gdt.gov.vn/TBaoThue"
PLACEHOLDER = '<Signature xmlns="http://www.w3.org/2000/09/xmldsig#" Id="placeholder"/>'
DOC = f"""<TBaoThueDTu xmlns="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<TBaoThue Id="_NODE_TO_SIGN"><TTinChung><NNhanTBaoThue><mst>0100000000</mst>
<tenNNT>CONG TY &lt;script&gt;alert(1)&lt;/script&gt;</tenNNT><diaChiTT xsi:nil="true"/></NNhanTBaoThue>
<TTinTBaoThue><ngayTBao>2026-12-17</ngayTBao></TTinTBaoThue></TTinChung>
<NDungTBao><hoSo_TamNgungKD>false</hoSo_TamNgungKD><HoSoThue>
<CTietHoSoThue><lanNop>1</lanNop><ma_HoSo>HS-A</ma_HoSo></CTietHoSoThue>
<CTietHoSoThue><lanNop>2</lanNop><ma_HoSo>HS-B</ma_HoSo></CTietHoSoThue></HoSoThue></NDungTBao></TBaoThue>
<CKyDTu>{PLACEHOLDER}</CKyDTu></TBaoThueDTu>"""


def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def cert(cn, issuer_cn, k, issuer_k, ca):
    now = dt.datetime.now(dt.timezone.utc)
    name = lambda s: x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, s)])  # noqa: E731
    return (x509.CertificateBuilder().subject_name(name(cn)).issuer_name(name(issuer_cn))
            .public_key(k.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
            .sign(issuer_k, hashes.SHA256()))


ROOT_K, LEAF_K, EVIL_K = key(), key(), key()
ROOT = cert("Test Root", "Test Root", ROOT_K, ROOT_K, True)
LEAF = cert("CỤC THUẾ", "Test Root", LEAF_K, ROOT_K, False)
FAKE = cert("CỤC THUẾ GIẢ", "CỤC THUẾ", EVIL_K, LEAF_K, False)  # do một chứng thư KHÔNG phải CA cấp


def signed(c, k, doc=DOC):
    root = etree.fromstring(doc.encode())  # ký tại chỗ (placeholder) giống file của Cục Thuế
    return etree.tostring(XMLSigner(method=methods.enveloped).sign(root, key=k, cert=[c], reference_uri="_NODE_TO_SIGN"))


def view(data, roots):
    p = Path(tempfile.mkdtemp()) / "t.xml"
    p.write_bytes(data)
    return g.render(p, roots)


g.GOV_ROOTS = {"Test Root"}
g.fetch_issuers = lambda c: [LEAF]  # giả lập AIA trả về chứng thư lá (không phải CA)
good = signed(LEAF, LEAF_K)

page = view(good, [ROOT])
assert g.MSG_OK in page, page
assert "<script>alert" not in page and "&lt;script&gt;alert(1)" in page  # escape HTML
assert "17/12/2026" in page and "Không" in page  # ngày + boolean
assert "Địa chỉ trụ sở" not in page  # thẻ xsi:nil bị ẩn
assert page.count("HS-A") == 1 and "<th>Lần nộp</th>" in page  # bản ghi lặp -> bảng

assert g.MSG_TAMPERED in view(good.replace(b"0100000000", b"0100000001"), [ROOT])
assert g.MSG_NO_CHAIN in view(good, [])  # CA gốc không nằm trong danh sách tin cậy
assert g.MSG_NOT_GOV in view(good, [])
assert g.MSG_NO_CHAIN in view(signed(FAKE, EVIL_K), [ROOT])  # chứng thư thường không được cấp chứng thư khác
extra = good.replace(b"</TBaoThue>", b"</TBaoThue><ghiChu>them sau khi ky</ghiChu>")
page = view(extra, [ROOT])
assert g.MSG_UNSIGNED in page and 'class="unsigned"' in page
assert g.MSG_NO_SIG in view(DOC.replace(PLACEHOLDER, "").encode(), [ROOT])
print("OK")
