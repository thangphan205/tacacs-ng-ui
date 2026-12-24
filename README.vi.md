# TACACS-NG-UI

<div align="center">

🌐 **Language / Ngôn ngữ:** [🇬🇧 English](./README.md) | [🇻🇳 Tiếng Việt](./README.vi.md)

</div>

---

> [!IMPORTANT]
> ### ⚠️ Nâng cấp lên 0.6.0 — toàn bộ URL thay đổi
>
> Dashboard, API, Swagger và MCP endpoint giờ dùng chung **một URL**.
> `dashboard.<domain>` và `api.<domain>` không còn route nữa.
>
> - `VITE_API_URL` phải **để trống**, và image frontend **bắt buộc phải build lại** — biến này được biên dịch vào bundle lúc build.
> - `FRONTEND_HOST` phải là URL duy nhất đó; nó quyết định CORS, passkey, OAuth và link trong email.
> - **Passkey đã đăng ký sẽ hỏng nếu bạn đổi host.** Giữ nguyên bằng cách đặt `DOMAIN` là host dashboard hiện tại.
> - Redirect URI của OAuth phải đăng ký lại với Google / Keycloak.
> - Các MCP client phải trỏ lại về `https://<domain>/mcp/`; API key hiện có vẫn dùng được.
>
> Checklist đầy đủ: [Nâng cấp lên 0.6.0](docs/vi/deployment.md#nâng-cấp-lên-060).

---

**tacacs-ng-ui** là ứng dụng web full-stack hiện đại, cung cấp giao diện đồ họa thân thiện để quản lý cấu hình TACACS+ server. Ứng dụng giúp đơn giản hóa việc quản trị xác thực, phân quyền và kế toán (AAA) cho thiết bị mạng thông qua dashboard web trực quan.

Được xây dựng trên nền tảng công nghệ hiện đại với backend FastAPI và frontend React, đảm bảo hiệu suất cao, khả năng mở rộng và dễ bảo trì cho quản trị viên mạng.

## Cấu hình bằng trợ lý AI (khuyến nghị)

Cách nhanh nhất để thiết lập hoặc thay đổi cấu hình TACACS+ là "nói chuyện" với hệ thống. tacacs-ng-ui tích hợp sẵn một máy chủ [Model Context Protocol](https://modelcontextprotocol.io) (MCP), nên các trợ lý như **Claude Code, Claude Desktop, Gemini, Cursor, Windsurf hay Antigravity** có thể đọc host, user, group, profile và ruleset của bạn, soạn thực thể mới, và kiểm tra cú pháp bằng chính bộ phân tích `tac_plus-ng -P` mà daemon sử dụng — tất cả ngay trong khung chat.

Tính năng này **bật mặc định**, không cần thêm container hay cổng: MCP dùng chung URL với giao diện, tại `https://<tên-miền-của-bạn>/mcp/`.

> [!IMPORTANT]
> **Trợ lý AI không bao giờ tự triển khai được.** Không có tool MCP nào lưu file cấu hình, kích hoạt cấu hình hay reload daemon. Mọi thứ trợ lý tạo ra nằm trong database cho đến khi *bạn* mở **TACACS Configs**, xem diff, rồi bấm **Generate** và **Activate**. Trang này báo các thay đổi đang chờ, nên không có gì có hiệu lực một cách âm thầm.

### Bắt đầu nhanh

1. **Tạo API key.** Đăng nhập bằng superuser, vào **User Settings → API Keys → Create API Key** và chọn mức truy cập:
   - **Read-only** — trợ lý chỉ xem và kiểm tra, không thay đổi gì. Nên bắt đầu từ đây.
   - **Read-write** — trợ lý còn có thể tạo, sửa, xóa thực thể. Dùng khi muốn nó nhập liệu thay bạn.

   Sao chép key (chỉ hiển thị **một lần**). Hộp thoại cũng cung cấp sẵn một lệnh để dán.
2. **Kết nối trợ lý.** Với Claude Code:

   ```bash
   claude mcp add --transport http tacacs-ng https://<tên-miền-của-bạn>/mcp/ \
     --header "Authorization: Bearer tngk_..."
   ```

   Các client khác (Claude Desktop, Gemini, Cursor, Windsurf, Antigravity) có trong [hướng dẫn MCP](docs/en/mcp-server.md#connecting-a-client) (tiếng Anh).
3. **Nói điều bạn muốn.** Ví dụ:
   - *"Liệt kê các host và group hiện có, và cho biết một router Juniper mới cần những gì."*
   - *"Tạo host mẫu `branch-template` kèm key, rồi thêm `branch-01` … `branch-20` kế thừa từ host đó."*
   - *"Thêm user `alice` vào `tacacs_read_only`, hết hạn ngày 2026-12-31."*
   - *"Thành viên nhóm `admins` có priv-lvl 15 chỉ trên các switch lõi; từ chối tất cả còn lại. Hãy kiểm tra cú pháp."*
   - *"Nếu generate cấu hình ngay bây giờ thì có gì thay đổi?"*
4. **Xem lại và triển khai trong giao diện.** Mở **TACACS Configs**, kiểm tra diff so với cấu hình đang chạy, rồi **Generate** và **Activate**.

Trong Claude Code, prompt `author_tacacs_config` dẫn trợ lý đi theo trình tự an toàn — đọc tài liệu cú pháp, khảo sát thực thể hiện có, soạn thảo, kiểm tra, lặp lại.

### Khi nào dùng giao diện web, khi nào dùng MCP

| Tình huống | Nên dùng |
|---|---|
| Quản lý hằng ngày — thêm host, user, group, chỉnh profile hoặc ruleset đơn giản, xem log và thống kê | **Giao diện web** |
| Tạo nhiều thực thể giống nhau, thay đổi hàng loạt, hoặc câu hỏi "thay đổi này ảnh hưởng gì?" | **MCP** |
| Mọi thứ vượt quá biểu mẫu cơ bản của giao diện — `if` lồng nhau, `&&` / `\|\|`, regex, bộ lọc user/thiết bị phức tạp | **Configuration Options** (văn bản `tac_plus-ng` thô); trợ lý có thể soạn và kiểm tra cú pháp giúp bạn |

Giao diện web chủ ý chỉ phục vụ trường hợp cơ bản; các trường hợp nâng cao được viết bằng văn bản `tac_plus-ng` thô trong một [Configuration Option](docs/en/user-guide.md#complex-rules) (tiếng Anh) và được kiểm tra trước khi bạn kích hoạt.

### An toàn khi dùng thử

- **Key có phạm vi, thu hồi được.** Mặc định chỉ đọc, có thể đặt thời hạn và danh sách IP nguồn được phép, thu hồi mềm; mọi lần dùng đều ghi vào audit log (thay đổi qua MCP được gắn nhãn `mcp/api-key:<tên key>`).
- **Bí mật được che** trong mọi dữ liệu trợ lý nhìn thấy (`key = "***REDACTED***"`); xuất bí mật không che là một tùy chọn riêng, chỉ dành cho key của superuser và được ghi audit.
- **Đừng đưa shared secret thật vào prompt.** Những gì bạn gõ được gửi tới nhà cung cấp LLM, nên hãy để trợ lý tạo host không có key và đặt key trong giao diện.

**Hướng dẫn đầy đủ:** [docs/en/mcp-server.md](docs/en/mcp-server.md)

## Mục Lục

- [Cấu hình bằng trợ lý AI (MCP)](#cấu-hình-bằng-trợ-lý-ai-khuyến-nghị)
- [Tính Năng Nổi Bật](#tính-năng-nổi-bật)
- [Demo Trực Tuyến](#demo-trực-tuyến)
- [Thiết Bị Được Hỗ Trợ](#thiết-bị-được-hỗ-trợ)
- [Cấu Hình Thiết Bị](#cấu-hình-thiết-bị)
  - [Thiết bị đã kiểm thử (GitHub Discussions)](https://github.com/thangphan205/tacacs-ng-ui/discussions/185)
  - [Cấu hình Juniper (Junos)](docs/vi/config-examples/juniper.md)
  - [Cấu hình Cisco (IOS/XE)](docs/vi/config-examples/cisco.md)
  - [Cấu hình Arista (EOS)](docs/vi/config-examples/arista.md)
  - [Cấu hình Huawei - Switch Ảo CE12800 (VRP)](docs/vi/config-examples/huawei.md)
  - [Cấu hình Huawei - Switch Vật Lý Campus S-Series (VRP)](docs/vi/config-examples/huawei-physical.md)
- [Công Nghệ Sử Dụng](#công-nghệ-sử-dụng)
- [Hướng Dẫn Sử Dụng](#hướng-dẫn-sử-dụng)
- [Triển Khai](#triển-khai-trên-localhost)
  - [Localhost](#triển-khai-trên-localhost)
  - [Remote server](#triển-khai-trên-remote-server)
  - [Tên miền](#triển-khai-với-tên-miền)
  - [High Availability (HA)](#triển-khai-high-availability-ha)
- [MCP Server](#mcp-server)
- [Tài Liệu Phát Triển](#phát-triển-backend)
- [Ảnh Chụp Màn Hình](#dashboard-1)
- [Lộ Trình Phát Triển](#lộ-trình-phát-triển)
- [Release Notes](#release-notes)
- [Giấy Phép](#giấy-phép)

---

## Tính Năng Nổi Bật

- **Giao Diện Web Trực Quan**: Quản lý người dùng, nhóm và chính sách TACACS+ qua giao diện responsive được xây dựng bằng React và Chakra UI.
- **TACACS+ Server**: Sử dụng [tac_plus-ng](https://github.com/MarcJHuber/event-driven-servers) làm TACACS+ server — bản triển khai hiện đại, được duy trì tích cực.
- **Quản Lý Cấu Hình Có Phiên Bản**: Tạo, xem trước và kích hoạt các snapshot cấu hình TACACS+ — mỗi phiên bản được lưu trữ, có thể khôi phục và so sánh với trình xem diff tích hợp.
- **Dashboard Quan Sát**: Tóm tắt log hôm nay (số lượng auth/authz/acct), thẻ tổng quan thực thể, hoạt động người dùng gần đây và biểu đồ Top 5 & xu hướng với bộ lọc 7 ngày / 30 ngày / khoảng thời gian tùy chọn.
- **Trình Xem Sự Kiện Log**: Duyệt sự kiện log TACACS+ với bộ chọn ngày, bộ lọc loại/kết quả/tên người dùng, drill-down theo tên người dùng, cột lệnh, cột port/TTY và ngăn kéo chi tiết với timeline phiên để kiểm tra chuỗi lệnh.
- **Tích Hợp SIEM**: Chuyển tiếp sự kiện log TACACS+ theo thời gian thực qua HTTP webhook (định dạng Splunk HEC) và/hoặc syslog (UDP/TCP).
- **Tìm Kiếm Toàn Cục**: Mọi bảng quản lý (Hosts, Users, Groups, Profiles, Rulesets,...) đều có ô tìm kiếm trực tiếp với lọc phía server, không phân biệt hoa thường, có debounce.
- **Audit Logging Toàn Diện**: Mọi hành động trên UI được ghi lại với thông tin actor, IP, snapshot thực thể (trước/sau) và timestamp. Bảng chỉ dành cho superuser với tìm kiếm, bộ lọc ngày và xuất CSV.
- **Alert Rules Thời Gian Thực**: Định nghĩa quy tắc (đột biến lỗi xác thực, tên người dùng/IP mới, nhiều lần từ chối từ cùng một source IP, thay đổi cấu hình, kích hoạt) với cửa sổ thời gian, ngưỡng, cooldown và mức độ nghiêm trọng có thể cấu hình. Thông báo qua Telegram, Slack, Discord, Teams hoặc webhook — đánh giá mỗi 5 phút từ file log trực tiếp. Kênh webhook còn nhận cảnh báo dưới dạng JSON có cấu trúc (`data.ip`, `data.fail_count`, `data.triggered_ips`) để hệ thống tự động hóa xử lý mà không cần phân tích văn bản.
- **Phát Hiện Bất Thường ML**: Mô hình IsolationForest chấm điểm mỗi người dùng hàng ngày theo 4 đặc trưng hành vi (trung bình/độ lệch chuẩn lỗi xác thực, số IP duy nhất, tỷ lệ từ chối). Kết quả phân loại normal/low/medium/high/critical và hiển thị trên trang UI riêng.
- **High Availability**: Chạy một node primary cùng N node standby. Thay đổi cấu hình được fan-out đến mọi peer đang bật, standby đồng bộ qua PostgreSQL streaming replication, và peer được thêm, tắt hoặc xóa ngay trên giao diện HA mà không cần khởi động lại dịch vụ. Thăng cấp standby lên primary chỉ bằng một cú nhấp.
- **MCP Server cho LLM Client**: Endpoint [Model Context Protocol](https://modelcontextprotocol.io) cho phép Claude Desktop, Claude Code, Antigravity, Gemini, Cursor hoặc Windsurf xem các thực thể TACACS+, xem trước cấu hình và diff, kiểm tra cú pháp cấu hình bằng chính bộ phân tích `tac_plus-ng -P` — và với key read-write, tạo, sửa, xóa các thực thể. **Không bao giờ deploy được**: không có tool nào lưu file cấu hình, kích hoạt cấu hình hay reload daemon, nên thay đổi chỉ đến được daemon sau khi con người bấm Generate rồi Activate trên giao diện. Mặc định bật (có thể tắt), xác thực bằng API key có scope và có thể thu hồi, và mọi secret đều được che trong phản hồi.
- **API Key Có Scope**: Thông tin đăng nhập cho máy, quản lý trong User Settings. Hai mức truy cập (chỉ đọc hoặc đọc-ghi), một tùy chọn riêng để lấy secret không che, thời hạn, hiển thị plaintext đúng một lần, thu hồi mềm và ghi audit log đầy đủ. Mỗi key còn có thể giới hạn theo danh sách IP/CIDR nguồn được phép, chỉnh sửa được bất cứ lúc nào mà không cần cấp lại key.
- **Xác Thực Đa Yếu Tố & Thư Mục**: Google OAuth, Keycloak OIDC, Microsoft (tài khoản cá nhân và Entra ID), LDAP / Active Directory / FreeIPA / OpenLDAP gốc (có failover nhiều server) và Passkeys (WebAuthn) ngoài email/mật khẩu.
- **Bảo Mật Theo Thiết Kế**: Chính sách mật khẩu tuân thủ PCI DSS, xác thực JWT và khôi phục mật khẩu qua email.
- **Công Cụ Tích Hợp**: Traefik reverse proxy, tài liệu API tự động qua Swagger UI và kiểm thử end-to-end với Playwright.

## Demo Trực Tuyến

Video Demo (English): [English - Demo tacacs-ng-ui - Setup for Juniper Devices](https://youtu.be/MUGusXOFJBI)

Video Tiếng Việt: [tacacs-ng-ui - Demo - Cấu hình chứng thực tập trung với thiết bị Juniper](https://youtu.be/vnuZMcHxpH4)

Nhóm Telegram: <https://t.me/+v1eAXg-BhotlODY1>

Cộng đồng Reddit: <https://www.reddit.com/r/tacacs_ng_ui/>

Bạn có thể dùng TACACS+ server này để test với lab mô phỏng. Bản demo có **hai loại tài khoản riêng biệt**: một loại để mở dashboard, một loại để đăng nhập vào thiết bị mạng.

### Bước 1: Mở dashboard (tài khoản web UI)

Truy cập <https://tacacs.9ping.cloud> và **đăng nhập bằng Google hoặc Microsoft**, hoặc đăng ký bằng email của bạn.

> [!IMPORTANT]
> `user_admin` và `user_read_only` **không** dùng được ở trang này, kể cả tab LDAP lẫn tab Local Account. Đó là user TACACS+ dành cho thiết bị mạng: xem bước 2.

### Bước 2: Đăng nhập vào thiết bị lab (user TACACS+)

Trỏ router hoặc switch của bạn tới server demo ([ví dụ cấu hình thiết bị](#cấu-hình-thiết-bị)):

- **TACACS+ server:** địa chỉ IP của `tacacs.9ping.cloud`

  ```bash
  ping tacacs.9ping.cloud
  ```

- **TACACS+ key:** `change_this`

Sau đó đăng nhập **vào thiết bị** (SSH hoặc console) bằng một trong các user sau:

| Username | Password | Quyền trên thiết bị |
|---|---|---|
| `user_admin` | `change_this` | Toàn quyền admin |
| `user_read_only` | `change_this` | Chỉ đọc |

## Thiết Bị Được Hỗ Trợ

Đã được kiểm thử trên thiết bị thật bởi tác giả và cộng đồng. Báo cáo đầy đủ, cấu hình thiết bị và các lưu ý có trong [Danh sách thiết bị tương thích](https://github.com/thangphan205/tacacs-ng-ui/discussions/185). Bạn đã thử một thiết bị chưa có ở đây? Hãy trả lời trong thảo luận đó.

| Hãng | Nền tảng / OS | Model đã kiểm thử | OS / firmware | Hướng dẫn |
|---|---|---|---|---|
| Juniper | Junos | SRX300, MX204, MX960, MX304 | 21.2R3-S8, 21.4R3, 24.4R2-S4 | [Junos](docs/vi/config-examples/juniper.md) |
| Juniper | Junos OS Evolved | PTX10001-36MR, ACX7100-32C | 24.4R2-S4-EVO | [Junos](docs/vi/config-examples/juniper.md) |
| Cisco | IOS-XE | Catalyst 9300, ISR 4331 | 17.9.3 | [Cisco IOS-XE](docs/vi/config-examples/cisco.md) |
| Cisco | IOS XR | NCS-55A2 | 7.0.2 | [Báo cáo cộng đồng](https://github.com/thangphan205/tacacs-ng-ui/discussions/185#discussioncomment-19431099) |
| Arista | EOS | vEOS | 4.28F | [Arista EOS](docs/vi/config-examples/arista.md) |
| Huawei | VRP (CloudEngine) | CloudEngine 6800 | VRP 8.1 | [VRP ảo](docs/vi/config-examples/huawei.md) |
| Huawei | VRP (Campus S-Series) | S6720-54C-EI-48S, S6720-50L-HI-48S | VRP 5.170 V200R010C00 → V200R019C10 | [VRP vật lý](docs/vi/config-examples/huawei-physical.md) |
| Ciena | 6500 Packet-Optical (TL1 / Site Manager) | Shelf 2/7/14 slot, node hợp nhất TIDc | Release 16.91 | [Ciena 6500 (EN)](docs/en/config-examples/ciena-6500.md) |
| Datacom | DmOS | DM4170, DM4250, DM4270, DM4360, DM4380, DM4770, DM4780 | DmOS 5.8.0 → 12.6.0 | [Báo cáo cộng đồng](https://github.com/thangphan205/tacacs-ng-ui/discussions/185#discussioncomment-19431099) |
| Datacom | DmSwitch (legacy) | Dòng DM4100 / DM4000 | 15.2.2 → 15.2.18 | [Báo cáo cộng đồng](https://github.com/thangphan205/tacacs-ng-ui/discussions/185#discussioncomment-19431099) |

> [!WARNING]
> **Cisco IOS XR, Datacom DmOS và Datacom DmSwitch gửi yêu cầu authorization cho từng lệnh** dưới dạng `service = shell`, với dòng lệnh nằm trong `cmd`. Một profile chỉ có `if (service == shell) { set priv-lvl = 1 ; permit }` sẽ cho user read-only chạy **mọi** lệnh, kể cả `configure`. Hãy tách phần bắt đầu phiên (`cmd == ""`) khỏi các lệnh, như trong [báo cáo cộng đồng](https://github.com/thangphan205/tacacs-ng-ui/discussions/185#discussioncomment-19431099).

## Cấu Hình Thiết Bị

> [!TIP]
> **Thiết bị đã kiểm thử**: Bạn đang tìm kiếm danh sách các thiết bị tương thích đã được cộng đồng kiểm thử hoặc muốn báo cáo thiết bị bạn đã thử nghiệm? Hãy truy cập [Danh sách thiết bị tương thích trên GitHub Discussions](https://github.com/thangphan205/tacacs-ng-ui/discussions/185).

Dưới đây là các ví dụ cấu hình nhanh cho các nhà sản xuất thiết bị mạng phổ biến. Để xem hướng dẫn tích hợp chi tiết từng bước bao gồm ánh xạ user/group, AAA scheme và bản dump cấu hình tham chiếu đầy đủ, vui lòng xem:

* **Juniper Junos**: [docs/vi/config-examples/juniper.md](docs/vi/config-examples/juniper.md)
* **Cisco IOS/XE**: [docs/vi/config-examples/cisco.md](docs/vi/config-examples/cisco.md)
* **Arista EOS**: [docs/vi/config-examples/arista.md](docs/vi/config-examples/arista.md)
* **Huawei VRP (Switch Ảo CloudEngine)**: [docs/vi/config-examples/huawei.md](docs/vi/config-examples/huawei.md)
* **Huawei VRP (Switch Vật Lý Campus S-Series)**: [docs/vi/config-examples/huawei-physical.md](docs/vi/config-examples/huawei-physical.md)

---

### Cấu Hình Juniper

<details>
<summary>Hiển thị câu lệnh cấu hình</summary>

```bash
# Ví dụ cấu hình Juniper cho TACACS+

# 1. Định nghĩa class người dùng cục bộ cho TACACS+
set system login class read-only-local idle-timeout 15
set system login class read-only-local permissions view
set system login class read-only-local permissions view-configuration
set system login class super-user-local idle-timeout 15
set system login class super-user-local permissions all
set system login user tacacs_read_only uid 2001
set system login user tacacs_read_only class read-only-local
set system login user tacacs_super_user uid 2002
set system login user tacacs_super_user class super-user-local

# 2. Đặt thứ tự xác thực: TACACS+ trước, sau đó mật khẩu cục bộ
set system authentication-order tacplus
set system authentication-order password

# 3. Cấu hình thông tin TACACS+ server
set system tacplus-server <IP_TACACS_SERVER> port 49
set system tacplus-server <IP_TACACS_SERVER> secret <TACACS_SECRET_KEY>
set system tacplus-server <IP_TACACS_SERVER> source-address <DEVICE_SOURCE_IP>

# 4. Cấu hình accounting để gửi log đến TACACS+ server
set system accounting events login
set system accounting events change-log
set system accounting events interactive-commands
set system accounting destination tacplus server <IP_TACACS_SERVER> secret <TACACS_SECRET_KEY>
set system accounting destination tacplus server <IP_TACACS_SERVER> source-address <DEVICE_SOURCE_IP>
```
</details>

### Cấu Hình Cisco

Hướng dẫn đầy đủ: [docs/vi/config-examples/cisco.md](docs/vi/config-examples/cisco.md)

<details>
<summary>Hiển thị câu lệnh cấu hình</summary>

```text
! 1. Kích hoạt AAA
aaa new-model
!
! 2. Định nghĩa TACACS+ server (key phải khớp secret của Host trong tacacs-ng-ui)
tacacs server TACACS-NG-1
 address ipv4 <IP_TACACS_SERVER>
 key 0 <TACACS_SECRET_KEY>
 timeout 5
!
! 3. Server group; gửi từ đúng IP đã đăng ký làm Host
aaa group server tacacs+ TACACS-GROUP
 server name TACACS-NG-1
 ip tacacs source-interface GigabitEthernet0/0
 ! Cổng quản lý Catalyst 9000: ip vrf forwarding Mgmt-vrf
!
! 4. Ưu tiên TACACS+, chỉ dùng local khi không server nào trả lời
aaa authentication login default group TACACS-GROUP local
aaa authorization exec default group TACACS-GROUP local
aaa accounting exec default start-stop group TACACS-GROUP
aaa accounting commands 1 default start-stop group TACACS-GROUP
aaa accounting commands 15 default start-stop group TACACS-GROUP
!
! 5. Áp dụng cho VTY lines (SSH/Telnet)
line vty 0 4
 login authentication default
 authorization exec default
```
</details>

### Cấu Hình Arista

Hướng dẫn đầy đủ: [docs/vi/config-examples/arista.md](docs/vi/config-examples/arista.md)

<details>
<summary>Hiển thị câu lệnh cấu hình</summary>

```text
! 1. Định nghĩa TACACS+ server (key phải khớp secret của Host trong tacacs-ng-ui)
tacacs-server host <IP_TACACS_SERVER> key 0 <TACACS_SECRET_KEY>
tacacs-server timeout 5
!
! 2. Server group
aaa group server tacacs+ TACACS_GROUP
   server <IP_TACACS_SERVER>
!
! 3. Ưu tiên TACACS+, chỉ dùng local khi không server nào trả lời
aaa authentication login default group TACACS_GROUP local
aaa authorization exec default group TACACS_GROUP local
aaa authorization commands all default group TACACS_GROUP local
aaa accounting exec default start-stop group TACACS_GROUP
aaa accounting commands all default start-stop group TACACS_GROUP
!
! 4. Gửi từ đúng IP đã đăng ký làm Host
ip tacacs source-interface Management1
```
</details>

> [!WARNING]
> Khi bật authorization từng lệnh, mọi lệnh đến server dưới dạng `service = shell`. Các profile tạo sẵn cho phép mọi yêu cầu `service = shell`, nên không giới hạn lệnh. Giữ một phiên thứ hai khi áp dụng, và xem hướng dẫn đầy đủ để có profile chỉ cho user read-only chạy lệnh `show`.

## Công Nghệ Sử Dụng

- ⚡ [**FastAPI**](https://fastapi.tiangolo.com) cho Python backend API.
  - 🧰 [SQLModel](https://sqlmodel.tiangolo.com) cho tương tác SQL database (ORM).
  - 🔍 [Pydantic](https://docs.pydantic.dev) cho validation dữ liệu và quản lý settings.
  - 💾 [PostgreSQL](https://www.postgresql.org) làm SQL database.
- 🚀 [React](https://react.dev) cho frontend.
  - 💃 TypeScript, hooks, Vite và các thành phần của modern frontend stack.
  - 🎨 [Chakra UI](https://chakra-ui.com) cho frontend components.
  - 🤖 Frontend client tự động generate từ OpenAPI schema.
  - 🧪 [Playwright](https://playwright.dev) cho kiểm thử End-to-End.
  - 🦇 Hỗ trợ Dark mode.
- 🐋 [Docker Compose](https://www.docker.com) cho development và production.
- 🔒 Băm mật khẩu bảo mật theo mặc định.
- 🔑 Xác thực JWT (JSON Web Token).
- 📫 Khôi phục mật khẩu qua email.
- ✅ Kiểm thử với [Pytest](https://pytest.org).
- 📞 [Traefik](https://traefik.io) làm reverse proxy / load balancer.
- 🚢 Hướng dẫn triển khai bằng Docker Compose, bao gồm cách thiết lập HTTPS tự động với Traefik.
- 🏭 CI/CD dựa trên GitHub Actions.

## Hướng Dẫn Sử Dụng

Xem hướng dẫn đầy đủ tại **[User Guide](docs/vi/user-guide.md)** (song ngữ English / Tiếng Việt).

## Triển Khai Trên Localhost

```bash
git clone https://github.com/thangphan205/tacacs-ng-ui
cd tacacs-ng-ui
cp .env.example .env   # chỉnh sửa .env và đặt secrets của bạn
docker compose up -d
```

Truy cập: <http://localhost:5173> với thông tin đăng nhập đã cấu hình trong `.env`:

```bash
Username: admin@example.com   # FIRST_SUPERUSER trong .env
Password: <FIRST_SUPERUSER_PASSWORD trong .env>
```

URL phát triển cục bộ:

Frontend proxy `/api`, `/mcp`, `/docs` và `/redoc` sang backend, nên mọi thứ ứng
dụng cần đều nằm trên một origin — cổng 8000 vẫn mở để truy cập backend trực tiếp.

| Dịch vụ | URL |
|---|---|
| Frontend (và API, Swagger, MCP) | <http://localhost:5173> |
| Swagger UI | <http://localhost:5173/docs> |
| ReDoc | <http://localhost:5173/redoc> |
| MCP endpoint | <http://localhost:5173/mcp/> |
| Backend, trực tiếp | <http://localhost:8000> |
| Adminer | <http://localhost:8080> |
| Traefik UI | <http://localhost:8090> |
| MailCatcher | <http://localhost:1080> |

## Triển Khai Trên Remote Server

Ví dụ, triển khai tacacs-ng-ui trên server `192.168.8.8`. Chỉ cần chỉnh sửa `.env` — không cần thay đổi bất kỳ file compose nào.

```bash
git clone https://github.com/thangphan205/tacacs-ng-ui
cd tacacs-ng-ui
cp .env.example .env
```

Chỉnh sửa `.env` — thay 3 giá trị sau:

```bash
DOMAIN=192.168.8.8
FRONTEND_HOST=http://192.168.8.8:5173
SECRET_KEY=<chạy: openssl rand -hex 32>
```

`VITE_API_URL` để trống: UI gọi chính origin của nó và frontend proxy sang
backend, nên một URL duy nhất phục vụ tất cả.

Build và khởi động:

```bash
docker compose build
docker compose up -d
```

Truy cập — UI, API, Swagger (`/docs`) và MCP (`/mcp/`) đều nằm dưới
<http://192.168.8.8:5173>, với thông tin đăng nhập trong `.env`.

> **Lưu ý:** `FRONTEND_HOST` quyết định danh sách CORS, origin của WebAuthn/passkey, redirect OAuth và link trong email gửi đi — nó phải khớp chính xác với URL trên trình duyệt, kể cả cổng. `BACKEND_CORS_ORIGINS` không cần chỉnh sửa.

## Triển Khai Với Tên Miền

Xem [deployment.vi.md](docs/vi/deployment.md).

## Triển Khai High Availability (HA)

tacacs-ng-ui hỗ trợ ba mô hình triển khai HA:

| Mô hình | Mô tả |
|---------|-------|
| **A — Độc lập** | Hai stack hoàn toàn tách biệt — không đồng bộ, mỗi vùng quản lý độc lập |
| **B — Primary–Standby** | Zone B sao chép từ Zone A qua PostgreSQL streaming replication; cấu hình đồng bộ tự động hoặc theo yêu cầu |
| **C — Đa Node** | Một primary + N standby; đồng bộ cấu hình fan-out đến tất cả peer; quản lý peer qua UI không cần restart |

<p align="center">
  <img src="img/high-availability-model-a.svg" alt="Mô hình A — Độc lập" width="49%" />
  <img src="img/high-availability-model-b.svg" alt="Mô hình B — Primary–Standby" width="49%" />
</p>

Tất cả mô hình đều hỗ trợ cấu hình LDAP riêng theo vùng qua biến `MAVIS_OVERRIDE_*`.

**Hướng dẫn đầy đủ:** [docs/vi/high-availability.md](docs/vi/high-availability.md)

### Cấu Hình

Cập nhật các giá trị trong file `.env` trước khi triển khai. Tối thiểu phải thay đổi:

- `SECRET_KEY`
- `FIRST_SUPERUSER_PASSWORD`
- `POSTGRES_PASSWORD`

Xem [deployment.vi.md](docs/vi/deployment.md) để biết thêm chi tiết.

### Google OAuth (tùy chọn)

Để bật "Đăng nhập bằng Google", tạo OAuth credentials tại [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → Credentials → OAuth 2.0 Client ID, sau đó thêm vào `.env`:

```bash
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
GOOGLE_REDIRECT_URI=http://<your-host>:8000/api/v1/oauth/google/callback
```

### LDAP / Active Directory cho Web UI (tùy chọn)

Dành cho môi trường air-gapped hoặc chỉ có mạng nội bộ: cấu hình xác thực LDAP / LDAPS gốc tại **Admin → Auth Providers → LDAP / AD** (hoặc qua các biến `.env` dự phòng):

- **Provider hỗ trợ**: **FreeIPA**, **Microsoft Active Directory**, **OpenLDAP** và **Generic LDAP** (chọn provider sẽ điền sẵn thuộc tính user/group và bộ lọc tìm kiếm; cũng có thể bấm **Prefill from MAVIS**).
- **Nhiều server & failover**: cấu hình nhiều server LDAP/LDAPS theo thứ tự ưu tiên (`1 = Primary`, `2 = Secondary`, …). Failover chỉ xảy ra khi không kết nối được (socket/TLS/kết nối), không bao giờ vì sai thông tin đăng nhập.
- **Trang đăng nhập hai tab**: **LDAP** (username thư mục) và **Local Account** (email). Mật khẩu local không bao giờ bị gửi tới thư mục. Tắt **Allow password login** sẽ ẩn tab Local Account; LDAP có công tắc **Enable** riêng.
- **Giới hạn theo group (tùy chọn)**: đặt **Required LDAP Group** là tên group (vd. `tacacs-ui-users`) hoặc DN đầy đủ (`cn=network-admins,cn=groups,dc=example,dc=com`) để giới hạn ai được đăng nhập, hoặc để trống để cho phép mọi user hợp lệ dưới `Base DN`.
- **Phân quyền local trên TACACS-NG-UI**: LDAP chỉ dùng để xác thực. User LDAP đăng nhập lần đầu được tạo với quyền **Read-Only** (`is_superuser = False`); nâng quyền Superuser hoặc vô hiệu hóa tài khoản được quản lý local trong **Admin → Users Management**.
- **Liên kết tài khoản an toàn**: tài khoản được gắn với ID bất biến của entry (`objectGUID` / `ipaUniqueID` / `entryUUID`). Tài khoản local có cùng email chỉ được liên kết khi bạn bật tùy chọn này, và tài khoản superuser thì không bao giờ. Xem [hướng dẫn sử dụng](docs/vi/user-guide.md#cấu-hình-ldap--active-directory).

| Provider | Ví dụ Base DN | Bộ lọc tìm user mặc định |
|---|---|---|
| **FreeIPA** | `cn=accounts,dc=example,dc=com` | `(&(objectClass=posixAccount)(\|(uid={username})(krbPrincipalName={username})))` |
| **Active Directory** | `DC=example,DC=com` | `(&(objectClass=user)(\|(sAMAccountName={username})(userPrincipalName={username})))` |
| **OpenLDAP** | `ou=people,dc=example,dc=com` | `(&(objectClass=inetOrgPerson)(uid={username}))` |

### Tạo Secret Keys

Một số biến môi trường có giá trị mặc định là `changethis`. Tạo secret key bằng lệnh:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

## MCP Server

> Mới làm quen? Xem phần [Cấu hình bằng trợ lý AI](#cấu-hình-bằng-trợ-lý-ai-khuyến-nghị) để bắt đầu nhanh. Phần này là tài liệu tham chiếu.

Endpoint [Model Context Protocol](https://modelcontextprotocol.io) cho phép LLM client (Claude Desktop, Claude Code, Antigravity, Gemini, Cursor, Windsurf) xem các thực thể TACACS+, xem trước cấu hình và diff, và kiểm tra cú pháp cấu hình bằng chính bộ phân tích `tac_plus-ng -P`. Mặc định bật (`MCP_ENABLED=true`; đặt `false` để tắt); xác thực bằng API key riêng, có thể thu hồi, và mọi secret đều được che trong phản hồi.

Key được cấp ở một trong hai mức truy cập:

| Mức | Client làm được gì |
|---|---|
| **Read-only** | Xem thực thể và cài đặt, render preview, diff và section, kiểm tra cú pháp cấu hình. Không thay đổi gì. |
| **Read-write** | Như trên, cộng thêm tạo, sửa, xóa các thực thể TACACS+. Yêu cầu key thuộc về superuser. |

**Cả hai mức đều không deploy được.** Không có tool nào lưu file cấu hình, kích hoạt cấu hình hay reload tac_plus-ng. Thực thể được sửa qua MCP nằm trong database cho đến khi con người mở **TACACS Configs** và bấm *Generate*, rồi *Activate* — và trang đó giờ báo khi database đã lệch so với cấu hình đang chạy, nên thay đổi đang chờ luôn hiện rõ chứ không âm thầm.

**Hướng dẫn đầy đủ:** [docs/en/mcp-server.md](docs/en/mcp-server.md)

## Phát Triển Backend

Tài liệu backend: [backend/README.md](./backend/README.md).

## Phát Triển Frontend

Tài liệu frontend: [frontend/README.md](./frontend/README.md).

## Tài Liệu Triển Khai

Xem [deployment.vi.md](docs/vi/deployment.md).

## Tài Liệu Phát Triển

Xem [development.vi.md](docs/vi/development.md).

Bao gồm Docker Compose, custom local domains, cấu hình `.env`, v.v.

## Dashboard

[![Dashboard](img/dashboard.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Docs API

[![API docs](img/api.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Tacacs Config File Generator

[![Tacacs Config](img/dashboard-tacacs-config.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Traefik

[![Traefik](img/traefik.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Adminer

[![Adminer](img/adminer.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Audit Logs

[![Audit Logs](img/audit-logs.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Auth Providers

[![Auth Providers](img/auth-providers.png)](https://github.com/thangphan205/tacacs-ng-ui)

## Lộ Trình Phát Triển

1. **Framework Xác Thực Hiện Đại**: ✅ Google OAuth (Authorization Code flow), ✅ Keycloak OIDC và ✅ Passkeys (WebAuthn) cho đăng nhập không mật khẩu — hỗ trợ từ v0.2.0; ✅ đăng nhập Microsoft / Entra ID được thêm ở v0.6.1.
2. **Audit Logging Frontend Toàn Diện**: ✅ Mọi hành động UI đều được ghi lại với actor, IP, snapshot thực thể và timestamp từ v0.2.1. Bao gồm xuất CSV, tìm kiếm và bộ lọc ngày.
3. **Dashboard Quan Sát Nâng Cao**: ✅ Tóm tắt log hôm nay, thẻ tổng quan, hoạt động người dùng gần đây, biểu đồ Top 5 với bộ lọc 7/30 ngày — ra mắt trong v0.3.0. Cải tiến trong v0.3.2 với drill-down tên người dùng, cột lệnh/port, ngăn kéo chi tiết và timeline phiên.
4. **Tích Hợp SIEM**: ✅ Chuyển tiếp thời gian thực qua HTTP webhook (Splunk HEC) và syslog (UDP/TCP) từ v0.3.0.
5. **Phát Hiện Bất Thường & Cảnh Báo**: ✅ Alert rules thời gian thực với thông báo đa kênh (Telegram, Slack, Discord, Teams, Google Chat, Email/SMTP, webhook) và phát hiện bất thường ML (IsolationForest) từ v0.3.5–v0.3.6. Mở rộng trong v0.5.3 với ngưỡng theo từng source IP (cảnh báo khi một IP vượt N lần từ chối xác thực trong cửa sổ thời gian) và đối tượng `data` có cấu trúc trong payload webhook cho tự động hóa.
6. **Cải Thiện UX / Khởi Chạy Không Cần Cấu Hình**: ✅ Ra mắt trong v0.4.0 — bảng Field Guide tương tác trong mọi hộp thoại Thêm/Sửa, thiết kế lại giao diện cho toàn bộ bảng quản lý, dữ liệu mẫu đa hãng (Cisco, Arista, Huawei, Juniper, Palo Alto, Fortinet) nạp sẵn ở lần khởi động đầu, chỉnh sửa file cấu hình TACACS+ trực tiếp trên trình duyệt và định dạng thời gian 24 giờ thống nhất.
7. **High Availability**: ✅ Ra mắt trong v0.5.0 — HA đa node Mô hình C (một primary + N standby) với fan-out cấu hình đến mọi peer đang bật và theo dõi trạng thái đồng bộ theo từng peer. Mọi thiết lập HA ngoài `NODE_ROLE` và `INTERNAL_SYNC_TOKEN` được lưu trong database và chỉnh sửa được từ UI mà không cần khởi động lại. Được củng cố trong v0.5.1 với seeding peer khi failover, dashboard standby an toàn với database chỉ đọc và script triển khai hợp nhất `setup-ha.sh`.
8. **Quản Trị Với Trợ Lý LLM**: ✅ Ra mắt trong v0.6.0 — MCP server với 15 tool, một resource tra cứu cú pháp tac_plus-ng, một resource mô tả schema thực thể và một prompt hỗ trợ soạn cấu hình, cho phép LLM client xem thực thể, xem trước và diff cấu hình, kiểm tra cú pháp cấu hình bằng chính bộ phân tích thật, và — với key read-write — tạo, sửa, xóa thực thể. Xác thực bằng API key có scope, có thể thu hồi, và mọi secret đều được che. Việc deploy cấu hình (lưu, kích hoạt, reload daemon) được cố ý loại khỏi phạm vi vĩnh viễn, và được bảo vệ bằng một guard test chứ không chỉ bằng quy ước.

## Release Notes

Xem file [release-notes.md](docs/en/release-notes.md).

## Giấy Phép

Dự án được cấp phép theo giấy phép MIT.

Source code: <https://github.com/thangphan205/tacacs-ng-ui>
