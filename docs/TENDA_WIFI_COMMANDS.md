# The commands Tenda's driver sends to the Wi-Fi firmware

Read on 2026-12-24 in Tenda's own driver (`mtlk.ko`, copied from the i29 on 2026-12-15), by disassembly, without the i29. For task T167. What is missing, seen from the board: [`HARDWARE_USE_6.12.md`](HARDWARE_USE_6.12.md#ce-qui-nest-pas-encore-identifié).

**How far to trust it.** The number, the size and the bytes come from the instructions. The meaning of a field comes from the driver's own log texts and function names. What the firmware 6.1.1.72 *does* with a command is **not** known from here. Nothing was sent to the i29.

## In short

- 67 command numbers were found with the function that sends each one; **35 are not in the translation table of our patch `0001`**, so our driver has no way to send them today.
- `MU_OPERATION_CONFIG` (`0x44e`, 4 bytes) **is** in our table, number and size right. Only the code that sends it is missing: our driver sends `HE_MU_OPERATION_CONFIG` instead, which this firmware generation does not have (-122 at each start).
- `ATF_QUOTAS` (`0x45f`, 564 bytes) is not in our table. It does not switch a function on: a program must work out the shares and send them again and again.

## Sending to several devices at once: `MU_OPERATION_CONFIG`, `0x44e`

From `mtlk_core_set_mu_operation` and `mtlk_core_receive_mu_operation`:

| Byte | Content |
|---|---|
| 0 | 0 to set, 1 to read |
| 1 | The value: 0 or 1 in Tenda's settings |
| 2 | Answer of the firmware: anything but 0 is an error (the driver returns -23) |
| 3 | Not used by the driver |

The driver waits up to 30 s for the answer, and keeps the value once accepted. Tenda's settings had `muOperation='1'` and `ofdma='0'` for the 2.4 GHz network.

**Reading is the safest first trial:** byte 0 at 1, the rest at 0, says whether the firmware knows the command and what its value is now. It still needs the maintainer's agreement on the i29. `ofdma='0'` next to it suggests that Tenda did not use OFDMA on 2.4 GHz; which of the two the value 1 allows is not known.

A second one, `DYNAMIC_MU` (`0x472`, 8 bytes, `wave_core_cfg_send_dynamic_mu_type`), takes five bytes (0 to 4) from the caller, and byte 6 is the answer. The meaning of the five was not read.

## The share of the air time: `ATF_QUOTAS`, `0x45f`

From `mtlk_core_cfg_set_atf_quotas`. The message, little-endian, 564 bytes:

| Offset | Size | Content |
|---|---|---|
| 0 | 4 | Interval |
| 4 | 4 | Free time |
| 8 | 1 | Type of algorithm |
| 9 | 1 | Type of weighting |
| 10 | 1 | Number of networks (VAP) |
| 11 | 1 | Error code, filled by the firmware |
| 12 | 2 | Number of grants |
| 16 | 512 | One share of 2 bytes for each device, at `16 + 2 × SID` (256 places) |
| 528 | 32 | One byte for each network: the type of distribution, the same for all |
| 560 | 1 | Answer: anything but 0 is an error |

The bytes not named above stay at 0. The units of the interval and of the shares were not found.

What the driver receives from the program, big-endian: byte 1 distribution, 2 algorithm, 3 weighting, 4 to 7 interval, 8 to 11 free time, 12-13 number of networks, 14-15 number of devices, 16-17 number of grants, 18-19 length of what follows the 20 bytes of the header; then, for each grant, 2 bytes of SID and 2 bytes of share.

- The driver refuses a wrong length, too many networks or devices, and a SID above 256. **It lets 256 through**, one more than the table holds: it would write on the byte of the first network. Ours must stop at 255.
- Tenda's settings had `atf='1'` on the 2.4 GHz radio. This shows the setting, not that shares were really sent. No program that works them out was found in the files read so far.
- **A lead for the slow 2.4 GHz (D13), not a proof.** The phone at 3.0 Mb/s on 2026-12-24 was at -77 dBm: its weak signal is enough to explain that figure.

## Every command found

"In our table" is the translation table of `0001-wave600-gen6b-i29-firmware-interface.patch`. "No" does not mean useful. Two or three functions for one number often mean one to set and one to read.

