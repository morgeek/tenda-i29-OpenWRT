# Home Assistant & Grafana Integration — Tenda i29 V1.0 Pro

## 1. Prometheus + Grafana

Point Prometheus to `http://<ROUTER_IP>/cgi-bin/metrics`:

```yaml
scrape_configs:
  - job_name: tenda_i29_pro
    scrape_interval: 15s
    metrics_path: /cgi-bin/metrics
    static_configs:
      - targets: ['192.168.1.1']  # replace with your router IP
```

Then import [`grafana/tenda-i29-pro-dashboard.json`](../grafana/tenda-i29-pro-dashboard.json) in Grafana (`Dashboards → Import`). It tracks:
- Intel Wave radio temperature (`i29_radio_temp_celsius`) with `85 °C` / `100 °C` warning thresholds
- Intel PPA LAN/WAN hardware offload status (`i29_ppa_lan_enabled`, collisions)
- Live RX/TX throughput (`eth1`, `wlan2.1`, `wlan0.1`)
- Per-band Wi-Fi 6 client count, RSSI, and TX retry rate
- Available RAM and JFFS2 `/overlay` headroom

---

## 2. Home Assistant Sensors (`configuration.yaml`)

Poll live telemetry via `rest` or SSH `ubus call i29pro getStatus`:

```yaml
rest:
  - resource: http://192.168.1.1/cgi-bin/metrics  # replace with your router IP
    scan_interval: 30
    sensor:
      - name: "i29 Radio Temperature"
        unique_id: i29_radio_temp
        unit_of_measurement: "°C"
        device_class: temperature
        value_template: >-
          {{ (value | regex_findall('i29_radio_temp_celsius ([0-9.-]+)') | first | default(0)) }}
      - name: "i29 WiFi 5GHz Clients"
        unique_id: i29_wifi_5g_clients
        value_template: >-
          {{ (value | regex_findall('i29_wifi_stations_count\\{band="5 GHz"[^}]*\\} ([0-9]+)') | first | default(0)) }}
      - name: "i29 WiFi 2.4GHz Clients"
        unique_id: i29_wifi_24g_clients
        value_template: >-
          {{ (value | regex_findall('i29_wifi_stations_count\\{band="2.4 GHz"[^}]*\\} ([0-9]+)') | first | default(0)) }}
```

---

## 3. Night-Mode Front LED Automation (Stealth Schedule)

Using a `shell_command` over Dropbear SSH (with key authentication):

```yaml
shell_command:
  i29_led_off: >-
    ssh -i /config/.ssh/id_i29 -o HostKeyAlgorithms=+ssh-rsa -o StrictHostKeyChecking=accept-new
    root@192.168.1.1 'ubus call i29pro setLed "{\"mode\":\"off\"}"'
  i29_led_on: >-
    ssh -i /config/.ssh/id_i29 -o HostKeyAlgorithms=+ssh-rsa -o StrictHostKeyChecking=accept-new
    root@192.168.1.1 'ubus call i29pro setLed "{\"mode\":\"on\"}"'
```

---

## 4. Direct JSON Status API (`/cgi-bin/status.json`) — Homelab, Uptime Kuma & iOS Shortcuts

`/cgi-bin/status.json` exposes a zero-Lua `ubus` fast snapshot of thermal, Intel PPA, switch ports, WAV600 radios, Wi-Fi clients, and health invariants in a single JSON payload (protected by the same optional Bearer token configured in `/etc/i29pro_metrics.token`):

```sh
curl -fsS -H "Authorization: Bearer YOUR_TOKEN" http://192.168.1.1/cgi-bin/status.json
```

- **Uptime Kuma (`HTTP(s) - Json Query`):**
  - URL: `http://192.168.1.1/cgi-bin/status.json` (header `Authorization: Bearer YOUR_TOKEN` when token auth is enabled)
  - JSON Query: `$.health.ok` → Expected value: `true`
- **Homepage / Homarr Custom API Widget:**
  - Read `$.thermal.temp_c`, `$.system.cpu_pct`, `$.system.mem_avail_kb`, `$.ppa.lan_enabled`, and `$.stations.length`.
