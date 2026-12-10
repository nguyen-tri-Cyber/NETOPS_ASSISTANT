# CI/CD cho NETOPS_ASSISTANT

| Workflow | Khi chạy | Kết quả |
| --- | --- | --- |
| [CI](../.github/workflows/ci.yml) | Pull request và push nhánh `feature/*`, `fix/*` hoặc `security/*` | Kiểm tra dependency, secret, cú pháp và test Python/JavaScript. Build image Linux amd64, khởi động chín dịch vụ với PostgreSQL tạm, kiểm tra Alembic head và quyền truy cập API. |
| [Auto PR](../.github/workflows/auto-pr.yml) | CI xanh trên nhánh do chủ repo push, khi đã bật tự động hóa | Mở PR vào `main` và gộp đúng commit khi CI của PR và SonarCloud đạt. PR có thay đổi workflow hoặc script triển khai được giữ để xem xét. |
| [Release](../.github/workflows/release.yml) | Push vào `main` hoặc chạy thủ công với phiên bản `v1.2.3` | Kiểm tra lại commit trên `main`. Khi bật tự động hóa, publish image đã test và provenance cho bản `build-<commit>`. |
| [VPS pull](../deploy/pull-release.sh) | Timer trên VPS | Kiểm tra release của commit hiện tại trên `main`, xác minh provenance trước khi kéo image theo digest và triển khai. |
| [Deploy](../.github/workflows/deploy.yml) | Chạy thủ công từ `main` | Triển khai bản SemVer qua SSH vào staging hoặc production đã cấu hình. |

## Bật luồng push tự động

