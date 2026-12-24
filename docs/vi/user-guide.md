# Hướng Dẫn Sử Dụng tacacs-ng-ui

---

> ### ⚠️ QUAN TRỌNG — ĐỌC TRƯỚC
>
> **Bất cứ khi nào bạn thay đổi cấu hình TACACS (người dùng, nhóm, thiết bị, profile, ruleset, cài đặt), bạn PHẢI vào TACACS Configs → Generate Config → đánh dấu config mới là Active.**
>
> Các thay đổi sẽ KHÔNG có hiệu lực trên TACACS+ server cho đến khi config được tạo lại và kích hoạt.

---

## Mục Lục

1. [Bắt Đầu](#bắt-đầu)
2. [Khái Niệm Cơ Bản](#khái-niệm-cơ-bản)
3. [Thiết Lập Lần Đầu](#thiết-lập-lần-đầu)
4. [Quản Lý Người Dùng & Nhóm TACACS+](#quản-lý-người-dùng--nhóm-tacacs)
5. [Cấu Hình Thiết Bị Mạng (Hosts)](#cấu-hình-thiết-bị-mạng-hosts)
6. [Kiểm Soát Truy Cập: Profiles & Rulesets](#kiểm-soát-truy-cập-profiles--rulesets)
7. [Cài Đặt Server](#cài-đặt-server)
8. [Tạo và Kích Hoạt File Config](#tạo-và-kích-hoạt-file-config)
9. [Tổng Quan Dashboard](#tổng-quan-dashboard)
10. [Xem Sự Kiện Log TACACS](#xem-sự-kiện-log-tacacs)
11. [Tích Hợp SIEM](#tích-hợp-siem)
12. [Giám Sát & Thống Kê](#giám-sát--thống-kê)
13. [Nhật Ký Kiểm Tra (Audit Logs)](#nhật-ký-kiểm-tra-audit-logs)
14. [Quản Lý Người Dùng Ứng Dụng](#quản-lý-người-dùng-ứng-dụng)
15. [Nâng Cao: MAVIS Backend](#nâng-cao-mavis-backend)
16. [Nâng Cao: Tùy Chọn Cấu Hình Tùy Chỉnh](#nâng-cao-tùy-chọn-cấu-hình-tùy-chỉnh)
17. [Xử Lý Sự Cố](#xử-lý-sự-cố)

---

## Bắt Đầu

### Đăng Nhập

Truy cập URL dashboard của bạn (ví dụ: `http://localhost:5173` hoặc domain đã cấu hình).

![Dashboard Login](../../img/login.png)

Các phương thức đăng nhập:
- **Email + Mật khẩu** — phương thức mặc định
- **Đăng nhập với Google** — yêu cầu cấu hình Google OAuth trong `.env`
- **Đăng nhập với Keycloak** — yêu cầu cấu hình Keycloak OIDC
- **Đăng nhập với Microsoft** — tài khoản Microsoft cá nhân và Entra ID; yêu cầu cấu hình provider Microsoft
- **Passkeys** — đăng nhập không mật khẩu qua WebAuthn (sinh trắc học/hardware key)

Thông tin đăng nhập admin mặc định được cấu hình qua `FIRST_SUPERUSER` và `FIRST_SUPERUSER_PASSWORD` trong file `.env`.

#### Hai loại tài khoản

Tài khoản web UI và user TACACS+ là hai loại riêng biệt, không dùng thay cho nhau được.

| | Tài khoản web UI | User TACACS+ |
|---|---|---|
| Đăng nhập vào | Dashboard này | Thiết bị mạng (router, switch, firewall) |
| Đăng nhập bằng | Email và mật khẩu, Google, Microsoft, Keycloak, OIDC, LDAP hoặc passkey | Username và mật khẩu tại màn hình đăng nhập SSH hoặc console của thiết bị, ví dụ `user_admin` |
| Quản lý tại | **Admin → Users Management** ([hướng dẫn](#quản-lý-người-dùng-ứng-dụng)) | **AAA Config → Users** ([hướng dẫn](#quản-lý-người-dùng--nhóm-tacacs)) |

Cùng một thư mục LDAP có thể phục vụ cả hai, nhưng mỗi bên được cấu hình riêng: [Auth Providers](#auth-providers) cho dashboard, [MAVIS](#nâng-cao-mavis-backend) cho thiết bị mạng.

---

## Khái Niệm Cơ Bản

Hiểu cách tacacs-ng-ui ánh xạ tới cấu hình TACACS+:

| Khái niệm | Chức năng |
|-----------|-----------|
| **TACACS User** | Người dùng thiết bị mạng (người đăng nhập vào router/switch) |
| **TACACS Group** | Nhóm mà người dùng thuộc về; chính sách được áp dụng theo nhóm |
| **Host** | Thiết bị mạng (router, switch, firewall) xác thực với TACACS+ server |
| **Profile** | Định nghĩa các thuộc tính (service, privilege level) trả về trong phản hồi authorization |
| **Ruleset** | Quy tắc truy cập có điều kiện — cho phép hoặc từ chối dựa trên user/group/service/command |
| **TACACS Config** | File cấu hình được tạo ra và nạp vào daemon `tac_plus-ng` |
| **MAVIS** | Backend xác thực bên ngoài (ví dụ: LDAP/AD) thay cho mật khẩu cục bộ |

> **Nhắc nhở:** Sau khi chỉnh sửa bất kỳ mục nào ở trên, luôn phải tạo lại và kích hoạt config. Xem [Tạo và Kích Hoạt File Config](#tạo-và-kích-hoạt-file-config).

---

## Thiết Lập Lần Đầu

Thực hiện theo thứ tự này khi cấu hình từ đầu:

### 1. Cấu Hình Cài Đặt Server

Vào **TACACS-NG Settings** và thiết lập:
- Địa chỉ IPv4 và cổng (mặc định: `0.0.0.0`, cổng `49`)
- Đường dẫn file log cho authentication, authorization và accounting
- Backend xác thực (`local`, `mavis`, `pap`, v.v.)

### 2. Tạo Nhóm TACACS

Vào **TACACS Groups** → **Add Group**.
- Ví dụ nhóm: `network-admins`, `read-only-ops`

### 3. Tạo Người Dùng TACACS

Vào **TACACS Users** → **Add User**.
- Thiết lập `username`, `password`, `password_type` (`pap`), và gán vào nhóm.

### 4. Tạo Profiles (Thuộc Tính Authorization)

Vào **Profiles** → **Add Profile**.
- Đặt `action` là `permit` hoặc `deny`.
- Thêm **Profile Scripts** để trả về các cặp key-value cho thiết bị (ví dụ: `service=exec`, `priv-lvl=15`).

### 5. Tạo Rulesets (Kiểm Soát Truy Cập)

Vào **Rulesets** → **Add Ruleset**.
- Định nghĩa các quy tắc có điều kiện khớp với user/group/service và ánh xạ tới profiles.
- Thêm **Ruleset Scripts** với các điều kiện (ví dụ: `$user == "admin"`, `$nas == "192.168.1.1"`).

### 6. Thêm Thiết Bị Mạng (Hosts)

Vào **Hosts** → **Add Host**.
- Đặt địa chỉ IP thiết bị và `secret_key` (phải khớp với cấu hình trên thiết bị).
- Thiết bị chỉ hỗ trợ RADIUS (ví dụ MikroTik) dùng **RADIUS Secret** thay cho `secret_key`, sau khi bật RADIUS tại **AAA Config → RADIUS**. Xem [RADIUS](../en/radius.md).

### 7. Tạo và Kích Hoạt Config

> **⚠️ Bước này bắt buộc sau MỖI lần thay đổi cấu hình.**

Vào **TACACS Configs** → **Generate Config** → đánh dấu config mới là **Active**.

![TACACS Config Generator](../../img/dashboard-tacacs-config.png)

### 8. Cấu Hình Thiết Bị Mạng

Trỏ các router/switch tới TACACS+ server. Xem [ví dụ cấu hình thiết bị](#cấu-hình-phía-thiết-bị).

---

## Quản Lý Người Dùng & Nhóm TACACS+

### Nhóm TACACS

**Đường dẫn:** Sidebar → TACACS Groups

![TACACS Groups](../../img/tacacs-groups.png)

| Trường | Mô tả |
|--------|-------|
| `group_name` | Tên duy nhất của nhóm (ví dụ: `network-admins`) |
| `description` | Mô tả tùy chọn |

Nhóm được tham chiếu trong TACACS Users và Rulesets để áp dụng chính sách cho nhiều người dùng cùng lúc.

### Người Dùng TACACS

**Đường dẫn:** Sidebar → TACACS Users

![TACACS Users](../../img/tacacs-users.png)

| Trường | Mô tả |
|--------|-------|
| `username` | Tên đăng nhập dùng trên thiết bị mạng |
| `password` | Mật khẩu người dùng (lưu dưới dạng hash) |
| `password_type` | Giao thức trao đổi mật khẩu — thường dùng `pap` |
| `member` | Nhóm mà người dùng này thuộc về |
| `description` | Mô tả tùy chọn |

**Lưu ý:**
- `password_type: pap` là phổ biến nhất. Dùng `login` cho ASCII auth.
- Người dùng kế thừa chính sách từ nhóm của họ qua Rulesets.
- Cột **Last Authenticated** hiển thị lần đăng nhập TACACS+ thành công gần nhất của người dùng trên bất kỳ node nào, hoặc **Never**. Giá trị được lưu bởi lần chạy thống kê authentication và bổ sung bằng các lần đăng nhập hôm nay từ file log hiện tại (cache một phút). Cột này trống sau khi nâng cấp lên 0.6.9; để điền từ các file log cũ còn trên đĩa, chạy `python scripts/tacacs_logs_authentication.py YYYY-MM-DD` cho những ngày đó. Việc ghi nhận đăng nhập không thay đổi `updated_at` của người dùng.

> **Sau khi thêm/sửa người dùng:** tạo lại và kích hoạt config.

---

## Cấu Hình Thiết Bị Mạng (Hosts)

**Đường dẫn:** Sidebar → Hosts

![Hosts](../../img/hosts.png)

| Trường | Mô tả |
|--------|-------|
| `name` | Định danh thiết bị (ví dụ: `core-switch-01`) |
| `ipv4_address` | Địa chỉ IP thiết bị (dùng để khớp với TACACS request) |
| `ipv6_address` | Địa chỉ IPv6 tùy chọn |
| `secret_key` | Khóa bí mật dùng chung — phải khớp với cấu hình TACACS key trên thiết bị |
| `radius_secret_key` | Khóa bí mật RADIUS dùng chung (chỉ dùng khi RADIUS được bật). Host có thể có TACACS+ key, RADIUS secret hoặc cả hai |
| `parent` | Host cha tùy chọn để kế thừa cài đặt |
| `welcome_banner` | Thông báo gửi tới người dùng khi đăng nhập thành công |
| `reject_banner` | Thông báo gửi khi bị từ chối truy cập |
| `motd_banner` | Thông báo ngày (Message of the Day) hiển thị sau đăng nhập |
| `failed_authentication_banner` | Thông báo gửi khi xác thực thất bại |

> **Sau khi thêm/sửa host:** tạo lại và kích hoạt config.

### Cấu Hình Phía Thiết Bị

**Cisco IOS / IOS-XE:**
```bash
! 1. Bật AAA trước (phải đặt trước khối tacacs server)
aaa new-model

! 2. Định nghĩa TACACS+ server
tacacs server MY-TACACS
  address ipv4 <TACACS_SERVER_IP>
  key <secret_key>
  exit

! 3. Tạo nhóm server có tên (giúp dễ dàng thêm server dự phòng)
aaa group server tacacs+ TACACS-GROUP
  server name MY-TACACS
  exit

! 4. Xác thực, Phân quyền, Ghi nhật ký
aaa authentication login default group TACACS-GROUP local
aaa authorization exec default group TACACS-GROUP local
aaa accounting exec default start-stop group TACACS-GROUP
aaa accounting commands 15 default start-stop group TACACS-GROUP

! 5. Áp dụng cho VTY lines (SSH/Telnet) — bắt buộc, nếu không TACACS sẽ không được dùng
line vty 0 4
  login authentication default
  exit
```

**Juniper JunOS:**
```bash
# 1. Định nghĩa class người dùng cục bộ mà TACACS users sẽ được ánh xạ vào
set system login class tacacs-admin permissions all
set system login class tacacs-read permissions [ view view-configuration ]
set system login user user_demo uid 9999 class tacacs-admin

# 2. Cấu hình TACACS+ server (source-address = IP interface quản lý)
set system tacplus-server <TACACS_SERVER_IP> port 49 secret <secret_key>
set system tacplus-server <TACACS_SERVER_IP> source-address <DEVICE_MGMT_IP>

# 3. Thứ tự xác thực (TACACS trước, fallback về local password)
set system authentication-order tacplus
set system authentication-order password

# 4. Bật accounting
set system accounting events login
set system accounting events interactive-commands
set system accounting destination tacplus server <TACACS_SERVER_IP> secret <secret_key>
set system accounting destination tacplus server <TACACS_SERVER_IP> source-address <DEVICE_MGMT_IP>
```

**Arista EOS:**
```bash
# 1. Định nghĩa TACACS+ server (key 7 = mã hóa; key 0 = plaintext, tránh dùng trong production)
tacacs-server host <TACACS_SERVER_IP> key 7 <encrypted_secret_key>

# 2. Tạo nhóm server có tên
aaa group server tacacs+ TACACS-GROUP
   server <TACACS_SERVER_IP>
!

# 3. Xác thực, Phân quyền, Ghi nhật ký
aaa authentication login default group TACACS-GROUP local
aaa authorization exec default group TACACS-GROUP local
aaa authorization commands all default group TACACS-GROUP local
aaa accounting exec default start-stop group TACACS-GROUP

# 4. Nguồn traffic TACACS từ interface quản lý
ip tacacs source-interface Management0
```

---

## Kiểm Soát Truy Cập: Profiles & Rulesets

### Profiles

**Đường dẫn:** Sidebar → Profiles

![Profiles](../../img/profiles.png)

Profiles định nghĩa **phản hồi authorization** gửi lại cho thiết bị khi truy cập được cấp phép.

| Trường | Mô tả |
|--------|-------|
| `name` | Định danh profile |
| `action` | `permit` hoặc `deny` |
| `description` | Mô tả tùy chọn |

#### Profile Scripts

Thêm các cặp thuộc tính-giá trị trả về cho thiết bị trong phản hồi authorization.

**Đường dẫn:** Profiles → chọn profile → Profile Scripts

| Trường | Mô tả |
|--------|-------|
| `condition` | Biểu thức điều kiện tùy chọn (ví dụ: `$user == "admin"`) |
| `key` | Tên thuộc tính (ví dụ: `priv-lvl`, `service`) |
| `value` | Giá trị thuộc tính (ví dụ: `15`, `exec`) |
| `action` | `set`, `add`, hoặc `optional` |

**Ví dụ — Cấp quyền đầy đủ cho admin:**
```
key: service     value: exec
key: priv-lvl    value: 15
```

**Ví dụ — Quyền chỉ đọc:**
```
key: service     value: exec
key: priv-lvl    value: 1
```

### Rulesets

**Đường dẫn:** Sidebar → Rulesets

![Rulesets](../../img/rulesets.png)

Rulesets định nghĩa **người dùng nào được profile nào** dựa trên điều kiện.

| Trường | Mô tả |
|--------|-------|
| `name` | Định danh ruleset |
| `enabled` | `yes` hoặc `no` — bật/tắt mà không cần xóa |
| `action` | Hành động mặc định nếu không có script nào khớp: `permit` hoặc `deny` |
| `description` | Mô tả tùy chọn |

#### Ruleset Scripts

Thêm quy tắc có điều kiện trong ruleset.

**Biến điều kiện thường dùng:**
- `$user` — Tên người dùng TACACS
- `$group` — Nhóm của người dùng
- `$nas` — Địa chỉ IP của thiết bị mạng (NAS)
- `$service` — Dịch vụ yêu cầu (ví dụ: `shell`, `exec`)
- `$protocol` — Giao thức (ví dụ: `telnet`, `ssh`)

**Ví dụ logic ruleset:**
```
condition: $group == "network-admins"   action: permit   key: priv-lvl   value: 15
condition: $group == "read-only"        action: permit   key: priv-lvl   value: 1
default action: deny
```

#### Thứ tự là quan trọng: khối khớp đầu tiên được áp dụng

tac_plus-ng kiểm tra các khối script của một profile hoặc ruleset từ trên xuống
dưới và dừng ở `permit` hoặc `deny` đầu tiên gặp được. Các rule trong khối
`ruleset { }` cũng được thử theo cách đó. Vì vậy, một khối điều kiện rộng đặt
phía trên sẽ che mất khối hẹp hơn bên dưới:

```
if (service==shell)     { set priv-lvl=1  ; permit }   # khớp với mọi phiên shell trước
if (device==CORE-SW-01) { set priv-lvl=15 ; permit }   # không bao giờ được xét tới
```

Hãy đặt các khối cụ thể lên trước và khối bao quát (catch-all) ở cuối.

- Mục **Script Structure** của profile hoặc ruleset liệt kê các khối theo đúng
  thứ tự mà trình tạo config ghi ra, đánh số `#1`, `#2`, … Dùng nút **↑ / ↓**
  trên mỗi khối để di chuyển.
- Danh sách **Rulesets** hiển thị theo thứ tự rule. Nút ↑ / ↓ chỉ hiện khi không
  có bộ lọc tìm kiếm.
- Khối hoặc ruleset mới được thêm vào cuối. Sửa một khối (giá trị, script set,
  mô tả) không bao giờ làm thay đổi vị trí của nó.
- `elif` hoặc `else` nối tiếp `if` ngay phía trên nó. Thao tác di chuyển làm cho
  chúng mất `if` đó sẽ bị từ chối.
- Khối không có **Script Set** nào vẫn được ghi ra, ví dụ
  `if (device==LAB-SW) { deny }`.

Bước `check` chỉ kiểm tra cú pháp, không phát hiện được khối đặt sai vị trí. Hãy
xem **Preview** trước khi kích hoạt.

Qua API, mỗi script và ruleset có trường `position` (bắt đầu từ 0). Truyền giá
trị này khi tạo để chèn vào vị trí đó (bỏ trống để thêm vào cuối), hoặc gọi
`POST /api/v1/profilescripts/{id}/move`, `/rulesetscripts/{id}/move` hay
`/rulesets/{id}/move` với `{"position": n}`. Các phần tử cùng cấp được đánh số
lại trong cùng một transaction.

> **Sau khi thêm/sửa profiles hoặc rulesets:** tạo lại và kích hoạt config.

---

## Cài Đặt Server

**Đường dẫn:** Sidebar → TACACS-NG Settings

![TACACS-NG Settings](../../img/tacacs-ng-settings.png)

| Trường | Mô tả |
|--------|-------|
| `ipv4_enabled` | Bật listener IPv4 |
| `ipv4_address` | Địa chỉ bind (dùng `0.0.0.0` để lắng nghe trên tất cả interface) |
| `ipv4_port` | Cổng TACACS+ (mặc định: `49`) |
| `ipv6_enabled` | Bật listener IPv6 |
| `instances_min` / `instances_max` | Số tiến trình server tối thiểu/tối đa |
| `background` | Chạy server ở nền (`yes`/`no`) |
| `*_logfile_destination` | Chỉ đọc. Lấy từ biến môi trường `TACACS_LOG_DIRECTORY`: `{TACACS_LOG_DIRECTORY}/%Y/%m/<type>-%Y-%m-%d.log`, cũng là nơi thống kê, cảnh báo, SIEM và trang TACACS Logs đọc |
| `login_backend` | Backend xác thực đăng nhập (`local`, `mavis`) |
| `pap_backend` | Backend cho PAP auth |

> **Sau khi thay đổi cài đặt server:** tạo lại và kích hoạt config.

---

## Tạo và Kích Hoạt File Config

**Đường dẫn:** Sidebar → TACACS Configs

> ### ⚠️ BẮT BUỘC SAU MỖI THAY ĐỔI
>
> Các thay đổi đối với users, groups, hosts, profiles, rulesets, MAVIS, hoặc cài đặt server sẽ **không có hiệu lực** trên TACACS+ server cho đến khi bạn tạo lại và kích hoạt config.

### Quy trình: Generate → Preview → Activate

**Bước 1 — Generate Config**: Nhấn **Generate Config** để tạo config `tac_plus-ng` đầy đủ từ tất cả cài đặt hiện tại. Hộp thoại sẽ hỏi tên file và mô tả; mặc định điền sẵn theo thời gian hiện tại.

**Bước 2 — Preview Config**: Nhấn **Preview Config** để xem trước nội dung config mà không lưu lại. Hữu ích để kiểm tra thay đổi trước khi xác nhận.

**Bước 3 — Activate**: Trong bảng danh sách config, mở menu Actions của snapshot cần dùng và chọn **Activate**. Hàng đang active được tô nền xanh với badge **Active**.

**Nút Active Config**: Nhấn để xem file config đang chạy với syntax highlighting.

![TACACS Config](../../img/tacacs_config.png)

Sau khi kích hoạt, daemon `tac_plus-ng` nhận cấu hình mới. Trong triển khai Docker, file config được ghi vào volume `/app/tacacs_config/` dùng chung với container TACACS+ server.

---

## Tổng Quan Dashboard

**Đường dẫn:** Sidebar → Dashboard

Dashboard tổng hợp môi trường TACACS+ thành bốn dải. "Hôm nay" là ngày theo múi giờ của log (**TACACS NG Settings → Timezone**), không phải múi giờ của trình duyệt. Đồng hồ cạnh nút làm mới cho biết lần lấy dữ liệu gần nhất; nút làm mới tải lại mọi khung.

**KPI hôm nay**: Bốn thẻ lấy từ file log hiện tại: **Auth Success** (đăng nhập thành công), **Auth Failed** (đăng nhập thất bại), **Unique Source IPs** (số địa chỉ client khác nhau), **Unique NAS IPs** (số thiết bị mạng khác nhau).

**Today's AAA Breakdown** và **TACACS+ Inventory**: Khung thứ nhất chia sự kiện hôm nay theo loại, cập nhật mỗi phút: Authentication (Success/Failed), Authorization (Permit/Deny), Accounting (Start/Stop); liên kết của nó mở trang TACACS Logs. Khung thứ hai hiển thị số Hosts, TACACS Users, TACACS Groups, Profiles, Rulesets hiện tại; mỗi ô mở trang tương ứng, liên kết ở tiêu đề mở TACACS Configs.

**AAA Trends & Top Contributors**: Biểu đồ xu hướng 6 series (auth success/fail, authz permit/deny, acct start/stop) và bốn danh sách Top 5: **Users — Success**, **Source IPs**, **NAS IPs**, **Users — Failed**. Bộ lọc: **7 Ngày Qua** / **30 Ngày Qua** / **Khoảng Thời Gian** (nhập ngày tùy chỉnh), mặc định 7 Ngày Qua. Dữ liệu lấy từ thống kê trong database, được thu thập mỗi `stats_interval_minutes` và một lần mỗi đêm cho ngày hôm trước. Người dùng khớp với danh sách loại trừ thống kê không được tính; ghi chú cạnh tiêu đề trang liệt kê các mẫu.

**Last TACACS Logs** và **Recent User Activity**: Bảng thứ nhất liệt kê 20 sự kiện log TACACS+ mới nhất trong 7 ngày qua; bảng thứ hai liệt kê 10 bản ghi audit log gần nhất. **View all** mở trang TACACS Logs hoặc Audit Logs.

---

## Xem Sự Kiện Log TACACS

**Đường dẫn:** Sidebar → TACACS Logs → tab Events

Duyệt và tìm kiếm các sự kiện TACACS+ được phân tích từ file log thô.

| Bộ lọc | Tùy chọn |
|--------|----------|
| Ngày | Chọn ngày cụ thể (mặc định: hôm nay) |
| Loại | All / Authentication / Authorization / Accounting |
| Kết quả | All / Success / Failed / Permit / Deny / Start / Stop |
| Tên người dùng | Tìm kiếm văn bản tự do |

Kết quả phân trang. Mỗi sự kiện hiển thị: Thời gian, Loại (badge màu), Kết quả (badge màu), Tên người dùng, NAS IP, Thông điệp.

---

## Tích Hợp SIEM

tacacs-ng-ui có thể chuyển tiếp **bản ghi thống kê AAA** và **mục nhật ký audit** đến SIEM bên ngoài, qua HTTP webhook (định dạng Splunk HEC) và/hoặc syslog.

### Dữ liệu được chuyển tiếp

**Bản ghi thống kê TACACS+** (`SIEM_FORWARD_TACACS_EVENTS=true`). Mỗi lần chạy thống kê đọc file log của ngày và gửi **một bản ghi cho mỗi tổ hợp người dùng, thiết bị, IP nguồn và kết quả** trong ngày đó, ví dụ "alice, 10.0.0.1, từ 192.0.2.7, failed". Bản ghi không có số lần và không có thời điểm của từng sự kiện.

- Chạy mỗi `STATS_INTERVAL_MINUTES` (mặc định 30) cho hôm nay, và một lần mỗi đêm cho hôm qua. Mỗi lần chạy gửi lại toàn bộ bản ghi của ngày, nên phía nhận sẽ thấy cùng bản ghi nhiều lần; hãy khử trùng lặp theo các trường của bản ghi nếu cần đếm.
- Chỉ node **primary** chạy thống kê, nên chỉ primary chuyển tiếp.
- Đây **không phải nhật ký audit theo từng sự kiện**: không có thời điểm sự kiện, profile, service hay lệnh accounting. Để có điều đó, xem [Chuyển tiếp từng sự kiện từ mọi node](#chuyển-tiếp-từng-sự-kiện-từ-mọi-node-remote-syslog-destination).

**Mục nhật ký audit** (tạo / sửa / xoá / kích hoạt trên giao diện) được gửi đến webhook ngay khi xảy ra, miễn là `SIEM_WEBHOOK_URL` được đặt, với `sourcetype` là `tacacs-ng-ui:audit`.

### Cấu hình trong `.env`

```bash
# Chuyển tiếp bản ghi thống kê TACACS+
SIEM_FORWARD_TACACS_EVENTS=true

# HTTP Webhook (định dạng Splunk HEC)
SIEM_WEBHOOK_URL=https://splunk.example.com:8088/services/collector/event
SIEM_WEBHOOK_TOKEN=your-hec-token

# Syslog (UDP hoặc TCP)
SIEM_SYSLOG_HOST=syslog.example.com
SIEM_SYSLOG_PORT=514
SIEM_SYSLOG_PROTOCOL=udp   # hoặc tcp
```

Khởi động lại backend sau khi thay đổi các biến này.

### Chuyển tiếp từng sự kiện từ mọi node (Remote Syslog Destination)

Để có nhật ký audit đầy đủ, hãy để tac_plus-ng **tự gửi từng sự kiện**. Mỗi sự kiện access, authentication, authorization và accounting được gửi ngay qua UDP syslog, từ **mọi node**, kể cả lệnh accounting.

1. **TACACS NG Settings** → **Remote Syslog Destination**: địa chỉ IPv4, có thể kèm cổng, ví dụ `192.0.2.10:514`. Để trống để tắt.
2. **Generate** rồi **Activate** một cấu hình. Thiết lập này nằm trong cấu hình tac_plus-ng, nên được đồng bộ sang node standby như bình thường.

Cấu hình sinh ra thêm các dòng sau, bên cạnh các file log cục bộ (vẫn giữ nguyên), nên thống kê, cảnh báo và trang TACACS+ Logs vẫn hoạt động:

```
log remotelog { destination = 192.0.2.10:514 }
access log = remotelog
authentication log = remotelog
authorization log = remotelog
accounting log = remotelog
```

Thông điệp là BSD syslog (RFC 3164), mỗi sự kiện một thông điệp, các trường phân cách bằng `|`:

```
<70>Nov  7 14:00:04 primary tacplus[184]: AUTHC-FAIL|10.0.0.1|alice|tty0|192.0.2.7|shell login failed
<70>Nov  7 14:00:05 primary tacplus[184]: ACCT-START|10.0.0.1|alice|tty0|192.0.2.7|start|shell|show version <cr>
```

- **Hostname** là hostname của container backend, được `docker-compose.yml` đặt bằng `NODE_NAME` trong `.env`. Dùng `NODE_NAME` không có dấu cách, và tạo lại container backend sau khi đổi.
- **Timestamp** là giờ địa phương của node, **không kèm múi giờ**, theo đúng RFC 3164. Hãy cho phía nhận biết múi giờ đó. Trong Graylog, đặt **Time Zone** của input Syslog UDP bằng `TZ` của node (ví dụ `Asia/Ho_Chi_Minh`); nếu không, thời gian bị hiểu là UTC và lệch đúng bằng độ lệch múi giờ.
- **Giới hạn:** chỉ UDP, chỉ IPv4, một đích. tac_plus-ng không chấp nhận hostname ở đây. Cho phép UDP từ mọi node tới đích.

Cách này và việc chuyển tiếp bản ghi thống kê ở trên là độc lập; có thể dùng một hoặc cả hai.

### Định dạng syslog (bản ghi thống kê)

Thông điệp theo [RFC 5424](https://datatracker.ietf.org/doc/html/rfc5424), facility `user`, severity `info`:

```
<14>1 2026-11-07T06:46:25.100Z primary tacacs-ng - - - type=authentication ts=2026-10-25T17:00:00Z username=alice nas_ip=10.0.0.1 client_ip=192.0.2.7 result=failed
```

| Thành phần | Giá trị |
|---|---|
| Timestamp | Thời điểm gửi bản ghi (UTC) |
| Hostname | Tên node (`NODE_NAME`), để phía nhận phân biệt các node |
| App name | `tacacs-ng` |
| `type` | `authentication`, `authorization` hoặc `accounting` |
| `ts` | Đầu ngày mà bản ghi tổng hợp (nửa đêm giờ địa phương, quy về UTC) |
| `result` | `success` / `failed`, `permit` / `deny`, hoặc `start` / `stop` |

Qua **TCP**, mỗi thông điệp kết thúc bằng ký tự xuống dòng (RFC 6587, non-transparent framing), đúng với mặc định của các input syslog TCP. Qua **UDP**, mỗi thông điệp là một datagram. Nếu không kết nối được tới phía nhận, việc chuyển tiếp syslog tạm dừng 60 giây và lần chạy thống kê vẫn tiếp tục.

### Payload webhook (định dạng Splunk HEC)

```json
{
  "time": 1792947600,
  "event": {
    "type": "authentication",
    "username": "alice",
    "nas_ip": "10.0.0.1",
    "client_ip": "192.0.2.7",
    "result": "failed"
  },
  "sourcetype": "tacacs-ng:authentication"
}
```

`time` là đầu ngày mà bản ghi tổng hợp. Khi đặt `SIEM_WEBHOOK_TOKEN`, request có header `Authorization: Splunk <token>`.

### Nền tảng hỗ trợ

| Nền tảng | Cách nhận |
|----------|-----------|
| Splunk | Webhook HTTP Event Collector (HEC), hoặc input syslog |
| Graylog | Input **Syslog TCP** hoặc **Syslog UDP** với cấu hình mặc định. Không hỗ trợ GELF: payload webhook là Splunk HEC, không phải GELF. |
| Elastic / Logstash | Input syslog, hoặc input HTTP nhận được JSON ở trên |
| Bất kỳ syslog receiver nào | RFC 5424 qua UDP, hoặc TCP với framing xuống dòng |

---

## Giám Sát & Thống Kê

### Thống Kê AAA (Hôm nay)

**Đường dẫn:** Sidebar → AAA Statistics

![AAA Statistics](../../img/aaa-statistics.png)

Hiển thị tổng số ngày hôm nay:
- Số lần xác thực thành công/thất bại
- Số quyết định authorization cho phép/từ chối
- Sự kiện accounting start/stop
- Biểu đồ xu hướng 7 ngày

Trong triển khai multi-node HA, dropdown **Node** xuất hiện ở góc trên bên phải. Chọn node cụ thể để xem thống kê riêng của node đó, hoặc để **All Nodes** để xem tổng hợp.

### Thống Kê Theo Khoảng Thời Gian

**Đường dẫn:** Sidebar → AAA Range Stats — chọn khoảng thời gian tùy chỉnh. Trong triển khai multi-node, dropdown **Node** lọc biểu đồ theo từng node.

### So Sánh Node (Node Comparison)

**Đường dẫn:** Sidebar → Node Comparison

So sánh song song tất cả TACACS-NG node theo khoảng thời gian đã chọn. Mỗi node hiện dưới dạng card riêng:
- Tổng số xác thực thành công / thất bại
- Tổng số authorization cho phép / từ chối
- Tổng sự kiện accounting start / stop
- Biểu đồ xu hướng theo thời gian
- Top 3 người dùng theo thành công và thất bại

Bộ chọn khoảng thời gian ở trên áp dụng cho tất cả card đồng thời.

> **Yêu cầu cấu hình multi-node.** Trang này hiện "No node statistics found" trên triển khai single-node cho đến khi thống kê được thu thập. Gọi `POST /api/v1/aaa_statistics/run/` hoặc chờ cron job hàng đêm.

### Loại Trừ Tài Khoản Dịch Vụ Khỏi Thống Kê

**Đường dẫn:** Sidebar → AAA Statistics → **Manage** (chỉ superuser)

Tài khoản tự động hóa, ví dụ tài khoản thu thập inventory (`data_collector`) đăng nhập vào mọi thiết bị theo lịch, có thể sinh ra nhiều sự kiện AAA hơn hẳn những người thực sự vận hành mạng. Chúng chiếm hết "top users", làm phình tổng số và xu hướng, và khiến mọi thiết bị trông như đang bận. Để loại chúng ra, thêm vào danh sách tài khoản bị loại trừ khỏi thống kê.

- **Username or pattern**: một username chính xác, hoặc pattern có `*` làm ký tự đại diện (`svc_*`, `*_monitor`). So khớp không phân biệt hoa thường. Pattern chỉ gồm `*` sẽ bị từ chối.
- **Note**: tùy chọn, ví dụ lý do loại trừ.

Tài khoản bị loại trừ không được tính trong:

- trang AAA Statistics: Today, Historic Range và Node Comparison (bộ đếm, top users, biểu đồ theo IP và theo thiết bị, xu hướng);
- Dashboard: Today's Log Summary, Top 5 và xu hướng AAA;
- các endpoint thống kê theo dòng (`/authentication_statistics`, `/authorization_statistics`, `/accounting_statistics`).

Bộ lọc được áp dụng khi đọc thống kê, không phải khi thu thập log. Vì vậy thêm một tài khoản cũng loại nó khỏi các ngày trước đó, và xóa nó sẽ đưa lịch sử trở lại.

Khi có loại trừ, trang AAA Statistics hiện một thanh liệt kê chúng, và Dashboard hiện "N accounts excluded from statistics", để không ai đọc số đã lọc như tổng số. Tích **Include excluded** trên trang thống kê để xem số chưa lọc trong lúc cần. Client API truyền `include_excluded=true`; phản hồi đã lọc liệt kê các pattern đã áp dụng trong `excluded_users`.

> **Chỉ ảnh hưởng thống kê.** Loại trừ không bao giờ thay đổi hoạt động của tac_plus-ng hay những gì được ghi lại. Tài khoản vẫn xác thực và vẫn được phân quyền theo rule của nó. Mọi sự kiện vẫn được ghi vào file log thô và hiện trong **TACACS Log Events Viewer**. Nó vẫn được tính cho **alert rules** (tài khoản bị loại trừ vẫn có thể kích hoạt cảnh báo đăng nhập thất bại) và cho anomaly detection, và vẫn được chuyển tiếp tới SIEM.

Việc thêm và xóa loại trừ được ghi vào audit log (`StatsExcludedUser`). Quản lý qua `GET/POST /api/v1/stats_exclusions/` và `DELETE /api/v1/stats_exclusions/{id}`. Mọi người dùng đã đăng nhập đều xem được danh sách; thay đổi cần superuser trên node primary.

### Thống Kê Xác Thực / Authorization / Accounting

- **Authentication Statistics** — Phân tích theo người dùng, thiết bị (thành công/thất bại)
- **Authorization Statistics** — Phân tích quyết định cho phép/từ chối theo người dùng
- **Accounting Statistics** — Thống kê phiên làm việc theo người dùng
- **TACACS Statistics** — Thống kê hiệu suất toàn server

---

## Nhật Ký Kiểm Tra (Audit Logs)

**Đường dẫn:** Sidebar → Audit Logs

![Audit Logs](../../img/audit-logs.png)

Mọi thay đổi cấu hình qua UI đều được ghi lại:

| Trường | Mô tả |
|--------|-------|
| `action` | `create`, `update`, `delete` |
| `entity_type` | Đối tượng bị thay đổi (ví dụ: `TacacsUser`, `Host`) |
| `user_email` | Người dùng dashboard thực hiện thay đổi |
| `ip_address` | Địa chỉ IP của trình duyệt người dùng |
| `old_values` / `new_values` | Snapshot trước/sau thay đổi |
| `timestamp` | Thời điểm thay đổi |

---

## Quản Lý Người Dùng Ứng Dụng

Đây là người dùng đăng nhập vào **dashboard** (không phải người dùng TACACS thiết bị).

**Đường dẫn:** Sidebar → Admin → Users Management (chỉ superuser)

![Users Management](../../img/users-management.png)

| Trường | Mô tả |
|--------|-------|
| `email` | Email đăng nhập |
| `is_active` | Kích hoạt/vô hiệu hóa tài khoản |
| `is_superuser` | Cấp quyền quản trị đầy đủ |
| `password_login_disabled` | Bắt buộc dùng OAuth/Passkey/LDAP (vô hiệu hóa mật khẩu local) |

Cột **Last Login** hiển thị lần đăng nhập Web UI thành công gần nhất của mỗi người dùng (mật khẩu local, LDAP, Google, Keycloak, Microsoft hoặc passkey), hoặc **Never**. Đăng nhập trên node standby không được ghi nhận, vì database của nó là bản sao chỉ đọc.

### Auth Providers

**Đường dẫn:** Sidebar → Admin → Auth Providers

![Auth Providers](../../img/auth-providers.png)

| Provider | Cấu hình |
|----------|----------|
| `google` | Cần client ID và client secret (trên UI hoặc `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` trong `.env`). Redirect URI được điền sẵn từ URL của site |
| `keycloak` | Cần URL Keycloak server, client ID và client secret |
| `microsoft` | Cần tenant, application (client) ID và client secret. Xem [Cấu hình Microsoft Entra ID](#cấu-hình-microsoft-entra-id) |
| `ldap` | LDAP / LDAPS với FreeIPA, Active Directory hoặc OpenLDAP. Xem [Cấu hình LDAP / Active Directory](#cấu-hình-ldap--active-directory) |
| `passkeys` | WebAuthn — không cần cấu hình thêm; người dùng đăng ký từ trang Settings |

**Require admin approval for new users.** Google, Keycloak, Microsoft và LDAP đều có công tắc này (mặc định tắt). Khi bật, tài khoản được tạo ở lần đăng nhập đầu tiên qua provider đó sẽ ở trạng thái **Inactive**: người dùng thấy thông báo *Pending Administrator Approval* trên trang đăng nhập và không đăng nhập được cho đến khi một superuser bật `is_active` trong **Users Management**. Tài khoản đã có, kể cả tài khoản được liên kết theo email, không bị ảnh hưởng. Khi công tắc đang bật, mọi tài khoản inactive đăng nhập qua provider đó đều nhận cùng thông báo, kể cả tài khoản bị admin vô hiệu hóa.

#### Cấu hình Microsoft Entra ID

Một provider dùng cho cả tài khoản Microsoft cá nhân và tài khoản Entra ID (cơ quan/trường học).

1. Trong **Entra admin center → App registrations → New registration**, chọn loại tài khoản được hỗ trợ phù hợp và thêm redirect URI loại **Web**, đúng giá trị đã điền sẵn trong form: `https://<domain-của-bạn>/api/v1/oauth/microsoft/callback`.
2. Ở **Certificates & secrets**, tạo client secret và sao chép **Value** (không phải Secret ID — chỉ hiển thị một lần).
3. Trong **Admin → Auth Providers → Microsoft Entra ID**, nhập **Tenant**, **Application (client) ID**, **Client Secret**, bấm **Save** rồi **Enable**.

| Tenant | Ai đăng nhập được |
|--------|-------------------|
| `common` (mặc định) | Tài khoản cơ quan, trường học và cá nhân |
| `organizations` | Tài khoản cơ quan/trường học của mọi tenant Entra |
| `consumers` | Chỉ tài khoản Microsoft cá nhân |
| tenant ID hoặc domain | Chỉ một tổ chức |

> **Tài khoản đã có.** Người dùng có email trùng tài khoản local chỉ được tự liên kết ở lần đăng nhập Microsoft đầu tiên khi dùng **single tenant** hoặc tài khoản cá nhân. Với `common` hoặc `organizations`, đăng nhập bị từ chối (HTTP 403), vì claim email của Entra không được xác minh — liên kết theo email sẽ cho phép tenant khác chiếm tài khoản. Người dùng mới vẫn được tạo bình thường. Để người dùng hiện có đăng nhập bằng Microsoft, hãy giới hạn tenant về tổ chức của bạn.

Người dùng mới được tạo không có quyền admin.

#### Cấu hình LDAP / Active Directory

Cho phép đăng nhập dashboard bằng tài khoản thư mục (directory) — không cần identity provider hay kết nối Internet. Chỉ dành cho **Web UI**; đăng nhập thiết bị qua TACACS+ vẫn đi qua MAVIS, và hai phần này được cấu hình riêng (**Prefill from MAVIS** sao chép các thiết lập kết nối không bí mật làm điểm khởi đầu).

1. Trong **Admin → Auth Providers → LDAP / AD**, chọn **provider type**. Các thuộc tính và bộ lọc bên dưới được điền sẵn; mọi trường đều sửa được.
2. Thêm các **server** theo thứ tự ưu tiên. Tất cả phải là bản sao (replica) của cùng một thư mục.
3. Nhập **Base DN**, cùng **Bind DN** / **Bind Password** của một service account chỉ đọc (để trống cả hai nếu dùng tìm kiếm ẩn danh).
4. Bấm **Test Connection**, rồi **Test User Login** với một tài khoản thật, sau đó **Save** và **Enable**.

Trang đăng nhập khi đó có hai tab: **LDAP** (username và mật khẩu thư mục) và **Local Account** (email và mật khẩu, như cũ). Tab LDAP được chọn trước, và trình duyệt nhớ tab dùng lần cuối. Hai tab hoàn toàn tách biệt: tab Local Account không bao giờ liên hệ thư mục (mật khẩu local không bao giờ bị gửi tới đó), và tab LDAP không bao giờ kiểm tra mật khẩu local. Vì vậy admin local luôn đăng nhập được ở tab Local Account, kể cả khi mọi server LDAP đều ngừng hoạt động.

Khi đăng nhập LDAP, hệ thống tìm người dùng bằng service account, kiểm tra mật khẩu bằng cách bind với chính người dùng đó, rồi kiểm tra **Required LDAP Group** nếu có đặt.

Khi tắt **Allow password login** trong **Passkeys**, tab Local Account biến mất và chỉ còn tab LDAP. Công tắc đó, cùng cờ *vô hiệu hóa đăng nhập mật khẩu* của từng tài khoản trong **Users Management**, chỉ áp dụng cho mật khẩu local; đăng nhập LDAP do công tắc **Enable** riêng của provider LDAP quyết định. Khi cả mật khẩu local và LDAP đều tắt, trang chỉ còn nút passkey và đăng nhập một lần (SSO).

API client dùng `POST /api/v1/login/access-token` cho tài khoản local và `POST /api/v1/login/ldap/access-token` cho LDAP; cả hai nhận cùng form `username` / `password`.

| Provider | Ví dụ Base DN | Bộ lọc user mặc định | Unique ID |
|----------|---------------|----------------------|-----------|
| FreeIPA | `cn=accounts,dc=example,dc=com` | `(&(objectClass=posixAccount)(\|(uid={username})(krbPrincipalName={username})))` | `ipaUniqueID` |
| Active Directory | `DC=example,DC=com` | `(&(objectClass=user)(\|(sAMAccountName={username})(userPrincipalName={username})))` | `objectGUID` |
| OpenLDAP | `ou=people,dc=example,dc=com` | `(&(objectClass=inetOrgPerson)(uid={username}))` | `entryUUID` |

**Failover.** Mỗi lần đăng nhập, các server được thử theo thứ tự ưu tiên. Chỉ chuyển sang server kế tiếp khi server hiện tại không kết nối được (bị từ chối kết nối, hết thời gian chờ, lỗi TLS) hoặc trả lời *busy* / *unavailable*. Mọi câu trả lời khác — kể cả service bind bị từ chối hay Bind DN sai cú pháp — kết thúc lần đăng nhập. Sai mật khẩu, không tìm thấy user, thiếu group hoặc sai Base DN cho cùng một kết quả trên mọi replica, nên lần đăng nhập kết thúc ngay. Failover được ghi vào audit log với action `LDAP_FAILOVER` một lần mỗi 15 phút cho cùng một nhóm server đang ngừng, không phải mỗi lần đăng nhập. Referral không bao giờ được theo, nên thông tin đăng nhập chỉ gửi tới các server đã cấu hình. Khi server chính đang ngừng, mỗi lần đăng nhập sẽ chờ server đó tối đa bằng **Connect Timeout** trước.

**Giới hạn theo group.** **Required LDAP Group** có thể là tên (`tacacs-ui-users`) hoặc DN đầy đủ. DN đầy đủ phải khớp chính xác; tên thì khớp mọi group có `cn` đó dưới **Group Base DN**. Thành viên được đọc trước từ `memberOf` của user, sau đó bằng cách tìm theo thuộc tính thành viên của group (`member`, `uniqueMember` với DN của user, `memberUid` với username), nên OpenLDAP không có overlay `memberOf` vẫn hoạt động. Group AD lồng nhau được khớp bằng `LDAP_MATCHING_RULE_IN_CHAIN`; `memberOf` của FreeIPA đã bao gồm các group gián tiếp.

**Phân quyền vẫn ở local.** LDAP quyết định *ai* được đăng nhập, không quyết định họ được làm gì. Lần đăng nhập LDAP đầu tiên tạo một tài khoản thường (không phải admin); nâng quyền trong **Users Management**. Không hỗ trợ ánh xạ group sang vai trò.

**Tài khoản được liên kết với unique ID của entry trong thư mục**, không phải username, nên username bị đổi tên hoặc tạo lại sẽ không bao giờ thừa hưởng tài khoản của người khác. Xóa trống **Unique ID Attribute** nếu muốn liên kết theo username.

**Đổi định danh.** Tài khoản được liên kết theo username vì entry khi đó không đọc được unique ID sẽ tự động được liên kết lại khi ID đọc được (cùng username, cùng email). Mọi thay đổi khác của **Unique ID Attribute** hoặc provider type cho mỗi người dùng một định danh mới, và tài khoản cũ trông như đã liên kết với entry khác nên bị từ chối đăng nhập. Trong **Users Management → Edit User**, bấm **Reset LDAP link** cho từng tài khoản bị ảnh hưởng: lần đăng nhập LDAP kế tiếp với email đó sẽ liên kết lại, kể cả khi tắt liên kết theo email. Trong thời gian chờ, tài khoản vẫn là tài khoản LDAP. Không reset được tài khoản superuser — hãy bỏ quyền superuser trước, để chủ tài khoản đăng nhập, rồi cấp lại.

**Tài khoản thư mục chỉ đăng nhập qua thư mục.** Tài khoản được LDAP tạo hoặc liên kết không dùng được mật khẩu cục bộ (tab Local Account, *Forgot password?* và đặt lại mật khẩu đều từ chối), passkey, API key, hay đăng nhập Google / Keycloak / Microsoft cùng email, nên khi xóa người dùng khỏi thư mục, hoặc khỏi Required LDAP Group, lần đăng nhập kế tiếp của họ sẽ bị chặn. Phiên đang mở vẫn giữ token tới khi hết hạn — mặc định 8 giờ với tài khoản thư mục (`LDAP_ACCESS_TOKEN_EXPIRE_MINUTES`) — vì token không được kiểm tra lại với thư mục.

> **Tài khoản local đã có.** Mặc định, người dùng thư mục có email trùng với một tài khoản local sẽ bị từ chối (HTTP 403) thay vì được liên kết: thuộc tính `mail` của LDAP thường do help desk hoặc người dùng tự sửa được, nên liên kết theo email sẽ cho phép ai đặt được `mail` đăng nhập vào tài khoản đó. Chỉ bật **Link existing local accounts by email** khi người dùng không thể tự đổi `mail` của mình. Tùy chọn này bị từ chối khi `USERS_OPEN_REGISTRATION` bật: bất kỳ ai cũng có thể đã đăng ký trước bằng email của đồng nghiệp, và phiên của họ sẽ còn hiệu lực sau khi liên kết. Tài khoản **superuser** không bao giờ được liên kết theo cách này, tài khoản đã liên kết với một entry thư mục khác cũng vậy.

Người dùng thư mục không có email hợp lệ sẽ bị từ chối, trừ khi đặt **Fallback Email Domain** (tài khoản khi đó nhận email `username@domain`).

Trên node standby, người đã từng đăng nhập có thể đăng nhập lại; lần đăng nhập đầu tiên phải thực hiện trên node primary.

Khi đổi server, Bind DN hoặc thiết lập TLS rồi bấm **Test** hoặc **Save Changes**, hệ thống yêu cầu nhập lại Bind Password, để mật khẩu đã lưu chỉ được gửi tới đúng các server mà nó được lưu cho.

**Test Connection** kiểm tra mọi server nhưng đánh giá kết quả đúng như khi đăng nhập: chỉ đạt khi server đầu tiên trả lời chấp nhận service bind. Server từ chối Bind DN hoặc mật khẩu làm bài test thất bại kể cả khi server sau chấp nhận, vì đăng nhập dừng ở đó. Đăng nhập thất bại do cấu hình (service bind, Base DN, bộ lọc tìm kiếm, tìm nhóm, thiếu Bind Password) trả về *LDAP sign-in is misconfigured* (HTTP 503) thay vì *Incorrect username or password*; chi tiết nằm trong audit log.

Trước khi lưu thiết lập LDAP nào, thẻ cấu hình hiển thị các giá trị `LDAP_*` từ `.env` (`LDAP_HOSTS`, `LDAP_BASE_DN`, `LDAP_BIND_DN`, `LDAP_REQUIRED_GROUP`, `LDAP_PROVIDER_TYPE`), nên bấm lưu vẫn giữ cấu hình qua env hoạt động. Không bắt buộc lưu Bind Password ở đó: khi không có, `LDAP_BIND_PASSWORD` vẫn được dùng. Sau khi lưu, trường để trống sẽ giữ trống — không còn lấy giá trị `LDAP_*` — nên có thể xóa Required Group hoặc Bind DN đặt trong `.env` ngay trên thẻ cấu hình. `ldap://` thuần không StartTLS gửi mật khẩu không mã hóa và bị từ chối khi lưu, khi Test và khi đăng nhập, trừ khi bật **Allow unencrypted connections** (hoặc `LDAP_ALLOW_INSECURE`); thẻ cấu hình cảnh báo khi server cần tùy chọn này. Bộ lọc tìm kiếm không có `{username}` (hoặc `%s`) bị từ chối, vì mọi lần đăng nhập sẽ thành thử mật khẩu một tài khoản. Nếu Bind Password đã lưu không giải mã được (`SECRET_KEY` đã đổi), thẻ hiển thị là chưa đặt và đăng nhập báo rõ; hãy nhập lại. Sau `LOGIN_THROTTLE_MAX_FAILURES_PER_USER` lần đăng nhập LDAP thất bại cho một username, hoặc `_PER_IP` từ một địa chỉ (cả hai form đăng nhập), các lần thử tiếp theo nhận HTTP 429 trong phần còn lại của khoảng thời gian, nên việc đoán mật khẩu không kích hoạt chính sách khóa của thư mục. Standby không ghi audit nên không throttle. Địa chỉ server có cổng sai hoặc scheme khác `ldap://` / `ldaps://`, và CA certificate không phải PEM hợp lệ, bị từ chối khi lưu. Mọi thay đổi auth provider đều được ghi audit log (secret chỉ ghi là *Secret changed*), mỗi lần **Test User Login** cũng vậy, kèm username và kết quả nhưng không bao giờ ghi mật khẩu.

---

## Nâng Cao: MAVIS Backend

**Đường dẫn:** Sidebar → Mavises

![Mavises](../../img/mavises.png)

MAVIS cho phép `tac_plus-ng` ủy quyền xác thực cho hệ thống bên ngoài (LDAP, Active Directory, v.v.).

Trường hợp sử dụng điển hình: xác thực người dùng TACACS với Active Directory qua module LDAP MAVIS thay vì mật khẩu cục bộ.

Dùng **Preview** để xem khối config MAVIS sẽ được tạo.

> **Sau khi thay đổi MAVIS:** tạo lại và kích hoạt config.

---

## Nâng Cao: Tùy Chọn Cấu Hình Tùy Chỉnh

**Đường dẫn:** Sidebar → Configuration Options

![Configuration Options](../../img/configuration-options.png)

Chèn các khối cấu hình `tac_plus-ng` thô không được UI hỗ trợ.

| Trường | Mô tả |
|--------|-------|
| `name` | Nhãn cho khối config này |
| `config_option` | Văn bản cấu hình thô (được nối vào cuối config được tạo) |
| `description` | Mô tả tùy chọn |

> **Sau khi thêm tùy chọn tùy chỉnh:** tạo lại và kích hoạt config.

---

## Xử Lý Sự Cố

| Triệu chứng | Kiểm tra |
|-------------|----------|
| Thiết bị không xác thực được | Kiểm tra `secret_key` khớp trên cả Host lẫn cấu hình thiết bị; xác nhận đã tạo lại và kích hoạt config |
| Thay đổi không có hiệu lực | **Tạo lại và kích hoạt config** — đây là nguyên nhân phổ biến nhất |
| Xác thực thành công nhưng không vào được shell | Đảm bảo profile trả về `service=exec` và thuộc tính `priv-lvl` |
| Người dùng không áp dụng được chính sách nhóm | Kiểm tra trường `member` của người dùng khớp chính xác tên nhóm |
| Không có log | Kiểm tra `TACACS_LOG_DIRECTORY`, volume log có được mount tại đó không, và quyền thư mục |
| `user_admin` hoặc user TACACS+ khác không đăng nhập được dashboard | Đúng thiết kế: user TACACS+ chỉ đăng nhập vào thiết bị mạng. Hãy dùng tài khoản web UI — xem [Hai loại tài khoản](#hai-loại-tài-khoản) |
| Lỗi 401/403 trên dashboard | Token hết hạn — đăng xuất và đăng nhập lại |
| Lỗi cú pháp config | Xem TACACS Logs để biết thông báo lỗi từ `tac_plus-ng` |

---

## Quy Trình Nhanh

```
1. Server Settings        → đặt IP, cổng, đường dẫn log
2. TACACS Groups          → tạo nhóm (ví dụ: admins, read-only)
3. TACACS Users           → tạo người dùng, gán vào nhóm
4. Profiles               → định nghĩa phản hồi auth (priv-lvl, service)
5. Profile Scripts        → thêm cặp key-value vào profile
6. Rulesets               → ánh xạ user/group tới profile theo điều kiện
7. Hosts                  → thêm thiết bị với IP và secret key
8. ⚠️  TACACS Configs     → TẠO CONFIG → đánh dấu ACTIVE  ← BẮT BUỘC SAU MỖI THAY ĐỔI
9. Cấu hình thiết bị      → trỏ thiết bị tới TACACS+ server
10. Giám sát              → dùng Statistics và Logs để kiểm tra hoạt động
```

---

## Liên Kết Hữu Ích

- TACACS+ Server: [tac_plus-ng](https://github.com/MarcJHuber/event-driven-servers)
- Tài liệu API: `http://<your-host>:8000/docs`
- Hướng dẫn triển khai: [deployment.md](./deployment.md)
- Cộng đồng: [Telegram](https://t.me/+v1eAXg-BhotlODY1) | [Reddit](https://www.reddit.com/r/tacacs_ng_ui/)
