#!/bin/sh
# Tạo app "Xem hồ sơ thuế" trong ~/Applications: chuột phải file .xml -> Open With -> Xem hồ sơ thuế.
set -eu
DIR=$(cd "$(dirname "$0")" && pwd)
UV=$(command -v uv) || { echo "Cần cài uv trước: brew install uv" >&2; exit 1; }
APP="$HOME/Applications/Xem hồ sơ thuế.app"

mkdir -p "$HOME/Applications"
rm -rf "$APP"
osacompile -o "$APP" -e "on open theFiles
	set args to \"\"
	repeat with f in theFiles
		set args to args & \" \" & quoted form of POSIX path of f
	end repeat
	set py to POSIX path of (path to me) & \"Contents/Resources/gdtview.py\"
	do shell script quoted form of \"$UV\" & \" run -q --script \" & quoted form of py & args
end open
on run
	open (choose file of type {\"public.xml\"} with prompt \"Chọn file XML hồ sơ thuế\" with multiple selections allowed)
end run"
# Chép code vào trong app: app không cần quyền đọc thư mục Documents/Desktop nơi đặt repo.
cp "$DIR/gdtview.py" "$APP/Contents/Resources/"
cp -R "$DIR/roots" "$APP/Contents/Resources/"
# Bundle id để macOS hỏi và nhớ quyền đọc Downloads/Desktop; khai báo app mở được XML để hiện trong Open With.
plutil -replace CFBundleIdentifier -string io.github.ltlongtma.gdt-xml-viewer "$APP/Contents/Info.plist"
plutil -replace CFBundleDocumentTypes -json \
  '[{"CFBundleTypeName":"XML","CFBundleTypeRole":"Viewer","LSHandlerRank":"Alternate","LSItemContentTypes":["public.xml"]}]' \
  "$APP/Contents/Info.plist"
codesign --force --sign - "$APP"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"
"$UV" sync -q --script "$APP/Contents/Resources/gdtview.py"  # tải thư viện trước để lần mở đầu không phải chờ
echo "Đã cài: $APP"
