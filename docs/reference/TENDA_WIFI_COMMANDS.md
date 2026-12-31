# The commands of the Wi-Fi firmware: Tenda's and ours

Task T167, 2026-12-24, without the i29. **None of these commands was sent to it.** Where each thing comes from:

- the numbers, the sizes and the senders: Tenda's own driver (`mtlk.ko`, copied from the i29 on 2026-12-15), by disassembly;
- the names and the fields: the vendor's public driver, branch `ugw_8.4.2` (GPL-2.0), `mhi_umi.h` and `core_config.c`. The sizes read in Tenda's driver agree with it, but for two: `0x45e`, where this firmware takes an older form, and `0x440` (23 bytes, not 8);
- what a command does: its handler in the firmware 6.1.1.72, the one of the i29;
- what Tenda sends: the start scripts of the first system.

## In short

- **Air time shared and several devices at once: there is nothing to catch up.** Tenda's settings say `atf='1'` and `muOperation='1'`, but its scripts write a fixed 0 for the first, and the lines of the second are commented out. By its files, neither was ever on.
- **The largest difference is the protection (RTS/CTS).** Tenda protects all its data on both bands, our driver never does. It is a field of a message that we already send: parameter `protection`, off (`0042`).
- **The second one is the "fast drop" of the rates.** Tenda switches it off, ours stays on: parameter `fast_drop`, untouched (`0043`). **Both were tried on 2026-12-25 next to the i29 (E74, [§45](HW_FINDINGS_2026-12-20.md)): no gain.** They are not the cause of the slow 2.4 GHz (D13).
- Of the 35 commands that our driver did not know, one was missing: the report of radars (`0x444`, corrected by `0041`). `0x438` serves since `0044`, `0x40c` since `0059`, `0x478` since `0060`. One may serve later: `0x445`. The others are tests, a repeater's work, or chips that the i29 does not have.
- **Never send `0x47a`:** the firmware stops on it. Since `0061` the driver no longer sends anything under that number. It stops on `0x469` too, with some values.

## What Tenda changes at the start

`/etc/sh/iw_custom_post_radio_cmd.sh` of the first system, the same for both bands, each time a radio starts:

| Tenda's line | What it changes | Ours |
|---|---|---|
| `s11nProtection 2` | RTS/CTS before all the data of a network | 0, never: no gain next to the i29 (§45). `0042` can choose |
| `sFastDrop 0` | Some lost frames no longer lower the rate at once | On, as the firmware starts: no gain without it (§45). `0043` can choose |
| `sScanParamsBG 100 20 1 1 1 200 5000` | A scan with networks on the air stays 200 ms with them between two channels | The same since T168 (`0039`) |
| `sCcaTh -50 -50 -50 -50 -50` | Sends although it hears others, up to -50 dBm | -62, -62, -72, -72, -69. **Not to copy**, see below |
| `sBfMode 4` | No beam forming | The same |
| `sReliableMcast 0`, for each network | The firmware does not turn group frames into single ones | The same: our driver makes the copies itself |
| `sCoCPower`, by the temperature | Antennas off when it is hot | `i29-thermal` does it |