| Number | Function in Tenda's driver | Size (bytes) | In our table |
|---|---|---|---|
| `0x402` | `_core_set_umi_key` | 58 | yes |
| `0x407` | `mtlk_hw_mmb_stop_card_finalize` | 0 | yes |
| `0x409` | `wave_core_get_pvt_sensor` | 8 | yes |
| `0x40b` | `_scan_do_scan`, `core_cfg_send_set_chan`, `mtlk_scan_recovery_continue_scan` | 216 | yes |
| `0x40c` | `scan_send_get_chan_load` | 4 | **no** |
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
| `0x438` | `poll_client_req` | 4 | **no** |
| `0x439` | `mtlk_mbss_send_vap_activate` | 1081 | yes |
| `0x43a` | `send_calibrate` | 44 | yes |
| `0x43c` | `mtlk_core_receive_reliable_multicast`, `mtlk_core_set_reliable_multicast` | 4 | **no** |
| `0x43d` | `mtlk_core_mcast_notify_fw` | 7 | **no** |
| `0x43e` | `mtlk_hw_psdb_send_fields` | not read | yes |
| `0x43f` | `mtlk_hw_psdb_send_table` | 8 | yes |
| `0x440` | `mtlk_efuse_eeprom_load_to_hw` | 8 | yes |
| `0x441` | `mtlk_efuse_eeprom_load_to_hw` | not read | **no** |
| `0x442` | `mtlk_efuse_eeprom_load_to_hw` | not read | yes |
| `0x444` | `core_on_rcvry_configure`, `mtlk_core_send_iwpriv_config_to_fw` | not read | **no** |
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
| `0x46a` | `mtlk_core_cfg_send_fast_drop`, `mtlk_core_receive_fast_drop` | 4 | **no** |
| `0x46e` | `core_cfg_country_code_set` | 4 | yes |
| `0x46f` | `wave_core_cfg_get_rts_rate` | 4 | **no** |
| `0x470` | `wave_core_set_nfrp_cfg` | 2 | **no** |
| `0x472` | `wave_core_cfg_get_dynamic_mu_cfg`, `wave_core_cfg_send_dynamic_mu_type` | 8 | **no** |
| `0x475` | `wave_core_cfg_get_twt_params` | 24 | **no** |
| `0x478` | `_wave_core_cfg_get_rts_threshold`, `_wave_core_cfg_set_rts_threshold` | 8 | **no** |
| `0x479` | `wave_core_cfg_receive_retry_limit`, `wave_core_cfg_send_retry_limit` | 4 | **no** |
| `0x47c` | `_wave_unsolicited_frame_template_push` | 16 | **no** |
| `0x47d` | `_wave_core_get_mu_ofdma_bf`, `wave_core_set_mu_ofdma_bf` | 8 | **no** |

**Not complete.** Only the numbers written as a constant next to the message are found, so a command sent another way is missing here: `BF_MODE_CONFIG` (`0x453`) or `STA_ADD` (`0x425`), for example. "Not read" is a size worked out while the driver runs.

## Where Tenda's system is still ahead

The maintainer wants a product better than Tenda's (2026-12-24). The aim and the order of work are in [`AGENT_NEXT.md`](AGENT_NEXT.md); these are the figures to beat, side by side. The speeds were not measured on the same day nor the same way.

| | Tenda | Linux 6.12, today |
|---|---|---|
| Internet to a 5 GHz client | 439 to 550 Mb/s | 308 Mb/s on 2026-12-24 next to the i29, 326 at best |
| Processor meanwhile | 15 to 18 % | One core almost full |
| Between the two cables | Never measured | About 400 Mb/s; 719 to 898 with `short_path` 3, off since D14 |
| Clients per band | 127 | 32 (W8: 64 planned) |
| 2.4 GHz | Air time shared and MU set on; speed never compared at the same place | Neither; D13 |
| Stability | Not measured by us | D14 (network stop, 2026-12-23), D15 (Wi-Fi firmware assert, 2026-12-24) |

The order proposed to the maintainer, who has not confirmed it: stability (D15, then D14), speed (`short_path` 3 without a stop), 2.4 GHz, clients per band, then beam forming and 160 MHz.