1. Tạo GitHub Environment **automation**, giới hạn deployment branch ở `main`. Thêm secret `NETOPS_PR_TOKEN` là fine-grained PAT dành riêng cho repo này, với Contents và Pull requests quyền đọc/ghi, Actions và Checks quyền đọc. Token riêng cho phép PR và lần merge tự kích hoạt các workflow tiếp theo. [Sự kiện do token GitHub tạo](https://docs.github.com/en/actions/concepts/security/github_token)
2. Đặt repo variable `NETOPS_AUTO_PR=true`. Chủ repo push vào nhánh như `feature/ten-tinh-nang`. Sau khi CI trên nhánh đạt, bot mở PR, đợi CI PR và SonarCloud, rồi squash merge vào `main` nếu các check đạt. Khi có lỗi, push bản sửa lên cùng nhánh.
3. Đặt repo variable `NETOPS_AUTO_RELEASE=true`. Mỗi commit mới trên `main` chạy lại CI và xuất GitHub Release `build-<commit>` khi CI đạt.
4. Cài timer VPS theo phần dưới. VPS kiểm tra bản phát hành khoảng hai phút một lần và dùng cấu hình Compose trên máy.

## Cài VPS pull một lần

Máy Linux cần `gh` hỗ trợ xác minh provenance, `jq`, Docker Compose, Python 3, `flock` và systemd. Máy cần kết nối ra GitHub và GHCR.

Chép `deploy/install-pull-release.sh`, `deploy/release.sh`, `deploy/pull-release.sh` và `deploy/netops-release-pull.timer` vào cùng một thư mục trên VPS. Tạo token GitHub classic chỉ có scope `read:packages` để VPS đọc package GHCR. Chạy installer một lần bằng quyền quản trị và nhập token tại prompt.

```bash
sudo bash install-pull-release.sh nguyen-tri-Cyber/NETOPS_ASSISTANT
sudo journalctl -u netops-release-pull.service -n 80
```

Installer lấy file Compose và overlay từ container `monitor-api` đang chạy, kiểm tra cấu hình, lưu token trong file giới hạn quyền và bật timer. Timer kiểm tra bản phát hành tự động mới nhất của commit hiện tại trên `main`.

Khi một digest đã thử triển khai và gặp lỗi, timer giữ trạng thái để tránh lặp rollout và sao lưu. Người vận hành xem log rồi xóa file `auto-attempted` trong thư mục trạng thái khi muốn thử lại cùng bản.

## Cấu hình Deploy thủ công qua SSH

Tạo GitHub Environments **staging** và **production**, giới hạn deployment branch ở `main`. Điền cấu hình cho từng Environment. Dùng máy, dữ liệu và khóa SSH riêng cho staging.

| Loại | Tên | Giá trị |
| --- | --- | --- |
| Variable | `NETOPS_SSH_HOST` | DNS name hoặc IPv4 của máy đã chuẩn bị. |
| Variable | `NETOPS_SSH_USER` | Tài khoản triển khai có forced command. |
| Variable | `NETOPS_SSH_PORT` | Cổng SSH, mặc định 22. |
| Secret | `NETOPS_SSH_KEY` | Private key dành riêng cho workflow của môi trường. |
| Secret | `NETOPS_SSH_KNOWN_HOSTS` | Dòng host key đã xác minh qua console/kênh quản trị tin cậy. Dùng `[host]:port` nếu cổng khác 22. |

Workflow dùng `GITHUB_TOKEN` để publish và đọc provenance. Nếu package GHCR ở chế độ private, cấp quyền pull cho tài khoản Docker trên máy đích và đăng nhập GHCR tại máy. Token DB, Telegram và provider AI ở `.env` của máy đích.

## Chuẩn bị máy Compose

Máy Linux cần Bash, Docker Compose v2 có `--wait`, Python 3 và `flock`. Thiết lập stack theo [hướng dẫn triển khai](DEPLOYMENT.md) trước, với Compose project `netops-product`. Cấu hình `NETOPS_TOOLS_TOKEN` nếu phiên bản Compose đang dùng yêu cầu. Giữ bộ file Compose và overlay theo môi trường, bao gồm cấu hình Caddy và giới hạn Azure nếu đang dùng. Các dịch vụ Python chạy cùng image và lấy image qua `NETOPS_IMAGE`.

Cài [release.sh](../deploy/release.sh) tại `/usr/local/sbin/netops-release` với chủ sở hữu root và mode `0755`. Tạo thư mục trạng thái riêng, chẳng hạn `/var/lib/netops-release` mode `0700`. Tài khoản thực thi cần đọc `.env`, chạy Docker CLI và ghi vào thư mục trạng thái. Nếu hệ thống dùng `sudo docker`, dùng wrapper root-owned với tham số cố định và chỉ cấp quyền sudo cho wrapper đó.

Ví dụ wrapper `/usr/local/sbin/netops-deploy-entry` trên máy Azure. Thay đường dẫn bằng đường dẫn tuyệt đối của máy và truyền đủ overlay theo đúng thứ tự đang vận hành.

```bash
#!/usr/bin/env bash
set -euo pipefail
exec /usr/local/sbin/netops-release \
  /srv/netops /var/lib/netops-release ghcr.io/nguyen-tri-cyber/netops_assistant \
  /srv/netops/compose.override.yaml /srv/netops/deploy/compose.azure-2cpu-4g.yaml
```

Ví dụ sudoers cho tài khoản `netops-cd`. Cài bằng `visudo`.

```sudoers
Cmnd_Alias NETOPS_DEPLOY = /usr/local/sbin/netops-deploy-entry ""
Defaults!NETOPS_DEPLOY env_keep += "SSH_ORIGINAL_COMMAND"
netops-cd ALL=(root) NOPASSWD: NETOPS_DEPLOY
```

Trong `authorized_keys` của tài khoản đó, gắn public key của workflow với forced command. Wrapper, script, thư mục cấu hình Compose và state phải thuộc quyền quản trị của máy. Giới hạn SSH theo quy tắc mạng đã duyệt và bảo đảm runner có đường tới cổng SSH.

```text
restrict,command="/usr/bin/sudo -n /usr/local/sbin/netops-deploy-entry" ssh-ed25519 <public-key> netops-cd
```

## Phát hành và theo dõi

1. Push các commit cập nhật từ nhánh `main` bằng `git push origin main`. Sau khi CI xanh, chạy **Release → Run workflow** trên `main` và nhập phiên bản mới.
2. Kiểm tra GitHub Release và `release.json`. Chạy **Deploy** vào `staging`. Xác minh portal HTTPS, đăng nhập, quyền truy cập và worker bằng dữ liệu staging.
3. Chạy **Deploy** với cùng phiên bản vào `production`. Kiểm tra kết quả workflow, HTTPS `/health` qua Caddy và trạng thái worker sau rollout.

Workflow CD gửi digest đến máy đích. File Compose và các overlay được quản lý trên máy và cần được cập nhật khi một bản phát hành thay đổi cấu hình triển khai. Khi dùng Docker Compose thủ công sau một lần deploy, truyền `.env` của máy trước và `/var/lib/netops-release/current.env` sau, cùng các overlay hiện hành. File thứ hai ghim image của lần rollout thành công gần nhất.

## Sao lưu và rollback

- Mỗi lần rollout khóa triển khai trên máy, giữ lại image đang chạy và tạo dump PostgreSQL cùng SHA-256 và danh mục `pg_restore --list`. Thư mục backup nằm dưới thư mục trạng thái. Đặt chính sách lưu giữ và sao lưu ngoài máy phù hợp với dung lượng thực tế.
- Script cập nhật theo thứ tự gateway/tools/agent → API → worker và các dịch vụ ứng dụng tùy chọn đang chạy. Compose giữ nguyên PostgreSQL và tunnel. Script kiểm tra API health và revision DB đích khi kết thúc.
- Nếu rollout thất bại và cả image cũ lẫn image mới dùng cùng revision DB, script thử khôi phục image trước đó và đánh dấu job thất bại để người vận hành thấy sự cố. Workflow **Deploy** cũng nhận phiên bản cũ đã publish nếu tương thích với revision DB hiện hành.
- Nếu bản mới có migration và rollout lỗi, đường dẫn dump và file `previous.env` được ghi trong log workflow. Người vận hành kiểm tra revision hiện tại và ưu tiên triển khai bản sửa tương thích. Khi cần khôi phục dữ liệu, làm theo [quy trình restore vào database rỗng](DEPLOYMENT.md#backup-và-restore) và đối chiếu checksum trước khi chuyển traffic.

## Chạy lại kiểm tra cục bộ

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
python -m infra.security_check.scan_secrets
python -m pytest -q
node --test tests/*.cjs
docker build --platform linux/amd64 --provenance=false -f infra/Dockerfile -t netops-ci:candidate .
python scripts/ci_smoke.py netops-ci:candidate
```

Smoke test tạo tên project, network, volume và thông tin xác thực riêng cho mỗi lần chạy. Test kiểm tra PostgreSQL và API nội bộ, sau đó dọn tài nguyên tạm. Các lượt kiểm tra AI provider, Telegram và tunnel thật thuộc môi trường staging.

Docker cài wheel ứng dụng theo phiên bản và SHA-256 trong `requirements-runtime.lock`.
CI dùng `requirements-ci.lock` để cài thêm các gói kiểm thử với cùng cơ chế.
Khi sửa `requirements.txt` hoặc `requirements-dev.txt`, tạo lại lock cho Python 3.13 Linux amd64 và commit lock thay đổi.

```bash
docker run --rm --platform linux/amd64 --mount "type=bind,source=$PWD,target=/src" \
  --workdir /src python:3.13-slim python scripts/lock_ci_dependencies.py
```
