# Hướng Dẫn Triển Khai

> ### ⚠️ Đang nâng cấp từ phiên bản cũ hơn?
>
> **0.6.0 thay đổi toàn bộ URL.** Dashboard, API, Swagger và MCP giờ dùng chung
> một host; `dashboard.` và `api.` không còn route nữa. Passkey đã đăng ký sẽ hỏng
> nếu bạn đổi host, và redirect URI của OAuth phải được đăng ký lại với nhà cung
> cấp. Đọc [Nâng cấp lên 0.6.0](#nâng-cấp-lên-060) **trước khi** pull.

## Yêu Cầu

- Server từ xa với [Docker Engine](https://docs.docker.com/engine/install/) (không phải Docker Desktop) và Docker Compose v2
- Tên miền với DNS A record trỏ đến IP server — chính host này phục vụ UI, API, Swagger và MCP
- Một DNS record thứ hai (hoặc wildcard) cho các công cụ vận hành: `traefik.` và `adminer.`
- Cổng `80` và `443` mở trên firewall server — HTTP/HTTPS cho ứng dụng
- Cổng `49/tcp` cho các thiết bị mạng truy cập được — đây chính là TACACS+, do container `backend` publish. Nó không đi qua Traefik, và nếu không mở thì không switch hay router nào xác thực được.

> **Lưu ý về wildcard.** Chứng chỉ `*.yourdomain.com` chỉ khớp một nhãn, nên nếu
> đặt `DOMAIN=tacacs.yourdomain.com` thì các công cụ sẽ nằm ở
> `adminer.tacacs.yourdomain.com` và không được wildcard bao phủ. Đặt
> `TOOLS_DOMAIN=yourdomain.com` để giữ chúng ở `adminer.yourdomain.com`.

---

## Bắt đầu nhanh — `setup.sh`

Một lệnh làm trọn những gì phần thủ công bên dưới làm: ghi `.env` với các secret
sinh mới, hash mật khẩu dashboard kèm quy tắc nhân đôi `$` mà Compose đòi hỏi,
khởi động Traefik dưới đúng tên project riêng, build image, chạy migration và
chờ health check.

```bash
git clone https://github.com/thangphan205/tacacs-ng-ui
cd tacacs-ng-ui
bash setup.sh
```

Script hỏi sáu thứ — domain ứng dụng, domain cho tools, email quản trị, email
liên hệ Let's Encrypt, timezone và username dashboard — rồi tự sinh phần còn
lại: `SECRET_KEY`, `POSTGRES_PASSWORD`, `INTERNAL_SYNC_TOKEN`, mật khẩu admin và
thông tin Basic Auth của Traefik. Hai mật khẩu mà người dùng cần được in ra một
lần duy nhất ở cuối.

**Trỏ DNS về server trước khi chạy.** Script đối chiếu từng hostname với IP công
khai của server rồi cảnh báo trước khi tiếp tục, vì Let's Encrypt không thể cấp
chứng chỉ cho tên miền không phân giải về đây.

| Cờ | Tác dụng |
|---|---|
| *(không có)* | Hỏi tương tác |
| `--yes` | Không tương tác; mọi giá trị lấy từ biến môi trường hoặc giá trị mặc định |
| `--config-only` | Chỉ ghi `.env` rồi dừng — tự deploy sau |
| `--reconfigure` | Sinh lại `.env` đang có (file cũ được giữ thành `.env.bak`) |

Chạy lại nhiều lần vẫn an toàn. `.env` đang có không bao giờ bị ghi đè nếu thiếu
`--reconfigure`, và một container Traefik đang chạy sai Compose project sẽ được
báo lại chứ không bị đụng tới.

Chạy hoàn toàn tự động:

```bash
DOMAIN=tacacs.yourdomain.com \
TOOLS_DOMAIN=yourdomain.com \
FIRST_SUPERUSER=admin@yourdomain.com \
bash setup.sh --yes
```

Từ đây trở xuống chính là những gì `setup.sh` tự động hoá. Đọc tiếp khi muốn làm
thủ công, muốn chỉnh sửa về sau, hoặc cần tìm nguyên nhân một lần chạy thất bại.

---

## Bước 1 — Cài Đặt Traefik (một lần cho mỗi server)

Traefik xử lý HTTPS termination và tự động gia hạn chứng chỉ Let's Encrypt. Nó
chạy như một Compose project riêng, nên vòng đời của nó độc lập với ứng dụng, và
một instance phục vụ mọi stack trên server.

Trước tiên hãy clone repository. Traefik đọc cùng file `.env` với ứng dụng, nên
một bản checkout duy nhất mang cả hai:

```bash
git clone https://github.com/thangphan205/tacacs-ng-ui
cd tacacs-ng-ui
cp .env.example .env
```

Chỉ một file đó là đủ cho Traefik — không cần thư mục riêng, không phải copy
file compose, và không phải export lại sau khi đăng xuất. Điền phần
`── Traefik ──` gần cuối file `.env`:

```dotenv
# Địa chỉ liên hệ Let's Encrypt để nhận thông báo chứng chỉ sắp hết hạn.
EMAIL=admin@yourdomain.com

# HTTP Basic Auth cho trang Traefik dashboard.
USERNAME=admin
HASHED_PASSWORD=$$apr1$$xxxxxxxx$$yyyyyyyyyyyyyyyyyyyyyy
```

`DOMAIN` và `TOOLS_DOMAIN` chính là giá trị Bước 2 đặt — đọc từ cùng một file,
nên không có gì phải giữ đồng bộ thủ công.

Tạo hash mật khẩu với mọi ký tự `$` được nhân đôi. `openssl` có sẵn trên mọi bản
Ubuntu và Debian tiêu chuẩn nên không phải cài thêm gì. Lệnh sẽ hỏi mật khẩu ngay
trên terminal nên không có gì lọt vào lịch sử shell:

```bash
openssl passwd -apr1 | sed -e 's/\$/\$\$/g'
```

Kết quả in ra chỉ là phần hash — dán nguyên vào `HASHED_PASSWORD`. Tên đăng nhập
nằm ở `USERNAME`, khai báo riêng; Traefik tự ghép hai giá trị lại.

> **Muốn dùng bcrypt?** `htpasswd -nB` sinh hash `$2y$` mạnh hơn scheme apr1
> (MD5) của `openssl passwd -apr1`; Traefik chấp nhận cả hai, và apr1 nằm sau
> HTTPS với mật khẩu ngẫu nhiên đủ dài không phải là mắt xích yếu. Lệnh
> `htpasswd` nằm trong gói `apache2-utils`, gói này **không** được cài sẵn trên
> Ubuntu 24.04 hay Debian, và nó in thêm tiền tố `admin:` trước hash — dùng
> `cut` để bỏ đi:
>
> ```bash
> sudo apt install -y apache2-utils
> htpasswd -nB admin | cut -d: -f2 | sed -e 's/\$/\$\$/g'
> ```

> **Bắt buộc phải nhân đôi, và nếu bỏ qua thì lỗi diễn ra âm thầm.** Compose
> nội suy `$` bên trong giá trị của `.env`, nên chuỗi thô
> `$apr1$I.9.f7f.$Twb1x…` tới tay Traefik chỉ còn `.9.f7f.…` — một hash méo mó
> từ chối mọi mật khẩu mà không ghi log lý do. Viết `$$` thì Compose sinh ra
> đúng một ký tự `$`. (Chỉ áp dụng cho `.env`. Giá trị truyền bằng `export` của
> shell được dùng nguyên văn và **không** được nhân đôi.)

Tạo network dùng chung rồi khởi động Traefik từ thư mục gốc của repo:

```bash
docker network create traefik-public
docker compose -p traefik-public -f docker-compose.traefik.yml up -d
```

> **`-p traefik-public` là bắt buộc.** Thiếu nó, stack Traefik sẽ mang cùng tên
> Compose project với ứng dụng, mỗi stack sẽ coi container của stack kia là
> orphan, và một lệnh `--remove-orphans` ở bên nào cũng xóa mất bên còn lại.

**Lỡ khởi động mà thiếu `-p`?** Mỗi lần `up` ứng dụng sẽ thấy dòng `Found orphan
containers ([tacacs-ng-ui-traefik-1])`, và container mang tên
`tacacs-ng-ui-traefik-1` thay vì `traefik-public-traefik-1`. Kiểm tra bằng:

```bash
docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' tacacs-ng-ui-traefik-1
```

Nếu in ra `tacacs-ng-ui`, hãy chuyển container sang project riêng của nó. Dùng
`docker rm -f`, **không** dùng `docker compose down` — `down` sẽ đồng thời gỡ
luôn network `tacacs-ng-ui_default` mà các container ứng dụng đang dùng:

```bash
docker rm -f tacacs-ng-ui-traefik-1
docker compose -p traefik-public -f docker-compose.traefik.yml up -d
```

Project mới sẽ tạo một volume chứng chỉ rỗng, nên Let's Encrypt cấp lại chứng chỉ
ở request kế tiếp — thường không sao, nhưng có tính vào giới hạn năm chứng chỉ
trùng nhau mỗi tuần. Muốn giữ lại chứng chỉ cũ, chạy đoạn sau giữa lệnh
`docker rm` và lệnh `up`:

```bash
docker volume create traefik-public_traefik-public-certificates
docker run --rm \
  -v tacacs-ng-ui_traefik-public-certificates:/from \
  -v traefik-public_traefik-public-certificates:/to \
  alpine sh -c 'cp -a /from/. /to/'
```

Khi stack mới đã chạy HTTPS, xóa volume cũ:
`docker volume rm tacacs-ng-ui_traefik-public-certificates`.

Kiểm tra Traefik đang chạy: `https://traefik.yourdomain.com` (Basic Auth với
username/password ở trên).

> **Chạy nhiều ứng dụng khác nhau sau cùng một Traefik?** Hãy để file compose ở
> thư mục riêng kèm `.env` riêng, để việc khởi động lại Traefik không phụ thuộc
> vào repo này có đang được checkout hay không. Cờ `-p` và quy tắc `$$` vẫn áp
> dụng y hệt.

---

## Bước 2 — Cấu Hình `.env`

Bước 1 đã tạo `.env` từ file example và điền phần Traefik. Giờ đặt nốt phần còn
lại.

**Các thay đổi tối thiểu cần thiết trong `.env`:**

```bash
# URL duy nhất mà ứng dụng được phục vụ.
DOMAIN=tacacs.yourdomain.com
# Phải khớp chính xác với URL trên trình duyệt, kể cả scheme: nó quyết định CORS,
# origin của WebAuthn/passkey, redirect OAuth và link trong email gửi đi.
FRONTEND_HOST=https://tacacs.yourdomain.com
# Giữ adminer./traefik. ở tên miền gốc (xem lưu ý ở trên).
TOOLS_DOMAIN=yourdomain.com

ENVIRONMENT=production
PROJECT_NAME="TACACS+ NG UI"

SECRET_KEY=<tạo bằng: openssl rand -hex 32>
FIRST_SUPERUSER=admin@yourdomain.com
FIRST_SUPERUSER_PASSWORD=<mật-khẩu-mạnh>

# Không tạo user/host TACACS+ demo với mật khẩu công khai "change_this"
SEED_DEMO_DATA=false

POSTGRES_USER=postgres
POSTGRES_PASSWORD=<mật-khẩu-mạnh>
POSTGRES_DB=app

TZ=Asia/Ho_Chi_Minh   # hoặc timezone của bạn — ảnh hưởng đến log rotation và lịch cron TACACS+
```

**Tùy chọn (thông báo email):**

```bash
SMTP_HOST=smtp.youremailprovider.com
SMTP_USER=your-smtp-user
SMTP_PASSWORD=your-smtp-password
EMAILS_FROM_EMAIL=noreply@yourdomain.com
SMTP_PORT=587
SMTP_TLS=true
```

**Tùy chọn (theo dõi lỗi):**

```bash
SENTRY_DSN=https://your-dsn@sentry.io/project-id
```

### Tạo secret key

```bash
openssl rand -hex 32   # SECRET_KEY
openssl rand -hex 32   # POSTGRES_PASSWORD (dùng giá trị khác)
```

---

## Bước 3 — Triển Khai

```bash
docker compose -f docker-compose.yml up -d
```

Lệnh này bỏ qua `docker-compose.override.yml` (cấu hình dev) và chỉ dùng cài đặt production.

**Trình tự khởi động lần đầu:**

1. PostgreSQL khởi động và vượt qua health check
2. Container `prestart` chạy DB migrations và seed dữ liệu ban đầu
3. `backend` khởi động (FastAPI + tac_plus-ng + cron qua supervisord)
4. `frontend` (Nginx) khởi động
5. Traefik nhận routing labels — chứng chỉ HTTPS được cấp tự động

Kiểm tra logs để xác nhận mọi thứ hoạt động ổn:

```bash
docker compose -f docker-compose.yml logs -f backend
docker compose -f docker-compose.yml ps
```

### URL Production

Ứng dụng được phục vụ từ **một URL duy nhất**. Nginx của frontend proxy
`/api`, `/mcp`, `/docs` và `/redoc` sang backend, nên không còn host API riêng
cần nhớ hay cấu hình trong MCP client.

Thay `yourdomain.com` bằng tên miền của bạn:

| Service | URL |
|---------|-----|
| Dashboard | `https://tacacs.yourdomain.com` |
| API | `https://tacacs.yourdomain.com/api/v1` |
| Swagger | `https://tacacs.yourdomain.com/docs` |
| MCP endpoint | `https://tacacs.yourdomain.com/mcp/` |
| Adminer (DB UI) | `https://adminer.yourdomain.com` |
| Traefik dashboard | `https://traefik.yourdomain.com` |

Hai mục cuối theo `TOOLS_DOMAIN` khi được đặt, ngược lại nằm dưới `DOMAIN`.
Cả hai đều nằm sau cùng một HTTP Basic Auth — `USERNAME` và mật khẩu từ Bước 1.
Adminer là một form đăng nhập database nằm trên Internet công cộng, nên tuyệt đối
không được để lộ nếu thiếu lớp chặn đó; nếu production không cần DB client trên
trình duyệt, hãy xóa hẳn service `adminer` khỏi `docker-compose.yml` và truy cập
Postgres qua SSH tunnel.

### Giới Hạn Tốc Độ (Rate Limiting)

Traefik giới hạn tốc độ cho URL ứng dụng ngay từ đầu — không cần cài đặt thêm.
Middleware được khai báo trên service `frontend` trong `docker-compose.yml`, nên
nó đi kèm ứng dụng: không phải sửa `docker-compose.traefik.yml`, cũng không phải
copy lại lên server mỗi khi bạn chỉnh thông số.

Vì mọi thứ được phục vụ từ một URL duy nhất, một hạn mức duy nhất áp dụng cho cả
SPA, API, Swagger và MCP:

| Biến | Mặc định | Ý nghĩa |
|------|----------|---------|
| `RATE_LIMIT_AVERAGE` | `100` | Số request cho phép mỗi period, tính theo từng IP nguồn |
| `RATE_LIMIT_PERIOD` | `1s` | Khoảng thời gian dùng để tính mức trung bình |
| `RATE_LIMIT_BURST` | `200` | Số request được phép dồn trong một đợt |

Đổi giá trị trong `.env` rồi chạy lại `docker compose -f docker-compose.yml up -d`;
chỉ container frontend được tạo lại. Request vượt hạn mức nhận `429 Too Many
Requests`.

**Đếm theo từng IP nguồn.** Mọi người sau cùng một NAT văn phòng dùng chung một
hạn mức, nên một đội đông đi ra bằng một địa chỉ duy nhất cần `AVERAGE` cao hơn
con số nhìn qua tưởng là đủ.

**Nếu người dùng thật gặp `429`, hãy tăng `RATE_LIMIT_BURST` trước.** Bản build
frontend chia thành vài trăm chunk và Nginx không đặt `Cache-Control`, nên tải
nguội hoặc hard reload sẽ đến như một đợt dồn ngắn nhưng lớn. Đó là vấn đề burst,
không phải vấn đề rate.

**Cái này chặn được gì và không chặn được gì.** Nó chặn flood và các script quét
dồn dập từ một IP, giữ cho backend, database và đường gửi mail không bị bão hòa.
Nó **không** thực sự chặn được credential stuffing chậm rãi vào
`/api/v1/login/access-token` hay dò key vào `/mcp` — ở mức 100 request mỗi giây,
kẻ tấn công vẫn có nhiều lượt thử hơn bất kỳ người dùng thật nào cần. Nếu muốn
chống brute-force, thêm một router Traefik thứ hai với `priority` cao hơn khớp
`PathPrefix(/api/v1/login)` và đặt hạn mức chặt hơn nhiều (ví dụ
`average=5, period=1m`).

### Tắt Đăng Ký Mở

Đăng ký mở **được bật sẵn** (`USERS_OPEN_REGISTRATION=True`): bất kỳ ai vào được
URL đều có thể tự tạo tài khoản tại `/signup`. Điều này tiện cho môi trường lab
hoặc nội bộ, nơi ai vào được host thì đã là người tin cậy.

Để chỉ cho admin tạo tài khoản, đặt giá trị trong `.env` rồi tạo lại container
backend:

```bash
# .env
USERS_OPEN_REGISTRATION=False
```

```bash
docker compose -f docker-compose.yml up -d backend
```

Restart thường là không đủ — giá trị được truyền qua khối `environment:` trong
`docker-compose.yml`, nên container phải được tạo lại mới nhận. Lệnh `up -d` lo
việc đó.

**Thay đổi gì:** trang đăng nhập bỏ link "Sign up", `/signup` chuyển hướng về
trang đăng nhập nếu có ai vào thẳng, và `POST /api/v1/users/signup` trả về `400`
kèm `"Open user registration is forbidden on this server"`.

Hai điều đầu chỉ là hiển thị, đọc từ endpoint công khai
`GET /api/v1/auth-providers/status`. Chính endpoint signup mới là nơi thực thi,
nên trang bị cache cũ hay gọi API trực tiếp vẫn bị từ chối.

**Tạo user sau khi đã tắt:** đăng nhập bằng superuser từ `FIRST_SUPERUSER` rồi
dùng **Admin → Users Management** trên UI, hoặc gọi `POST /api/v1/users/` với
token superuser.

Muốn bật lại thì đặt giá trị `True` và chạy đúng lệnh `up -d` ở trên.

---

## Bước 4 — Database Migrations (cập nhật)

**Không có bước migration thủ công.** Container `prestart` tự chạy
`alembic upgrade head`, và `backend` chỉ khởi động sau khi `prestart` kết thúc
thành công — `depends_on: prestart: condition: service_completed_successfully`
trong `docker-compose.yml`. Vì vậy một lần deploy bình thường đã áp dụng đúng
thứ tự mọi revision mới:

```bash
git pull origin main

# Image được build tại chỗ: DOCKER_IMAGE_BACKEND/FRONTEND mặc định chỉ là tag
# `backend`/`frontend`, không có registry phía sau. Chỉ dùng
# `docker compose pull` nếu bạn đã trỏ hai biến đó tới một registry.
docker compose -f docker-compose.yml build backend frontend

docker compose -f docker-compose.yml up -d
```

Hãy build lại cả `frontend`, không chỉ `backend` — SPA được biên dịch vào
image, nên nếu chỉ build backend thì assets cũ vẫn được phục vụ.

> **Đừng chạy `alembic upgrade head` thủ công trên container đang chạy.** Lệnh
> đó chạy bên trong image *cũ*, nơi chưa có file revision mới, nên nó báo thành
> công mà thực tế không áp dụng gì cả.

Xem [Nâng Cấp Lên Phiên Bản Mới](#nâng-cấp-lên-phiên-bản-mới) để biết quy trình
đầy đủ, gồm cả bước backup phải làm trước.

---

## Triển Khai Liên Tục Với GitHub Actions

Repo đã có workflow deploy production tại `.github/workflows/deploy-production.yml`. Workflow kích hoạt mỗi khi publish GitHub Release và deploy lên self-hosted runner gắn nhãn `production`.

### Cài đặt GitHub Actions self-hosted runner

**Trên server từ xa:**

```bash
# Tạo user riêng
sudo adduser github
sudo usermod -aG docker github

# Chuyển sang user github
sudo su - github
cd ~

# Làm theo hướng dẫn cài runner của GitHub:
# Repository → Settings → Actions → Runners → New self-hosted runner
# Chạy các lệnh được cung cấp, sau đó thêm label: production
```

**Cài runner như systemd service (tự khởi động sau reboot):**

```bash
exit   # quay lại root
sudo su
cd /home/github/actions-runner
./svc.sh install github
./svc.sh start
./svc.sh status
```

Xem [GitHub docs: cấu hình runner như service](https://docs.github.com/en/actions/hosting-your-own-runners/managing-self-hosted-runners/configuring-the-self-hosted-runner-application-as-a-service).

### Đặt GitHub repository secrets

Vào **Repository → Settings → Secrets and variables → Actions** và thêm:

| Secret | Mô tả |
|--------|-------|
| `DOMAIN_PRODUCTION` | Host duy nhất phục vụ ứng dụng (ví dụ `tacacs.yourdomain.com`). Workflow suy ra `FRONTEND_HOST` từ nó |
| `STACK_NAME_PRODUCTION` | Tên Docker Compose project (ví dụ `tacacs-ng-ui`) |
| `SECRET_KEY` | FastAPI JWT secret key |
| `FIRST_SUPERUSER` | Email admin ban đầu |
| `FIRST_SUPERUSER_PASSWORD` | Mật khẩu admin ban đầu |
| `POSTGRES_PASSWORD` | Mật khẩu PostgreSQL |
| `SMTP_HOST` | Hostname SMTP server (tùy chọn) |
| `SMTP_USER` | SMTP username (tùy chọn) |
| `SMTP_PASSWORD` | SMTP password (tùy chọn) |
| `EMAILS_FROM_EMAIL` | Địa chỉ email gửi (tùy chọn) |
| `SENTRY_DSN` | Sentry DSN (tùy chọn) |

**Kích hoạt deploy:** publish GitHub Release → workflow tự động build và deploy.

---

## Tham Chiếu Biến Môi Trường

Tất cả biến với giá trị mặc định (từ `.env.example`):

| Biến | Mặc định | Mô tả |
|------|----------|-------|
| `DOMAIN` | `localhost` | Host duy nhất phục vụ UI, API, Swagger và MCP |
| `TOOLS_DOMAIN` | *(trống)* | Domain gốc cho `adminer.` và `traefik.`; mặc định lấy theo `DOMAIN` |
| `FRONTEND_HOST` | `http://localhost:5173` | URL đầy đủ của ứng dụng — quyết định CORS, origin WebAuthn, redirect OAuth, link email |
| `VITE_API_URL` | `""` | Để trống để bundle gọi chính origin của nó; chỉ đặt khi backend nằm ở origin khác |
| `RATE_LIMIT_AVERAGE` | `100` | Số request mỗi `RATE_LIMIT_PERIOD` cho mỗi IP nguồn, tại lớp Traefik |
| `RATE_LIMIT_PERIOD` | `1s` | Khoảng thời gian dùng để tính mức trung bình |
| `RATE_LIMIT_BURST` | `200` | Sức chứa cho các đợt dồn ngắn (tải trang lần đầu) |
| `ENVIRONMENT` | `local` | `local`, `staging`, hoặc `production` |
| `PROJECT_NAME` | `TACACS+ NG UI` | Tên hiển thị trong UI và email |
| `STACK_NAME` | `tacacs-ng-ui` | Tên Docker Compose project |
| `TZ` | `Asia/Ho_Chi_Minh` | Timezone cho cron jobs và log rotation |
| `SECRET_KEY` | *(bắt buộc)* | JWT signing key — tạo bằng `openssl rand -hex 32` |
| `FIRST_SUPERUSER` | *(bắt buộc)* | Email admin ban đầu |
| `FIRST_SUPERUSER_PASSWORD` | *(bắt buộc)* | Mật khẩu admin ban đầu |
| `SEED_DEMO_DATA` | `true` | Tạo dữ liệu TACACS+ demo (`DEMO_HOSTS`, `user_admin` / `user_read_only` với mật khẩu `change_this`) chỉ ở lần khởi động đầu tiên. Không bao giờ áp dụng lại; `setup.sh` và workflow production đặt `false` |
| `BACKEND_CORS_ORIGINS` | `""` | Origin CORS bổ sung; hiếm khi cần vì UI đã cùng origin với API |
| `USERS_OPEN_REGISTRATION` | `True` | Bất kỳ ai vào được URL đều tự tạo tài khoản được. Đặt `False` để chỉ admin mới tạo được tài khoản — xem [Tắt Đăng Ký Mở](#tắt-đăng-ký-mở) |
| `POSTGRES_SERVER` | `localhost` | Hostname PostgreSQL (để là `db` cho Docker Compose) |
| `POSTGRES_PORT` | `5432` | Cổng PostgreSQL |
| `POSTGRES_USER` | `postgres` | User PostgreSQL |
| `POSTGRES_PASSWORD` | *(bắt buộc)* | Mật khẩu PostgreSQL |
| `POSTGRES_DB` | `app` | Tên database |
| `SMTP_HOST` | *(tùy chọn)* | SMTP server cho thông báo email |
| `SMTP_PORT` | `587` | Cổng SMTP |
| `SMTP_TLS` | `true` | Bật STARTTLS |
| `SMTP_SSL` | `false` | Bật SSL (cổng 465) |
| `SMTP_USER` | *(tùy chọn)* | SMTP username |
| `SMTP_PASSWORD` | *(tùy chọn)* | SMTP password |
| `EMAILS_FROM_EMAIL` | *(tùy chọn)* | Địa chỉ gửi |
| `TACACS_LOG_DIRECTORY` | `/var/log/tacacs/` | Nơi tac_plus-ng ghi log và nơi thống kê, cảnh báo, SIEM đọc log. Đường dẫn tuyệt đối, không chứa khoảng trắng, dấu nháy, dấu ngoặc nhọn, `#`, `%` hay `\`. Phải khớp với volume log và giống nhau trên mọi node HA |
| `SENTRY_DSN` | *(tùy chọn)* | Sentry error tracking DSN |
| `GOOGLE_CLIENT_ID` | *(tùy chọn)* | Google OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | *(tùy chọn)* | Google OAuth client secret |
| `GOOGLE_REDIRECT_URI` | *(tự suy ra)* | Tùy chọn; mặc định `<FRONTEND_HOST>/api/v1/oauth/google/callback` |
| `KEYCLOAK_SERVER_URL` | *(tùy chọn)* | Keycloak server URL |
| `KEYCLOAK_REALM` | *(tùy chọn)* | Keycloak realm name |
| `KEYCLOAK_CLIENT_ID` | *(tùy chọn)* | Keycloak client ID |
| `KEYCLOAK_CLIENT_SECRET` | *(tùy chọn)* | Keycloak client secret |
| `KEYCLOAK_REDIRECT_URI` | *(tự suy ra)* | Tùy chọn; mặc định `<FRONTEND_HOST>/api/v1/oauth/keycloak/callback` |
| `MICROSOFT_CLIENT_ID` | *(tùy chọn)* | Application (client) ID của app registration trên Entra |
| `MICROSOFT_CLIENT_SECRET` | *(tùy chọn)* | Giá trị client secret trên Entra |
| `MICROSOFT_TENANT` | `common` | `common`, `organizations`, `consumers` hoặc tenant ID. Tài khoản local có sẵn chỉ tự liên kết theo email với single tenant hoặc tài khoản cá nhân |
| `MICROSOFT_REDIRECT_URI` | *(tự suy ra)* | Tùy chọn; mặc định `<FRONTEND_HOST>/api/v1/oauth/microsoft/callback` |
| `LDAP_HOSTS` | *(tùy chọn)* | Các server LDAP cho Web UI, theo thứ tự ưu tiên, phân cách bằng dấu phẩy (`ldaps://ipa01:636, ldaps://ipa02:636`). Chỉ dùng khi **Admin → Auth Providers → LDAP / AD** chưa từng được lưu |
| `LDAP_PROVIDER_TYPE` | `freeipa` | `freeipa`, `active_directory`, `openldap` hoặc `generic` — chọn thuộc tính và bộ lọc mặc định |
| `LDAP_BASE_DN` | *(tùy chọn)* | Search base cho user và group |
| `LDAP_BIND_DN` | *(tùy chọn)* | DN của service account; để trống = tìm kiếm ẩn danh |
| `LDAP_BIND_PASSWORD` | *(tùy chọn)* | Mật khẩu service account |
| `LDAP_REQUIRED_GROUP` | *(tùy chọn)* | Tên group hoặc DN đầy đủ mà user phải là thành viên |
| `LDAP_ALLOW_INSECURE` | `false` | Cho phép `ldap://` thuần không StartTLS (mật khẩu gửi không mã hóa). Mặc định bị từ chối |
| `LDAP_ACCESS_TOKEN_EXPIRE_MINUTES` | `480` | Thời hạn token phiên của tài khoản thư mục (không vượt quá `ACCESS_TOKEN_EXPIRE_MINUTES`). Việc xóa khỏi thư mục có hiệu lực khi token hết hạn |
| `LDAP_MAX_CONCURRENT_SIGNINS` | `8` | Số lần đăng nhập thư mục đang xử lý đồng thời trên mỗi worker uvicorn. Mỗi lần giữ một thread tối đa bằng thời gian chờ kết nối cho mỗi server, nên các yêu cầu vượt mức nhận HTTP 503 ngay thay vì làm đầy threadpool khi thư mục không truy cập được |
| `LOGIN_THROTTLE_MAX_FAILURES_PER_IP` / `_PER_USER` | `50` / `10` | Số lần đăng nhập thất bại tối đa theo địa chỉ client (cả hai endpoint) hoặc theo username từ một địa chỉ (chỉ LDAP) trong `LOGIN_THROTTLE_WINDOW_MINUTES` (`15`) trước khi trả HTTP 429. `0` để tắt. Sự cố thư mục không được tính. Node standby không ghi được bản ghi audit nên tự đếm lần thất bại trong một file ở thư mục tạm của container |
| `TRUSTED_PROXIES` | `auto` | Các reverse proxy được phép đặt `X-Forwarded-For`. `auto` tin loopback cùng các mạng Docker mà container backend đang gắn vào (đọc từ bảng định tuyến khi khởi động và mỗi 5 phút; ghi log mức INFO), không bao giờ tin gateway của các mạng đó (chính là máy host). Như vậy nginx và Traefik trong stack đi kèm luôn được tin, dù Docker cấp dải nào (`172.x`, `10.x`, `192.168.x`). Hoặc nhập danh sách IP/CIDR phân tách bằng dấu phẩy, có thể kèm `auto` (`auto,104.16.0.0/13` thêm một CDN). Header chỉ được tin khi peer kết nối được tin (người khác, như máy trong LAN hay gọi thẳng cổng 8000, chính là client bất kể header gửi gì); khi đó danh sách được duyệt từ bên phải và địa chỉ đầu tiên không được tin là client. Chỉ liệt kê proxy, không bao giờ liệt kê dải của client: client nằm trong dải được tin sẽ bị bỏ qua như một proxy và có thể tự khai bất kỳ địa chỉ nào, vượt qua throttle đăng nhập và danh sách IP của API key. Hãy đặt giá trị cụ thể khi dùng host networking (khi đó `auto` chỉ tin loopback và ghi cảnh báo) và trên Kubernetes (ingress controller thường ở subnet của node khác). Khi thiếu một proxy, backend ghi log `X-Forwarded-For ... not in TRUSTED_PROXIES` nêu tên proxy, mỗi giờ một lần, và cho đến khi thêm vào thì mọi người dùng dùng chung một nhóm throttle đăng nhập. Dùng cho bản ghi audit và throttle đăng nhập |
| `SIEM_WEBHOOK_URL` | *(tùy chọn)* | URL Splunk HEC hoặc Logstash HTTP input |
| `SIEM_WEBHOOK_TOKEN` | *(tùy chọn)* | Splunk HEC token hoặc bearer token |
| `SIEM_FORWARD_TACACS_EVENTS` | `false` | Chuyển tiếp bản ghi thống kê auth/authz/acct theo ngày đến SIEM (xem hướng dẫn sử dụng) |
| `SIEM_SYSLOG_HOST` | *(tùy chọn)* | Host syslog đích |
| `SIEM_SYSLOG_PORT` | `514` | Cổng syslog |
| `SIEM_SYSLOG_PROTOCOL` | `udp` | `udp` hoặc `tcp` |
| `AUDIT_LOG_RETENTION_DAYS` | `90` | Xóa audit log cũ hơn N ngày (0 = giữ mãi) |
| `AUDIT_LOG_MAX_ROWS` | `0` | Chỉ giữ N dòng gần nhất (0 = không giới hạn) |

Các biến **High Availability** (`NODE_ROLE`, `SCHEDULER_ENABLED`, `SYNC_MODE`, v.v.) xem tại [high-availability.md](high-availability.md).

---

## Nâng cấp lên 0.6.0

0.6.0 gộp bốn subdomain thành một URL duy nhất. Database không thay đổi gì —
toàn bộ công việc nằm ở DNS, `.env`, và một lần build lại image bắt buộc. Hãy
backup theo [Bước 1](#bước-1--backup-luôn-làm-trước) bên dưới trước.

### Chọn host nào làm URL duy nhất

Đây là quyết định quan trọng nhất, vì **`WEBAUTHN_RP_ID` được suy ra từ hostname
của `FRONTEND_HOST`**, và passkey đăng ký dưới host này không dùng được ở host khác.

| | Giữ được passkey cũ | Ghi chú |
|---|---|---|
| `DOMAIN=dashboard.example.com` | ✅ có | Người dùng vẫn thấy URL quen thuộc; API và MCP chuyển về đó |
| `DOMAIN=example.com` (hoặc host mới) | ❌ không | URL gọn hơn, nhưng mọi passkey đã đăng ký phải đăng ký lại |

Đăng nhập bằng mật khẩu và OAuth không bị ảnh hưởng trong cả hai trường hợp. Nếu
bạn có người dùng passkey và không có lý do đặc biệt, hãy giữ host dashboard hiện tại.

### 1. DNS

URL duy nhất cần A record riêng trỏ về Traefik. Trước đây chỉ `dashboard.` và
`api.` có — nếu bạn dựa vào wildcard, hãy kiểm tra nó thực sự bao phủ host bạn
chọn. `api.<domain>` có thể gỡ bỏ khi không còn client nào dùng.

### 2. `.env`

```dotenv
# Trước là tên miền gốc; giờ chính là host của ứng dụng.
DOMAIN=tacacs.example.com

# Mới trong 0.6.0. Để trống thì adminer./traefik. nằm dưới DOMAIN; đặt bằng tên
# miền gốc để giữ chúng trong wildcard *.example.com sẵn có.
TOOLS_DOMAIN=example.com

# Trước đây không được nhắc tới trong tài liệu, nên rất dễ còn nguyên giá trị
# localhost mặc định — làm hỏng CORS, passkey, OAuth và link trong email gửi đi.
FRONTEND_HOST=https://tacacs.example.com

# BẮT BUỘC để trống. Bundle giờ gọi chính origin của nó.
VITE_API_URL=

# Chuyển về URL duy nhất.
GOOGLE_REDIRECT_URI=https://tacacs.example.com/api/v1/oauth/google/callback
KEYCLOAK_REDIRECT_URI=https://tacacs.example.com/api/v1/oauth/keycloak/callback
```

`BACKEND_CORS_ORIGINS` có thể rút gọn: UI giờ cùng origin với API, và request
cùng origin không bao giờ bị preflight.

### 3. Build lại frontend — không được bỏ qua

`VITE_API_URL` được biên dịch vào bundle lúc build. Chỉ restart thôi thì host API
cũ vẫn nằm trong bundle, và mọi request sẽ đi tới hostname không còn phân giải được.

```bash
git pull origin main
docker compose -f docker-compose.yml build backend frontend
docker compose -f docker-compose.yml up -d
```

### 4. Đăng ký lại redirect URI của OAuth

Cập nhật authorised redirect URI trong **Google Cloud Console** và trong
**Keycloak client** cho khớp các giá trị ở trên. Redirect URI cũ sẽ lỗi ngay tại
nhà cung cấp, nên thông báo lỗi hiện trên màn hình của họ chứ không phải ứng dụng này.

### 5. Trỏ lại các MCP client

Đổi `https://api.<domain>/mcp/` thành `https://<domain>/mcp/` trong cấu hình của
từng client. **API key hiện có vẫn dùng được** — chỉ URL thay đổi. Hướng dẫn
trong ứng dụng tại **User Settings → API Keys** luôn hiển thị URL đúng với
deployment bạn đang xem.

### 6. HA peers

Mọi peer URL có dạng `api.<domain>` phải được cập nhật — sang URL duy nhất của
peer đó, hoặc sang `http://<ip>:8000` để đi thẳng tới backend, bỏ qua proxy. Kiểm
tra cả `PEER_BACKEND_URL`/`PEER_NODES` trong `.env` lẫn các bản ghi `HaPeerNode`
đã có trong database (`GET /api/v1/sync/peers`).

### 7. Kiểm tra

```bash
curl -sf https://tacacs.example.com/api/v1/utils/health-check/   # API qua proxy
curl -sI https://tacacs.example.com/docs                         # Swagger
curl -si -X POST https://tacacs.example.com/mcp/                 # 401 khi không có key
```

Sau đó đăng nhập, và — nếu bạn dùng — xác nhận passkey và OAuth vẫn hoạt động
trước khi coi như đã nâng cấp xong.

### Nếu có sự cố

Không có thay đổi nào chạm tới database, nên rollback chỉ là `git checkout <tag
cũ>`, khôi phục `.env` cũ và build lại. Không có migration nào phải hoàn tác.

---

## Nâng Cấp Lên Phiên Bản Mới

> **Cơ chế migration:** Container `prestart` tự động chạy `alembic upgrade head` trước khi backend khởi động. **Không** chạy migration thủ công — để Docker Compose xử lý thứ tự.

### Bước 1 — Backup (luôn làm trước)

```bash
export $(grep -v '^#' .env | xargs)

# Database
docker compose exec db pg_dump -U $POSTGRES_USER $POSTGRES_DB > backup_$(date +%Y%m%d_%H%M).sql

# File cấu hình TACACS+
tar -czf tacacs_config_backup_$(date +%Y%m%d_%H%M).tar.gz backend/tacacs_config/
```

### Bước 2 — Kiểm tra release notes

Đọc [release-notes.md](release-notes.md) cho phiên bản mục tiêu. Chú ý:
- **Breaking changes** — biến env đổi tên hoặc bị xóa
- **Biến env mới bắt buộc** — thêm vào `.env` trước khi restart
- **Bước migration thủ công** — hiếm gặp, được ghi rõ khi cần

### Bước 3 — Pull và rebuild

```bash
git pull origin main

docker compose -f docker-compose.yml build backend frontend
```

### Bước 4 — Restart

```bash
docker compose -f docker-compose.yml up -d
```

Docker Compose restart theo thứ tự phụ thuộc:
1. `db` — PostgreSQL (không thay đổi)
2. `prestart` — tự động chạy `alembic upgrade head`
3. `backend` — chỉ khởi động sau khi `prestart` thành công
4. `frontend` — phục vụ static assets mới

TACACS+ bị gián đoạn ~5–10 giây trong lúc backend restart.

### Bước 5 — Kiểm tra

```bash
# Xác nhận prestart đã chạy migration và thoát sạch
docker compose logs prestart | tail -20

# Xác nhận backend khởi động sạch
docker compose logs --tail=20 backend

# Xác nhận revision đang được áp dụng
export $(grep -v '^#' .env | xargs)
docker compose exec db psql -U $POSTGRES_USER $POSTGRES_DB -c \
  "SELECT version_num FROM alembic_version;"

# Xác nhận API healthy. Cổng 8000 cố ý không được publish ở production (chỉ có
# 49/tcp cho TACACS+), nên hãy hỏi thẳng container.
# Endpoint trả về đúng giá trị JSON `true`.
docker compose exec backend \
  curl -sf http://localhost:8000/api/v1/utils/health-check/

# Từ bên ngoài thì đi qua URL công khai:
curl -sf https://tacacs.yourdomain.com/api/v1/utils/health-check/
```

### Rollback

Nếu phiên bản mới có lỗi nghiêm trọng:

```bash
# 1. Khôi phục DB backup (thay toàn bộ dữ liệu — đảm bảo backup còn mới)
cat backup_<YYYYMMDD_HHMM>.sql | \
  docker compose exec -T db psql -U $POSTGRES_USER $POSTGRES_DB

# 2. Checkout phiên bản cũ
git checkout <tag-hoặc-commit-cũ>

# 3. Rebuild và restart
docker compose -f docker-compose.yml build backend frontend
docker compose -f docker-compose.yml up -d
```

> **Triển khai HA:** Xem [high-availability.md — Nâng Cấp](high-availability.md#nâng-cấp-lên-phiên-bản-mới) để biết quy trình rolling upgrade không gián đoạn.

---

## Backup

**Database:**

```bash
docker compose exec db pg_dump -U $POSTGRES_USER $POSTGRES_DB > backup_$(date +%Y%m%d).sql
```

**File cấu hình TACACS+:**

```bash
tar -czf tacacs_config_backup_$(date +%Y%m%d).tar.gz backend/tacacs_config/
```

**Khôi phục database:**

```bash
cat backup_20260101.sql | docker compose exec -T db psql -U $POSTGRES_USER $POSTGRES_DB
```
