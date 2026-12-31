# i29 fuzz harnesses

These harnesses target parser helpers with libFuzzer, and the whole core of `i29-mqttd` (commands of the broker, snapshots of the i29). They require clang and ASan/UBSan, the last one `libjson-c-dev` too.

```sh
clang -DI29PROD_UNIT_TEST -Isrc/i29prod/test_stubs \
  -fsanitize=fuzzer,address,undefined tests/fuzz/i29prod_fuzz.c -o i29prod-fuzz
./i29prod-fuzz tests/fuzz/seeds/i29prod -runs=300000

clang -DI29ACME_UNIT_TEST \
  -fsanitize=fuzzer,address,undefined tests/fuzz/i29acme_fuzz.c -o i29acme-fuzz
./i29acme-fuzz tests/fuzz/seeds/i29acme -runs=300000

clang -fsanitize=fuzzer,address,undefined tests/fuzz/i29mqttd_fuzz.c -ljson-c -o i29mqttd-fuzz
./i29mqttd-fuzz tests/fuzz/seeds/i29mqttd -runs=300000
```