**-50 dBm is above the levels of the European standards: not to copy.** For an antenna without gain, a radio must keep quiet from -62 dBm in 20 MHz on 5 GHz ([EN 301 893](https://www.etsi.org/deliver/etsi_en/301800_301899/301893/02.01.01_60/en_301893v020101p.pdf), 4.2.7.3.2.5) and from -57 dBm on 2.4 GHz at 20 dBm ([EN 300 328](https://www.etsi.org/deliver/etsi_en/300300_300399/300328/02.02.02_60/en_300328v020202p.pdf), 4.3.2.6.3.2; the gain of the antenna may be added). Tenda's figures were measured with -50: next to busy neighbours, its speed is not a fair aim.

## Protection: `SET_BSS`, `0x413`, byte 5

| Value | What the firmware does with the data of the network |
|---|---|
| 0 | Nothing, and does not even look at what gets lost. **Ours, inherited from the port** |
| 1 | RTS/CTS for a device or for the network as soon as too many frames are lost, and no longer when it goes better. The vendor's driver starts with it |
| 2 | RTS/CTS always. **Tenda's** |
| 3 | CTS-to-self always |
| 4 | CTS-to-self when too many frames are lost |

With RTS/CTS the i29 first asks for silence with a short frame, and the device answers. If a neighbour spoils it, only the short frame is lost, not up to 5 ms of data. It costs a little time where the air is free. So 1 or 2 can help 2.4 GHz where neighbours do not hear each other, and can cost some speed elsewhere: only a measurement tells.

What `hostapd` asks for old devices (protection, long slot, long preamble) is lost as well: our driver has no `change_bss`, slot and preamble are always short.

## Several devices at once: `0x44e` and `0x472`

- `MU_OPERATION_CONFIG` (`0x44e`: `op`, `enableMuOperation`, `st`) switches the groups of **Wi-Fi 5** (MU-MIMO). They are off when the firmware starts, and only this command switches them on: **off in both systems**. They need beam forming, off as well, and 2.4 GHz has no Wi-Fi 5. No patch.
- `DYNAMIC_MU_TYPE` (`0x472`: `dlMuType`, `ulMuType`, least and most devices in a group, `cdbConfig`, `op`, `st`) limits the groups of **Wi-Fi 6** (OFDMA). This firmware takes 0 (none) or 1 (OFDMA) down, 0 up, and groups of 4 or 8. Without it all these groups are allowed, four devices at a time, on both bands: **the same in both systems**. Nothing to send.
- `HE_MU_OPERATION_CONFIG`, which our driver sent at each start until `0061`, does not exist in this firmware: it answered -122.

## The share of the air time: `ATF_QUOTAS`, `0x45f`

The message, little-endian, 564 bytes:

| Offset | Size | Content |
|---|---|---|
| 0 | 4 | Interval, in ms (300 to 10,000) |
| 4 | 4 | Free time, in ms |
| 8 | 1 | Algorithm: 0 global, 1 weighted |
| 9 | 1 | Weights: 0 for each device, 1 for each device and priority, 2 for each network |
| 10 | 1 | Number of networks |
| 11 | 1 | Error code, filled by the firmware (1 to 5) |
| 12 | 2 | Number of devices with a share |
| 16 | 512 | One share of 2 bytes for each device, at `16 + 2 × SID` (256 places): percent × 100 |
| 528 | 32 | One byte for each network: 0 no sharing, 1 dynamic, 2 static |
| 560 | 1 | Answer: anything but 0 is an error |

- **Tenda never used it.** `lib/netifd/wireless/mac80211.sh` writes `distr_type=0` whatever `atf` says. The program that works out the shares exists, inside Tenda's `hostapd` (`hostapd_atf_calc_quotas`): that 0 switches it off.
- Tenda's driver lets a SID of 256 through, one more than the table holds. Ours would have to stop at 255.
- **If it is wanted one day, no program of our own is needed.** The `wpad` of our image already has the standard policy (`airtime_mode`, `airtime_sta_weight`, `airtime_bss_weight`, `airtime_bss_limit`, passed on by OpenWrt's scripts). Our driver would announce it and turn the weights into this message.
- Not for D13: next to the i29, one phone alone was slow. No patch.

## The 35 commands that our driver did not know

`op` is 0 to set and 1 to read, `st` is the answer of the firmware, 0 when it accepts. "-": nothing sent at the start.

| Command | Fields, in order | What the firmware does with it | Tenda | For us |
|---|---|---|---|---|
| `0x40c` `GET_CHANNEL_LOAD` | u32 load | Gives the share of the time the channel is busy | Its scan asks on each channel | **`0059`**: `iw survey dump` ([§63](HW_FINDINGS_2026-12-20.md)). What an automatic choice of the channel needs (F4) |
| `0x438` `POLL_CLIENT` | u16 device, u8 active, `st` | Says whether that device has been active since the last question (one bit for each, set by the chip itself) | Each time somebody reads a client | **`0044`**, E76 |
| `0x43c` `SET_MULTICAST_MODE` | `op`, u8 action, u8 network, `st` | Turns the group frames of a network into single ones | 0 | No: our driver makes the copies |
| `0x43d` `MULTICAST_ACTION` | u16 device, u8 action, u8 group (1 to 31), `st` | A device joins or leaves a group, for `0x43c` | - | No |
| `0x441` `SET_RFIC_CALIBRATION_DATA` | up to 22 bytes, `st` | Calibration of the radio chip | None: its log says that this i29 has no such data | No |
| `0x444` `ENABLE_RADAR_INDICATION` | u8 on, `st` | Reports the radars; without it the firmware keeps them to itself | 1 on both bands | **Done:** `0041`, T169 |
| `0x445` `SET_AGG_RATE_LIMIT` | u16 rate, u8 mode, `op`, `st` | Mode 1: a device below that rate gets transmissions of 1 ms (2.6 ms below 12 Mb/s) instead of 5.4 ms. For all the devices of the radio | - | **Perhaps:** a slow device far away would hold the air less long. After E43 and E74 |
| `0x447` `TEST_BUS_EN` | u32 on | A test output of the chip | - | No |
| `0x448` `SET_RX_TH` | `op`, s8 dBm, `st` | No longer hears the devices weaker than that | - | No |
| `0x449` `SET_RX_DUTY_CYCLE` | u32 on, u32 off, `op`, `st` | Receiver off part of the time (ms, below 32,768) | - | No |
| `0x44a` `SET_ADMISSION_CAPACITY` | u32, `op`, `st` | Air time kept for the calls that ask for it | - | No |
| `0x450` `RADAR_DETECTION_RSSI_TH_CONFIG` | s32 dBm, `op`, `st` | The weakest radar it looks for | - | No: a legal limit, left as it is |
| `0x451` `RTS_MODE_CONFIG` | `op`, u8 dynamic, u8 static, `st` | RTS frames that say the width of the channel | - | No |
| `0x454` `SET_IRE_SWITCH_B` | s8 filters, `st` | Filters of a repeater | - | No |
| `0x456` `SSB_MODE` | `op`, u8 on, u8 20 MHz, `st` | Single side band | - | No |
| `0x458` `BEACON_BLOCKED_INTERVAL` | u32 first, u32 next, `op`, `st` | How often the firmware complains that its beacons find no free air | - | No |
| `0x45a` `FREQ_JUMP_MODE` | u8 on, `st` | Frequency jump | - | No |
| `0x45b` `SLOW_PROBING_MASK` | `op`, u8 mask (0 to 0x7F), `st` | Leaves out some of the slow tests of the rates | - | No |
| `0x45e` `2_4GHZ_COEX` | `op`, u8 quality, u8 on, `st` (12 bytes in the newer header) | Shares 2.4 GHz with a Bluetooth chip | - | No such chip on the i29 |
| `0x45f` `ATF_QUOTAS` | above | above | - | No |
| `0x460` `STATIC_PLAN_CONFIG` | 192 bytes | A fixed plan of the groups, for tests | - | No |
| `0x461` `FIXED_LTF_AND_GI` | u8 automatic, u8 value (below 6), `op`, `st` | A fixed guard interval, for tests | - | No |
| `0x463` `OPERATING_MODE` | u16 device, u8 width, u8 streams | Fewer streams or a narrower channel | As a repeater only | No |
| `0x465` `HDK_PREPARE_ANT_CONFIG_CHANGE` | four antenna masks | First half of a move of antennas from one band to the other | - | No: the i29 is 2 + 2, soldered |
| `0x468` `QOS_PD_THRESH` | u16 (300 or more), u8 mode (0 to 2), u8 amount, `op`, `st` | Buffers kept for the priorities | - | No |
| `0x469` `RESTRICTED_AC_MODE` | u16 enter, u16 leave, u8 on, u8 priorities, `op`, `st` | Few buffers: some priorities only. **The firmware stops** if none is named with the mode on, or if "enter" is not below "leave" | - | No |
| `0x46a` `FAST_DROP_CONFIG` | `op`, u8 on, `st` | On: a lower rate at once after 2 to 6 lost frames in a row, or 5 to 13 out of 16. Off: the count out of 16 no longer does it, and the slowest rates and those of Wi-Fi 4 and 5 need 16 in a row. Those of Wi-Fi 6 keep 3 to 6 | 0 on both bands | **`0043`, E74** |
| `0x46f` `RTS_RATE_SET` | `op`, u8 (below 3), `st` | Rate of the RTS frames | - | No |
| `0x470` `NFRP_CONFIG` | u8 on, u8 threshold | Counts the command, nothing else | - | No |
| `0x472` `SET_DYNAMIC_MU_TYPE` | above | above | - | No |
| `0x475` `GET_TWT_PARAMS` | 24 bytes | Reads what a device that wakes up by appointment has agreed | - | To look, once such a device is there |
| `0x478` `SET_RTS_THRESHOLD` | u16 bytes, u8 network, u8 off, `op`, `st` | Protects the long frames only, with the machine of the protection | - | **`0060`, `0068`**: the threshold of `iw phy`, off at the start, E86 |
| `0x479` `SET_RETRY_LIMIT` | `op`, u8 (below 16), `st` | Number of tries for a frame | - | No |
| `0x47c` `SET_UNSOLICITED` | 16 bytes | Unknown to this firmware | - | No |
| `0x47d` `MU_OFDMA_BF_CONFIG` | u32 period, `op`, u8 mode, `st` | Beam forming for the groups of Wi-Fi 6 | - | No: beam forming is off |

**Known to the firmware; the code that would send them was not found in Tenda's driver.** None is of use today:

| Command | What the firmware does with it |
|---|---|
| `0x414` `SET_INTERFERER_DETECTION_PARAMS` | The level from which it reports an interferer |
| `0x415` `SEND_11B_SET_ANT` | The antennas of the oldest rates |
| `0x41a` `QAMPLUS_ACTIVATE` | "QAM+", on or off |
| `0x44b` `CPU_LOAD` | Reads the load counters of the chip's processors |
| `0x455` `FIXED_RATE_CONFIG`, `0x462` `FIXED_POWER` | A fixed rate, a fixed power, for tests |
| `0x459` `GET_CCA_TH` | Reads the sensing levels |
| `0x46b` `ERP_SET` | Radio off part of the time when nobody is connected, to save energy |
| `0x476` `GET_AX_DEFAULT_PARAMS` | Reads the start values of Wi-Fi 6 |
| `0x477` `SET_ETSI_PPDU_DURATION_LIMITS` | The longest frames that Europe allows. The region sent by `0x46e` switches them on by itself, and our driver sends it to both radios since T148 |
| `0x47b` `SET_AP_BEACON_INFO` | Beacon interval and DTIM of a network |
| `0x46c`, `0x471`, `0x473`, `0x474` | Nothing: refused, counted or only answered |
| **`0x47a` `PIE`** | **Stops. Never send it** |

## Where each number was found in Tenda's driver

"In our table" is the translation table of our driver: `0001`, then `0041`, `0043`, `0044`, `0059` and `0060`. "No" does not mean useful: see above. Two or three functions for one number often mean one to set and one to read.

| Number | Function in Tenda's driver | Size (bytes) | In our table |
|---|---|---|---|
| `0x402` | `_core_set_umi_key` | 58 | yes |
| `0x407` | `mtlk_hw_mmb_stop_card_finalize` | 0 | yes |
| `0x409` | `wave_core_get_pvt_sensor` | 8 | yes |
| `0x40b` | `_scan_do_scan`, `core_cfg_send_set_chan`, `mtlk_scan_recovery_continue_scan` | 216 | yes |
| `0x40c` | `scan_send_get_chan_load` | 4 | yes |
| `0x40d` | `mtlk_core_cfg_send_active_ant_mask` | 4 | yes |
| `0x40e` | `wave_progmodel_load` | 0 | yes |
| `0x40f` | `_mtlk_mmb_send_hw_dep_cfg` | 16 | yes |
| `0x411` | `mtlk_mbss_send_vap_activate`, `wave_radio_calibrate` | 71 | yes |
| `0x412` | `wave_radio_calibrate` | 4 | yes |
| `0x413` | `core_on_rcvry_configure`, `mtlk_core_set_bss` | 68 | yes |
| `0x41b` | `mtlk_hw_get_statistics` | 12 | yes |
| `0x426` | `core_ap_remove_sta` | 4 | yes |
| `0x429` | `core_cfg_internal_request_sid` | 12 | yes |
| `0x42a` | `core_remove_sid` | 4 | yes |
| `0x42b` | `core_ap_stop_traffic` | 4 | yes |
| `0x42c` | `core_on_rcvry_configure` | 8 | yes |
| `0x42d` | `_mtlk_send_filter_req` | 5 | yes |
| `0x435` | `mtlk_reload_tpc` | 200 | yes |
| `0x437` | `wave_radio_read_hdk_config` | 27 | yes |
| `0x438` | `poll_client_req` | 4 | since `0044` |
| `0x439` | `mtlk_mbss_send_vap_activate` | 1081 | yes |
| `0x43a` | `send_calibrate` | 44 | yes |
| `0x43c` | `mtlk_core_receive_reliable_multicast`, `mtlk_core_set_reliable_multicast` | 4 | **no** |
| `0x43d` | `mtlk_core_mcast_notify_fw` | 7 | **no** |
| `0x43e` | `mtlk_hw_psdb_send_fields` | not read | yes |
| `0x43f` | `mtlk_hw_psdb_send_table` | 8 | yes |
| `0x440` | `mtlk_efuse_eeprom_load_to_hw` | 23 | yes |
| `0x441` | `mtlk_efuse_eeprom_load_to_hw` | not read | **no** |
| `0x442` | `mtlk_efuse_eeprom_load_to_hw` | not read | yes |
| `0x444` | `core_on_rcvry_configure`, `mtlk_core_send_iwpriv_config_to_fw` | 4 | since `0041` |
| `0x445` | `mtlk_core_set_agg_rate_limit` | 8 | **no** |
| `0x447` | `wave_core_send_test_bus_mode` | 4 | **no** |
| `0x448` | `mtlk_core_cfg_get_rx_threshold`, `mtlk_core_set_rx_threshold` | 4 | **no** |
| `0x449` | `mtlk_core_cfg_get_rx_duty_cycle`, `mtlk_core_set_rx_duty_cycle` | 12 | **no** |
| `0x44a` | `mtlk_core_receive_admission_capacity`, `mtlk_core_set_admission_capacity` | 8 | **no** |
| `0x44d` | `mtlk_core_get_amsdu_num` | 8 | yes |
| `0x44e` | `mtlk_core_receive_mu_operation`, `mtlk_core_set_mu_operation` | 4 | yes |
| `0x44f` | `mtlk_core_cfg_send_cca_threshold_req` | 8 | yes |
| `0x450` | `mtlk_core_cfg_get_radar_rssi_threshold` | 8 | **no** |
| `0x451` | `mtlk_core_receive_rts_mode`, `mtlk_core_set_rts_mode` | 4 | **no** |
| `0x452` | `mtlk_core_cfg_receive_max_mpdu_length`, `mtlk_core_cfg_send_max_mpdu_length` | 8 | yes |
| `0x454` | `mtlk_core_cfg_recovery_ire_ctrl` | 4 | **no** |
| `0x456` | `mtlk_core_get_ssb_mode`, `mtlk_core_send_ssb_mode` | 4 | **no** |
| `0x458` | `mtlk_core_cfg_init_cca_adapt` | 12 | **no** |
| `0x45a` | `mtlk_core_cfg_send_freq_jump_mode` | 4 | **no** |
| `0x45b` | `mtlk_core_cfg_send_slow_probing_mask`, `mtlk_core_receive_slow_probing_mask` | 4 | **no** |
| `0x45c` | `wave_core_cfg_receive_txop_params`, `wave_core_cfg_send_txop_params` | 12 | yes |
| `0x45e` | `mtlk_core_receive_coex_config`, `mtlk_core_send_coex_config_req` | 4 | **no** |
| `0x45f` | `mtlk_core_cfg_set_atf_quotas` | 564 | **no** |
| `0x460` | `mtlk_core_cfg_set_static_plan` | 192 | **no** |
| `0x461` | `mtlk_core_set_fixed_ltf_and_gi` | 4 | **no** |
| `0x463` | `mtlk_core_cfg_set_operating_mode` | 4 | **no** |
| `0x464` | `mtlk_hw_send_hdk_antennas_config` | 8 | yes |
| `0x465` | `mtlk_hw_send_hdk_prepare_ant_config` | 4 | **no** |
| `0x468` | `mtlk_core_cfg_get_restricted_ac_mode_cfg`, `mtlk_core_cfg_send_pd_threshold` | 8 | **no** |
| `0x469` | `mtlk_core_cfg_get_restricted_ac_mode_cfg`, `mtlk_core_cfg_send_restricted_ac_mode` | 8 | **no** |
| `0x46a` | `mtlk_core_cfg_send_fast_drop`, `mtlk_core_receive_fast_drop` | 4 | since `0043` |
| `0x46e` | `core_cfg_country_code_set` | 4 | yes |
| `0x46f` | `wave_core_cfg_get_rts_rate` | 4 | **no** |
| `0x470` | `wave_core_set_nfrp_cfg` | 2 | **no** |
| `0x472` | `wave_core_cfg_get_dynamic_mu_cfg`, `wave_core_cfg_send_dynamic_mu_type` | 8 | **no** |
| `0x475` | `wave_core_cfg_get_twt_params` | 24 | **no** |
| `0x478` | `_wave_core_cfg_get_rts_threshold`, `_wave_core_cfg_set_rts_threshold` | 8 | yes |
| `0x479` | `wave_core_cfg_receive_retry_limit`, `wave_core_cfg_send_retry_limit` | 4 | **no** |
| `0x47c` | `_wave_unsolicited_frame_template_push` | 16 | **no** |
| `0x47d` | `_wave_core_get_mu_ofdma_bf`, `wave_core_set_mu_ofdma_bf` | 8 | **no** |

**Not complete.** Only the numbers written as a constant next to the message are found, so a command sent another way is missing here: `BF_MODE_CONFIG` (`0x453`) or `STA_ADD` (`0x425`), for example. "Not read" is a size worked out while the driver runs.

## What the access point announces

A beacon says what the access point can do, and a client may then use it. Compared on 2026-12-24 (T166), item by item, with the tables of the i29's own driver and with Intel's public source for this chip (release `ugw_8.4.2`). These two are the same.

| Announcement | Tenda's and Intel's | Ours, up to image 14 | With `0036` to `0038` | Why |
|---|---|---|---|---|
| Takes STBC: the same data sent by two antennas at once (Wi-Fi 4, 5 and 6) | No | **Yes** | No | Intel's driver answers no for the whole family of chips. A client that is far away may send this way, and the chip may not read it |
| Takes the extended range on 106 tones | No, only for a later chip | **Yes** | No | The same risk, for the same clients |
| Takes the shortest Wi-Fi 6 preamble (1x LTF with 0.8 µs) | No | **Yes** | No | Never announced by Intel, for any chip of the family |
| All Ack: takes one short answer for a whole group of frames | No | **Yes** | No | If the chip does not understand it, it sends the frames again. What is public of its registers does not name this answer |
| BSR and BQR: takes two kinds of reports of the clients, what they have to send and which channels are free | No | **Yes** | No | Read in the firmware 6.1.1.72: it counts them and throws them away. What a client has to send, it takes from another field, which they all fill in |
| Takes several kinds of traffic in one frame | No | **8** | No | The firmware stops at such a frame ([D15](WIFI_APP_FATAL_ANALYSIS.md#11-another-assert-170184-t165)) |
| Sends STBC in Wi-Fi 6 | No, only for a later chip | **Yes** | No | Only says what we send. Taken away to say the same |
| **Asks for 16 µs of padding behind each Wi-Fi 6 frame** | **Yes** | No: none | Yes | The time that the chip has to read the end of a frame before its answer, which must leave 16 µs later. In Linux, `mt76` asks for the same, `iwlwifi` for 80 and 160 MHz |

**Not known:** whether a client ever used one of these, and what was lost. With image 14 a phone at -77 dBm on 5 GHz still sent 83.0 Mb/s. The trial [E69](../guides/I29_TRIALS.md#on-any-image-nothing-is-cut) measures it, before and after.

**Announced by Tenda's, not by ours:** beamforming (line S9 of [the plan](../PLAN.md)), sleep by appointment (TWT), 4x LTF with 0.8 µs, the RU of 242 tones on 2.4 GHz, the sending of STBC in Wi-Fi 4 and 5. A client does without them,
and nothing is lost for that. Each one needs its messages to the firmware, or a test on the i29, first.

## Where Tenda's system is still ahead

Speed of the Wi-Fi, processor under load, number of clients: objectives 3, 4 and 5 of [the plan](../PLAN.md#the-goal), with the figures of both systems. The speed between the two cables was never measured on Tenda's system.
