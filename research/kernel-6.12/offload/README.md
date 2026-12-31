# Network acceleration patches (T71, T101)

Study, risks and router test: [`docs/reference/HW_BRIDGE_OFFLOAD_6.12.md`](../../../docs/reference/HW_BRIDGE_OFFLOAD_6.12.md).

`port/apply.sh` applies `00*.patch` to the port, after those of `../wave600-gen6b/`. None of them turns anything on: `right_auto` is switched on at the start by `i29-net-tune`, in the image ([`files/`](../files)).

| Patch | What |
|---|---|
| `0001` | A flowtable can bind to the Wi-Fi interfaces |
| `0002` | `right_fdb`: MAC addresses written by hand into the right switch, for the bench |
| `0003` | `right_auto`: the driver writes the addresses that the software bridge learns on the wired ports |
| `0004` | Those addresses leave the table in turns, for a moment only if the device is busy: `right_auto` no longer sends everything through the CPU for 5 s out of 80 |

## Test

`test/run.sh` runs the real functions of the two drivers and of `nf_flow_table` in QEMU. The hardware is simulated: it shows what
the drivers ask for, not that frames are forwarded. It also types the commands of the router test, read from the study.

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
docker run --rm -v "$PWD:/r:ro" -v <port with the patches>:/port:ro wave600-mock sh /r/research/kernel-6.12/offload/test/run.sh /port
```

Without `0001`, three checks fail (bind, callback, unbind). Without `0002`, its part is left out.

`test/follow.sh` puts the whole switch driver in front of the **real bridge of Linux 6.12**, in six virtual machines at the same time (KASAN, lockdep, about five minutes; `PARTS="turns moves"` runs some only). Devices and the
table of the switch are simulated; the commands are real ones (`ip`, `bridge`, `tc`), and those of the study. It needs a kernel with the bridge, built once by `test/kernel.sh`:

```sh
docker run --rm -v "$PWD:/r:ro" -v i29-bridge:/k wave600-mock sh /r/research/kernel-6.12/offload/test/kernel.sh /k/linux
docker run --rm -v "$PWD:/r:ro" -v <port with the patches>:/port:ro -v i29-bridge:/k:ro wave600-mock \
  sh /r/research/kernel-6.12/offload/test/follow.sh /port /k/linux
```
