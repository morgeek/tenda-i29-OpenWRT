# Drafts: not built, not in any image

`0021-wave600-gen6b-firmware-statistics.diff`, 2026-12-22: asks the i29's firmware for its statistics (real transmit rate, retries, channel load), to
understand the slow 2.4 GHz download (D13). **Never compiled nor tried.** It applies on the port at `04bbf10` after the patches of the installed image.

- Read in the firmware: message `0x042e`, 12 bytes, buffer of `0x1bf68` bytes. **Only one request at a time**, or the firmware stops.
- To do: compile, teach the fake firmware this message and this rule, then make it a numbered patch.
