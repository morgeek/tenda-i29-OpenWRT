# Home Assistant & Grafana Integration — Tenda i29 V1.0 Pro

> **6.12 image:** a native MQTT 5 link with Home Assistant Discovery is specified in [`MQTT_HOME_ASSISTANT_SPEC.md`](MQTT_HOME_ASSISTANT_SPEC.md) (implemented as `i29-mqttd`, in the 6.12 image; it connected to a real broker from the i29 on 2026-12-21. The build for Tenda's system is on the branch `legacy`). **Sections 1 to 6 were written on Tenda's 4.9 system with the Pro stack.** Their pages (`metrics`, `status.json`) are in the 6.12 image too, but the PPA values and the interface names `eth0_4` and `eth1` are those of 4.9: on 6.12 the sockets are `lan0` and `lan1`, and there is no PPA: leave out *Tenda i29 Intel PPA Offload* of section 5, it stays off.

> **Addresses in `https://` only** (6.12 images from 2026-12-23): a request to `http://` is sent to `https://`, which most tools do not follow with the
> token. The router makes its own certificate, hence `insecure_skip_verify` and `verify_ssl: false` below.
> To go back to HTTP, with the password and the token in clear on the network: the box *Force HTTPS Redirect* of `/pro/` (*Admin & Security*), or over SSH
> `uci set uhttpd.main.redirect_https=0; uci commit uhttpd; /etc/init.d/uhttpd restart`. An update that keeps the settings does not switch it on again.

## 1. Prometheus + Grafana

`/cgi-bin/metrics` is **fail-closed** (`401 Unauthorized` unless `/etc/i29pro_metrics.token` exists and matches the `Authorization: Bearer <TOKEN>` header; `?token=` query strings are rejected). Set your token in `/pro/` (*Admin & Security → Prometheus Token*) or inspect the auto-generated `/etc/i29pro_metrics.token` over SSH, then point Prometheus to `https://<ROUTER_IP>/cgi-bin/metrics`:

```yaml
scrape_configs:
  - job_name: tenda_i29_pro
    scheme: https
    tls_config:
      insecure_skip_verify: true  # or configure ca_file for your custom PEM cert
    scrape_interval: 15s
    metrics_path: /cgi-bin/metrics
    authorization:
      type: Bearer
      credentials: "YOUR_METRICS_TOKEN"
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

Poll live telemetry via `rest` (HTTPS + mandatory `Authorization: Bearer` header) or SSH `ubus call i29pro getStatus`:

```yaml
rest:
  - resource: https://192.168.1.1/cgi-bin/metrics  # replace with your router IP
    verify_ssl: false
    scan_interval: 30
    headers:
      Authorization: "Bearer YOUR_METRICS_TOKEN"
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
    ssh -i /config/.ssh/id_i29 -o StrictHostKeyChecking=accept-new
    root@192.168.1.1 'ubus call i29pro setLed "{\"mode\":\"off\"}"'
  i29_led_on: >-
    ssh -i /config/.ssh/id_i29 -o StrictHostKeyChecking=accept-new
    root@192.168.1.1 'ubus call i29pro setLed "{\"mode\":\"on\"}"'
```

---

## 4. Direct JSON Status API (`/cgi-bin/status.json`) — Homelab, Uptime Kuma & iOS Shortcuts

`/cgi-bin/status.json` exposes a zero-Lua `ubus` fast snapshot of thermal, Intel PPA, switch ports, WAV600 radios, Wi-Fi clients, and health invariants in a single JSON payload (**fail-closed** `401 Unauthorized` unless `/etc/i29pro_metrics.token` is set and supplied via `Authorization: Bearer`):

```sh
curl -fsSk -H "Authorization: Bearer YOUR_TOKEN" https://192.168.1.1/cgi-bin/status.json
```

- **Uptime Kuma (`HTTP(s) - Json Query`):**
  - URL: `https://192.168.1.1/cgi-bin/status.json` (enable *Ignore TLS errors* unless using a trusted custom PEM cert + header `Authorization: Bearer YOUR_TOKEN`)
  - JSON Query: `$.health.ok` → Expected value: `true`
- **Homepage / Homarr Custom API Widget:**
  - Read `$.thermal.temp_c`, `$.system.cpu_pct`, `$.system.mem_avail_kb`, `$.ppa.lan_enabled`, and `$.stations.length`.

---

## 5. Complete Copy-Paste Home Assistant YAML Package (`packages/i29_pro.yaml`)

Save this file to `/config/packages/i29_pro.yaml` and enable `packages: !include_dir_named packages` under `homeassistant:` in `configuration.yaml`. Replace `192.168.1.1` and `YOUR_TOKEN` (if Metrics Bearer Token is enabled).

```yaml
rest:
  - resource: https://192.168.1.1/cgi-bin/status.json
    verify_ssl: false
    scan_interval: 15
    headers:
      Authorization: "Bearer YOUR_TOKEN"
    sensor:
      - name: "Tenda i29 Radio Temperature"
        unique_id: i29_radio_temp
        value_template: "{{ value_json.thermal.temp_c }}"
        unit_of_measurement: "°C"
        device_class: temperature
      - name: "Tenda i29 Wi-Fi Clients"
        unique_id: i29_wifi_clients
        value_template: "{{ value_json.stations | length }}"
        icon: mdi:wifi
      - name: "Tenda i29 Available RAM"
        unique_id: i29_mem_avail_kb
        value_template: "{{ (value_json.system.mem_avail_kb / 1024) | round(1) }}"
        unit_of_measurement: "MiB"
      - name: "Tenda i29 CPU Load"
        unique_id: i29_cpu_pct
        value_template: "{{ value_json.system.cpu_pct }}"
        unit_of_measurement: "%"
      - name: "Tenda i29 Gateway Latency"
        unique_id: i29_gw_rtt_ms
        value_template: "{{ value_json.ping.gw_rtt_ms | default(0) }}"
        unit_of_measurement: "ms"
      - name: "Tenda i29 WAN Latency"
        unique_id: i29_wan_rtt_ms
        value_template: "{{ value_json.ping.wan_rtt_ms | default(0) }}"
        unit_of_measurement: "ms"
    binary_sensor:
      - name: "Tenda i29 Health OK"
        unique_id: i29_health_ok
        value_template: "{{ value_json.health.ok }}"
        device_class: safety
      - name: "Tenda i29 Intel PPA Offload"
        unique_id: i29_ppa_ok
        value_template: "{{ value_json.ppa.lan_enabled and value_json.ppa.wan_enabled }}"
        device_class: connectivity

automation:
  - alias: "i29 Thermal Alert"
    trigger:
      - platform: numeric_state
        entity_id: sensor.tenda_i29_radio_temperature
        above: 90
        for: "00:02:00"
    action:
      - service: persistent_notification.create
        data:
          title: "Tenda i29 High Radio Temperature"
          message: "gPVT sensor reached {{ states('sensor.tenda_i29_radio_temperature') }} °C"

  - alias: "i29 Hardware Invariant Alert"
    trigger:
      - platform: state
        entity_id: binary_sensor.tenda_i29_health_ok
        to: "off"
        for: "00:01:00"
    action:
      - service: persistent_notification.create
        data:
          title: "Tenda i29 Health Guard Alert"
          message: "Check /pro/ console (thermal/PPA/service invariant triggered)."
```

---

## 6. Native `ntfy.sh` Mobile Push Alerts (No Extra Agents Required)

`i29-health-guard.sh` automatically detects `ntfy.sh` URLs saved in `/etc/i29pro_webhook.url` (configurable via `/pro/` → *Admin & Security → Health Webhook* or directly on the router) and sends plain-text alerts with `Title:` and `Priority: high` headers whenever thermal, RAM, service recovery, or **Mini-IDS unknown Wi-Fi MAC** events fire:

```sh
printf '%s\n' "https://ntfy.sh/your-private-i29-topic" > /etc/i29pro_webhook.url
chmod 600 /etc/i29pro_webhook.url
```

---

## 7. Alerts blueprint on the MQTT sensors (`i29-mqttd`, no router change)

[`ha-blueprints/i29_alertes.yaml`](ha-blueprints/i29_alertes.yaml) (messages in French) uses only the entities that
`i29-mqttd` already publishes through MQTT Discovery: processor and radio temperatures, free memory, free `/overlay`,
`Health problem`, `Thermal power limit`, and availability (LWT). Nothing is added on the router.

| Alert | Default |
|---|---|
| Processor temperature | above 105 °C for 3 min (Tenda caps the CPU at 115 °C) |
| Either radio | above 95 °C for 3 min (same as `i29-health-guard.sh`) |
| Free memory | below 12 MiB for 10 min (in normal use: 21-25 MB measured on 6.12, 26-34 MiB on 4.9) |
| Free `/overlay` | below 256 KiB (the reserve kept by `overlay_guard.sh`) |
| Health problem / thermal power limit | on for 5 min / on |
| Offline | 5 min unavailable, then a "back online" message (not sent when Home Assistant itself restarts) |

Install: copy the file to `/config/blueprints/automation/i29/`, then *Settings → Automations → Blueprints →
i29 : alertes → Create automation*, pick the i29 entities and a notification action such as
`notify.mobile_app_<phone>` with `message: "{{ message }}"`. Checked as YAML only; not yet loaded in a Home Assistant.
