# Network acceleration patches (T71)

Study, risks and router test: [`docs/HW_BRIDGE_OFFLOAD_6.12.md`](../../../docs/HW_BRIDGE_OFFLOAD_6.12.md).

`port/apply.sh` applies `00*.patch` to the port, after those of `../wave600-gen6b/`. Neither patch turns anything on.

| Patch | What |
|---|---|
| `0001` | A flowtable can bind to the Wi-Fi interfaces |
| `0002` | `right_fdb`: MAC addresses written by hand into the right switch, for the bench |

## Test

`test/run.sh` runs the real functions of the two drivers and of `nf_flow_table` in QEMU. The hardware is simulated: it shows what
the drivers ask for, not that frames are forwarded. It also types the commands of the router test, read from the study.

```sh
docker build -t wave600-mock research/kernel-6.12/wave600-gen6b/mock
docker run --rm -v "$PWD:/r:ro" -v <port with the patches>:/port:ro wave600-mock sh /r/research/kernel-6.12/offload/test/run.sh /port
```

Without `0001`, three checks fail (bind, callback, unbind). Without `0002`, its part is left out.
