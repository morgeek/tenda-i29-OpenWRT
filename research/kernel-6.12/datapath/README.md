# Lighter packet path (T95)

Study, order and router test: [`docs/HARDWARE_MAX_6.12.md`](../../../docs/HARDWARE_MAX_6.12.md).

`port/apply.sh` applies `00*.patch` after `../wave600-gen6b/` and `../offload/`. **Everything is off by default.**

| Patch | What |
|---|---|
| `0001` | `cpu_cost`: time per frame and per stage, free buffers |
| `0002` | `rx_prefetch`: prefetch while copying a received frame |
| `0003` | `tx_short_sync`: write back only the bytes sent |
| `0004` | `rx_csum`: observe, then use, the checksum verdict of the switch |
| `0005` | Accepts a smaller jumbo pool |
| `0006` | Detour through memory towards `lan0`, from mordesku's `83b3300` |

## Test

`test/run.sh` compiles the whole real `grx500-datapath.c` for a PC kernel, with simulated registers, and runs it in QEMU under KASAN and
kmemleak. It also types the commands of the router test, read from the study. It takes about 80 seconds. It proves neither a speed nor
what the real switch answers.

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
docker run --rm -v "$PWD:/r:ro" -v <port with the patches>:/port:ro wave600-mock sh /r/research/kernel-6.12/datapath/test/run.sh /port
```
