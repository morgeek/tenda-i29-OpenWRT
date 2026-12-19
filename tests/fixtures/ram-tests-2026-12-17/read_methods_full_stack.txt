ok   i29pro.getSystemOverview 0.4s 7397B keys=webhook_preview,services,log_proto,log_size_kb,timezone,ntp_servers,security,hostname,webhook_url_set,cron,log_ip,log_port
     led: {}
ok   i29pro.getTotpStatus 0.3s 54B keys=ok,pending,enabled
ok   i29pro.getRoamingEvents 0.7s 23B keys=events
ok   i29pro.getNetworkOverview 0.6s 14307B keys=device_mode,arp,interfaces,neigh6,routes,conntrack,ipv6_config,dns_services,routes6,static_hosts
ok   i29pro.getConfigDiff 0.4s 4687B keys=ok,files,has_custom_baseline,baseline_ts
ok   i29pro.getRadioAdvanced 0.6s 820B keys=ok,radios
ok   i29pro.getHardwareOverview 0.5s 6243B keys=cpufreq,gswip_macs,gswip_storm,button_mode,crypto_eip97,rf_thermals,tx_limit,ap_modules,gswip_qos
     led: {'button_mode': 'led_stealth'}
ok   i29pro.getAuditLog 0.3s 1523B keys=ok,entries
ok   i29pro.getHealth 0.6s 260B keys=ok,alerts,checks
ok   i29pro.getFastStatus 0.5s 18725B keys=stations,radios,ports,netdev,system,rollback,history,ppa,iperf3_running,health,iperf3_available,thermal,leds
      ports [{"duplex": "Full", "role": "gswr", "name": "eth1", "up": true, "speed": 100}, {"duplex": "Half", "role": "gswl", "name": "eth0_4", "up": false, "speed": 0}]
     led: {'leds': '{"green_trigger": "none", "green_brightness": 0, "red_brightness": 255}'}
ok   i29pro.getFirewallOverview 0.3s 3433B keys=zones,defaults,forwardings,ratelimit_raw,synflood_raw,rules
ok   i29pro.getStatus 0.4s 24915B keys=radios,netdev,device_mode,paused_macs,known_macs,wifi_schedule,primary_ssids,iperf3_available,multi_psk,mac_filter,stations,ssids,radio_config,wifi_tuning
      ports [{"duplex": "Full", "role": "gswr", "name": "eth1", "up": true, "speed": 100}, {"duplex": "Half", "role": "gswl", "name": "eth0_4", "up": false, "speed": 0}]
ok   i29pro.getProcesses 0.4s 10958B keys=list,total
ok   i29pro.auditClientsHe 1.2s 5303B keys=ok,summary,clients
ok   i29pro.getLogs 0.3s 2607B keys=lines
ok   i29pro.getDmesg 0.3s 1938B keys=lines
ok   i29pro.configGuard 0.4s 41B keys=remaining_sec,armed
      {"remaining_sec": 0, "armed": false}
ok   i29pro.manageFleetPeers 0.3s 35B keys=ok,peers
ok   i29prod.getStats 0.1s 637B keys=version,uptime_sec,rss_kb,fast_ticks,med_ticks,slow_ticks,prom_writes,prom_age_sec,rpc_get_fast,rpc_get_history,rpc_get_stats,last_fast_ms,avg_fast_ms,last_med_ms
      version "2.8.0"
      rss_kb 1208
      uptime_sec 116
ok   i29prod.getFast 0.1s 13257B keys=thermal,ppa,ports,radios,stations,leds,netdev,iperf3_running,health,rollback,ndr,live_events,system,ping
      ports [{"name": "eth1", "role": "gswr", "up": true, "speed": 100, "duplex": "Full", "flaps": 0, "last_flap": 0, "state_sec": 116}, {"name": "eth0_4", "role": "gswl", "up": false, "speed": 0, "duplex": "Half", "flaps": 0, "last_flap": 0, "state_sec": 116}]
ok   i29prod.getHistory 0.0s 852B keys=capacity,interval_sec,count,samples
not ok: 0
