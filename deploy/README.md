# Cloud deployment

The production deployment uses the same files in `docs/` as the local launcher. Nginx serves the public HTTPS endpoint, Gunicorn runs the Flask application, and Ollama serves BGE-M3 and Qwen privately on the host. The persistent Chroma directory and lecture ledger live in `/var/lib/vedantix` independently of the checked-out source code.

## Confirm zero-cost cloud capacity

Oracle Cloud Infrastructure (OCI) Always Free is a candidate for a small public demo. As of December 14, 2026, an Always Free-only tenancy allows a total of **2 Arm OCPUs and 12 GB RAM** across A1 Flex instances (1,500 OCPU-hours and 9,000 GB-hours per month). Confirm the current offer and capacity in the actual tenancy's home region before provisioning. Use one VM, `VM.Standard.A1.Flex`, Ubuntu 24.04 LTS ARM64, and an Always Free boot volume with sufficient capacity within the total 200 GB allowance. Keep within Always Free limits after the promotional trial. An optional temporary trial or paid account can have different allowances.

- [Always Free resources, limits and idle reclamation](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- [Free Tier trial and account lifecycle](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm)
- [Free Tier FAQ, identity verification and service availability](https://www.oracle.com/cloud/free/faq/)
- [Public Ubuntu instance networking guide](https://docs.oracle.com/en-us/iaas/Content/developer/apache-on-ubuntu/01oci-ubuntu-apache-summary.htm)

A confirmed Free Tier account, valid payment verification and eligible capacity are prerequisites. An eligible parent or legal guardian must handle account ownership, acceptance and identity/billing verification where the developer is under the age required to enter into the agreement. Enter accurate account details directly with Oracle. Free Tier can involve a temporary card authorization. Remain on the free account and select only included resources.

OCI can reclaim a VM when, during seven days, its CPU (95th percentile), network and A1 memory utilization are each below 20%. Oracle can also suspend an abandoned account that has been idle for 30 days or more. Always Free has no service-level agreement. Keep recoverable off-instance backups and expect possible downtime or lack of available capacity.

The published model download sizes are approximately 3.3 GB for [Qwen 3.5 4B Q4_K_M](https://ollama.com/library/qwen3.5/tags) and 1.2 GB for [BGE-M3](https://ollama.com/library/bge-m3). Runtime memory also includes the context cache, both models' working buffers, Python, Chroma and the operating system. ARM64 and RAM must be tested on the actual eligible VM. Treat the configuration below as a conservative starting point. If it fails the performance or memory checks, leave public deployment pending until suitable free capacity is available.

## 1. Install the application and models

Use an authorized SSH session. Verify the VM architecture, memory and disk first.

```sh
uname -m
lscpu
free -h
df -h /
sudo apt-get update
sudo apt-get install -y python3-venv git nginx curl ca-certificates rsync
python3 --version
```

These commands assume Ubuntu 24.04 ARM64 and Python 3.12. Transfer the verified source revision to `/opt/vedantix` (for example, clone the public repository and check out the tested commit). Record the commit and installed versions so the deployed source can be reproduced.

Create an unprivileged application user, a persistent data directory and the Python environment. If the user or environment already exists, reuse it.

```sh
sudo useradd --system --user-group --home-dir /var/lib/vedantix --shell /usr/sbin/nologin vedantix
sudo install -d -o vedantix -g vedantix -m 0750 /var/lib/vedantix
cd /opt/vedantix
sudo python3 -m venv .venv
sudo .venv/bin/python -m pip install --only-binary=:all: -r requirements-web.txt
sudo .venv/bin/python -m pip check
```

Install a current, tested Ollama release from the official [Linux ARM64 instructions](https://docs.ollama.com/linux). Install its service override, restart the service and pull the exact models used in the project.

```sh
sudo install -D -m 0644 deploy/ollama-override.conf /etc/systemd/system/ollama.service.d/vedantix.conf
sudo systemctl daemon-reload
sudo systemctl enable --now ollama
sudo systemctl restart ollama
ollama --version
ollama pull bge-m3:latest
ollama pull qwen3.5:4b-q4_K_M
ollama list
```

Check that the Ollama listener is bound to `127.0.0.1:11434`. The configuration limits parallel work, internal queue depth and loaded models. The application starts with a model keep-alive of zero to free memory after each inference. Tune this value only after a memory and latency benchmark. Review [Ollama concurrency and context settings](https://docs.ollama.com/faq) when tuning after a benchmark.

## 2. Restore the lecture data and start Gunicorn

Prefer an offline, consistent copy of the original `RAG Application/vector_db/` and `RAG Application/library.sqlite3` (including the matching raw transcript files in `json/` if available). Stop any process writing the source index while copying it. Keep both database files together and use the source revision that matches their metadata. Transfer them into `/var/lib/vedantix/` using the authorized SSH connection and assign ownership to `vedantix`.

For a clean deployment that has neither database, the included compact snapshot can rebuild them, without downloading lecture media or embedding every lecture again:

```sh
cd /opt/vedantix
sudo -u vedantix env VEDANTIX_DATA_DIR=/var/lib/vedantix HOME=/var/lib/vedantix \
  /opt/vedantix/.venv/bin/python library/restore_snapshot.py
```

The compact vectors are quantized. Preserve the original full-precision database when available and keep the backup of the original data separately.

```sh
sudo install -d -m 0750 /etc/vedantix
sudo install -m 0640 deploy/vedantix.env.example /etc/vedantix/vedantix.env
sudo install -m 0644 deploy/vedantix.service /etc/systemd/system/vedantix.service
sudo systemctl daemon-reload
sudo systemctl enable --now vedantix
curl --fail-with-body http://127.0.0.1:8000/api/health
sudo ss -lntp
```

The application listens on `127.0.0.1:8000`. Edit `/etc/vedantix/vedantix.env` to tune deployment settings, and restart the service after a change. Gunicorn uses one threaded worker so the Chroma index, request limiter and inference semaphore are all shared within the process. Use one worker on this deployment. It accepts a small number of HTTP requests while a single inference is in progress.

## 3. Create the HTTPS endpoint

Set the VM's public IPv4 address, preferably a stable assigned address from the included resources. A domain that is already owned or available without charge can also be used. Restrict SSH ingress to the authorized operator's IP. In both the OCI virtual network rules and any operating-system firewall, permit public TCP ports 80 and 443, and keep 8000 and 11434 private. Preserve the working SSH rule while changing the firewall.

Deploy the HTTP challenge endpoint first. Set the shell variable `VEDANTIX_HOST` to the actual public IPv4 address or DNS name (the following read command prompts for it). If using DNS, confirm that the hostname resolves to this VM.

```sh
printf "Public IPv4 address or hostname: "
read -r VEDANTIX_HOST
sudo install -d -m 0755 /var/www/vedantix-acme
sed "s/__SERVER_NAME__/$VEDANTIX_HOST/g" deploy/nginx-acme.conf | \
  sudo tee /etc/nginx/sites-available/vedantix >/dev/null
sudo ln -sfn /etc/nginx/sites-available/vedantix /etc/nginx/sites-enabled/vedantix
```

On a dedicated fresh VM, remove only Nginx's default site symlink, enable Nginx and test the configuration.

```sh
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

Install current Certbot using its [official installation instructions](https://certbot.eff.org/instructions) and verify its version. Public IP certificates require Certbot 5.4+ for webroot and the Let's Encrypt short-lived profile (160 hours). The certificate is free and a domain purchase is unnecessary. [IP address certificate instructions](https://letsencrypt.org/2026/03/11/shorter-certs-certbot)

For a public IPv4 address:

```sh
sudo certbot certonly --dry-run --preferred-profile shortlived \
  --webroot -w /var/www/vedantix-acme --ip-address "$VEDANTIX_HOST"
sudo certbot certonly --preferred-profile shortlived --cert-name "$VEDANTIX_HOST" \
  --webroot -w /var/www/vedantix-acme --ip-address "$VEDANTIX_HOST"
```

For an available DNS hostname:

```sh
sudo certbot certonly --dry-run --webroot -w /var/www/vedantix-acme -d "$VEDANTIX_HOST"
sudo certbot certonly --cert-name "$VEDANTIX_HOST" \
  --webroot -w /var/www/vedantix-acme -d "$VEDANTIX_HOST"
```

Review the actual paths returned by `sudo certbot certificates`. Once a trusted production certificate exists, use those paths to substitute the HTTPS configuration's placeholders. The commands below assume the certificate name equals the hostname or IP.

```sh
sed -e "s|__SERVER_NAME__|$VEDANTIX_HOST|g" \
    -e "s|__TLS_FULLCHAIN__|/etc/letsencrypt/live/$VEDANTIX_HOST/fullchain.pem|g" \
    -e "s|__TLS_PRIVKEY__|/etc/letsencrypt/live/$VEDANTIX_HOST/privkey.pem|g" \
    deploy/nginx-https.conf | sudo tee /etc/nginx/sites-available/vedantix >/dev/null
sudo nginx -t
sudo systemctl reload nginx
sudo install -D -m 0755 deploy/reload-nginx /etc/letsencrypt/renewal-hooks/deploy/reload-nginx
sudo certbot renew --dry-run --run-deploy-hooks
systemctl list-timers
```

Verify that an automatic certificate renewal job runs at least twice daily and reloads Nginx after renewal. IP certificates need especially reliable frequent renewal. The HTTP challenge remains reachable on port 80 and all other HTTP requests redirect to HTTPS.

## 4. Validate before announcing the link

Start with the loopback endpoint before publishing. Use the same verification with the actual HTTPS endpoint from a different device and network. A successful public response must include the lecture citations with real timestamps.

```sh
curl --fail-with-body http://127.0.0.1:8000/api/health
curl --fail-with-body --max-time 490 -sS -w '\nHTTP %{http_code}, total %{time_total}s\n' \
  -H 'Content-Type: application/json' -H 'Accept: application/json' \
  -d '{"q":"What is the difference between classification and clustering?","history":[]}' \
  http://127.0.0.1:8000/api/chat
free -h
ollama ps
sudo journalctl -u vedantix -u ollama --since today --no-pager
sudo journalctl -k --since today --no-pager | grep -Ei 'out of memory|oom-kill' || true
```

- Measure actual cold and repeated requests on the selected ARM64 VM. During a request monitor `free -h`, `vmstat 1`, loaded model sizes and service memory. Observe a representative request with several source passages and a follow-up. There must be adequate memory headroom and no OOM or sustained swap pressure. Time to the first streamed answer and end-to-end latency must be useful on the chosen CPU and below the configured request deadline.
- Try two independent sessions asking different questions concurrently. Ensure each completed request has its own history, answer and citations. With the default one-inference limit, the second request may receive a timely busy response. Retry after the first completes and check that the second answer is independent. Verify the configured per-client request limit and recovery after overload.
- Verify `/api/health` reports HTTP 200 only when the loaded index and both model tags are available. Before exposing the site, perform a controlled Ollama stop/start test and confirm a temporary unavailable response followed by recovery.
- Verify `https://$VEDANTIX_HOST/` from outside the VM using normal TLS validation, the HTTP redirect, the public chat stream, the desktop and mobile pages, and the citation links. Confirm ports 8000 and 11434 are unreachable externally.
- Restart the application, and during controlled pre-publication validation reboot the VM. Verify automatic restart, healthy index, and a new question. Check that the model, data and certificate still exist.

Record the measured results and the checked source revision. Add the real public URL to the project README once these checks pass.

## 5. Logs and recoverable backups

Application and Ollama logs are in the systemd journal. The included journal drop-in limits retention and disk use. Nginx writes access and error logs under `/var/log/nginx/`; its access log includes method, path, status and timing while excluding query parameters and request bodies. Confirm that the system logrotate configuration covers these files.

```sh
sudo install -D -m 0644 deploy/journald.conf /etc/systemd/journald.conf.d/vedantix.conf
sudo systemctl restart systemd-journald
sudo journalctl -u vedantix -u ollama
sudo tail -n 50 /var/log/nginx/vedantix-error.log
```

The supplied backup job takes the application briefly offline, archives the entire persistent data directory, checks the archive, and restarts the application. While running public service, perform ingestion or imports only during coordinated maintenance when they cannot overlap with this backup. Keep the archive private.

```sh
sudo install -m 0644 deploy/vedantix-backup.service deploy/vedantix-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now vedantix-backup.timer
sudo systemctl start vedantix-backup.service
sudo systemctl status vedantix-backup.timer
sudo ls -lh /var/backups/vedantix/
```

The timer is scheduled at 02:30 UTC and keeps approximately two weeks of daily snapshots. Verify the archive and transfer copies off the VM over the authorized SSH connection. Always Free includes up to five OCI volume backups and 20 GB object storage, subject to the current allowance in the tenancy. Choose included resources only.

For recovery, stop the application and any index-writing tools. Retain the current data in a separate directory if space permits, restore a known-good archive into a fresh `/var/lib/vedantix`, and verify ownership `vedantix:vedantix` before restarting. Reinstall the same application revision and model tags if the VM was lost. Re-run health, citations, HTTPS and concurrency checks before reopening public access.
